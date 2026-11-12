# RuView one-time setup (repo-portable: resolves everything from its own location).
#
# What it does, in order:
#   1. checks git / uv / cargo and prints actionable install hints if missing;
#   2. `uv sync` the desktop app (app/.venv);
#   3. creates vendor/ruview-src if missing: clone our fork branch
#      (beastbroak30/RuView @ ruview-vitals, bench changes already baked in),
#      pin the commit, init submodules, verify the baked-in changes;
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
# 3. Vendor clone (upstream RuView + our patch)
# ---------------------------------------------------------------------------
$vendor = Join-Path $repo "vendor\ruview-src"
$patch  = Join-Path $repo "docs\ruview\upstream-fused-mmwave-and-live-ws.patch"
# Our fork branch carries the bench changes (fused vitals, /api/v1/mmwave,
# observatory mmWave HUD) already applied on top of upstream 3686bc7.
$forkUrl    = "https://github.com/beastbroak30/RuView.git"
$forkBranch = "ruview-vitals"
$pin        = "4e2fc3117dd9d734fb2385d8ad16571b0c128625"

if (-not $SkipServer) {
    Write-Host "== vendor/ruview-src =="
    if (Test-Path (Join-Path $vendor ".git")) {
        Write-Host "  clone already present: $vendor"
        $head = (git -C $vendor rev-parse HEAD).Trim()
        Write-Host "  HEAD: $head"
        if (-not $head.StartsWith($pin)) {
            Write-Host "  note: HEAD is not $pin; the bench changes expect that commit."
            Write-Host "        if the verify step below fails, run: git -C `"$vendor`" checkout $pin"
        }
    } else {
        Write-Host "  cloning $forkUrl (branch $forkBranch) -> $vendor"
        git clone --branch $forkBranch --filter=blob:none $forkUrl $vendor
        if ($LASTEXITCODE -ne 0) { Write-Error "git clone failed"; exit 1 }
        git -C $vendor checkout $pin
        if ($LASTEXITCODE -ne 0) { Write-Error "checkout $pin failed"; exit 1 }
        git -C $vendor submodule update --init --recursive --depth 1
        if ($LASTEXITCODE -ne 0) { Write-Error "submodule init failed"; exit 1 }
    }

    # Force LF checkout: global core.autocrlf=true would leave the tree CRLF,
    # and the LF-context bench patch then fails to apply/reverse-apply.
    git -C $vendor config core.autocrlf false
    git -C $vendor checkout -f HEAD
    if ($LASTEXITCODE -ne 0) { Write-Error "LF re-checkout failed"; exit 1 }

    # Verify: the bench patch is already baked into the fork branch, so a
    # REVERSE apply must succeed (i.e. the working tree contains the changes).
    Write-Host "== bench patch verify =="
    git -C $vendor apply --reverse --check $patch
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  bench changes present in clone (verified)"
    } else {
        Write-Host "  fork branch missing bench changes -> applying patch from docs/ruview/"
        git -C $vendor apply --check $patch
        if ($LASTEXITCODE -ne 0) {
            Write-Error "patch does not apply and is not already applied (clone may have drifted from $pin)"
            exit 1
        }
        git -C $vendor apply $patch
        if ($LASTEXITCODE -ne 0) { Write-Error "git apply failed for $patch"; exit 1 }
        Write-Host "  patch applied"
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
