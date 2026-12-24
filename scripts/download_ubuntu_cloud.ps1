# Fetch the Ubuntu cloud image used by the automated guest setup.
[CmdletBinding()]
param([string]$Destination = '')

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Destination)) {
    $Destination = Join-Path $PSScriptRoot '..\vm-artifacts\ubuntu-24.04-server-cloudimg-amd64.ova'
}
$Uri = 'https://cloud-images.ubuntu.com/releases/noble/release-20261017/ubuntu-24.04-server-cloudimg-amd64.ova'
$ExpectedSha256 = 'ce599f89777c6eaa1a3156698f004b7938dcc16680132d5f10da1269770e74a2'
$Destination = [System.IO.Path]::GetFullPath($Destination)

if (Test-Path -LiteralPath $Destination) {
    $actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -eq $ExpectedSha256) {
        Write-Host "Verified existing Ubuntu cloud appliance: $Destination"
        exit 0
    }
    Write-Host 'Existing file is incomplete or invalid; attempting a resumable download.'
}

$parent = Split-Path -Parent $Destination
New-Item -ItemType Directory -Force -Path $parent | Out-Null
curl.exe --fail --location --continue-at - --output $Destination $Uri
if ($LASTEXITCODE -ne 0) { throw "Ubuntu cloud image download failed: $LASTEXITCODE" }

$actual = (Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $ExpectedSha256) {
    throw "Ubuntu cloud OVA SHA-256 mismatch. Expected $ExpectedSha256; got $actual"
}
Write-Host "Downloaded and verified: $Destination"

