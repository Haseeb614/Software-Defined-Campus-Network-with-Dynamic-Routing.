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
$SshCommon = @('-i', $Key, '-p', '2222', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', '-o', 'LogLevel=ERROR')
$Target = 'sdnlab@127.0.0.1'

function Invoke-Guest([string]$Command) {
    & ssh @SshCommon $Target $Command
    if ($LASTEXITCODE -ne 0) { throw "Guest command failed ($LASTEXITCODE): $Command" }
}

if (-not (Test-Path -LiteralPath $Key)) { throw "SSH key not found: $Key" }
$VBox = Get-Command VBoxManage.exe -ErrorAction SilentlyContinue
$VBoxPath = if ($VBox) { $VBox.Source } elseif (Test-Path 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe') { 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' } else { $null }
if (-not $VBoxPath) { throw 'VirtualBox VBoxManage.exe is not on PATH or in the standard install location.' }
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
$sshReady = $false
for ($i = 0; $i -lt 45; $i++) {
    try { $portReady = Test-NetConnection 127.0.0.1 -Port 2222 -InformationLevel Quiet -WarningAction SilentlyContinue } catch { $portReady = $false }
    if ($portReady) {
        & ssh @SshCommon $Target 'true' 2>$null
        if ($LASTEXITCODE -eq 0) { $sshReady = $true; break }
    }
    Start-Sleep -Seconds 2
}
if (-not $sshReady) { throw 'The VM did not become reachable over SSH.' }

& scp @('-i', $Key, '-P', '2222', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', '-o', 'LogLevel=ERROR', (Join-Path $Root 'scripts\start_platform_guest.sh'), "$Target`:/tmp/start_platform_guest.sh")
if ($LASTEXITCODE -ne 0) { throw 'Unable to synchronize the guest launcher helper.' }
Invoke-Guest 'sudo install -m 0755 /tmp/start_platform_guest.sh ~/SDN-Campus-Network/scripts/start_platform_guest.sh'

$remote = 'cd ~/SDN-Campus-Network && mkdir -p logs results && screen -S sdn-campus -X quit >/dev/null 2>&1 || true; if test -s logs/dashboard-live.pid; then kill $(cat logs/dashboard-live.pid) >/dev/null 2>&1 || true; fi; bash scripts/stop_project.sh >/dev/null 2>&1 || true; screen -DmS sdn-campus -L -Logfile logs/platform-live.log scripts/start_platform_guest.sh ' + $Policy + '; sleep 2; nohup .venv/bin/python -m dashboard.server --state results/runtime-state.json --host 127.0.0.1 --port ' + $DashboardPort + ' >logs/dashboard-live.log 2>&1 < /dev/null & echo $! > logs/dashboard-live.pid; disown -a >/dev/null 2>&1 || true; exit 0'
# The guest command deliberately owns a detached screen session. OpenSSH can
# keep a control channel open while that session is alive, so launch the
# command asynchronously and verify readiness through the local tunnel below.
$remoteArgs = $SshCommon + @($Target, $remote)
Start-Process -FilePath 'ssh.exe' -ArgumentList $remoteArgs -WindowStyle Hidden | Out-Null
Start-Sleep -Seconds 3

$TunnelPidFile = Join-Path $Root 'logs\dashboard-tunnel.pid'
$existing = Get-NetTCPConnection -LocalPort $DashboardPort -State Listen -ErrorAction SilentlyContinue
if (-not $existing) {
    $proc = Start-Process -FilePath 'ssh.exe' -ArgumentList ($SshCommon + @('-N', '-L', "${DashboardPort}:127.0.0.1:${DashboardPort}", $Target)) -PassThru -WindowStyle Hidden
    Set-Content -LiteralPath $TunnelPidFile -Value $proc.Id
    Start-Sleep -Seconds 2
}
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$DashboardPort/" }
Write-Host ''
Write-Host 'SDN Campus Network is running.' -ForegroundColor Green
Write-Host "Dashboard: http://127.0.0.1:$DashboardPort/"
Write-Host "Policy: $Policy"
Write-Host 'Use RUN_DEMO.bat for the guided demonstration, or STOP_SDN_PROJECT.bat to stop safely.'
