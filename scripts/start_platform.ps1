# Coordinate Windows-side VM startup, SSH, guest startup and browser access.
[CmdletBinding()]
param(
    [ValidateSet('baseline','dynamic')][string]$Policy = 'dynamic',
    [int]$DashboardPort = 8080,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$VmName = 'SDN-Campus-Network'
$Key = Join-Path $Root 'configs\ssh\sdn_campus_ed25519'
Set-Location -LiteralPath $Root
$SshCommon = @('-i', $Key, '-p', '2222', '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=configs/ssh/known_hosts', '-o', 'ConnectTimeout=5', '-o', 'BatchMode=yes', '-o', 'LogLevel=ERROR')
$Target = 'sdnlab@127.0.0.1'

function Invoke-Guest([string]$Command) {
    & ssh @SshCommon $Target $Command
    if ($LASTEXITCODE -ne 0) { throw "Guest command failed ($LASTEXITCODE): $Command" }
}

if (-not (Test-Path -LiteralPath $Key)) { throw "SSH key not found: $Key" }
$VBox = Get-Command VBoxManage.exe -ErrorAction SilentlyContinue
$VBoxPath = if ($VBox) { $VBox.Source } elseif (Test-Path 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe') { 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' } else { $null }
if (-not $VBoxPath) { throw 'VirtualBox VBoxManage.exe is not on PATH or in the standard install location.' }
# Reuse an existing VM when its forwarded SSH port is reachable.
$guestAlreadyUp = $false
try { $guestAlreadyUp = Test-NetConnection 127.0.0.1 -Port 2222 -InformationLevel Quiet -WarningAction SilentlyContinue } catch { $guestAlreadyUp = $false }
$Info = if (-not $guestAlreadyUp) { & $VBoxPath showvminfo $VmName --machinereadable 2>$null } else { @() }
$StateLine = $Info | Select-String '^VMState='
$State = if ($StateLine) { ($StateLine.ToString() -replace '.*="?([^" ]+)"?','$1') } else { 'unknown' }
if (-not $guestAlreadyUp -and $State -ne 'running') {
    Write-Host "Starting VirtualBox VM $VmName..."
    & $VBoxPath startvm $VmName --type headless | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'VirtualBox could not start the VM.' }
}

Write-Host 'Waiting for Ubuntu SSH (127.0.0.1:2222)...'
# A listening NAT port can appear before Ubuntu is ready. Wait for a real SSH command to succeed.
$sshReady = $false
for ($i = 0; $i -lt 45; $i++) {
    try { $portReady = Test-NetConnection 127.0.0.1 -Port 2222 -InformationLevel Quiet -WarningAction SilentlyContinue } catch { $portReady = $false }
    if ($portReady) {
        & ssh @SshCommon $Target 'true'
        if ($LASTEXITCODE -eq 0) { $sshReady = $true; break }
    }
    Start-Sleep -Seconds 2
}
if (-not $sshReady) { throw 'The VM did not become reachable over SSH.' }

Invoke-Guest 'cd ~/SDN-Campus-Network && test -f scripts/platform.sh || { echo Run scripts/sync_to_vm.ps1 first; exit 1; }'
Invoke-Guest 'cd ~/SDN-Campus-Network && bash scripts/platform.sh stop'
Invoke-Guest "cd ~/SDN-Campus-Network && bash scripts/platform.sh start $Policy $DashboardPort"
# Keep the SSH tunnel PID so the Stop launcher can find the port forward it owns.
$TunnelPidFile = Join-Path $Root 'logs\dashboard-tunnel.pid'
$existing = Get-NetTCPConnection -LocalPort $DashboardPort -State Listen -ErrorAction SilentlyContinue
if (-not $existing) {
    $forward = @('-N', '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=15',
                 '-o', 'ServerAliveCountMax=3', '-L', "127.0.0.1:${DashboardPort}:127.0.0.1:${DashboardPort}", $Target)
    $proc = Start-Process -WorkingDirectory $Root -FilePath 'ssh.exe' -ArgumentList (@('-i',('"'+$Key+'"')) + $SshCommon[2..($SshCommon.Length-1)] + $forward) -PassThru -WindowStyle Hidden
    Set-Content -LiteralPath $TunnelPidFile -Value $proc.Id
}
# Wait for a healthy controller and the expected studio inventory before opening the dashboard.
$deadline = [DateTime]::UtcNow.AddSeconds(45)
do {
    if ($proc -and $proc.HasExited) { throw "SSH tunnel exited. Check local port $DashboardPort and SSH access." }
    try {
        $snapshot = Invoke-RestMethod "http://127.0.0.1:$DashboardPort/api/state" -TimeoutSec 4
        $ready = $snapshot.controller.healthy -and $snapshot.controller.active_policy -eq $Policy -and
                 $snapshot.network.counts.discovered_hosts -eq 15 -and $snapshot.network.counts.connected_switches -eq 7
        if ($ready) { break }
    } catch { $ready = $false }
    Start-Sleep -Seconds 1
} while ([DateTime]::UtcNow -lt $deadline)
if (!$ready) { throw "Dashboard did not report a healthy campus on port $DashboardPort within 45 seconds." }
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$DashboardPort/" }
Write-Host ''
Write-Host 'SDN Campus Network is running.' -ForegroundColor Green
Write-Host "Dashboard: http://127.0.0.1:$DashboardPort/"
Write-Host "Policy: $Policy"
Write-Host 'Use RUN_DEMO.bat for the guided demonstration, or STOP_SDN_PROJECT.bat to stop safely.'
