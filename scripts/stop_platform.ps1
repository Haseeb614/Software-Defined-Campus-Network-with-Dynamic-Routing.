[CmdletBinding()]
param([switch]$PowerOffVm)
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Key = Join-Path $Root 'configs\ssh\sdn_campus_ed25519'
$SshCommon = @('-i', $Key, '-p', '2222', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', '-o', 'LogLevel=ERROR')
$Target = 'sdnlab@127.0.0.1'
$remoteStop = 'cd ~/SDN-Campus-Network 2>/dev/null; screen -S sdn-campus -X quit 2>/dev/null || true; bash scripts/stop_project.sh; if test -s logs/dashboard-live.pid; then read pid < logs/dashboard-live.pid; kill "$pid" 2>/dev/null || true; fi'
& ssh @SshCommon $Target $remoteStop
$pidFile = Join-Path $Root 'logs\dashboard-tunnel.pid'
if (Test-Path -LiteralPath $pidFile) {
    $tunnelPid = Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue
    if ($tunnelPid -match '^\d+$') { Stop-Process -Id ([int]$tunnelPid) -Force -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
if ($PowerOffVm) {
    $vbox = Get-Command VBoxManage.exe -ErrorAction SilentlyContinue
    $vboxPath = if ($vbox) { $vbox.Source } elseif (Test-Path 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe') { 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' } else { $null }
    if ($vboxPath) { & $vboxPath controlvm 'SDN-Campus-Network' acpipowerbutton | Out-Null }
}
Write-Host 'SDN Campus Network stopped; Mininet and controller cleanup were requested.' -ForegroundColor Yellow
