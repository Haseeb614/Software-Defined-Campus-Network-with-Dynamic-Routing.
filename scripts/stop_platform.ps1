# Request guest cleanup, then close the Windows-side dashboard port forward.
[CmdletBinding()]
param([switch]$PowerOffVm)
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Key = Join-Path $Root 'configs\ssh\sdn_campus_ed25519'
Set-Location -LiteralPath $Root
$SshCommon = @('-i', $Key, '-p', '2222', '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=configs/ssh/known_hosts', '-o', 'ConnectTimeout=5', '-o', 'BatchMode=yes', '-o', 'LogLevel=ERROR')
$Target = 'sdnlab@127.0.0.1'
# Stop Mininet and the guest dashboard before closing the host's port forward.
$remoteStop = 'cd ~/SDN-Campus-Network && bash scripts/platform.sh stop'
& ssh @SshCommon $Target $remoteStop
if ($LASTEXITCODE) { exit $LASTEXITCODE }
# Match the recorded PID and SSH command line so an unrelated process is not stopped if Windows
# reused the PID.
$pidFile = Join-Path $Root 'logs\dashboard-tunnel.pid'
if (Test-Path -LiteralPath $pidFile) {
    $tunnelPid = Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue
    if ($tunnelPid -match '^\d+$') { Get-CimInstance Win32_Process -Filter "ProcessId=$tunnelPid" | Where-Object { $_.Name -eq 'ssh.exe' -and $_.CommandLine -match 'sdnlab@127\.0\.0\.1' -and $_.CommandLine -match ' -L ' } | ForEach-Object { Stop-Process -Id $_.ProcessId } }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
if ($PowerOffVm) {
    $vbox = Get-Command VBoxManage.exe -ErrorAction SilentlyContinue
    $vboxPath = if ($vbox) { $vbox.Source } elseif (Test-Path 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe') { 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' } else { $null }
    if ($vboxPath) { & $vboxPath controlvm 'SDN-Campus-Network' acpipowerbutton | Out-Null }
}
Write-Host 'SDN Campus Network stopped; Mininet and controller cleanup were requested.' -ForegroundColor Yellow
