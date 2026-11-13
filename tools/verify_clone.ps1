# Fresh-clone portability verify: prove that a public clone works end to end.
#
# Steps:
#   1. clone the repo into %TEMP%\opencode\ruview-verify (deleted first);
#   2. run setup.ps1 there (-SkipServer unless -Server given);
#   3. QT offscreen: uv run python -m unittest discover -s tests;
#   4. print pass/fail summary.
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\verify_clone.ps1 [-Server] [-Keep]
#   -Server   also build the sensing server (slow: cargo release build)
#   -Keep     keep the verify clone afterwards

#requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$Server,
    [switch]$Keep
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$dest = Join-Path $env:TEMP "opencode\ruview-verify"

if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
git clone $repo $dest
if ($LASTEXITCODE -ne 0) { Write-Error "clone failed"; exit 1 }

Write-Host "== setup =="
$flags = @()
if (-not $Server) { $flags += "-SkipServer" }
powershell -ExecutionPolicy Bypass -File (Join-Path $dest "setup.ps1") @flags
if ($LASTEXITCODE -ne 0) { Write-Error "setup.ps1 failed"; exit 1 }

Write-Host "== tests =="
$env:QT_QPA_PLATFORM = "offscreen"
Push-Location (Join-Path $dest "app")
try {
    uv run python -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) { Write-Error "unit tests failed"; exit 1 }
} finally {
    Pop-Location
}

Write-Host ""
if ($Keep) {
    Write-Host "PASS - clone kept at: $dest"
} else {
    try { Remove-Item $dest -Recurse -Force } catch { Write-Host "note: could not delete $dest ($($_.Exception.Message))" }
    Write-Host "PASS - fresh clone -> setup -> tests all green"
}
