# RuView — run & demo commands

Everything below is copy-paste. Paths are absolute on this machine.
One command per line — do not merge them.

---

## 0. Paths

| Thing | Path |
|---|---|
| Sensing server exe | `C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe` |
| Server working dir | `C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2` |
| Model (RVF) | `..\docker\wifi-densepose-v1.rvf` (relative to the working dir) |
| Desktop app | `D:\Ruview_v1\app` |
| Bridge python | `D:\Ruview_v1\app\.venv\Scripts\python.exe` |
| Fixtures | `%TEMP%\opencode\*.bin` |

Ports: HTTP **3000**, WebSocket **3001**, UDP **5005**.
Node ids: **1** = C3+LD2450, **9** = LD6002 bridge, **4/5/6** = S3 CSI (later).

---

## 1. Fastest demo (no hardware, ~10 s)

### 1.1 Start the server (skip if `/health` already answers)

```powershell
Start-Process -FilePath "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" -WindowStyle Hidden
```

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```

### 1.2 Feed the demo fixtures (looped, ~2 packets/s each)

LD6002 vitals fixture:

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld6002","--replay","$env:TEMP\opencode\com11_still.bin","--loop","--loop-delay","1" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden
```

LD2450 tracking fixture:

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld2450","--replay","$env:TEMP\opencode\ruview_ld2450_live_20s.bin","--loop","--loop-delay","1" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden
```

> The fixture was captured before the C3 reflash, so in the demo node 1 shows as
> `ld2410` (its old `mmwave_type=2`). The real board now reports `ld2450`; only
> fixtures (or a re-captured file) carry the old label.


### 1.3 Open the demo

```powershell
Start-Process "http://127.0.0.1:3000/ui/observatory.html"
```

Other pages (all auto-connect to `ws://127.0.0.1:3001/ws/sensing`):

- `http://127.0.0.1:3000/ui/index.html` — dashboard
- `http://127.0.0.1:3000/ui/viz.html` — 3D scene + distance badge
- `http://127.0.0.1:3000/ui/pose-fusion.html` — CSI/pose fusion
- `http://127.0.0.1:3000/health` — JSON health

### 1.4 Stop the demo

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*ruview_vitals.bridge*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```

```powershell
Get-Process sensing-server | Stop-Process
```

---

## 2. Real hardware (USB)

LD2450 on the C3 (opening COM9 resets the C3):

```powershell
uv run python -m ruview_vitals.bridge --mode ld2450 --port COM9 --duration 30
```

LD6002 on the FTDI adapter:

```powershell
uv run python -m ruview_vitals.bridge --mode ld6002 --port COM11 --min-interval 0.2 --duration 30
```

Run both in the background instead of `--duration` by launching them with
`Start-Process` in `D:\Ruview_v1\app` (same arguments, drop `--duration`).

Verify what the server sees:

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/mmwave | ConvertTo-Json -Depth 6
```

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes | ConvertTo-Json -Depth 6
```

Expected: `sensors` lists **ld2450** and **ld6002**; `distance.per_source`
shows both raw ranges; `vitals.source` is `ld6002`; `csi_fallback` stays null.

---

## 3. Desktop app demo (PySide6)

```powershell
cd D:\Ruview_v1\app
```

Live LD6002:

```powershell
uv run python -m ruview_vitals --port COM11 --baud 115200
```

Replay vitals:

```powershell
uv run python -m ruview_vitals --replay "$env:TEMP\opencode\com11_still.bin" --view ld6002 --speed 8
```

Replay tracking:

```powershell
uv run python -m ruview_vitals --replay "$env:TEMP\opencode\ruview_ld2450_live_20s.bin" --view ld2450 --speed 8
```

Replay both (fusion view):

```powershell
uv run python -m ruview_vitals --replay "$env:TEMP\opencode\com11_still.bin" --ruview-replay "$env:TEMP\opencode\ruview_ld2450_live_20s.bin" --view fusion --speed 8
```

Headless screenshot:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
uv run python -m ruview_vitals --replay "$env:TEMP\opencode\com11_still.bin" --capture-at 12 --speed 8 --screenshot demo.png
```

Tests:

```powershell
uv run python -m unittest discover -s tests
```

---

## 4. Endpoints cheat sheet

| Endpoint | What |
|---|---|
| `GET /health` | server state, tick, source |
| `GET /api/v1/nodes` | per-node JSON incl. `mmwave`, `fusion`, `sensors` |
| `GET /api/v1/mmwave` | room aggregate: fused distance/vitals + `per_source` + `sensors` |
| `GET /api/v1/sensing/latest` | latest sensing frame |
| `ws://127.0.0.1:3001/ws/sensing` | live stream (`edge_fused_vitals`, `sensing_update`) |

---

## 5. C3 over Wi-Fi (no reflash needed)

Talk to the C3 console on COM9 at 115200 (it replies with `#`):

```
cfg show
cfg set ssid <your-ssid>
cfg set pass <your-password>
cfg set ip 192.168.1.39
cfg set port 5005
cfg set node 1
cfg wifi on
cfg save
reboot
```

Server must listen on the LAN (restart it once):

```powershell
Start-Process -FilePath "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" -WindowStyle Hidden
```

Firewall rule (elevated shell, once):

```powershell
New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow
```

---

## 6. Rebuild / reflash

Server (stop it first — the linker cannot overwrite a running exe):

```powershell
cargo build --release -p wifi-densepose-sensing-server
```
(run in `C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2`)

C3 firmware (build in WSL, flash from Windows; app-only keeps NVS):

```powershell
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py build'
```

```powershell
C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 D:\Ruview_v1\firmware\c3_ld2450_node\build\c3_ld2450_node.bin
```

---

## 7. Troubleshooting

- **Port 3000 busy** → something is already running; `Get-Process sensing-server | Stop-Process` or `Get-NetTCPConnection -LocalPort 3000`.
- **`Address already in use`** → old server still alive; stop it, then start.
- **Model not found** → the `--model` path is relative to the working dir; use an absolute path if unsure.
- **No vitals** → LD6002 needs ~30–60 s of stillness at 0.4–1.5 m; zero means "not measuring" and the UI shows `--` (never fake data).
- **Distance blank on a page** → that page needs `/api/v1/mmwave`; check the server is the patched build.
- **COM9 not found** → the C3 must be plugged in; the port resets on open (counters restart).
- **COM11 silent** → check the FTDI adapter and the radar's own 1 A rail.
- **`uv` prints "NativeCommandError"** → harmless stderr noise from uv.
- **Tests: throughput test flake** → run `uv run python -m unittest tests.test_efficiency` alone; the 2.0 MB/s check is load-sensitive.
