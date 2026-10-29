# RuView Vitals + RuView sensing server (ESP32 mmWave / CSI bench)

Two things in one repo:

1. **RuView Vitals** — a PySide6 desktop app that reads the **HLK-LD6002** 60 GHz
   vitals radar (USB serial) and the **HLK-LD2450** 24 GHz tracking radar
   (through an ESP32-C3 node), with live charts, a radar view and a 4-state
   Kalman fusion page.
2. **RuView integration** — the upstream [ruvnet/RuView](https://github.com/ruvnet/RuView)
   sensing server with a patch that persists ADR-063 fused mmWave packets,
   exposes a room-level `/api/v1/mmwave` aggregate (module first, CSI last),
   makes the **LD2450 own the person count**, auto-points the observatory at the
   live WebSocket and lets the web UIs show distance everywhere.

Firmware included: ESP32-C3 + LD2450 node (`firmware/c3_ld2450_node`) and
ESP32-S3 CSI node sources plus a prebuilt 16 MB image
(`firmware/esp32-csi-node/build-16mb`).

> All commands below assume the repo is at `D:\Ruview_v1`. If you cloned
> somewhere else, substitute that path consistently.
> Shell: **Windows PowerShell 5.1**.

---

## 1. Repository layout

| Path | What |
|---|---|
| `app/` | PySide6 desktop app (protocol, model, fusion, UI) + 145 tests |
| `fixtures/` | Real captured streams (`com11_*.bin`, `ruview_ld2450_*.bin`) |
| `firmware/c3_ld2450_node/` | ESP-IDF firmware for the C3 + LD2450 node |
| `firmware/esp32-csi-node/build-16mb/` | Prebuilt ESP32-S3 16 MB CSI binaries |
| `vendor/ruview-src/` | Upstream RuView clone (**not** in git — build it, see §4); S3 CSI sources live in `vendor/ruview-src/firmware/esp32-csi-node/` |
| `docs/ruview/upstream-fused-mmwave-and-live-ws.patch` | The upstream patch |
| `COMMANDS.md` | Demo / no-hardware commands |
| `LIVE_COMMANDS.md` | Full bench runbook (hardware, IPs, flashing) |
| `AGENTS.md` | Working notes / verified hardware facts |

`vendor/` is git-ignored on purpose (it is a second git repo with submodules).

---

## 2. Requirements

| Tool | Why | Install |
|---|---|---|
| Git | clone | `winget install Git.Git` |
| uv | Python env + tools | `winget install astral-sh.uv` |
| Python 3.14 | app runtime | uv can fetch it; or `winget install Python.Python.3.14` |
| Rust (cargo/rustc) | build the sensing server | `winget install Rustlang.Rustup` |
| WSL + ESP-IDF 5.5.5 | only to build firmware | see §9 |
| esptool | flashing | used via `uvx esptool` (no install needed) |

Check:

```powershell
git --version
uv --version
cargo --version
```

---

## 3. Clone and set up the app

```powershell
git clone https://github.com/beastbroak30/human-pose-vital-using-rf.git D:\Ruview_v1
```

```powershell
cd D:\Ruview_v1\app
```

```powershell
uv sync
```

Run the app with fixtures (no hardware):

```powershell
uv run python -m ruview_vitals --replay "D:\Ruview_v1\fixtures\com11_still.bin" --view ld6002 --speed 8
```

```powershell
uv run python -m ruview_vitals --replay "D:\Ruview_v1\fixtures\ruview_ld2450_live_20s.bin" --view ld2450 --speed 8
```

```powershell
uv run python -m ruview_vitals --replay "D:\Ruview_v1\fixtures\com11_still.bin" --ruview-replay "D:\Ruview_v1\fixtures\ruview_ld2450_live_20s.bin" --view fusion --speed 8
```

Tests:

```powershell
uv run python -m unittest discover -s tests
```
Expected: `Ran 145 tests ... OK`.

---

## 4. Build the upstream sensing server (one time)

`vendor/` is not committed, so build it once:

```powershell
cd D:\Ruview_v1
```

```powershell
git clone https://github.com/ruvnet/RuView.git vendor\ruview-src
```

```powershell
cd D:\Ruview_v1\vendor\ruview-src
```

```powershell
git submodule update --init --recursive --depth 1
```

Apply the repo patch (fused mmWave persistence, `/api/v1/mmwave`,
module-first vitals, LD2450 person count, auto WS URL, static-IP + LED support):

```powershell
git apply "D:\Ruview_v1\docs\ruview\upstream-fused-mmwave-and-live-ws.patch"
```

Build (≈10 min first time):

```powershell
cd D:\Ruview_v1\vendor\ruview-src\v2
```

```powershell
cargo build --release -p wifi-densepose-sensing-server
```

Result: `D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe`

> The patch was written against upstream `main` @ `3686bc7`. If `git apply`
> fails, `git log --oneline -5` in the clone and check out that commit.

---

## 5. Demo the whole stack (no hardware)

Terminal 1 — server:

```powershell
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden
```

Check:

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```
Expected: `status ok`.

Terminal 2/3 — looped fixtures (they act as the two sensors):

```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld6002","--replay","D:\Ruview_v1\fixtures\com11_still.bin","--loop","--loop-delay","1" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden
```
```powershell
Start-Process -FilePath "D:\Ruview_v1\app\.venv\Scripts\python.exe" -ArgumentList "-m","ruview_vitals.bridge","--mode","ld2450","--replay","D:\Ruview_v1\fixtures\ruview_ld2450_live_20s.bin","--loop","--loop-delay","1" -WorkingDirectory "D:\Ruview_v1\app" -WindowStyle Hidden
```

Open:

```powershell
Start-Process "http://127.0.0.1:3000/ui/observatory.html"
```

Other pages: `/ui/index.html`, `/ui/viz.html`, `/ui/pose-fusion.html`.

Stop:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*ruview_vitals.bridge*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
```
```powershell
Get-Process sensing-server | Stop-Process
```

---

## 6. Live hardware

### 6.1 Wiring / serial facts

| Device | Link | Notes |
|---|---|---|
| HLK-LD6002 | FTDI → **COM11**, 115200 8N1 | 0.4–1.5 m, one person, needs ~30–60 s stillness for breathing |
| ESP32-C3 + HLK-LD2450 | **COM9** (USB CDC) **or** Wi-Fi UDP | LD2450 itself is 256000 8N1; opening COM9 resets the C3 |
| ESP32-S3 CSI nodes | Wi-Fi UDP 5005 | run an HTTP server on 8032 (useful reachability test) |

The LD6002 must have its own **1 A** supply; never power it from a devkit 3V3.

### 6.2 Network plan

| Device | IP |
|---|---|
| PC | 192.168.1.30 (only while on the `Ruview` SSID) |
| C3 | 192.168.1.5 |
| S3 #1 / #2 / #3 | 192.168.1.10 / .11 / .12 (nodes 4 / 5 / 6) |
| Gateway | 192.168.1.1 |

Nodes send UDP to **192.168.1.30:5005**.

PC address, scoped to the SSID (self-elevates, reverts to DHCP elsewhere):

```powershell
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1 -Status -NoElevate
```

### 6.3 Server on the LAN

Stop any loopback instance, then start:

```powershell
Get-Process sensing-server -ErrorAction SilentlyContinue | Stop-Process
```
```powershell
Start-Process -FilePath "D:\Ruview_v1\vendor\ruview-src\v2\target\release\sensing-server.exe" -ArgumentList "--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --model ..\docker\wifi-densepose-v1.rvf" -WorkingDirectory "D:\Ruview_v1\vendor\ruview-src\v2" -WindowStyle Hidden
```

Firewall (once, elevated):

```powershell
New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow
```

### 6.4 C3 (LD2450) over USB or Wi-Fi

USB path (host bridge, no Wi-Fi needed):

```powershell
cd D:\Ruview_v1\app
```
```powershell
uv run python -m ruview_vitals.bridge --mode ld2450 --port COM9
```

Wi-Fi path — configure once over the USB console, then no USB is needed:

```powershell
D:\Ruview_v1\app\.venv\Scripts\python.exe D:\Ruview_v1\tools\c3_provision.py --port COM9 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node 1 --static-ip 192.168.1.5 --netmask 255.255.255.0 --gw 192.168.1.1 --dns 192.168.1.1
```

`%USERPROFILE%\wifi.txt` holds the Wi-Fi password on one line (never commit it).
Equivalent console commands: `cfg set ssid|pass|ip|port|node|staticip|netmask|gw|dns`,
then `cfg wifi on`, `cfg save`, `reboot` (see `LIVE_COMMANDS.md` §4).

Do not run the LD2450 bridge while the C3 is on Wi-Fi — node 1 would arrive twice.

### 6.5 LD6002 over USB

```powershell
cd D:\Ruview_v1\app
```
```powershell
uv run python -m ruview_vitals.bridge --mode ld6002 --port COM11 --min-interval 0.2
```

### 6.6 ESP32-S3 CSI nodes

Prebuilt images: `firmware/esp32-csi-node/build-16mb/`.

```powershell
uvx esptool --chip esp32s3 --port COMx --baud 460800 write-flash --flash-mode dio --flash-size 16MB --flash-freq 80m 0x0 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\bootloader.bin" 0x8000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\partition-table.bin" 0xf000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\ota_data_initial.bin" 0x20000 "D:\Ruview_v1\firmware\esp32-csi-node\build-16mb\esp32-csi-node.bin"
```

Provision (flashing wipes NVS — do it immediately after; node 4 shown):

```powershell
$env:PYTHONIOENCODING = "utf-8"
```
```powershell
uv run --with esptool --with esp-idf-nvs-partition-gen python "D:\Ruview_v1\vendor\ruview-src\firmware\esp32-csi-node\provision.py" --port COMx --chip esp32s3 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node-id 4 --tdm-slot 0 --tdm-total 3 --static-ip 192.168.1.10 --netmask 255.255.255.0 --gateway 192.168.1.1 --dns 192.168.1.1
```

Node 5 → `--node-id 5 --tdm-slot 1 --static-ip 192.168.1.11`; node 6 → `6 / 2 / .12`.
If a board's RGB LED is dark, add `--led-gpio 38` (DevKitC-1 v1.0) or `47`/`21`;
`--led-mode 0|1|2`, `--led-brightness 0-100`.

Boot log (add `--reset` on a board that has already booted):

```powershell
D:\Ruview_v1\app\.venv\Scripts\python.exe D:\Ruview_v1\tools\serial_tail.py --port COMx --baud 115200 --seconds 8 --reset
```

---

## 7. Verify the live stack

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```
```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes | ConvertTo-Json -Depth 8
```
```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/mmwave | ConvertTo-Json -Depth 6
```

Healthy `/api/v1/mmwave`:

- `sensors` lists `ld2450` (node 1) and `ld6002` (node 9);
- `distance.per_source` has both raw ranges; `distance.source` prefers the
  LD6002 inside its 40–150 cm band, otherwise the LD2450;
- `vitals.source = ld6002` (the LD2450 has no vitals hardware);
- `person_count` + `person_source` come from the **LD2450** when fresh, then
  another module, then CSI (`person_source: "csi"`);
- `csi_fallback: null` while a module reports; stale values are kept with
  `stale: true` instead of disappearing.

WebSocket: `ws://127.0.0.1:3001/ws/sensing` (the observatory fills this in).
REST: `/api/v1/nodes`, `/api/v1/mmwave`, `/api/v1/sensing/latest`.

---

## 8. Desktop app commands

```powershell
cd D:\Ruview_v1\app
```

Live LD6002: `uv run python -m ruview_vitals --port COM11 --baud 115200`
Replay: `uv run python -m ruview_vitals --replay "D:\Ruview_v1\fixtures\com11_still.bin" --view ld6002 --speed 8`
Fusion: `uv run python -m ruview_vitals --replay "D:\Ruview_v1\fixtures\com11_still.bin" --ruview-replay "D:\Ruview_v1\fixtures\ruview_ld2450_live_20s.bin" --view fusion --speed 8`
Headless screenshot: set `$env:QT_QPA_PLATFORM = "offscreen"` first, then add `--capture-at 12 --screenshot demo.png`.

---

## 9. Rebuilding firmware (optional)

**C3** (WSL + ESP-IDF 5.5.5; flash from Windows because WSL cannot see COM ports):

```powershell
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py build'
```
```powershell
uvx esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 D:\Ruview_v1\firmware\c3_ld2450_node\build\c3_ld2450_node.bin
```
App-only flashing keeps the NVS config (`cfg ...` values and Wi-Fi credentials).

**S3 16 MB image** — the source lives in the upstream clone; the helper script
copies it into the WSL home (building on `/mnt/c` breaks the ESP-IDF component
hash check), builds with `sdkconfig.defaults.16mb`, and copies the four
binaries into the repo:

```powershell
powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\tools\build_s3_16mb.ps1
```

---

## 10. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ImportError: cannot import name 'SerialException'` | use `uvx esptool`, not a system `python -m esptool` shadowed by a stray `serial` module |
| `could not open port COMx` | port busy (close miniterm/esptool/app) or unplugged; list with `uv run python -c "import serial.tools.list_ports as lp; [print(p.device, p.vid, p.pid) for p in lp.comports()]"` |
| Serial tool prints nothing | the board already booted; add `--reset` |
| `/api/v1/mmwave` empty | no module packet arrived in the last 5 s, or the server is the **unpatched** build |
| Nodes missing from `/api/v1/nodes` | PC not on the same SSID/IP, firewall blocks UDP 5005, or server bound to `127.0.0.1` |
| `sendto ENOMEM` on a board | `192.168.1.30` unreachable — the PC is not joined/pinned to `Ruview` |
| HR/BR shows `--` | LD6002 not measuring: stand still 0.4–1.5 m for 30–60 s (zero = "not measuring", never faked) |
| RGB LED dark on one S3 | wrong LED GPIO for that board revision — provision with `--led-gpio 38` (v1.0) |
| Throughput test flakes | run `uv run python -m unittest tests.test_efficiency` alone; the 2 MB/s floor is load-sensitive |

---

## 11. Security / repo hygiene

- No Wi-Fi passwords, tokens or captures with credentials are committed.
- `vendor/` (upstream clone) is ignored; the patch in `docs/ruview/` is the
  reproducible source of the server changes.
- `tools/wifi_ip_for_ssid.ps1` and `provision_pc_ip.ps1` change adapter settings
  and need elevation; they only apply the static IP while joined to the
  configured SSID.

## 12. Credits

- Upstream sensing server, ADR-063 fused mmWave packets, CSI pipeline:
  [ruvnet/RuView](https://github.com/ruvnet/RuView).
- Radars: Hi-Link HLK-LD6002 (60 GHz vitals) and HLK-LD2450 (24 GHz tracking).
