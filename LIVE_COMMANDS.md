# RuView — LIVE runbook (real hardware)

For the no-hardware demo see `COMMANDS.md`. This file is the bench procedure:
USB sensors, Wi-Fi link, CSI nodes, and the health checks that prove each is real.

Verified bench: **2026-10-27**, C3+LD2450 on **COM9**, FTDI+LD6002 on **COM11**.

---

## 0. Preflight (30 s)

Server running?

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```

Which serial ports are real (ignore Bluetooth COM3/4/7/8)?

```powershell
uv run python -c "import serial.tools.list_ports as lp; [print(p.device, p.vid, p.pid, p.description) for p in lp.comports()]"
```

Expected: `COM9 0x303a 0x1001` (C3) and `COM11 0x0403 0x6001` (FTDI).
If the server answers and both ports are present, jump to §2.

---

## 1. Start the server (live)

Loopback (USB-only bench, no firewall needed):

```powershell
Start-Process -FilePath "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" -WindowStyle Hidden
```

Wi-Fi nodes (C3 and ESP32-S3) also need a LAN bind + allowlist:

```powershell
Start-Process -FilePath "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" -WindowStyle Hidden
```

Firewall (elevated, once):

```powershell
New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow
```

Packet-level proof (in the same terminal session, so the env var is inherited):

```powershell
$env:RUST_LOG = "debug"
```

Then start the server again with output captured:

```powershell
Start-Process -FilePath "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\opencode\srv_out.log" -RedirectStandardError "$env:TEMP\opencode\srv_err.log"
```

Watch packets arrive (`ESP32 vitals` = 0x0002, `Edge fused vitals` = 0x0004):

```powershell
Get-Content "$env:TEMP\opencode\srv_out.log" -Tail 20
```

---

## 2. Start the two USB sensors

LD2450 through the C3 (opening COM9 **resets** the C3; counters restart):

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld2450","--port","COM9" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\opencode\ld2450.log" -RedirectStandardError "$env:TEMP\opencode\ld2450.err"
```

LD6002 through the FTDI adapter (115200 8N1):

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld6002","--port","COM11","--min-interval","0.2" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden -RedirectStandardOutput "$env:TEMP\opencode\ld6002.log" -RedirectStandardError "$env:TEMP\opencode\ld6002.err"
```

Bridge health (counts + which packet types were forwarded):

```powershell
Get-Content "$env:TEMP\opencode\ld2450.log" -Tail 5
```

```powershell
Get-Content "$env:TEMP\opencode\ld6002.log" -Tail 5
```

Healthy LD6002 line: `in=… out=… rate=4.8/s` with `00000A38` and `00000A15` present.
Healthy LD2450 line: `C5110002=… C5110003=… C5110004=…`.

Foreground alternative (Ctrl+C to stop, shows live output):

```powershell
uv run python -m ruview_vitals.bridge --mode ld6002 --port COM11 --min-interval 0.2
```

---

## 3. Prove both modules are live

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/mmwave | ConvertTo-Json -Depth 6
```

Healthy aggregate (must query within ~5 s of a packet for `fresh: true`):

- `sensors`: one entry `ld2450` (node 1) and one `ld6002` (node 9)
- `distance.per_source`: both raw ranges, e.g. `ld2450 27.3 cm`, `ld6002 80.4 cm`
- `distance.source`: `ld6002` inside its 40–150 cm chest band, else `ld2450`
- `vitals.source`: `ld6002`, `hr_bpm` 60–120, `br_bpm` 8–22 when still
- `csi_fallback`: `null` while modules report
- `stale: true` means nothing arrived in the last 5 s — the last real values are kept

Per-node view (includes CSI status when the S3 nodes are on):

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes | ConvertTo-Json -Depth 8
```

Live pages (auto-connect to `ws://127.0.0.1:3001/ws/sensing`):

- `http://127.0.0.1:3000/ui/observatory.html` — vitals + module distances
- `http://127.0.0.1:3000/ui/index.html` — dashboard
- `http://127.0.0.1:3000/ui/viz.html` — 3D scene + distance badge

---

## 4. C3 over Wi-Fi (no reflash)

Console on COM9 at 115200 (`uv run python -m serial.tools.miniterm COM9 115200`):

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

After reboot, verify from the console:

```
cfg show
stats
```

Expected: `wifi=1` and `frames` climbing with `wifi=1`.
USB keeps streaming in parallel; nothing is hardcoded except what you set here.
The console never echoes the password back.

---

## 5. ESP32-S3 CSI nodes (4 / 5 / 6)

Flash **one** board at a time, then provision it before moving on.

Build (WSL, ESP-IDF 5.5.5):

```powershell
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/esp32-csi-node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py set-target esp32s3 && idf.py build'
```

Flash from Windows (16 MB layout):

```powershell
esptool --chip esp32s3 -p COMx -b 460800 write-flash 0x0 bootloader.bin 0x8000 partition-table.bin 0xf000 ota_data_initial.bin 0x20000 esp32-csi-node.bin
```

Provision (re-flashing wipes `csi_cfg`, so do this immediately after):

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

```powershell
uv run python C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\firmware\esp32-csi-node\provision.py --port COMx --chip esp32s3 --ssid "<ssid>" --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.39 --target-port 5005 --node-id 4 --tdm-slot 0 --tdm-total 3
```

Node 5 → `--node-id 5 --tdm-slot 1`; node 6 → `--node-id 6 --tdm-slot 2`.

Verify it joins:

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes | ConvertTo-Json -Depth 8
```

Expected per node: `status: active`, `csi_status: active`, `csi_sequence` climbing.
Modules still outrank CSI for vitals/distance in `/api/v1/mmwave`.

---

## 6. Live acceptance numbers (bench, 2026-10-27)

| Check | Healthy |
|---|---|
| Server | `/health` → `status: ok`, `source: esp32`, `tick` increasing |
| LD6002 | ~4.8 forwarded/s, 0 bad checksums, HR 60–120, BR 8–22 when still |
| LD2450 | ~15 packets/s into the bridge, `C5110004` ~2/s, distance in mm |
| Aggregate | both sensors listed, `vitals.source=ld6002`, `csi_fallback=null` |
| Person | stand still 0.4–1.5 m away; zero means "not measuring" (UI shows `--`) |

---

## 7. Stop everything

Bridges:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*ruview_vitals.bridge*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```

Server:

```powershell
Get-Process sensing-server | Stop-Process
```

---

## 8. Live troubleshooting

- **Server won't start / `Address already in use`** → an old instance is alive; stop it first.
- **`GET /api/v1/mmwave` returns empty `sensors`** → no fused packet arrived yet, or the server is the unpatched build.
- **Distance `--` but `sensors` non-empty** → page needs a refresh after the server restart; the badge polls every 2 s.
- **HR/BR blank, `distance` fine** → LD6002 is not measuring (person moving, out of 0.4–1.5 m, or <30 s of stillness).
- **Node 1 says `ld2410`** → the board still runs the old firmware; reflash (app-only keeps NVS):
  `C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 D:\Ruview_v1\firmware\c3_ld2450_node\build\c3_ld2450_node.bin`
- **COM11 silent** → FTDI driver/adapter or the radar's own 1 A rail; do not power the radar from a devkit 3V3.
- **S3 never appears** → UDP 5005 blocked (firewall/allowlist), wrong `target_ip`, or node id collision.
- **Do not open COM11 while the desktop app is streaming from it** — only one process can own the port.
