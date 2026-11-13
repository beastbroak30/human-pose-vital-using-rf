# Build the ESP32-S3 CSI node firmware (16 MB layout) and land the four
# flashable binaries in <repo>\firmware\esp32-csi-node\build-16mb\.
#
# WHY THE WSL-HOME COPY: ESP-IDF's component manager hash-checks component
# files; on a /mnt/* (DrvFs) checkout the mtimes/hashes it sees are unstable
# and the build fails or re-copies every run. The source is therefore copied
# to a WSL-native path (~/b/esp32-csi-node) and built there, then only the
# four binaries are copied back to Windows. Flashing always happens from
# Windows (WSL cannot see COM ports without usbipd, which is flaky).
#
# Repo-portable: the Windows paths come from $PSScriptRoot and the /mnt/*
# paths are derived with `wslpath -a`, so the repo can live anywhere.
#
# Usage:  powershell -ExecutionPolicy Bypass -File <repo>\tools\build_s3_16mb.ps1
#
# Requires: WSL Ubuntu-24.04 with ~/esp/esp-idf (v5.5.5). No hardware touched.

$ErrorActionPreference = "Stop"

$repo   = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$srcWin = Join-Path $repo "vendor\ruview-src\firmware\esp32-csi-node"
$dstWin = Join-Path $repo "firmware\esp32-csi-node\build-16mb"
$srcWsl = "~/b/esp32-csi-node"

if (-not (Test-Path (Join-Path $srcWin "CMakeLists.txt"))) {
    Write-Output "MISSING: $srcWin (vendor clone not present - run setup.ps1 at the repo root)"
    exit 1
}

# Derive the /mnt/... form of the repo paths with wslpath -a (forward slashes
# so bash does not eat the backslashes). Capture per-value: an unguarded
# .Trim() would throw before the exit-code check could report the cause.
$srcFwd = $srcWin -replace '\\', '/'
$dstFwd = $dstWin -replace '\\', '/'
$rawSrc = wsl bash -lc "wslpath -a '$srcFwd'"
$rawDst = wsl bash -lc "wslpath -a '$dstFwd'"
if ($LASTEXITCODE -ne 0 -or -not $rawSrc -or -not $rawDst) {
    Write-Output "wslpath failed - is WSL installed and running?"
    exit 1
}
$srcMount = "$rawSrc".Trim()
$dstMount = "$rawDst".Trim()
if (-not $srcMount -or -not $dstMount) {
    Write-Output "wslpath returned empty - is WSL installed and running?"
    exit 1
}
Write-Output "src (win): $srcWin"
Write-Output "src (wsl): $srcMount"
Write-Output "dst (win): $dstWin"
Write-Output "dst (wsl): $dstMount"

# 1. Fresh WSL-native copy of the source (no build/, no managed_components).
wsl bash -lc "rm -rf ~/b/esp32-csi-node && mkdir -p ~/b && cp -r '$srcMount' ~/b/ && rm -rf ~/b/esp32-csi-node/build ~/b/esp32-csi-node/managed_components ~/b/esp32-csi-node/sdkconfig"
if ($LASTEXITCODE -ne 0) { Write-Output "WSL copy failed"; exit 1 }

# 2. Build with the 16 MB sdkconfig overlay (S3, 16 MB flash, partitions_16mb).
wsl bash -lc "cd '$srcWsl' && . `$HOME/esp/esp-idf/export.sh > /dev/null && SDKCONFIG_DEFAULTS='sdkconfig.defaults;sdkconfig.defaults.16mb' idf.py set-target esp32s3 && SDKCONFIG_DEFAULTS='sdkconfig.defaults;sdkconfig.defaults.16mb' idf.py build"
if ($LASTEXITCODE -ne 0) { Write-Output "idf.py build failed"; exit 1 }

# 3. Copy the four binaries back to the repo.
New-Item -ItemType Directory -Path $dstWin -Force | Out-Null
wsl bash -lc "cd '$srcWsl/build' && cp bootloader/bootloader.bin partition_table/partition-table.bin ota_data_initial.bin esp32-csi-node.bin '$dstMount/'"
if ($LASTEXITCODE -ne 0) { Write-Output "binary copy-back failed"; exit 1 }

Write-Output "BINARIES LANDED IN $dstWin :"
Get-ChildItem $dstWin | Select-Object Name, Length, LastWriteTime
