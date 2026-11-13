# Start / stop / status for the RuView sensing server.
#
# Repo-portable: everything is derived from $PSScriptRoot, so this works from
# any working directory. The server runs from vendor\ruview-src\v2 with the
# model at ..\docker\wifi-densepose-v1.rvf (relative to that working dir).
#
# Usage (from anywhere):
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_server.ps1          # loopback
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_server.ps1 -Lan     # + --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_server.ps1 -Status
#   powershell -ExecutionPolicy Bypass -File <repo>\tools\start_server.ps1 -Stop
#   ... -HttpPort 3000 -WsPort 3001 -UdpPort 5005

#requires -Version 5.1
[CmdletBinding()]
param(
    # Bind UDP on all interfaces and allow the bench subnet (Wi-Fi nodes).
    [switch]$Lan,
    [int]$HttpPort = 3000,
    [int]$WsPort = 3001,
    [int]$UdpPort = 5005,
    [switch]$Stop,
    [switch]$Status
)

$ErrorActionPreference = "Stop"

$repo  = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$v2    = Join-Path $repo "vendor\ruview-src\v2"
$exe   = Join-Path $v2 "target\release\sensing-server.exe"
# Model path is relative to the server's working directory ($v2).
$model = "..\docker\wifi-densepose-v1.rvf"

Write-Host "repo: $repo"

if ($Stop) {
    $proc = Get-Process sensing-server -ErrorAction SilentlyContinue
    if ($proc) {
        $proc | Stop-Process -Force
        Write-Host "sensing-server stopped (pid $($proc.Id -join ', '))"
    } else {
        Write-Host "sensing-server is not running"
    }
    exit 0
}

if ($Status) {
    $proc = Get-Process sensing-server -ErrorAction SilentlyContinue
    if ($proc) { Write-Host "process : running (pid $($proc.Id -join ', '))" }
    else       { Write-Host "process : not running" }
    if (Test-Path $exe) { Write-Host "exe     : $exe" }
    else                { Write-Host "exe     : MISSING (run setup.ps1 at the repo root)" }
    try {
        $health = Invoke-RestMethod "http://127.0.0.1:$HttpPort/health" -TimeoutSec 2
        Write-Host "health  : $($health.status) (source=$($health.source) tick=$($health.tick))"
    } catch {
        Write-Host "health  : no answer on http://127.0.0.1:$HttpPort/health"
    }
    exit 0
}

if (-not (Test-Path $exe)) {
    Write-Error "sensing-server.exe not found at $exe - run setup.ps1 at the repo root first."
    exit 1
}

if (-not (Test-Path (Join-Path $v2 $model))) {
    Write-Error "model file not found at $v2\$model - the vendored tree is incomplete."
    exit 1
}

if (Get-Process sensing-server -ErrorAction SilentlyContinue) {
    Write-Host "sensing-server already running; stop it first: .\tools\start_server.ps1 -Stop"
    exit 1
}

$serverArgs = @(
    "--source", "esp32",
    "--udp-port", "$UdpPort",
    "--http-port", "$HttpPort",
    "--ws-port", "$WsPort",
    "--model", $model
)
if ($Lan) {
    $serverArgs += @("--udp-bind", "0.0.0.0", "--udp-allow", "192.168.1.0/24")
}

Start-Process -FilePath $exe -ArgumentList $serverArgs -WorkingDirectory $v2 -WindowStyle Hidden

# Short readiness poll so the caller knows it actually came up.
$ok = $false
for ($i = 0; $i -lt 10; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod "http://127.0.0.1:$HttpPort/health" -TimeoutSec 1
        if ($health.status -eq "ok") { $ok = $true; break }
    } catch { }
}
if ($ok) {
    Write-Host "sensing-server up: http://127.0.0.1:$HttpPort/health (ws :$WsPort, udp :$UdpPort$(if ($Lan) {', LAN bind'}) )"
} else {
    Write-Host "sensing-server launched but /health did not answer yet; check with .\tools\start_server.ps1 -Status"
}
