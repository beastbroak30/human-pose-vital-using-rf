# RuView integration runbook (verified 2026-10-27)

Copy-paste commands for the two-sensor bench and the 3× ESP32-S3 CSI nodes.
Everything here was measured on this machine unless marked **UNVERIFIED**.

## 0. Node map (nothing hardcoded in the firmware; all values are NVS keys)

| node_id | hardware | transport | payload | source of truth |
|---|---|---|---|---|
| 1 | ESP32-C3 SuperMini + HLK-LD2450 | USB CDC COM9 **or** Wi-Fi UDP 5005 | `0xC5110002` vitals, `0xC5110003` features, `0xC5110004` fused (`mmwave_type=3` LD2450) | `firmware/c3_ld2450_node` |
| 9 | FTDI + HLK-LD6002 | USB COM11 → host bridge → UDP 5005 | `0xC5110002` vitals, `0xC5110004` fused (`mmwave_type=4` LD6002) | `app/src/ruview_vitals/bridge.py` |
| 4,5,6 | ESP32-S3 16 MB (CSI) | Wi-Fi UDP 5005 | `0xC5110001` CSI (+ edge vitals when Tier 2) | `firmware/esp32-csi-node` |

The server keys everything by `node_id`, so keep the table above stable.
Node ids are set per board (`cfg set node N`, `--node-id N`); no rebuild needed.

## 1. Server

Build (Windows, native Rust; Docker not installed):

```powershell
cd C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2
cargo build --release -p wifi-densepose-sensing-server
```

Run with the published RVF model (loads 7 segments), loopback only:

```powershell
$exe = "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2\target\release\sensing-server.exe"
$env:RUST_LOG = "info"
Start-Process $exe -WorkingDirectory "C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\v2" `
  -ArgumentList "--source","esp32","--udp-port","5005","--http-port","3000","--ws-port","3001",`
                "--udp-bind","127.0.0.1","--model","..\docker\wifi-densepose-v1.rvf" `
  -RedirectStandardOutput "$env:TEMP\opencode\srv_out.log" `
  -RedirectStandardError  "$env:TEMP\opencode\srv_err.log" `
  -WindowStyle Hidden -PassThru | Select-Object -ExpandProperty Id | Set-Content "$env:TEMP\opencode\srv_pid.txt"
```

LAN nodes (S3 over Wi-Fi) need a wider bind **and** an allow rule:

```powershell
# add --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24   (or --udp-insecure-lan)
# then, once, from an elevated shell:
New-NetFirewallRule -DisplayName "RuView UDP 5005" -Direction Inbound -Protocol UDP -LocalPort 5005 -Action Allow
```

Model facts (verified): `--model ..\docker\wifi-densepose-v1.rvf` logs
`Layer A ready: model=wifi-densepose v1.0.0 (7 segments)`. The "Discovered 0
model files" line is just the `data/models` scan; `--model` already loaded.

## 2. USB sensor path (no firmware change)

C3 + LD2450 (opening COM9 resets the C3; counters restart):

```powershell
cd D:\Ruview_v1\app
uv run python -m ruview_vitals.bridge --mode ld2450 --port COM9 --host 127.0.0.1 --udp-port 5005
```

LD6002 (115200 8N1; `--min-interval 0.2` caps the fused rate at 5 Hz):

```powershell
uv run python -m ruview_vitals.bridge --mode ld6002 --port COM11 --host 127.0.0.1 --udp-port 5005 --min-interval 0.2
```

Replay instead of hardware (`--loop` keeps the fixture alive for UI work):

```powershell
uv run python -m ruview_vitals.bridge --mode ld6002 --replay "$env:TEMP\opencode\com11_still.bin" --loop --loop-delay 1
```

Measured: COM9 171 packets / 6 s (12 vitals, 12 fused, 147 features);
COM11 526 frames / 6 s → 29 fused packets, 0 bad checksums.

## 3. C3 Wi-Fi provisioning over the USB command line

The C3 always exposes a text console on USB CDC (`# ` replies). Send commands
at 115200 (any terminal; e.g. `uv run python -m serial.tools.miniterm COM9 115200`):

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
stats
```

Notes (from `firmware/c3_ld2450_node/main/main.c`):
- every `cfg set` replies `(not saved)`; `cfg save` persists to NVS `rv_cfg`;
- `cfg wifi on` needs a reboot to apply;
- `cfg show` prints node/ssid/ip/port/wifi but **never the password**;
- Wi-Fi is off by default, so USB keeps working either way;
- `cfg reset` restores defaults in RAM (not saved).

## 4. ESP32-S3 CSI nodes — flash once, provision per board

Prereqs: ESP-IDF v5.5.5 in WSL (`~/esp/esp-idf`), esptool on Windows, and the
board's COM port visible (WSL cannot see COM without `usbipd attach`).

Build in WSL:

```bash
cd /mnt/d/Ruview_v1/firmware/esp32-csi-node      # or the ruview-src copy
. ~/esp/esp-idf/export.sh
idf.py set-target esp32s3
idf.py build
```

Flash from **Windows** (16 MB layout: 0x0 bootloader, 0x8000 partition table,
0xf000 ota_data, 0x20000 app):

```powershell
esptool --chip esp32s3 -p COMx -b 460800 write_flash 0x0 bootloader.bin 0x8000 partition-table.bin 0xf000 ota_data_initial.bin 0x20000 esp32-csi-node.bin
```

Provision NVS (`csi_cfg`) — one line per board, node 4 / 5 / 6:

```powershell
$env:PYTHONIOENCODING = "utf-8"   # provision.py --help crashes on cp1252 ('→')
uv run python C:\Users\akant\AppData\Local\Temp\opencode\ruview-src\firmware\esp32-csi-node\provision.py `
  --port COMx --chip esp32s3 --ssid "<ssid>" --password-file "$env:USERPROFILE\wifi.txt" `
  --target-ip 192.168.1.39 --target-port 5005 --node-id 4 --tdm-slot 0 --tdm-total 3
# node 5: --node-id 5 --tdm-slot 1 ; node 6: --node-id 6 --tdm-slot 2
```

Read back / verify: `--state`, `--show-secrets`, `--dry-run` are supported.
**Full flag set** is required: reflashing erases the whole `csi_cfg` namespace
(Issue #391), so re-provision after every flash.

## 5. Verification

```powershell
(Invoke-RestMethod http://127.0.0.1:3000/api/v1/nodes) | ConvertTo-Json -Depth 8
```

Expected after the 2026-10-27 server patch:
- node 1: `status active`, `rssi_dbm -100` (our rewrite), `mmwave.sensor "ld2450"`,
  `mmwave.distance_cm` ~1205, `mmwave.targets 1`;
- node 9: `mmwave.sensor "ld6002"`, `mmwave.hr_bpm` live, `mmwave.targets 1`,
  `mmwave.fusion_confidence 100`;
- nodes 4/5/6: `csi_status active`, `csi_fps` ~20 (once flashed).

Debug log proof (run server with `RUST_LOG=debug`):

```powershell
Select-String "$env:TEMP\opencode\srv_out.log" -Pattern "ESP32 vitals from|Edge fused vitals from"
```

WebSocket / UI: `http://127.0.0.1:3000/` (static UI) — the observatory subscribes
to `ws://127.0.0.1:3001/ws/sensing` automatically (same origin, editable field).
`edge_fused_vitals` is broadcast as:

```json
{"type":"edge_fused_vitals","node_id":9,"breathing_rate_bpm":11.0,"heartrate_bpm":110.0,
 "mmwave":{"hr_bpm":110.0,"br_bpm":11.0,"distance_cm":68.9,"targets":1,"confidence":100,"type":4}}
```

### Vitals policy (module first)

- **Primary:** the mmWave module's fused packet (`edge_fused_vitals`) supplies
  HR/BR/presence; the observatory renders it whenever a packet is younger than
  5 s. Zero means "not measuring" and is shown as `--`, never replaced by demo.
- **Secondary:** CSI `sensing_update.vital_signs` is used only when no fresh
  fused packet exists (`vitals_source: "csi"`).
- **Never:** demo/simulated data supplies vitals once the live WS is enabled
  (`vitals_source: "none"` until real data arrives).
- CSI still drives the 3D scene/pose; the module owns vitals.

### Two-module distance aggregate (`GET /api/v1/mmwave`)

The server derives a room-level aggregate from every module that ever sent a
fused packet, independent of CSI and model inference:

```json
{"source":"mmwave","stale":false,
 "vitals":{"hr_bpm":95,"br_bpm":7,"source":"ld6002","node_id":9,"age_ms":52},
 "distance":{"distance_cm":40.2,"source":"ld6002","node_id":9,"age_ms":52,
             "per_source":[{"sensor":"ld2450","distance_cm":91.1},
                           {"sensor":"ld6002","distance_cm":40.2}]},
 "sensors":[{"node_id":1,"sensor":"ld2450","fresh":true,"distance_cm":91.1},
            {"node_id":9,"sensor":"ld6002","fresh":true,"hr_bpm":95,"distance_cm":40.2}],
 "csi_fallback":null}
```

- Priority: fresh modules (`age_ms ≤ 5000`) first; when none is fresh the last
  known values are still returned with `stale:true` and per-sensor `fresh:false`
  — distance never disappears.
- Distance choice: LD6002 wins inside its 40–150 cm chest band; otherwise the
  tracker (LD2450, mm resolution) wins. Both raw values stay in `per_source`.
- `/api/v1/nodes` exposes the same object as `fusion` plus a top-level `sensors`.

Every web UI shows a compact `#rv-module-distance` badge (`ui/services/mmwave-distance.js`,
polls this endpoint every 2 s): index, viz, pose-fusion, observatory.



## 6. When to flash the ESP32-S3

The C3 was already reflashed on 2026-10-27 (app-only, `0x10000`) so it now
reports `mmwave_type=3` (`sensor: ld2450`); NVS `rv_cfg` was preserved.

Do **not** flash the S3 nodes yet. Order of operations:

1. finish the two-sensor USB path (server + bridges + `/api/v1/mmwave` shows
   both `ld2450` and `ld6002` with per-source distances) — done 2026-10-27;
2. decide the host IP reachable from the S3 (`192.168.1.39`, or the Tailscale
   address `100.101.1.50` if the boards are not on the same LAN);
3. bind the server to `0.0.0.0`, add the firewall rule, confirm `nc -u` /
   a throwaway packet from another host reaches 5005;
4. only then flash **one** S3, provision node 4, confirm it appears active;
   repeat for 5 and 6.

C3 reflash recipe (works with WSL build + Windows esptool, NVS preserved):

```powershell
# build (WSL; ESP-IDF 5.5)
wsl bash -lc 'cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && . $HOME/esp/esp-idf/export.sh > /dev/null && idf.py build'
# flash app only from Windows (esptool 5.4)
C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 --baud 460800 write-flash 0x10000 D:\Ruview_v1\firmware\c3_ld2450_node\build\c3_ld2450_node.bin
```

Flashing an S3 erases NVS → always re-provision immediately after each flash
with the full flag set.
