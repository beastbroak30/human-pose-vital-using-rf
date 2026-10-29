# RuView — LIVE runbook (real hardware)

For the no-hardware demo see `COMMANDS.md`. This file is the bench procedure:
USB sensors, Wi-Fi link, CSI nodes, and the health checks that prove each is real.

Verified bench: **2026-10-27**, C3+LD2450 on **COM9**, FTDI+LD6002 on **COM11**.

## Network plan (RuView SSID)

| Device | Address | Notes |
|---|---|---|
| Main PC | **192.168.1.30** | only while joined to `Ruview`; DHCP otherwise |
| ESP32-C3 + LD2450 | **192.168.1.5** | static, gateway 192.168.1.1 |
| ESP32-S3 CSI #1 | **192.168.1.10** | node-id 4, TDM slot 0 |
| ESP32-S3 CSI #2 | **192.168.1.11** | node-id 5, TDM slot 1 |
| ESP32-S3 CSI #3 | **192.168.1.12** | node-id 6, TDM slot 2 |

C3/S3 stream UDP to **192.168.1.30:5005**. The static address is applied **only
after joining the configured SSID**; empty `static_ip` means DHCP. The PC is never
pinned globally — see §4.0.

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
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden
```

Wi-Fi nodes (C3 and ESP32-S3) also need a LAN bind + allowlist:

```powershell
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden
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
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden -RedirectStandardOutput "D:\Ruview_v1\logs\srv_out.log" -RedirectStandardError "D:\Ruview_v1\logs\srv_err.log"
```

Watch packets arrive (`ESP32 vitals` = 0x0002, `Edge fused vitals` = 0x0004):

```powershell
Get-Content "D:\Ruview_v1\logs\srv_out.log" -Tail 20
```

---

## 2. Start the two USB sensors

LD2450 through the C3 (opening COM9 **resets** the C3; counters restart):

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld2450","--port","COM9" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden -RedirectStandardOutput "D:\Ruview_v1\logs\ld2450.log" -RedirectStandardError "D:\Ruview_v1\logs\ld2450.err"
```

LD6002 through the FTDI adapter (115200 8N1):

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld6002","--port","COM11","--min-interval","0.2" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden -RedirectStandardOutput "D:\Ruview_v1\logs\ld6002.log" -RedirectStandardError "D:\Ruview_v1\logs\ld6002.err"
```

Bridge health (counts + which packet types were forwarded):

```powershell
Get-Content "D:\Ruview_v1\logs\ld2450.log" -Tail 5
```

```powershell
Get-Content "D:\Ruview_v1\logs\ld6002.log" -Tail 5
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

## 4. Static IPs — scoped to the Ruview SSID only

### 4.0 Main PC → 192.168.1.30 only while on `Ruview`

Windows has no per-SSID IP setting: an address belongs to the adapter, so the
only way to scope it is a small watcher. `tools/wifi_ip_for_ssid.ps1` sets
`192.168.1.30/24` when the Wi-Fi is joined to `Ruview` and reverts the adapter
to DHCP on every other network.

One check (elevated PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\tools\wifi_ip_for_ssid.ps1
```

Keep it enforcing (run at logon, elevated):

```powershell
schtasks /Create /TN "RuView IP for SSID" /SC ONLOGON /RL HIGHEST /TR "powershell -NoProfile -ExecutionPolicy Bypass -File D:\Ruview_v1\tools\wifi_ip_for_ssid.ps1 -Watch"
```

Optional arguments: `-Ssid Ruview -Address 192.168.1.30 -PrefixLength 24 -Gateway 192.168.1.1 -Dns 192.168.1.1 -InterfaceAlias "Wi-Fi" -Watch`.

### 4.1 C3 → 192.168.1.5 (applied after joining `Ruview`)

The firmware only joins the configured SSID and applies `static_ip` after that;
with no `static_ip` it stays on DHCP. Provision over USB (never echoes the
password; the file keeps it out of shell history):

```powershell
D:\Ruview_v1\app\.venv\Scripts\python.exe tools\c3_provision.py --port COM9 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node 1 --static-ip 192.168.1.5 --netmask 255.255.255.0 --gw 192.168.1.1 --dns 192.168.1.1
```

Equivalent console commands (`uv run python -m serial.tools.miniterm COM9 115200`):

```
cfg show
cfg set ssid Ruview
cfg set pass <password>
cfg set ip 192.168.1.30
cfg set port 5005
cfg set node 1
cfg set mode static
cfg set staticip 192.168.1.5
cfg set netmask 255.255.255.0
cfg set gw 192.168.1.1
cfg set dns 192.168.1.1
cfg wifi on
cfg save
reboot
```

Verify after reboot:

```
cfg show
stats
```

Expected: `wifi=1`, `net=static static=192.168.1.5 ... ip=192.168.1.30`, and
`frames` climbing. Back to DHCP with `cfg set mode dhcp` + `cfg save` + `reboot`.

Note: while the PC is *not* on `Ruview`, the node still joins that network and
sends UDP to 192.168.1.30 — nothing receives it until the PC joins too.

---

## 5. ESP32-S3 CSI nodes (4 / 5 / 6) → .10 / .11 / .12

Flash **one** board at a time, then provision it before moving on.

Build in the WSL home directory (building on `/mnt/c` breaks the ESP-IDF
component hash check), then copy the binaries back to Windows:

```powershell
wsl bash -lc 'rm -rf ~/b/esp32-csi-node && mkdir -p ~/b && cp -r /mnt/d/Ruview_v1/vendor/ruview-src/firmware/esp32-csi-node ~/b/ && rm -rf ~/b/esp32-csi-node/build ~/b/esp32-csi-node/managed_components && cd ~/b/esp32-csi-node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py set-target esp32s3 && idf.py build'
```

```powershell
wsl bash -lc 'cd ~/b/esp32-csi-node/build && cp bootloader/bootloader.bin partition_table/partition-table.bin ota_data_initial.bin esp32-csi-node.bin /mnt/d/Ruview_v1/firmware/esp32-csi-node/build-16mb/'
```

Flash from Windows (binaries already copied to `D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\`):

```powershell
uvx esptool --chip esp32s3 --port COMx --baud 460800 write-flash --flash-mode dio --flash-size 16MB --flash-freq 80m 0x0 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\bootloader.bin" 0x8000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\partition-table.bin" 0xf000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\ota_data_initial.bin" 0x20000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\esp32-csi-node.bin"
```

Read the boot log to confirm the join (expect `static ip 192.168.1.10 …`,
`connected with Ruview`, `Got IP: 192.168.1.10`, `UDP sender … 192.168.1.30:5005`):

```powershell
D:\Ruview_v1\app\.venv\Scripts\python.exe D:\Ruview_v1\tools\serial_tail.py --port COMx --baud 115200 --seconds 8 --reset
```

Provision (re-flashing wipes `csi_cfg`, so do this immediately after).
One-time: save the Wi-Fi password to `%USERPROFILE%\wifi.txt` (single line).

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

```powershell
uv run --with esptool --with esp-idf-nvs-partition-gen python D:\Ruview_v1\vendor\ruview-src\firmware\esp32-csi-node\provision.py --port COMx --chip esp32s3 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node-id 4 --tdm-slot 0 --tdm-total 3 --static-ip 192.168.1.10 --netmask 255.255.255.0 --gateway 192.168.1.1 --dns 192.168.1.1
```

Repeat with `--node-id 5 --tdm-slot 1 --static-ip 192.168.1.11`, then
`--node-id 6 --tdm-slot 2 --static-ip 192.168.1.12`.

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

## 8. Onboard WS2812 (why one board is dark)

The RGB LED data GPIO is **not** the same on every S3 board: DevKitC-1 v1.1 /
N16R8 use **GPIO48** (firmware default), DevKitC-1 v1.0 uses **GPIO38**, some
clones have no addressable LED at all; a few use 47/21. The colour is a viridis
motion map (still = purple, moving = yellow), not white.

Firmware now accepts an NVS override (`led_gpio`, `led_mode`, `led_bright`):

```powershell
uvx esptool --chip esp32s3 --port COMx --baud 460800 write-flash --flash-mode dio --flash-size 16MB --flash-freq 80m 0x0 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\bootloader.bin" 0x8000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\partition-table.bin" 0xf000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\ota_data_initial.bin" 0x20000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\esp32-csi-node.bin"
```

```powershell
uv run --with esptool --with esp-idf-nvs-partition-gen python "D:\Ruview_v1\vendor\ruview-src\firmware\esp32-csi-node\provision.py" --port COMx --chip esp32s3 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node-id 6 --tdm-slot 2 --tdm-total 3 --static-ip 192.168.1.12 --netmask 255.255.255.0 --gateway 192.168.1.1 --dns 192.168.1.1 --led-gpio 38 --led-mode 1 --led-brightness 60
```

Try `--led-gpio` 38 → 47 → 21 → 48 until it lights. Scope it with
`--led-mode 0` for dark rooms, `1` steady colour, `2` (default) 40 Hz flicker.

## 9. Live troubleshooting

- **Server won't start / `Address already in use`** → an old instance is alive; stop it first.
- **`GET /api/v1/mmwave` returns empty `sensors`** → no fused packet arrived yet, or the server is the unpatched build.
- **Distance `--` but `sensors` non-empty** → page needs a refresh after the server restart; the badge polls every 2 s.
- **HR/BR blank, `distance` fine** → LD6002 is not measuring (person moving, out of 0.4–1.5 m, or <30 s of stillness).
- **Node 1 says `ld2410`** → the board still runs the old firmware; reflash (app-only keeps NVS):
  `C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 D:\Ruview_v1\firmware\c3_ld2450_node\build\c3_ld2450_node.bin`
- **COM11 silent** → FTDI driver/adapter or the radar's own 1 A rail; do not power the radar from a devkit 3V3.
- **S3 never appears** → UDP 5005 blocked (firewall/allowlist), wrong `target_ip`, or node id collision.
- **Do not open COM11 while the desktop app is streaming from it** — only one process can own the port.



Power-on → running: one command at a time
Assumes everything is plugged in (C3 USB + LD2450, FTDI + LD6002, S3 boards USB/power) and Ruview exists.
1. List the ports (confirm what is where)
uv run python -c "import serial.tools.list_ports as lp; [print(p.device, p.vid, p.pid, p.description) for p in lp.comports()]"
Expect COM9 C3 (0x303a:0x1001), COM11 FTDI (0x0403:0x6001), S3 boards as CP210x (0x10C4).
2. Join the PC to Ruview, pin .30
Join Ruview in Windows first (Wi-Fi icon), then:
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1 -Status -NoElevate
Pass: ssid : Ruview and ip : 192.168.1.30/24 origin=Manual.
3. Firewall (only the first time)
New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow
Already exists → it errors with "rule already exists"; that's fine.
4. Restart the server on the LAN
Get-Process sensing-server -ErrorAction SilentlyContinue | Stop-Process
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden
Invoke-RestMethod http://127.0.0.1:3000/health
Pass: status ok, source esp32.
5. Check the C3 is on Wi-Fi (no bridge!)
D:\Ruview_v1\app\.venv\Scripts\python.exe D:\Ruview_v1\tools\serial_tail.py --port COM9 --baud 115200 --seconds 6 --reset
Pass:
# rv-ld2450 node=1 baud=256000 wifi=1
rv_wifi: got ip 192.168.1.5
rv_wifi: streaming to 192.168.1.30:5005
Give it ~3 s after the reset before the next step.
Do not start the LD2450 USB bridge — the C3 already sends over Wi-Fi; both would duplicate node 1.
6. Start the LD6002 USB bridge
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld6002","--port","COM11","--min-interval","0.2" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden
7. Verify nodes
Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes | ConvertTo-Json -Depth 8
Pass: node 1 (mmwave.sensor ld2450), node 9 (ld6002), plus 4/5/6 with csi_status: active once the S3 boards are up. Call it twice, csi_sequence must increase.
8. Verify the fused aggregate
Invoke-RestMethod http://127.0.0.1:3000/api/v1/mmwave | ConvertTo-Json -Depth 6
Pass: sensors lists both modules, distance.per_source has both ranges, vitals.source = ld6002, csi_fallback = null.
9. Open the web UIs
Start-Process "http://127.0.0.1:3000/ui/observatory.html"
Start-Process "http://127.0.0.1:3000/ui/viz.html"
Start-Process "http://127.0.0.1:3000/ui/index.html"
10. (Optional) check an S3 board over its own console
D:\Ruview_v1\app\.venv\Scripts\python.exe D:\Ruview_v1\tools\serial_tail.py --port COM6 --baud 115200 --seconds 6 --reset
Pass: static ip 192.168.1.1x, connected with Ruview, Got IP: 192.168.1.1x, UDP sender ... 192.168.1.30:5005.
11. Stop everything
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*ruview_vitals.bridge*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Get-Process sensing-server | Stop-Process
One-shot health summary (paste after step 8)
Invoke-RestMethod http://127.0.0.1:3000/health
(Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes).nodes | Select-Object node_id,status,csi_status,rssi_dbm
If something is missing
- Node 1 absent → PC not on Ruview, or C3 not wifi=1, or server still bound to 127.0.0.1.
- Nodes 4/5/6 absent → S3 on a different SSID/IP, or UDP 5005 blocked.
- sendto ENOMEM on a board → 192.168.1.30 unreachable: PC not joined/pinned; check step 2.
- Only -- for HR/BR → LD6002 not measuring (stand still 0.4–1.5 m, 30–60 s).
