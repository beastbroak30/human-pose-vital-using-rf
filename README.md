# RuView Vitals + RuView sensing server (ESP32 mmWave / CSI bench)

A complete, portable package: anyone with **Git + PowerShell + Windows** can
clone this, run one setup command, and get:

1. **RuView Vitals** — a PySide6 desktop app reading the **HLK-LD6002** 60 GHz
   vitals radar (USB serial) and the **HLK-LD2450** 24 GHz tracking radar
   (through an ESP32-C3 node), with live charts, a radar view and a fusion page.
2. **RuView integration** — the upstream
   [ruvnet/RuView](https://github.com/ruvnet/RuView) sensing server with a patch
   that persists ADR-063 fused mmWave packets, exposes a room-level
   `/api/v1/mmwave` aggregate (**modules first, CSI last**), makes the
   **LD2450 own the person count**, auto-points the web observatory at the live
   WebSocket and shows distance on every page.
3. **Firmware** — ESP32-C3 + LD2450 node (`firmware/c3_ld2450_node`) and a
   prebuilt ESP32-S3 16 MB CSI image (`firmware/esp32-csi-node/build-16mb`),
   with SSID-scoped static IPs and a configurable status LED.

> **Portability:** every command below is written relative to the repo root.
> Clone the repo anywhere (`git clone <url> ruview`, `cd ruview`) and the same
> commands work — the helper scripts find the repo from `$PSScriptRoot`.
> Shell: **Windows PowerShell 5.1**. The repo is private; the owner must grant
> you access before cloning.

---

## 1. Quick start (no hardware, ~15 min first run)

```powershell
git clone https://github.com/beastbroak30/human-pose-vital-using-rf.git ruview
```
```powershell
cd ruview
```
```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
`setup.ps1` checks tools (prints `winget` hints if missing), sets up the Python
app, verifies the vendored, pre-patched RuView server tree (`vendor/ruview-src`,
committed in the repo — the bench changes are already in the files) and
builds it. It is idempotent — re-running skips finished steps.

Then:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\start_server.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File .\tools\start_demo.ps1
```
```powershell
Start-Process "http://127.0.0.1:3000/ui/observatory.html"
```

Stop:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\start_demo.ps1 -Stop
```
```powershell
powershell -ExecutionPolicy Bypass -File .\tools\start_server.ps1 -Stop
```

Run tests:

```powershell
cd app
```
```powershell
uv run python -m unittest discover -s tests
```
Expected: `Ran 145 tests ... OK`.

`setup.ps1` flags: `-Rebuild` (force server rebuild), `-SkipServer`, `-SkipApp`.
`start_server.ps1` flags: `-Lan` (bind 0.0.0.0 + allow 192.168.1.0/24),
`-HttpPort/-WsPort/-UdpPort`, `-Status`, `-Stop`.

---

## 2. Repository layout

| Path | What |
|---|---|
| `app/` | PySide6 desktop app (protocol, model, fusion, UI) + 145 tests |
| `fixtures/` | Real captured streams (`com11_*.bin`, `ruview_ld2450_*.bin`) |
| `firmware/c3_ld2450_node/` | ESP-IDF firmware for the C3 + LD2450 node |
| `firmware/esp32-csi-node/build-16mb/` | Prebuilt ESP32-S3 16 MB CSI binaries |
| `tools/` | `setup` helpers, `verify_clone.ps1` (fresh-clone test), bridges, provisioning, serial log reader, S3 build |
| `provision_pc_ip.ps1` | PC static IP, scoped to one SSID (self-elevating) |
| `vendor/ruview-src/` | **Committed** pre-patched RuView server tree: v2 cargo workspace + worldgraph + rufield + ui/ + docker model + patched S3 firmware sources (gitignored sibling `vendor/ruview-src.orig/` = un-pruned local clone) |
| `docs/ruview/upstream-fused-mmwave-and-live-ws.patch` | Diff vs upstream `3686bc7` — provenance only; the vendored tree already contains these changes |
| `docs/agent-guide.md` | Agent runbook: golden commands, fork-packaging loop, PowerShell gotchas |
| `COMMANDS.md` / `LIVE_COMMANDS.md` / `AGENTS.md` | Bench notes (some legacy absolute paths; the scripts are the portable entry points) |

---

## 3. Requirements

| Tool | Why | Install |
|---|---|---|
| Git | clone | `winget install Git.Git` |
| uv | Python env + one-off tools | `winget install astral-sh.uv` |
| Rust (cargo/rustc) | build the sensing server | `winget install Rustlang.Rustup` (open a NEW shell after) |
| WSL + ESP-IDF 5.5.5 | only to build firmware | see section 9 |
| esptool | flashing | ships inside the app venv (`uv sync` after `setup.ps1`; same pyserial as the app) |

Check after installing:

```powershell
git --version
```
```powershell
uv --version
```
```powershell
cargo --version
```

> **One toolchain — nothing extra to install for flashing.**
> `setup.ps1` → `uv sync` installs `esptool` and the ESP-IDF NVS generator into
> the app venv, which already ships `pyserial`. The bridge, `serial_tail`,
> `-m esptool` and `provision.py` all share that same pyserial inside
> `app\.venv` — no separate python installs, no `uvx` one-off environments.

---

## 4. Hardware bill of materials

| Item | Qty | Role | Price (ballpark) |
|---|---|---|---|
| ESP32-C3 SuperMini (black board) | 1 | LD2450 → RuView node (USB-CDC console + Wi-Fi UDP) | ~₹250 |
| HLK-LD2450 (24 GHz tracking) | 1 | up to 3 targets, x/y mm + speed, ±60°, ~6 m | ~₹250 |
| FTDI FT232RL adapter | 1 | LD6002 USB bridge | ~₹300 |
| HLK-LD6002 (60 GHz vitals) | 1 | heart/breath/range, 0.4–1.5 m, 1 person | ~₹1500 |
| ESP32-S3 16 MB devkit (DevKitC-1 N16R8 class) | 1–3 | CSI nodes (nodes 4/5/6) | ~₹900 each |
| 5 V ≥ 1 A supply per radar (bench: wall charger → AMS1117 rail) | 1–2 | radars must not be powered from a devkit 3V3 | — |
| Dupont wires (soldered joints) | — | see wiring below | — |

Radar facts that drive the wiring:

- **LD2450**: UART **256000 8N1**, 5 V supply pin, **3.3 V UART logic**.
- **LD6002**: UART **115200 8N1**, 5 V supply, 3.3 V UART logic.
- **C3 / S3 GPIOs are 3.3 V** — fine for the radar UART lines directly.

---

## 5. Pinouts and wiring

### 5.1 ESP32-C3 SuperMini ↔ HLK-LD2450

Pins are the firmware defaults (`CONFIG_RV_UART_TX_GPIO=0`,
`CONFIG_RV_UART_RX_GPIO=1`, `CONFIG_RV_LED_GPIO=8` in
`firmware/c3_ld2450_node/sdkconfig.defaults`; change there if your wiring
differs, then rebuild).

```
 ESP32-C3 SuperMini              HLK-LD2450
 ----------------              ----------
 GPIO0  (UART TX)  ----------->  RX
 GPIO1  (UART RX)  <-----------  TX
 5V (VBUS)         ----------->  VCC (5 V)
 GND               -----------   GND      <- common ground is mandatory
```

- Radar TX → C3 RX, radar RX ← C3 TX (crossed).
- The C3's blue status LED is **GPIO8, active LOW** (solder it if your board
  lacks it).
- Keep GPIO2/8/9 free during reset (strapping) — GPIO8 is safe as an LED output.
- The USB-C connector carries both power and the command console (115200).

LED codes (C3, from the firmware): 3 flashes at boot · 400 ms blink = no radar
data · 40 ms pulse every 2 s = idle · double blink = 1 target · triple = 2–3
targets · 100 ms = error.

### 5.2 FTDI FT232RL ↔ HLK-LD6002

```
 FTDI FT232RL               HLK-LD6002
 ------------               ----------
 VCC  (5 V)   ----------->  VCC
 GND          -----------   GND
 RXD          <-----------  TX
 TXD          ----------->  RX
```

- Do **not** use the FTDI's 3V3 pin to power the radar.
- The bench powers each radar from its **own 5 V AMS1117 rail fed by a wall
  charger (≥ 1 A)**; only GND is shared with the adapter.

### 5.3 ESP32-S3 DevKit (CSI nodes) — nothing to wire

- USB-C only (power + console). On CP210x-based devkits the console is UART
  115200; on USB-Serial/JTAG-based boards it is native USB.
- On-board RGB WS2812: **GPIO48** on DevKitC-1 v1.1/N16R8, **GPIO38** on v1.0,
  some clones use 47/21 — set with `--led-gpio` at provisioning time.
- Optional: attach an mmWave module to the S3's UART1 (the firmware auto-probes
  it): `S3 GPIO17 (TX) → radar RX`, `S3 GPIO18 (RX) ← radar TX`, 5 V supply.

### 5.4 Mounting / placement

- **LD2450**: wall-mount 1–2 m high, antenna face toward the room centre so
  seated people stay inside ±60°; keep away from metal; a still person may drop
  off its track list (that is sensor physics, not a bug).
- **LD6002**: aim at the person's chest at **0.4–1.5 m**; stillness for 30–60 s
  before breathing shows; below ~40 cm reads as too-close.
- **CSI nodes**: spread around the room (one per TDM slot), antenna clear of
  metal; they self-assign channel 1 by default.

---

## 6. Flashing

### 6.0 Identify ports

```powershell
uv run python -c "import serial.tools.list_ports as lp; [print(p.device, p.vid, p.pid, p.description) for p in lp.comports()]"
```

| Device | Port signature |
|---|---|
| C3 (native USB CDC) | `VID 0x303A PID 0x1001` |
| FTDI (LD6002) | `VID 0x0403 PID 0x6001` |
| S3 (CP210x devkit) | `VID 0x10C4` (Silicon Labs) |

If a serial tool prints nothing, the board already booted — re-run with
`--reset` (see `tools/serial_tail.py`).

### 6.1 C3 — build (WSL) then flash (Windows)

Build (replace `/mnt/d/Ruview_v1` with your repo path from section 9):

```powershell
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py build'
```

Flash app only (keeps NVS: Wi-Fi credentials, node id, static IP survive):

```powershell
app\.venv\Scripts\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 .\firmware\c3_ld2450_node\build\c3_ld2450_node.bin
```

If you want a full erase + reflash (wipes NVS — re-provision afterwards!):

```powershell
app\.venv\Scripts\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 erase-flash
```
```powershell
app\.venv\Scripts\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x0 .\firmware\c3_ld2450_node\build\bootloader\bootloader.bin 0x8000 .\firmware\c3_ld2450_node\build\partition_table\partition-table.bin 0x10000 .\firmware\c3_ld2450_node\build\c3_ld2450_node.bin
```

### 6.2 Provision the C3 (Wi-Fi + static IP + node id)

One command over USB:

```powershell
app\.venv\Scripts\python.exe tools\c3_provision.py --port COM9 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node 1 --static-ip 192.168.1.5 --netmask 255.255.255.0 --gw 192.168.1.1 --dns 192.168.1.1
```

Old-style console (115200, replies with `#`, never echoes the password):

```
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
cfg show
```

Expected after reboot: `wifi=1`, `net=static static=192.168.1.5 ...`,
banner `# rv-ld2450 node=1 baud=256000 wifi=1`.
Re-run provisioning after any **full** flash; app-only flashes keep NVS.
Back to DHCP: `cfg set mode dhcp` → `cfg save` → `reboot`.

### 6.3 S3 nodes — flash the prebuilt image

Binaries live in `firmware/esp32-csi-node/build-16mb/` (16 MB layout).

```powershell
app\.venv\Scripts\python.exe -m esptool --chip esp32s3 --port COM6 --baud 460800 write-flash --flash-mode dio --flash-size 16MB --flash-freq 80m 0x0 .\firmware\esp32-csi-node\build-16mb\bootloader.bin 0x8000 .\firmware\esp32-csi-node\build-16mb\partition-table.bin 0xf000 .\firmware\esp32-csi-node\build-16mb\ota_data_initial.bin 0x20000 .\firmware\esp32-csi-node\build-16mb\esp32-csi-node.bin
```

Then provision **immediately** (flashing wipes NVS). Node 4 example:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```
```powershell
app\.venv\Scripts\python.exe "vendor\ruview-src\firmware\esp32-csi-node\provision.py" --port COM6 --chip esp32s3 --ssid Ruview --password-file "$env:USERPROFILE\wifi.txt" --target-ip 192.168.1.30 --target-port 5005 --node-id 4 --tdm-slot 0 --tdm-total 3 --static-ip 192.168.1.10 --netmask 255.255.255.0 --gateway 192.168.1.1 --dns 192.168.1.1 --led-gpio 48 --led-mode 1 --led-brightness 60
```

Node 5 → `--node-id 5 --tdm-slot 1 --static-ip 192.168.1.11`;
node 6 → `--node-id 6 --tdm-slot 2 --static-ip 192.168.1.12`.

LED flags: `--led-gpio 0`(auto)|38|47|48 · `--led-mode 0`(off)|`1`(steady)|`2`
(40 Hz flicker, default) · `--led-brightness 0-100`. The S3 LED colour is a
viridis motion map (still = purple, moving = yellow), not white.

Check the join in the boot log:

```powershell
app\.venv\Scripts\python.exe tools\serial_tail.py --port COM6 --baud 115200 --seconds 8 --reset
```

Look for: `static ip 192.168.1.10`, `connected with Ruview`,
`Got IP: 192.168.1.10`, `UDP sender initialized: 192.168.1.30:5005`.
(`sendto ENOMEM` = nobody answers at .30 yet — the PC is not on that network.)

### 6.4 PC static IP (SSID-scoped)

```powershell
powershell -ExecutionPolicy Bypass -File .\provision_pc_ip.ps1
```
Sets 192.168.1.30/24 **only** while joined to `Ruview`; reverts to DHCP on any
other network. `-Status` shows the current state without changing anything.

---

## 7. Run the live stack

1. Join the PC to `Ruview`, then `.\provision_pc_ip.ps1`.
2. Firewall (once, elevated):
   `New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow`
3. Server on the LAN: `.\tools\start_server.ps1 -Lan`
4. C3: Wi-Fi (no USB bridge!) — it is already streaming after provisioning, or
   USB bridge: `cd app; uv run python -m ruview_vitals.bridge --mode ld2450 --port COM9`
5. LD6002: `cd app; uv run python -m ruview_vitals.bridge --mode ld6002 --port COM11 --min-interval 0.2`
6. Verify and open:

```powershell
Invoke-RestMethod http://127.0.0.1:3000/api/v1/mmwave | ConvertTo-Json -Depth 6
```
```powershell
Invoke-RestMethod http://127.0.0.1:3000/ui/observatory.html
```

Healthy `/api/v1/mmwave`:

- `sensors` lists `ld2450` (node 1) and `ld6002` (node 9);
- `distance.per_source` keeps both raw ranges; `distance.source` prefers the
  LD6002 inside 40–150 cm, else the LD2450;
- `vitals.source = ld6002` (the LD2450 has no vitals hardware);
- `person_count` / `person_source` come from the **LD2450**, then another
  module, then CSI;
- stale values are kept with `stale: true` instead of vanishing.

WebSocket: `ws://127.0.0.1:3001/ws/sensing` (observatory pre-fills it).

---

## 8. Desktop app (stand-alone)

```powershell
cd app
```
```powershell
uv run python -m ruview_vitals --port COM11 --baud 115200
```
```powershell
uv run python -m ruview_vitals --replay ..\fixtures\com11_still.bin --view ld6002 --speed 8
```
```powershell
uv run python -m ruview_vitals --replay ..\fixtures\com11_still.bin --ruview-replay ..\fixtures\ruview_ld2450_live_20s.bin --view fusion --speed 8
```
Screenshot: set `$env:QT_QPA_PLATFORM = "offscreen"` first, then add
`--capture-at 12 --screenshot demo.png`.

---

## 9. Rebuilding firmware from source (optional)

**C3** (WSL + ESP-IDF 5.5.5; flash from Windows — WSL cannot see COM ports;
replace `/mnt/d/Ruview_v1` with your repo path in WSL form):

```powershell
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py build'
```

**S3 16 MB** — the sources live in `vendor/ruview-src/firmware/esp32-csi-node`
(one-time: `.\setup.ps1`); the helper copies them into the WSL home
(building on `/mnt/*` breaks ESP-IDF's component hash check), builds with
`sdkconfig.defaults.16mb`, and lands the four binaries in the repo:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\build_s3_16mb.ps1
```

---

## 10. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ImportError: cannot import name 'SerialException'` | a stray `serial` module shadows pyserial in the *system* python — always use the app venv (`app\.venv\Scripts\python.exe -m esptool`), never the global python |
| `could not open port COMx` | busy (close miniterm/esptool/app) or unplugged; list ports (section 6.0) |
| serial tool silent | board already booted → add `--reset` |
| `/api/v1/mmwave` empty | no module packet in the last 5 s, or the running server is the **unpatched** build |
| nodes missing in `/api/v1/nodes` | PC not on the same SSID/IP, firewall blocks UDP 5005, or server bound to `127.0.0.1` |
| `sendto ENOMEM` on a board | `192.168.1.30` unreachable — PC not joined/pinned to `Ruview` |
| HR/BR shows `--` | LD6002 not measuring: stand still 0.4–1.5 m for 30–60 s (zero = "not measuring", never faked) |
| one S3 LED dark | wrong LED GPIO for that board revision — provision with `--led-gpio 38` (v1.0) |
| throughput test flakes | `uv run python -m unittest tests.test_efficiency` alone; the 2 MB/s floor is load-sensitive |
| `git apply` fails in setup | upstream moved on; inside `vendor\ruview-src` run `git checkout 3686bc7`, submodules, then re-apply |

## 11. Security / hygiene

- No Wi-Fi passwords or tokens are committed; `%USERPROFILE%\wifi.txt` is the
  only secret holder on a bench machine.
- `vendor/` is git-ignored; `docs/ruview/*.patch` is the reproducible source of
  the server changes.
- The IP scripts change adapter settings and need elevation, but only apply the
  static IP while joined to the configured SSID.

## 12. Credits

- Upstream sensing server, ADR-063 fused mmWave packets, CSI pipeline:
  [ruvnet/RuView](https://github.com/ruvnet/RuView).
- Radars: Hi-Link HLK-LD6002 (60 GHz vitals) and HLK-LD2450 (24 GHz tracking).
