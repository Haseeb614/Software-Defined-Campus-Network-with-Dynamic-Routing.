# Request a Mininet reachability sweep to populate host attachments in the controller.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Key = Join-Path $Root 'configs\ssh\sdn_campus_ed25519'
$Target = 'sdnlab@127.0.0.1'
Set-Location -LiteralPath $Root
$SshCommon = @('-i', $Key, '-p', '2222', '-o', 'StrictHostKeyChecking=yes', '-o', 'UserKnownHostsFile=configs/ssh/known_hosts', '-o', 'ConnectTimeout=5', '-o', 'BatchMode=yes', '-o', 'LogLevel=ERROR')
if (-not (Test-Path -LiteralPath $Key)) { throw "SSH key not found: $Key" }
& ssh @SshCommon $Target 'cd ~/SDN-Campus-Network && bash scripts/platform.sh discover'
exit $LASTEXITCODE
