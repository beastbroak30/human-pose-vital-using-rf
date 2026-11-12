# Bake the local vendor\ruview-src bench changes into our fork branch and
# update the pin that setup.ps1 clones.
#
# Pipeline:
#   1. regenerate docs/ruview/upstream-fused-mmwave-and-live-ws.patch from the
#      applied vendor tree (intent-to-add untracked files first, UTF-8 redirect
#      via cmd /c - PowerShell `>` writes UTF-16 which `git apply` rejects);
#   2. in a scratch clone of the fork branch, apply the patch, commit, push;
#   3. update the $pin in setup.ps1 (and the README commit reference) to the
#      new fork HEAD;
#   4. print the new pin.
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\refresh_fork.ps1 [-Push] [-NoDocsPatch]
#   -Push          actually push the fork branch (default: commit locally only)
#   -NoDocsPatch   skip step 1 (reuse the existing patch file)

#requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$Push,
    [switch]$NoDocsPatch
)

$ErrorActionPreference = "Stop"
$repo    = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$vendor  = Join-Path $repo "vendor\ruview-src"
$patch   = Join-Path $repo "docs\ruview\upstream-fused-mmwave-and-live-ws.patch"
$forkUrl = "https://github.com/beastbroak30/RuView.git"
$branch  = "ruview-vitals"
$scratch = Join-Path $env:TEMP "opencode\ruview-fork-bake"

if (-not (Test-Path (Join-Path $vendor ".git"))) {
    Write-Error "vendor clone missing: $vendor (run setup.ps1 first)"
    exit 1
}

# Identity: commits must carry the GitHub noreply address.
git -C $vendor config user.name  "beastbroak30"
git -C $vendor config user.email "139042998+beastbroak30@users.noreply.github.com"

# ---------------------------------------------------------------------------
# 1. Regenerate the patch from the applied vendor tree
# ---------------------------------------------------------------------------
if (-not $NoDocsPatch) {
    Write-Host "== patch regen =="

    # Include untracked new files: intent-to-add makes them appear in git diff.
    $untracked = git -C $vendor status --porcelain | Where-Object { $_ -like "??*" } |
        ForEach-Object { $_.Substring(3).Trim('"') }
    foreach ($f in $untracked) { git -C $vendor add -N -- $f }

    # cmd /c redirect => UTF-8 without BOM. PowerShell `>` => UTF-16 (breaks git apply).
    cmd /c "git -C `"$vendor`" diff --no-color > `"$patch`""
    if ($LASTEXITCODE -ne 0) { Write-Error "git diff failed"; exit 1 }

    $lines = (Get-Content $patch | Measure-Object).Count
    if ($lines -lt 50) { Write-Error "patch suspiciously small ($lines lines)"; exit 1 }
    Write-Host ("  patch written: {0} ({1} lines)" -f $patch, $lines)
}

# ---------------------------------------------------------------------------
# 2. Bake into the fork branch (scratch clone)
# ---------------------------------------------------------------------------
Write-Host "== fork bake =="
if (Test-Path $scratch) { Remove-Item $scratch -Recurse -Force }
git clone --branch $branch --filter=blob:none $forkUrl $scratch
if ($LASTEXITCODE -ne 0) { Write-Error "fork clone failed"; exit 1 }
# LF checkout so the LF-context patch applies (see setup.ps1 same fix).
git -C $scratch config core.autocrlf false
git -C $scratch checkout -f HEAD

git -C $scratch config user.name  "beastbroak30"
git -C $scratch config user.email "139042998+beastbroak30@users.noreply.github.com"

git -C $scratch apply --check $patch
if ($LASTEXITCODE -eq 0) {
    git -C $scratch apply $patch
    if ($LASTEXITCODE -ne 0) { Write-Error "git apply failed"; exit 1 }
    git -C $scratch add -A
    git -C $scratch commit -m "feat(mmwave): refresh RuView Vitals bench changes from vendor tree"
    if ($LASTEXITCODE -ne 0) { Write-Error "commit failed"; exit 1 }
} else {
    git -C $scratch apply --reverse --check $patch
    if ($LASTEXITCODE -ne 0) {
        Write-Error "patch neither applies nor is already applied on $branch"
        exit 1
    }
    Write-Host "  branch already carries the changes - nothing to commit"
}

$pin = (git -C $scratch rev-parse HEAD).Trim()
if (-not $Push) {
    Write-Host "  -Push not given: commit left local in $scratch, pin NOT updated"
    Write-Host "  new pin would be: $pin"
    exit 0
}

git -C $scratch push origin $branch
if ($LASTEXITCODE -ne 0) { Write-Error "push failed"; exit 1 }
Write-Host "  pushed $branch -> $pin"

# ---------------------------------------------------------------------------
# 3. Update the pin in setup.ps1 (+ README reference)
# ---------------------------------------------------------------------------
Write-Host "== pin update =="
$setup = Join-Path $repo "setup.ps1"
$found = Select-String -Path $setup -Pattern '^\s*\$pin\s*=\s*"([0-9a-f]{40})"'
if (-not $found) { Write-Error "no \$pin line in setup.ps1"; exit 1 }
(Get-Content $setup -Raw) -replace '(\$pin\s*=\s*")[0-9a-f]{40}(")', ('$1' + $pin + '$2') |
    Set-Content $setup -NoNewline -Encoding UTF8
Write-Host "  setup.ps1 pin -> $pin"

$readme = Join-Path $repo "README.md"
if (Test-Path $readme) {
    (Get-Content $readme -Raw) -replace '[0-9a-f]{40}', $pin |
        Set-Content $readme -NoNewline -Encoding UTF8
    Write-Host "  README.md commit reference -> $pin"
}

Write-Host ""
Write-Host "refresh_fork complete. pin: $pin"
Write-Host "remember: commit setup.ps1 + README.md (+ patch) in the main repo and push."
