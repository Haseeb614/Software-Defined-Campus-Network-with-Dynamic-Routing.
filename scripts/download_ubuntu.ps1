# Download Ubuntu installation media into the VM artifact directory.
[CmdletBinding()]
param(
    [string]$Destination = (Join-Path $env:USERPROFILE 'Downloads\ubuntu-24.04.5-live-server-amd64.iso')
)

$ErrorActionPreference = 'Stop'
$Uri = 'https://releases.ubuntu.com/noble/ubuntu-24.04.5-live-server-amd64.iso'
$ExpectedSha256 = '97f3d7ffb032c3eb3b23d2c8be9cc76e60c2c1f2c0146ba5ba9fe01cafae0fd8'

if (Test-Path -LiteralPath $Destination) {
    $actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -eq $ExpectedSha256) {
        Write-Host "Verified existing Ubuntu ISO: $Destination"
        exit 0
    }
    Write-Host 'Existing ISO is incomplete or invalid; attempting a resumable download.'
}

$parent = Split-Path -Parent $Destination
New-Item -ItemType Directory -Force -Path $parent | Out-Null
curl.exe --fail --location --continue-at - --output $Destination $Uri
if ($LASTEXITCODE -ne 0) { throw "Ubuntu ISO download failed with exit code $LASTEXITCODE" }

$actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $ExpectedSha256) {
    throw "Ubuntu ISO SHA-256 mismatch. Expected $ExpectedSha256; got $actual"
}
Write-Host "Downloaded and verified: $Destination"

