# Start / stop the no-hardware demo: two looped fixture bridges that feed the
# sensing server over UDP 5005 exactly like the real sensors do.
#
#   LD6002 vitals  <- fixtures\com11_still.bin            (node 9)
#   LD2450 track   <- fixtures\ruview_ld2450_live_20s.bin (node 1)
#
# Repo-portable: paths derive from $PSScriptRoot; works from any CWD.
# Requires the app venv (setup.ps1) and a running server (tools\start_server.ps1).
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_demo.ps1
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_demo.ps1 -Stop

#requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$Stop
)

$ErrorActionPreference = "Stop"

$repo      = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$py        = Join-Path $repo "app\.venv\Scripts\python.exe"
$appDir    = Join-Path $repo "app"
$fixtures  = Join-Path $repo "fixtures"
$ld6002Bin = Join-Path $fixtures "com11_still.bin"
$ld2450Bin = Join-Path $fixtures "ruview_ld2450_live_20s.bin"

Write-Host "repo: $repo"

function Get-BridgeProcesses {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -like "*ruview_vitals.bridge*" }
}

if ($Stop) {
    $bridges = Get-BridgeProcesses
    if ($bridges) {
        $bridges | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
        Write-Host "bridges stopped ($($bridges.ProcessId -join ', '))"
    } else {
        Write-Host "no fixture bridges running"
    }
    exit 0
}

foreach ($f in @($py, $ld6002Bin, $ld2450Bin)) {
    if (-not (Test-Path $f)) {
        Write-Error "missing: $f (run setup.ps1 at the repo root first)"
        exit 1
    }
}

if (Get-BridgeProcesses) {
    Write-Host "fixture bridges already running; stop them first: .\tools\start_demo.ps1 -Stop"
    exit 1
}

# PS 5.1 Start-Process does NOT quote ArgumentList items with spaces, so the
# fixture paths are pre-quoted inside a single argument string.
# LD6002 vitals fixture (node 9)
Start-Process -FilePath $py `
    -ArgumentList ('-m ruview_vitals.bridge --mode ld6002 --replay "{0}" --loop --loop-delay 1' -f $ld6002Bin) `
    -WorkingDirectory $appDir -WindowStyle Hidden

# LD2450 tracking fixture (node 1)
Start-Process -FilePath $py `
    -ArgumentList ('-m ruview_vitals.bridge --mode ld2450 --replay "{0}" --loop --loop-delay 1' -f $ld2450Bin) `
    -WorkingDirectory $appDir -WindowStyle Hidden

Write-Host "bridges started:"
Write-Host "  ld6002 <- $ld6002Bin"
Write-Host "  ld2450 <- $ld2450Bin"
Write-Host ""
Write-Host "observatory: http://127.0.0.1:3000/ui/observatory.html"
Write-Host "health     : http://127.0.0.1:3000/health"
Write-Host "stop       : .\tools\start_demo.ps1 -Stop"
