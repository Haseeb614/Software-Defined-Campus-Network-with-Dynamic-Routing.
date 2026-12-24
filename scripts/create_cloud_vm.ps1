# Create the Ubuntu cloud-image VM and configure its local SSH port forward.
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$OvaPath,
    [string]$SshPublicKeyPath = '',
    [string]$VmName = 'SDN-Campus-Network',
    [string]$VmUser = 'sdnlab',
    [int]$MemoryMb = 2048,
    [int]$CpuCount = 2,
    [int]$DiskMb = 20480,
    [int]$SshHostPort = 2222
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($SshPublicKeyPath)) {
    $SshPublicKeyPath = Join-Path $PSScriptRoot '..\configs\ssh\sdn_campus_ed25519.pub'
}
$VBoxManage = Join-Path $env:ProgramFiles 'Oracle\VirtualBox\VBoxManage.exe'
if (-not (Test-Path -LiteralPath $VBoxManage)) { throw 'VBoxManage.exe was not found.' }
if (-not (Test-Path -LiteralPath $OvaPath)) { throw "OVA not found: $OvaPath" }
if (-not (Test-Path -LiteralPath $SshPublicKeyPath)) { throw "SSH public key not found: $SshPublicKeyPath" }
if ($MemoryMb -lt 2048 -or $MemoryMb -gt 4096) { throw 'MemoryMb must be between 2048 and 4096.' }
if ($CpuCount -lt 1 -or $CpuCount -gt 2) { throw 'CpuCount must be 1 or 2 for this host profile.' }

$registeredVms = & $VBoxManage list vms
if ($registeredVms | Where-Object { $_ -match ('^"' + [regex]::Escape($VmName) + '"\s') }) {
    Write-Host "VM already exists; leaving it unchanged: $VmName"
    exit 0
}

$publicKey = (Get-Content -LiteralPath $SshPublicKeyPath -Raw).Trim()
if ($publicKey -notmatch '^ssh-ed25519\s+') { throw 'Expected an Ed25519 OpenSSH public key.' }

$artifactDir = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\vm-artifacts'))
$seedDir = Join-Path $artifactDir 'cloud-init-seed'
$visoPath = Join-Path $artifactDir 'cloud-init-seed.viso'
New-Item -ItemType Directory -Force -Path $seedDir | Out-Null

$metadata = @"
instance-id: sdn-campus-network-v1
local-hostname: sdn-campus
"@
$userData = @"
#cloud-config
hostname: sdn-campus
manage_etc_hosts: true
timezone: Asia/Karachi
users:
  - name: $VmUser
    gecos: SDN Lab
    groups: [adm, sudo]
    sudo: 'ALL=(ALL) NOPASSWD:ALL'
    shell: /bin/bash
    lock_passwd: true
    ssh_authorized_keys:
      - $publicKey
ssh_pwauth: false
disable_root: true
write_files:
  - path: /etc/sudoers.d/90-sdnlab
    owner: root:root
    permissions: '0440'
    content: |
      $VmUser ALL=(ALL) NOPASSWD:ALL
growpart:
  mode: auto
  devices: ['/']
resize_rootfs: true
package_update: true
packages:
  - openssh-server
runcmd:
  - [systemctl, enable, --now, ssh]
final_message: 'SDN campus cloud-init complete'
"@
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText((Join-Path $seedDir 'meta-data'), $metadata, $utf8NoBom)
[System.IO.File]::WriteAllText((Join-Path $seedDir 'user-data'), $userData, $utf8NoBom)

$visoUuid = [guid]::NewGuid().ToString()
$metadataPath = (Join-Path $seedDir 'meta-data').Replace('\', '/')
$userDataPath = (Join-Path $seedDir 'user-data').Replace('\', '/')
$visoLines = @(
    "--iprt-iso-maker-file-marker-bourne-sh=$visoUuid",
    '--volume-id=cidata',
    "/meta-data=`"$metadataPath`"",
    "/user-data=`"$userDataPath`""
)
[System.IO.File]::WriteAllLines($visoPath, $visoLines, $utf8NoBom)

$importArgs = @(
    'import', [System.IO.Path]::GetFullPath($OvaPath), '--vsys', 0,
    '--vmname', $VmName, '--cpus', $CpuCount, '--memory', $MemoryMb,
    '--options=importtovdi',
    '--unit', 9, '--ignore', '--unit', 10, '--ignore',
    '--unit', 12, '--ignore', '--unit', 13, '--ignore'
)
& $VBoxManage @importArgs
if ($LASTEXITCODE -ne 0) { throw "VirtualBox OVA import failed: $LASTEXITCODE" }

$info = & $VBoxManage showvminfo $VmName '--machinereadable'
$diskLine = $info | Where-Object { $_ -match '^"(.+)-(\d+)-(\d+)"="([^"]+\.vdi)"$' } | Select-Object -First 1
if (-not $diskLine -or $diskLine -notmatch '^"(.+)-(\d+)-(\d+)"="([^"]+\.vdi)"$') {
    throw 'Unable to locate the imported VDI attachment.'
}
$diskPath = $Matches[4]

& $VBoxManage modifymedium disk $diskPath '--resize' $DiskMb
if ($LASTEXITCODE -ne 0) { throw "Unable to resize the VM disk: $LASTEXITCODE" }

$modifyArgs = @(
    'modifyvm', $VmName, '--memory', $MemoryMb, '--cpus', $CpuCount,
    '--nic1', 'nat', '--cableconnected1', 'on',
    '--natpf1', "ssh,tcp,127.0.0.1,$SshHostPort,,22",
    '--audio-enabled', 'off', '--usb', 'off',
    '--clipboard-mode', 'disabled', '--drag-and-drop', 'disabled'
)
& $VBoxManage @modifyArgs
if ($LASTEXITCODE -ne 0) { throw "Unable to configure VM hardware: $LASTEXITCODE" }

& $VBoxManage storagectl $VmName '--name' 'CloudInit' '--add' ide
if ($LASTEXITCODE -ne 0) { throw "Unable to add cloud-init controller: $LASTEXITCODE" }
& $VBoxManage storageattach $VmName '--storagectl' 'CloudInit' '--port' 0 '--device' 0 '--type' dvddrive '--medium' $visoPath
if ($LASTEXITCODE -ne 0) { throw "Unable to attach cloud-init media: $LASTEXITCODE" }

& $VBoxManage startvm $VmName '--type' headless
if ($LASTEXITCODE -ne 0) { throw "Unable to start VM: $LASTEXITCODE" }

Write-Host "VM started. SSH will become available at 127.0.0.1:$SshHostPort after cloud-init finishes."

