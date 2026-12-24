# Synchronize the working source and configuration into the prepared Ubuntu lab over SSH.
[CmdletBinding()]
param(
    [string]$VmUser = 'sdnlab',
    [int]$Port = 2222,
    [string]$IdentityFile = ''
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($IdentityFile)) {
    $IdentityFile = Join-Path $PSScriptRoot '..\configs\ssh\sdn_campus_ed25519'
}
$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Target = "${VmUser}@127.0.0.1"
Set-Location -LiteralPath $ProjectDir
$KnownHostsOption = 'UserKnownHostsFile=configs/ssh/known_hosts'

if (-not (Test-Path -LiteralPath $IdentityFile)) { throw "SSH key not found: $IdentityFile" }

# Prepare only the guest project's source directories. Check the host-key fingerprint before
# copying.
$sshArgs = @(
    '-i', $IdentityFile, '-p', $Port,
    '-o', 'StrictHostKeyChecking=yes',
    '-o', $KnownHostsOption,
    $Target, "mkdir -p ~/SDN-Campus-Network/configs && for d in controller topology routing monitoring experiments dashboard scripts tests configs; do if [ -d ~/SDN-Campus-Network/`$d ]; then sudo chown -R sdnlab:sdnlab ~/SDN-Campus-Network/`$d; find ~/SDN-Campus-Network/`$d -type d -exec chmod u+rwx '{}' + 2>/dev/null || true; fi; done"
)
ssh @sshArgs
if ($LASTEXITCODE -ne 0) { throw 'Unable to create guest project directory.' }

# Transfer the source and configuration required by the guest. Local credentials and measurement
# outputs stay on the host.
$scpArgs = @(
    '-i', $IdentityFile, '-P', $Port,
    '-o', 'StrictHostKeyChecking=yes',
    '-o', $KnownHostsOption, '-o', 'LogLevel=ERROR', '-r',
    (Join-Path $ProjectDir 'controller'),
    (Join-Path $ProjectDir 'topology'),
    (Join-Path $ProjectDir 'routing'),
    (Join-Path $ProjectDir 'monitoring'),
    (Join-Path $ProjectDir 'experiments'),
    (Join-Path $ProjectDir 'dashboard'),
    (Join-Path $ProjectDir 'scripts'),
    (Join-Path $ProjectDir 'tests'),
    (Join-Path $ProjectDir 'requirements.txt'),
    "${Target}:~/SDN-Campus-Network/"
)
scp @scpArgs
if ($LASTEXITCODE -ne 0) { throw 'Project synchronization failed.' }

$chmodArgs = @(
    '-i', $IdentityFile, '-p', $Port,
    '-o', 'StrictHostKeyChecking=yes',
    '-o', $KnownHostsOption,
    $Target, "chmod u+x ~/SDN-Campus-Network/scripts/*.sh 2>/dev/null || true"
)
ssh @chmodArgs
if ($LASTEXITCODE -ne 0) { throw 'Unable to mark guest scripts executable.' }

$configFiles = @(
    (Join-Path $ProjectDir 'configs\campus_network.yaml'),
    (Join-Path $ProjectDir 'configs\test_network.yaml'),
    (Join-Path $ProjectDir 'configs\routing.yaml'),
    (Join-Path $ProjectDir 'configs\monitoring.yaml')
)
$configScpArgs = @(
    '-i', $IdentityFile, '-P', $Port,
    '-o', 'StrictHostKeyChecking=yes',
    '-o', $KnownHostsOption, '-o', 'LogLevel=ERROR'
) + $configFiles + @("${Target}:~/SDN-Campus-Network/configs/")
scp @configScpArgs
if ($LASTEXITCODE -ne 0) { throw 'Configuration synchronization failed.' }

$lockFile = Join-Path $ProjectDir 'configs\requirements.lock.txt'
if (Test-Path -LiteralPath $lockFile) {
    $lockScpArgs = @(
        '-i', $IdentityFile, '-P', $Port,
        '-o', 'StrictHostKeyChecking=yes',
        '-o', $KnownHostsOption, '-o', 'LogLevel=ERROR',
        $lockFile, "${Target}:~/SDN-Campus-Network/configs/requirements.lock.txt"
    )
    scp @lockScpArgs
    if ($LASTEXITCODE -ne 0) { throw 'Dependency lock synchronization failed.' }
}

Write-Host 'Project synchronized to the VM.'

