# Select a live routing demonstration or inspect recorded experiment evidence.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Write-Host 'SDN Campus Network guided demonstration' -ForegroundColor Cyan
Write-Host '1 Normal operation (dashboard already shows topology and live status)'
Write-Host '2 Baseline policy'
Write-Host '3 Dynamic policy'
Write-Host '4 Link-failure recovery (verified experiment)'
Write-Host '5 Performance evidence'
Write-Host 'Q Quit'
$choice = Read-Host 'Choose a demonstration'
switch ($choice.ToUpperInvariant()) {
    '1' { Start-Process 'http://127.0.0.1:8080/'; Write-Host 'Point out 8 switches, 15 hosts, link status, policy, and controller health.' }
    '2' { & (Join-Path $PSScriptRoot 'start_platform.ps1') -Policy baseline; Write-Host 'Baseline is active. Generate traffic from the guest if desired.' }
    '3' { & (Join-Path $PSScriptRoot 'start_platform.ps1') -Policy dynamic; Write-Host 'Dynamic is active. Telemetry and route decisions are shown on the dashboard.' }
    '4' { Write-Host 'Run in the guest: ./scripts/run_experiments.sh dynamic 1'; Write-Host 'This produces results/phase4-dynamic-validation.json with the measured recovery.' }
    '5' { Write-Host 'Measured evidence:'; Get-Content (Join-Path $Root 'results\phase4-dynamic-validation.json'); Write-Host 'Congestion remains unresolved unless results/congestion-experiment.json has passed=true.' }
    'Q' { return }
    default { Write-Host 'No demonstration selected.' }
}
Read-Host 'Press Enter to return'
