# Register and configure the campus VirtualBox guest and its installation media.
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$IsoPath,
    [Parameter(Mandatory)] [securestring]$VmPassword,
    [string]$VmName = 'SDN-Campus-Network',
    [string]$VmUser = 'sdnlab',
    [int]$MemoryMb = 2048,
    [int]$CpuCount = 2,
    [int]$DiskMb = 20480,
    [int]$SshHostPort = 2222
)

$ErrorActionPreference = 'Stop'
$VBoxManage = Join-Path $env:ProgramFiles 'Oracle\VirtualBox\VBoxManage.exe'
if (-not (Test-Path -LiteralPath $VBoxManage)) { throw 'VBoxManage.exe was not found.' }
if (-not (Test-Path -LiteralPath $IsoPath)) { throw "ISO not found: $IsoPath" }
if ($MemoryMb -lt 2048 -or $MemoryMb -gt 4096) { throw 'MemoryMb must be between 2048 and 4096.' }
if ($CpuCount -lt 1 -or $CpuCount -gt 2) { throw 'CpuCount must be 1 or 2 for this host profile.' }

$plainPassword = [System.Net.NetworkCredential]::new('', $VmPassword).Password
try {
    & $VBoxManage showvminfo $VmName '--machinereadable' 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "VM already exists; leaving it unchanged: $VmName"
        exit 0
    }

    & $VBoxManage createvm '--name' $VmName '--ostype' Ubuntu_64 '--register'
    $modifyArgs = @(
        'modifyvm', $VmName, '--memory', $MemoryMb, '--cpus', $CpuCount,
        '--ioapic', 'on', '--boot1', 'dvd', '--boot2', 'disk',
        '--boot3', 'none', '--boot4', 'none', '--nic1', 'nat',
        '--nictype1', '82540EM', '--cableconnected1', 'on',
        '--natpf1', "ssh,tcp,127.0.0.1,$SshHostPort,,22",
        '--audio-enabled', 'off', '--usb', 'off',
        '--clipboard-mode', 'disabled', '--drag-and-drop', 'disabled'
    )
    & $VBoxManage @modifyArgs
    $mediumArgs = @(
        'createmedium', 'disk', '--filename', "$VmName.vdi", '--size',
        $DiskMb, '--format', 'VDI', '--variant', 'Standard'
    )
    & $VBoxManage @mediumArgs
    & $VBoxManage storagectl $VmName '--name' 'SATA' '--add' sata '--controller' IntelAhci
    $diskAttachArgs = @(
        'storageattach', $VmName, '--storagectl', 'SATA', '--port', 0,
        '--device', 0, '--type', 'hdd', '--medium', "$VmName.vdi"
    )
    & $VBoxManage @diskAttachArgs
    & $VBoxManage storagectl $VmName '--name' 'IDE' '--add' ide
    $dvdAttachArgs = @(
        'storageattach', $VmName, '--storagectl', 'IDE', '--port', 0,
        '--device', 0, '--type', 'dvddrive', '--medium',
        (Resolve-Path -LiteralPath $IsoPath).Path
    )
    & $VBoxManage @dvdAttachArgs

    $unattendedArgs = @(
        'unattended', 'install', $VmName, '--iso',
        (Resolve-Path -LiteralPath $IsoPath).Path, '--user', $VmUser,
        '--password', $plainPassword, '--full-user-name', 'SDN Lab',
        '--hostname', 'sdn-campus.local', '--locale', 'en_US',
        '--country', 'PK', '--time-zone', 'Asia/Karachi',
        '--install-additions', '--start-vm', 'headless'
    )
    & $VBoxManage @unattendedArgs
    if ($LASTEXITCODE -ne 0) { throw "VirtualBox unattended install failed: $LASTEXITCODE" }
} finally {
    $plainPassword = $null
}

Write-Host "VM installation started. SSH will be available at 127.0.0.1:$SshHostPort after setup completes."

