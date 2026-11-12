# RuView one-time setup (repo-portable: resolves everything from its own location).
#
# What it does, in order:
#   1. checks git / uv / cargo and prints actionable install hints if missing;
#   2. `uv sync` the desktop app (app/.venv);
#   3. verifies the vendored, pre-patched RuView server tree that ships in
#      the repo at vendor/ruview-src (no clone, no submodules, no patch);
#   4. builds the sensing server (only when the exe is missing, or -Rebuild).
#
# Idempotent: safe to re-run; every step is skipped when already done.
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File <repo>\setup.ps1 [-Rebuild] [-SkipServer] [-SkipApp]

#requires -Version 5.1
[CmdletBinding()]
param(
    # Force a server rebuild even if the exe exists.
    [switch]$Rebuild,
    # Do not touch the vendor clone / server build.
    [switch]$SkipServer,
    # Do not run `uv sync` for the app.
    [switch]$SkipApp
)

$ErrorActionPreference = "Stop"

$repo = $PSScriptRoot
if (-not $repo) {
    Write-Error "setup.ps1 must be run as a file: powershell -ExecutionPolicy Bypass -File .\setup.ps1"
    exit 1
}
Write-Host "repo: $repo"

# ---------------------------------------------------------------------------
# 1. Tool checks
# ---------------------------------------------------------------------------
function Test-Tool {
    param([string]$Name, [string]$Hint)
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host ("  ok      {0,-6} {1}" -f $Name, $cmd.Source)
        return $true
    }
    Write-Host ("  MISSING {0,-6} install with: {1}" -f $Name, $Hint)
    return $false
}

Write-Host "== tools =="
$haveGit   = Test-Tool "git"   "winget install Git.Git"
$haveUv    = Test-Tool "uv"    "winget install astral-sh.uv"
$haveCargo = Test-Tool "cargo" "winget install Rustlang.Rustup  (then open a NEW shell so PATH updates)"

if (-not $haveGit -or -not $haveUv) {
    Write-Host ""
    Write-Host "git and uv are required. Install them, reopen the shell, re-run setup.ps1."
    exit 1
}

# ---------------------------------------------------------------------------
# 2. Desktop app environment
# ---------------------------------------------------------------------------
if (-not $SkipApp) {
    Write-Host "== app: uv sync =="
    Push-Location (Join-Path $repo "app")
    try {
        uv sync
        if ($LASTEXITCODE -ne 0) { Write-Error "uv sync failed in app/"; exit 1 }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "== app: skipped (-SkipApp) =="
}

# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 3. Vendored RuView server tree (committed at vendor/ruview-src)
# ---------------------------------------------------------------------------
# The pre-patched server tree ships IN the repo (41.7 MB: v2 workspace +
# worldgraph + rufield crates + ui/ + docker model + S3 firmware sources).
# No clone, no submodules, no patch step. Marker check only.
$vendor = Join-Path $repo "vendor\ruview-src"
$patch  = Join-Path $repo "docs\ruview\upstream-fused-mmwave-and-live-ws.patch"

if (-not $SkipServer) {
    Write-Host "== vendor/ruview-src =="
    $markers = @(
        (Join-Path $vendor "v2\Cargo.toml"),
        (Join-Path $vendor "v2\Cargo.lock"),
        (Join-Path $vendor "v2\crates\wifi-densepose-sensing-server\src\main.rs"),
        (Join-Path $vendor "v2\crates\worldgraph\wifi-densepose-worldgraph\Cargo.toml"),
        (Join-Path $vendor "vendor\rufield\crates\rufield-core\Cargo.toml"),
        (Join-Path $vendor "ui\observatory.html"),
        (Join-Path $vendor "docker\wifi-densepose-v1.rvf"),
        (Join-Path $vendor "firmware\esp32-csi-node\main\main.c"),
        (Join-Path $vendor "LICENSE")
    )
    $missing = $markers | Where-Object { -not (Test-Path $_) }
    if ($missing) {
        Write-Error ("vendored RuView tree incomplete, missing: `n  " + ($missing -join "`n  "))
        exit 1
    }
    # Confirm the bench changes are the committed content (not the pristine
    # upstream): the LD2450/LD6002 sensor ids only exist in our patched tree.
    $sensorH = Join-Path $vendor "firmware\esp32-csi-node\main\mmwave_sensor.h"
    if (Select-String -Path $sensorH -Pattern "MMWAVE_TYPE_LD2450" -Quiet) {
        Write-Host "  vendored tree present with bench changes (verified)"
    } else {
        Write-Error "vendored tree lacks bench changes (mmwave_sensor.h unpatched)"
        exit 1
    }
} else {
    Write-Host "== vendor: skipped (-SkipServer) =="
}

# ---------------------------------------------------------------------------
# 4. Sensing server build (only when needed)
# ---------------------------------------------------------------------------
$exe = Join-Path $repo "vendor\ruview-src\v2\target\release\sensing-server.exe"

if (-not $SkipServer) {
    Write-Host "== sensing server =="
    if (-not $haveCargo) {
        Write-Host "  cargo missing -> cannot build. Install Rust, reopen the shell, re-run setup.ps1."
    } elseif ($Rebuild -or -not (Test-Path $exe)) {
        if (-not (Test-Path $exe)) { Write-Host "  exe missing -> building" }
        else { Write-Host "  -Rebuild -> rebuilding" }
        Push-Location (Join-Path $repo "vendor\ruview-src\v2")
        try {
            cargo build --release -p wifi-densepose-sensing-server
            if ($LASTEXITCODE -ne 0) { Write-Error "cargo build failed"; exit 1 }
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "  exe already built: $exe"
    }
}

if (Test-Path $exe) { Write-Host "  server exe: $exe" }

# ---------------------------------------------------------------------------
# 5. Next steps
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "setup complete."
Write-Host "next:"
Write-Host "  .\tools\start_server.ps1     # sensing server on 127.0.0.1:3000/3001"
Write-Host "  .\tools\start_demo.ps1       # looped fixture bridges + observatory URL"
Write-Host "  cd app; uv run python -m unittest discover -s tests   # 145 tests"
