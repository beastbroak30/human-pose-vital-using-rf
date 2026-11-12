# Part 0 — The RuView Project: Complete Dossier

*Everything about the system itself: what it is, every hardware design decision, every protocol byte, every firmware and software structure, every verified number, every bug, and every "why". Parts 1–3 then supply the physics/RF/electronics theory behind these choices.*

**How to read this document:** Part 0 = the project (facts, design, rationale). Part 1 = fundamental physics (atoms → waves). Part 2 = RF engineering & radar theory. Part 3 = electronics, circuits & signal processing. Every formula is rendered in LaTeX ($…$ inline, $$…$$ display).

---

## 0.1 What the system does, end to end

Two mmWave radars plus an ESP32-C3 node feed a Windows Python desktop console (and optionally the upstream RuView sensing server):

```
VITALS PATH
  HLK-LD6002 (60 GHz FMCW, vitals)
    → UART 115200 8N1 (3.3 V TTL)
    → FTDI FT232RL → COM11
    → SerialWorker (QThread) → FrameParser (TinyFrame)
    → StatusModel → dark GUI: heart / breath / distance / status KPIs + 60 s charts

TRACKING PATH
  HLK-LD2450 (24 GHz FMCW, ≤3 targets)
    → UART 256000 8N1 (5 V supply)
    → ESP32-C3 SuperMini (firmware/c3_ld2450_node: parses frames,
      emits only upstream RuView packets)
    → native USB CDC → COM9
    → RuViewWorker → RuViewParser → TrackingModel + IdentityTracker
    → targets / nearest / presence / motion KPIs + fan-aspect RadarView

FUSION PATH (both sources simultaneously)
    → fusion.py 4-state CV Kalman (LD2450 Cartesian fixes
      + LD6002 range-only update)
    → provenance badge: FUSED / RANGE-ONLY / UNASSIGNED / NO VITALS
    → fused radar page

SERVER PATH (added 2026-10-27)
    → app/src/ruview_vitals/bridge.py rewrites/creates 0xC5110002 /
      0xC5110004 packets → UDP :5005 → RuView sensing server (Rust)
    → REST :3000/api/v1/nodes gets a `mmwave` block
    → observatory UI renders edge_fused_vitals over WS :3001/ws/sensing
```

**Two projects share this workspace** (`<repo>`):

1. **RuView (WiFi-DensePose upstream)** — `github.com/ruvnet/RuView`, Rust pipeline, planning/staging only. Working clone pinned at commit `3686bc7` (= `v0.8.16-esp32`). Ports: REST 3000, WS 3001, UDP sink 5005. Docker is **not** installed → native `cargo build --release -p wifi-densepose-sensing-server`; needs `RUVIEW_API_TOKEN` (Docker exits 64 without it) and `--udp-bind 0.0.0.0 --udp-allow <subnet>` to hear real nodes.
2. **RuView Vitals** — the working Python desktop app in `app/`; **current focus**. Python ≥3.14, PySide6-Essentials + pyqtgraph + pyserial + numpy, 132+ tests, PyInstaller exe.

Repo: private origin `https://github.com/beastbroak30/human-pose-vital-using-rf.git`. Top level: `AGENTS.md` (agent memory), `HANDOFF.md`, `app/`, `docs/`, `firmware/`, `tools/`, `.opencode/`, `.gitignore`. No top-level README; `docs/board-options.md` still missing.

---

## 0.2 Hardware bill of materials & design

| # | Part | Role | Interface | Notes |
|---|---|---|---|---|
| 1 | **Hi-Link HLK-LD6002** 60 GHz vitals radar | heart/breath/distance | UART **115200 8N1**, 3.3 V TTL | COM11 via FTDI |
| 2 | **Hi-Link HLK-LD2450** 24 GHz tracking radar | presence / ≤3 targets x,y,speed | UART **256000 8N1**, 5 V supply | ₹622 (Quartz SKU MOD-QC5950) |
| 3 | **ESP32-C3 SuperMini** (black, HW-466AB) | RuView node: LD2450 parser → RuView packets | USB 2.0 FS CDC | COM9 `303A:1001`; ₹235 ea |
| 4 | **FTDI FT232RL** USB–UART | LD6002 host link (3.3 V TTL select) | USB FS | COM11 `0403:6001`; ₹104 |
| 5 | **AMS1117-3.3 module** | dedicated quiet rail for LD6002 | 5 V → 3.3 V | ≥1 A required |
| 6 | **5 V wall charger** | AMS1117 source | USB-A/barrel | bench |
| 7 | USB-C **data** cable | C3↔PC (charge-only cables enumerate nothing) | — | COM9 |
| 8 | USB-A→mini-USB cable | FTDI↔PC | — | COM11 |
| 9 | Host PC, Windows 11 | runs app, flashes C3 | Wi-Fi `192.168.1.39`, SSID `beastbroak30` | — |

Planned (HANDOFF.md): 3× ESP32-S3 16 MB CSI nodes, 1× classic ESP32 spare, MP1584/mini-360 buck (≥1 A @3.3 V, ₹30–60), LD2450 1.25 mm 4-pin cable (₹20–40); order total ≈ ₹1,289 inc-GST.

Nothing else on the bench: no external antenna, no level shifters, no oscilloscope; **all radar wires soldered** (no breadboard) after a week of intermittent-link debugging.

### 0.2.1 HLK-LD6002 — design & wiring principles

- Chip **ADT6101P**, 58–62 GHz FMCW (spec sheet 57–64), 2T2R PCB antenna, Cortex-M3, 1 MB flash; refresh 50 ms; settle ~1 min; **0.4–1.5 m chest range, max 1 person**; beam ±60° H/V; mount at chest height; breath spec 9–48 bpm, heart 60–150 bpm.
- **Power: 3.1–3.5 V (typ 3.3 V), ≤600 mA peak, supply must provide ≥1 A, ripple ≤50 mV.** ❌ Never from a devkit 3V3 pin — current spikes brown the rail and the UART dies mid-frame (sharing the C3's rail caused brown-out resets + truncated frames).
- **Own AMS1117 rail:** 5 V wall charger → AMS1117-3.3 → LD6002 3V3. The FTDI `3V3` pin is only the UART logic reference, **not** the supply.
- **P19 (Boot1, pin 3) soldered directly to GND** → module runs from internal flash (idle run mode). All wires soldered.
- UART **verified 115200 8N1, no flow control** on this unit (vendor protocol doc says 1382400; one doc revision says 115200 — keep baud configurable with fallback). 3.3 V TTL, **not 5 V tolerant**.
- Wiring to FTDI: TX→RXD, RX→TXD, GND→GND, 3V3→3V3 (reference).
- Behaviour: one person; **breath needs 30–60 s of stillness** (reads 0 before locking — not a fault); heart locks in seconds; empty room = all-zero payloads; live 28.7 cm is below the 0.4 m spec → treat sub-40 cm as "too close".

### 0.2.2 HLK-LD2450 — design & wiring principles

- 24–24.25 GHz ISM FMCW, 250 MHz sweep (⇒ theoretical range resolution ≈ 0.6 m), up to **3 targets**, detection range **6 m max** (reseller 8 m = beyond spec), FOV **±60° azimuth / ±35° pitch**, wall mount 1.5–2 m; weak at static targets (community), strong at motion.
- **UART 256000 8N1**, no flow control; nominal 10 fps, **measured ~11 fps** (10.8–11.3) → ~330 B/s; host-side packet cadence measured 14.9 fps (2026-10-27).
- **Power 5 V, >200 mA bursts (120 mA avg)** — powered from the C3 **VBUS 5 V** pad, common ground; **never from 3V3** (boots but RF misbehaves). Upright install, no metal within ~10 cm of radome.
- Wiring: radar 5V→VBUS, GND→GND, **radar TX→GPIO1 (UART1 RX)**, **radar RX→GPIO0 (UART1 TX)** (config mode only). GPIO2/8/9 are strapping pins, deliberately left free; GPIO8 = onboard blue LED.

### 0.2.3 ESP32-C3 SuperMini — design notes

- `USB\VID_303A&PID_1001`, **MAC `38:44:BE:46:6D:28`**, 4 MB XMC flash, chip rev v0.4, **native USB-Serial/JTAG (no bridge chip)**; runs `firmware/c3_ld2450_node`.
- USB CDC baud is irrelevant (not a UART); host may open at any rate.
- **DTR/RTS gotcha: opening the port asserts DTR/RTS and resets the C3** — firmware counters restart (why every live capture's stats restart).
- Flash from **Windows esptool** (WSL can't see COM9 without `usbipd attach`, and usbipd is flaky). LED: single blue **GPIO8, active-low**.

### 0.2.4 FTDI FT232RL & port map

- `FTDIBUS\VID_0403+PID_6001+A50285BIA` → **COM11**; 3.3 V TTL selected; 115200 8N1, no flow control.
- **Never open COM11 while another process streams it** — the second open steals bytes and looks like a checksum storm.
- **Stale COM10**: registry entry for an absent FTDI-passthrough C3 (MAC `8C:FD:49:54:F8:50`) — ignore; always check VID/PID before opening. `Win32_SerialPort` sometimes omits ports → trust pyserial `list_ports()`.
- **CP210x adapters fail silently at 1382400** (looks like "no radar") — use FTDI-class adapters for the vendor GUI.

| Port | Device | VID:PID | Use |
|---|---|---|---|
| COM9 | C3 SuperMini RuView node | `303A:1001` | LD2450 tracking page |
| COM11 | FTDI FT232RL (LD6002) | `0403:6001` | vitals page |
| COM10 | stale, device absent | — | ignore |

`Source = Auto` picks RuView when port VID is `0x303A`, else LD6002 (`main_window.py:109,1146-1159`).

### 0.2.5 Power distribution & bench topology

```
5 V wall charger → AMS1117-3.3 module → LD6002 (3V3, GND)
                                   └────→ FTDI 3V3 reference
PC USB-C → ESP32-C3 SuperMini → VBUS 5 V → LD2450 (5V, GND)
                                └─ GPIO1/GPIO0 ↔ LD2450 TX/RX
```

**Design rules learned the hard way:**
1. LD6002 gets its **own** regulator — sharing the C3's 3V3 caused brown-outs/truncated frames.
2. LD2450 runs from 5 V (the C3's onboard 3V3 LDO can't supply its peaks).
3. Solid common ground, soldered joints (breadboards caused a week of intermittent links).
4. Never hot-plug the radar UART while the host streams (parser resyncs, but first frames are garbage).

---

## 0.3 Protocols — field by field

### 0.3.1 LD6002 TinyFrame (verified on hardware)

Frame layout (`protocol.py:6-103`, `docs/ld6002-notes.md`):

```
SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK | payload[LEN] | PCK
```

- `HCK` = `~XOR` of the **first 7 header bytes** (`0xFF ^ xor(hdr)`); `PCK` = `~XOR(payload)`; for `LEN == 0`, PCK = `0xFF`.
- **Header fields big-endian; every payload scalar little-endian (floats and distance included).** `struct.unpack_from(">HHH", …)` for ID/LEN/TYPE (`protocol.py:373`).
- Constants: `HEADER_SIZE=8`, `MIN_FRAME_SIZE=9`, `MAX_PAYLOAD=512`, `MAX_BUFFER=64 KiB`.

Message types (all observed live):

| TYPE | LEN | Payload / meaning | Decoder |
|---|---|---|---|
| `0x0A38` | 1 | u8 status: **0 empty, 1 person, 2 measuring** | `decode_status` |
| `0x0A18` | 2 | u16 **LE** state; `01 00` = person present | `decode_state` |
| `0x0F09` | 2 | u16 **LE** signal quality/validity (`01 00`) | `decode_quality` |
| `0x0A16` | 8 | u32 LE flag + **f32 LE distance (cm)** | `decode_distance` |
| `0x0A15` | 4 | f32 LE **heart bpm** | `decode_heart_rate` |
| `0x0A14` | 4 | f32 LE **breath rpm** | `decode_breath_rate` |
| `0x0A17` | 8 | 2× f32 LE phase pair | `decode_phase_pair` |
| `0x0A04` | **20** | u32 + 2× f32 LE + **i32 (seen −1, −3)** + u32 — *not 16* | `decode_person_block` (`<IffiI`) |
| `0x0A13` | **12** | 3× f32 LE | `decode_phase_block` (`<3f`) |
| `0x0100` | var | ASCII text (`"heart rate = 87.000000 "`, `"invalid = N"`) | `decode_text` |

- All decoders return `None` on wrong length (never raise); `decode_frame` dispatches.
- **Zero = not-measuring invariant:** `distance == 0 ⟺ flag == 0`, verified across every capture; `StatusModel.ingest` refuses heart ≤0, breath ≤0, and flag==0/distance≤0 (`model.py:288-304`) so charts show **gaps instead of false drops**.
- Status labels `{0:"Empty", 1:"Person", 2:"Measuring"}`.
- **Baud story (the multi-day saga):** vendor doc default **1382400**, this unit runs **115200**. Listening at 1382400 on a 115200 stream = **12× oversampling** → each low bit becomes a run of framing-error zeros → pure **`0x00` flood** (fixture `com11_capture.bin`: 32 098 zero bytes, 0 frames). Probe order is `115200` then `1382400`; accept only ≥20 checksum-valid frames in 2 s (`detect.py:36-39`) — a wrong baud cannot fake that.
- Parser recovery: on any framing failure advance **one byte** and retry; counters `frames_ok / bad_hck / bad_pck / bad_len / dropped_bytes`; performance tricks: unrolled header XOR, `_xor_bytes` big-int lane fold, cursor compaction (amortised O(1)).

### 0.3.2 RuView packets (all little-endian, magic-driven resync, 64 KiB bounded buffer)

| Magic | Size | struct | Packet |
|---|---|---|---|
| `0xC5110002` | 32 B | `<IBBHIbB2xffII` | `VitalsPacket` (ADR-039) |
| `0xC5110003` | 48 B | `<IBBHq` + `<8f` | `FeaturePacket` (ADR-069) |
| `0xC5110004` | 48 B | `<IBBHIbBBBffIfffBBHI` | `FusedPacket` (ADR-063 + mmWave) |

Field semantics:

- **vitals:** 0 magic u32, 4 node u8, 5 flags u8, 6 breathing u16 (**BPM×100**), 8 heart u32 (**BPM×10000**), 12 rssi i8 (plausible ≤ −10 dBm; 0/−1/−2 = sentinel), 13 n_persons u8 (≤4, must be 0 when presence clear), 16 motion_energy f32 (**upstream: 0..1 phase-variance metric**), 20 presence_score f32 (0..1), 24 timestamp_ms u32. Python scaling: `breath/100.0`, `heart/10000.0`.
- **fused:** same 0–27 prefix + byte 14 `mmwave_type`, 15 `fusion_confidence` (0..100), 28 mmwave_hr f32, 32 mmwave_br f32, 36 mmwave_distance f32 **cm**, 40 mmwave_targets u8, 41 mmwave_confidence u8. Server presence gate accepts flags bit0 **or** bit3 (`(flags & 0x09)`).
- **features:** 0 magic, 4 node, 6 seq u16, 8 timestamp_us i64, 16–47 `features[8]` f32. **Our layout:** f0..f5 = x1,y1,x2,y2,x3,y3 **mm**, f6 = target count, f7 = mean |speed| **cm/s** — layout matches upstream, semantics do NOT (upstream expects normalized 0..1 ADR-069 vector; server has **no parser** for `0003` and drops it silently — integration risk S2).
- Flags: `PRESENCE 0x01, FALL 0x02, MOTION 0x04, MMWAVE 0x08`.
- **mmwave_type:** upstream enum `0=none, 1=MR60BHA2, 2=LD2410, 99=mock` — no LD2450 member originally. Firmware source now defines `RV_MMWAVE_TYPE_LD2450=3` / `LD6002=4` and the upstream patch adds `MMWAVE_TYPE_LD2450=3`, `MMWAVE_TYPE_LD6002=4`; **the flashed board still reports type 2 until reflashed**.

### 0.3.3 LD2450 sensor frame (30 bytes)

```
AA FF 03 00 | target1(8B) | target2(8B) | target3(8B) | 55 CC
```

Per-target record, all little-endian:

| Bytes | Field | Unit | Decode rule |
|---|---|---|---|
| 0-1 | x | mm | **sign-magnitude:** bit15 set → `raw − 0x8000` (positive); bit15 clear → `−raw` |
| 2-3 | y | mm | **offset:** `raw − 0x8000` (always positive forward) |
| 4-5 | speed | cm/s | sign-magnitude like x |
| 6-7 | resolution | mm | fixed distance-gate size (320/360 mm seen) — ignore for position |

- **Sign is a flag, not two's complement** — plain `int16` gives wrong coordinates. Official examples: `0x0110`→−272, `0x8ABE`→+2750, `0x8352`→850, `0x8011`→+17, `0x0011`→−17.
- All-zero slot = no target; an all-zero frame is a valid "nobody" frame and must still be published.
- Worked example: `AA FF 03 00 | 0E 03 B1 86 10 00 40 01 | 00×16 | 55 CC` → x = −782 mm, y = 1713 mm, speed = −16 cm/s, res = 320 mm.
- Coordinate frame: origin at antenna, x lateral ±5.5 m, y forward 0–8 m (spec gate 6 m), speed + = approaching. Display bearing = `atan2(x, y)` = **positive right** (ESPHome uses `atan2(-x, y)` = positive left; protocol defines no angle).
- Frame parser: 7-state byte machine (hunt AA → FF → 03 → 00 → 24B payload → 55 → CC), resync on footer mismatch, counters `frames_ok/bad/resyncs/bytes_in`.
- 14/22-byte frames exist only in the Flipper implementation — **not official v1.03**, not supported (P1 risk).
- Config commands (`FD FC FB FA … 04 03 02 01`, modes `0x0080/0x0090/0x0091`) = vendor tool only, unused by our firmware.

---

## 0.4 Firmware — `firmware/c3_ld2450_node` (ESP-IDF 5.5.5, esp32c3)

### 0.4.1 Architecture (async by design)

```
UART1 ISR → ring(4096) + event queue(32)
   → `ld_uart` task (parser, prio 12, 4 KiB stack)
   → frame queue(16)
   → `rv_pub` task (encode + USB/UDP, prio 9, 4 KiB)
   → `rv_cmd` task (text console, prio 3)
   → `rv_led` task (prio 4, 2 KiB)
```

Publisher never blocks on UART; UART task never touches USB → a slow host cannot stall capture. WDT registered on uart + publisher tasks; `UART_FIFO_OVF`/`UART_BUFFER_FULL` sets overflow flag + 5 s error LED; USB TX timeout 20 ms; `NO_DATA_MS=2000`. **Why async:** UART RX FIFO/ring overflow at 256 kbaud is the failure mode (same lesson as the LD6002's 128-byte FIFO trap at 1382400).

### 0.4.2 Packets emitted (only upstream RuView magics — user directive, no bespoke format)

- **features `0xC5110003` every radar frame** (~11–15 Hz): x1,y1..x3,y3 mm floats, f6 = n targets, f7 = mean |speed| cm/s.
- **vitals `0xC5110002` + fused `0xC5110004` every 1000 ms** → ~112 B/s total.
- `rv_summarize` — one pass: n_targets, flags (presence if n>0; **motion if |speed| ≥ 5 cm/s**), mean |speed|, nearest cm (one sqrt/frame).
- vitals: heart/breath **0** (sensor can't measure them), `motion_energy` = mean |speed| (cm/s — semantic mismatch S1 vs upstream 0..1), `presence_score` = n/3.
- fused: `mmwave_type` (3 in source; flashed build still sends 2), confidence 100 if n>0, `mmwave_distance` = nearest Euclidean cm, `mmwave_hr/br` = 0.

### 0.4.3 LED codes (single blue GPIO8, active-low)

| Pattern | Meaning |
|---|---|
| 3 × 140 ms flashes + 700 ms gap | boot |
| 400/400 ms (1 Hz) | no data |
| 40 ms per 2 s | idle |
| double-blink {50,150,50,750} | 1 target |
| triple-blink {50,120,50,120,50,530} | 2–3 targets |
| 100/100 ms for 5 s | error (overflow) |

### 0.4.4 Command console, NVS, Wi-Fi

- Newline ASCII over USB CDC, every reply prefixed `# `: `help | stats | cfg show | cfg set ssid/pass/ip/port/node | cfg wifi on|off | cfg save | cfg reset | reboot`. `cfg show` never prints the password.
- NVS namespace **`csi_cfg`** (same keys as upstream esp32-csi-node): `ssid`, `password`, `target_ip`, `target_port`, `node_id`, `wifi_en`. Defaults: node 1, `192.168.1.39:5005`, **Wi-Fi off**.
- Optional STA + `rv_udp_send()` of every packet to `target_ip:target_port` (default 5005). Off by default; USB keeps working either way.
- Kconfig: console forced to **UART0 (GPIO20/21)** so native USB CDC carries *only* binary packets + `#` replies; `FREERTOS_HZ=1000`; single-app-large partition (1.5 MB); 4 MB flash; log WARN; UART TX=GPIO0/RX=GPIO1.

### 0.4.5 Build & flash (verified commands)

```powershell
# build (WSL Ubuntu-24.04, ESP-IDF 5.5.5)
wsl -d Ubuntu-24.04 bash -lc "source ~/esp/esp-idf/export.sh && cd <repo-wsl>/firmware/c3_ld2450_node && idf.py build"
# flash from WINDOWS (WSL cannot see COM9 without usbipd)
C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 -b 460800 --before default-reset --after hard-reset write-flash --flash-mode dio --flash-freq 80m --flash-size 4MB `
  0x0 build\bootloader\bootloader.bin 0x8000 build\partition_table\partition-table.bin 0x10000 build\c3_ld2450_node.bin
```

Gotchas: `sdkconfig.defaults` is read only when `sdkconfig` is absent; opening COM9 resets the C3.

**Verified live:** 8 s run: features 11 fps, vitals+fused 1 Hz, **0 resync / 0 bad / 0 dropped / 0 USB drops**. 2026-10-27: 16 438 B / 20.1 s → 350 packets (300 features @ 14.9 fps + 25 vitals + 25 fused), 0 partial frames, 1205 mm → (0.11, 0.25) m.

### 0.4.6 Other firmware in the tree

- **`c3_uart_bridge`** — legacy USB-CDC ↔ UART1 @ 256000 pass-through (vendor LD2450 tool as dongle).
- **`c3_uart_bridge_ld6002`** — "FTDI-emulation" build @ **115200** (`RADAR_BAUD 115200 /* VERIFIED */`) for the vendor `RadarGui.exe`; console on UART0, log NONE; restates P19→GND + external ≥1 A 3.3 V rail.
- **`c3_ld6002_arduino`** — 4 sketches (`Serial1` RX=GPIO1/TX=GPIO0 @115200): `LD6002_FTDI`, `LD6002_LIB`, `LD6002_LOOP`, `LD6002_SCAN`. Arduino toolchain: WSL `~/bin/arduino-cli` v1.5.1, core `esp32:esp32 3.3.11`, FQBN `esp32:esp32:esp32c3:CDCOnBoot=cdc`.
- **Why USB CDC on the node:** frees UART0/UART1 for the radar; native USB-Serial/JTAG needs no bridge chip; CDC baud is meaningless so the host can open at any rate while the radar runs 256000 internally.

---

## 0.5 Python app architecture (`app/src/ruview_vitals/`)

Layout: src-layout uv package (`pyproject.toml`), deps `numpy≥2.5.4, pyqtgraph≥0.14.0, pyserial≥3.5, pyside6-essentials≥6.12.0`, dev `pyinstaller≥6.22.3`, `requires-python ≥3.14`, build-backend `uv_build`.

| Module | Lines | Responsibility |
|---|---|---|
| `protocol.py` ("frozen") | 566 | Pure-stdlib TinyFrame: `Frame` (frozen slots dataclass), `FrameParser` streaming state machine (chunk-agnostic, 1-byte resync, 64 KiB cap, counters), all `decode_*`, `decode_frame` dispatch. Single source of truth. |
| `serial_worker.py` | 447 | Qt-free contract + QThread sources: `StreamSource` base (parser/counters/signals `frames/error/stats/opened`, `request_stop/shutdown(3000 ms)`), `SerialWorker` (opens port **inside** the thread, 8N1, 4096-byte reads, timeout 0.1), `BaudProbeThread`, `RuViewWorker`; `FrameBatch`/`RuViewBatch`/`WorkerStats`; stats rate-limited 0.1 s. |
| `detect.py` | 189 | `list_ports()` via pyserial (never raises), vendor tags (FTDI/CP210x/CH340/…), `probe_baud((115200,1382400))`: ≥20 valid frames in 2 s, closes port on every exit path. |
| `model.py` | 671 | Stdlib only. Two clocks: `ts` = stream time (chart x-axis), `wall` = reception monotonic (staleness). `RollingSeries` (60 s, deque 8192, NaN gap >2 s, arrays cache), `StatusModel` (zero-filtering), `valid_target()` gate, `IdentityTracker` (greedy NN, 0.6 m gate, 0.5 s coast, 6-track cap), `TrackingModel` (tracks/rejected/fps/age, `TRACK_STALE_S=0.5`). |
| `ruview_proto.py` | 345 | Stdlib parser for magics `0xC5110002/0003/0004`, `VitalsPacket`/`FusedPacket`/`FeaturePacket`, magic-driven resync, `looks_like_ruview()`. |
| `replay.py` | 271 | Pacing model (GROUP_BYTES=160 per 0.1 s; `speed` scales wall clock only), `ReplayWorker`/`RuViewReplayWorker` (windowed rates), `detect_stream_format()` (reads first 64 KB, checks magics), `make_replay_worker()`. |
| `fusion.py` | 577 | Numpy-only 4-state CV Kalman (see section 0.6). |
| `bridge.py` | 467 | Host UDP bridge for the sensing server (see section 0.7). |
| `ui/theme.py` | 423 | IBM Carbon g100 dark palette, series colours heart `#ff4060` / breath `#3ddbd9` / distance `#ffb020`, per-LinkState accents, QSS, **`ensure_fonts()`** — offscreen Qt on Windows starts with an *empty* font database (tofu glyphs) → registers `segoeui.ttf`/`consola.ttf` explicitly. |
| `ui/widgets.py` | 989 | `KpiTile`, `StatePill`, `ChartPanel` (relative-time axis, `auto_y`, downsampling, clip-to-view, span auto-narrow), `RadarView` (fan-aspect, `RANGE_CHOICES_M=(2,4,6,8)`, FOV ±60°, rings/spokes/FOV shading/spec arc, trails keyed by track id with per-age dimming, colours `id % 3`). |
| `ui/main_window.py` | 2197 | Connection bar (port refresh 2500 ms, baud choices, Source-kind Auto/LD6002/RuView), LinkState machine, per-kind registries + generation tokens, view modes, diagnostics pane, QSettings, capture readiness. |
| `app.py` | 114 | CLI entry. |

### 0.5.1 Key mechanisms

- **Two-clock model:** `ts` = stream time (chart x-axis; replay reconstructs original timeline), `wall` = monotonic reception time (staleness).
- **Generation tokens (`_source_gen[kind]`):** every `_attach_source` bumps a per-kind counter; every signal handler bails when the captured generation no longer matches — stale/queued signals from dying workers are ignored. `finished` additionally keyed on worker identity. **Disconnect semantics:** `_user_stopped = True` is raised **before** stopping anything, so queued batches/errors/finished from the dying worker are treated as a user stop instead of resurrecting the link (the old "Disconnect reconnects itself" bug).
- **LinkState:** `DISCONNECTED → SCANNING → CONNECTING → PROBING_BAUD → STREAMING → DEGRADED → RECONNECTING` (+ `REPLAY`); severity-ordered aggregation (pill shows worst per-source state); backoff `BACKOFF_S=(0.5,1.0,2.0,4.0,5.0)`; `NO_DATA_TIMEOUT_S=5` → DEGRADED; replay never retried; `RATE_IDLE_S=0.6` shows last nonzero rate with an idle marker instead of a false 0.0 kB/s; single 100 ms GUI redraw timer.
- **View exclusivity:** LD6002 / LD2450 / Fusion pages, Ctrl+1/2/3, sticky via QSettings (`("RuView","RuViewVitals")`); per-kind worker/registry/model so switching views never tears down a stream; auto page-switch on connect only when the view is unpinned (`_view_pinned`).
- **Fusion connect:** auto-picks LD6002 port by tag `{FTDI,CP210x,CH340}` and RuView port by `RUVIEW_VID=0x303A`; refuses a port already owned by the other kind; either side may be missing.
- **`RADAR_PORT_TAGS` whitelist:** Bluetooth/virtual ports listed but **never auto-selected** (agent once picked a Bluetooth COM port; probing just timed out).
- **Capture readiness:** vitals needs heart>0, distance>0 and ≥15 s of stream — **breath excluded** (may legitimately be 0); tracking needs ≥5 samples + target + 5 s; fusion tolerates one missing side after 5 s, waits up to 2 s for `FUSED` provenance. Screenshot flow always defers `grab()` 300 ms so pyqtgraph repaints first.
- **CLI:** `--port --baud --replay --ruview-port --ruview-replay --view {ld6002,ld2450,fusion} --speed --screenshot --capture-at --capture-timeout --range (2–8)`; `WINDOW_SIZE=(1280,800)`; guard: `--port == --ruview-port` rejected (exit 2).
- **Packaging (`ruview_vitals.spec`):** onefile, windowed, icon `assets/ruview.ico`, hidden import `serial.tools.list_ports_windows`, excludes tkinter/pytest/QtWebEngine/QtQml/QtQuick/Qt3D/QtMultimedia/QtPdf, no UPX → `dist/RuViewVitals.exe` (53.8 MB). Build: `uv run pyinstaller --noconfirm --clean ruview_vitals.spec`.
- **Why PySide6-Essentials over full pyside6:** full pulls 125 MB WebEngine + 38 MB Addons for nothing; Essentials (78 MB) covers QtWidgets + pyqtgraph.
- **Model is Qt-free:** unit-testable without a display; only the GUI thread mutates it (workers hand over parsed batches), so no locking.
- **Chart ranges:** heart 40–180 bpm, breath 0–40 rpm, distance **0–150 cm** (was 0–300 — wasted 85 % of the plot); tracking nearest starts 0–200 cm, `auto_y` grows in 50 cm steps; window 60 s; x-axis seconds relative to newest sample.

### 0.5.2 Fusion engine (`fusion.py`)

- 4-state CV Kalman `[x, y, vx, vy]`.
- **LD2450 fixes:** range-dependent noise `sigma_radial = 0.15 m`, `sigma_cross = 0.08·range + 0.10 m`, rotated into x/y per detection.
- **LD6002 range-only update:** `h = sqrt(x²+y²)`, `sigma_range = 0.25 m`.
- Association: greedy nearest neighbour over Mahalanobis `χ²₂ 95 % = 5.991` **plus** 0.7 m Euclidean gate; process noise `SIGMA_A = 0.5 m/s²`; dt clamped 0.02–0.2 s; **M-of-N confirm 3/5**; `COAST_FLAG_S = 0.5` (one freshness number drives coast flag + provenance + UI dimming); `DELETE_S = 1.0`; `MAX_TRACKS = 3`.
- Vitals association only when status == 2 (Measuring), distance > 0, track range 0.3–1.8 m, bearing within ±60°, `|r − dist| ≤ max(0.5, 3σ)`; exactly one plausible track → range update.
- **Provenance:** `FUSED` (assigned track fix younger than 0.5 s), `RANGE-ONLY`, `UNASSIGNED` (none/many plausible), `NO VITALS` (invalid vitals). Recomputed inside `snapshot()`; `_expire()` runs from **both ingest paths and `snapshot()`** so a stopped radar cannot leave phantom tracks or a stale `FUSED` badge.
- Public methods take explicit monotonic time (deterministic tests).

### 0.5.3 Host bridge (`bridge.py`)

Stdlib + pyserial, no Qt. Node ids: LD2450 = 8, LD6002 = 9. Fixes upstream semantic mismatches host-side (no reflash needed):

- **S1:** `normalize_motion` maps cm/s → 0..1 (`/100`, saturating).
- **S3:** `plausible_rssi` (≤ −10 else −100).
- Clamps: hr ≤ 300, br ≤ 120, dist ≤ 2000 cm; `rewrite_fused` can retype `mmwave_type`.
- `LD6002State.feed/to_fused` converts TinyFrame state into an ADR-063 packet (heart/breath only when status == Measuring, presence flag when present).
- Drops `0xC5110003` by default (`--keep-features` opt-in) — upstream has no parser for it.
- CLI: `--mode ld2450|ld6002 --port --baud --host --udp-port --node --mmwave-type --min-interval 0.2 --duration --replay --loop --dry-run`.

---

## 0.6 Verified numbers (live hardware — not theoretical)

**LD6002 live (2026-10-24, COM11 @115200, 1550 frames):**
- **1702 B/s (1.7 kB/s), 102.6 frames/s, 0 bad checksums, 0 dropped bytes**
- heart **71 bpm**, breath **11–21 rpm**, distance **28.7 cm**, status `Measuring`
- Across all captures: heart **78–127 bpm**, breath **1–22 rpm**, distance **40–92 cm**, ~10 valid frames per 100 ms message group, ~102 frames/s.
- Empty-room fixture `com11_capture.bin` = 32 098 zero bytes, **0 frames** (the wrong-baud negative case).

**LD2450 live:**
- Sensor ~**11 fps** (10.8–11.3 over 4.3 s) → ~330 B/s.
- Node 8 s probe: **0 resync / 0 bad / 0 dropped / 0 USB drops**, target (226, 329) mm → 39.9 cm, fused distance 38.8 cm, n=1, presence+motion.
- 2026-10-27 sanity: **16 438 B / 20.1 s → 350 packets = 300 features @14.9 fps + 25 vitals + 25 fused, 0 partial frames**, 1205 mm → (0.11, 0.25) m. Packet payload rate ≈112 B/s.

**Bridge measured (runbook):** COM9 171 packets/6 s (12 vitals, 12 fused, 147 features); COM11 526 frames/6 s → 29 fused packets, 0 bad checksums.

**Server live proof (2026-10-27):** node 1 `mmwave.sensor="ld2410"`, `distance_cm≈34`, `targets=1` (firmware still sends type 2); node 9 `mmwave.sensor="ld6002"`, `hr=111`, `distance≈115 cm`, `targets=1`, `fusion_confidence=100`.

**Parser throughput:** **376 k frames/s** whole-file, **488 k frames/s** at 4 KiB chunks (1.3–1.6× after optimisation) ≈ **4000× the real stream** — never the bottleneck; 1-byte feeds are call-overhead bound, not parser bound. Efficiency test floors: `MIN_FRAMES_PER_S=150_000`, `MIN_MB_PER_S=2.0`.

**Test counts (2026-10-27 disk scan; AGENTS says 132, disk has grown):**

| File | Tests | Note |
|---|---|---|
| `test_protocol.py` | 29 | fixtures `com11_{115200,person,still,breath,dbg}.bin` + all-zero negative case |
| `test_ruview_proto.py` | 18–24 | includes live-capture asserts (sizes, resync, ≥10 Hz) |
| `test_tracking.py` | 8 | TrackingModel + replay detection |
| `test_identity.py` | 20 | validity gate / model gating / tracker / states |
| `test_fusion.py` | 16 | convergence / gating / provenance freshness / lifecycle |
| `test_ui_smoke.py` | 27 | offscreen real-window replay, 8 s budget, both fixtures |
| `test_efficiency.py` | 8 | throughput floors, no-fake-measurements, arrays cache |
| `test_bridge.py` | 13 | packet rewrites, LD6002→fused, stats |

**Chart/UI ranges:** heart 40–180 bpm, breath 0–40 rpm, distance 0–150 cm; tracking nearest 0–200 cm auto-grow; radar ranges 2/4/6/8 m (default 6 = spec, 8 labelled "beyond spec"); distance KPI in cm, one decimal.

**Artifacts:**
- `app/screenshot_live.png`, `screenshot_demo.png` (LD6002), `screenshot_tracking.png` (fixture), `screenshot_fusion.png` (FUSED), `screenshot_tracking_live.png` (COM9), `exe_tracking_check.png`.
- `dist/RuViewVitals.exe` — **56,446,923 B (53.8 MB)** onefile/windowed.
- `docs/observatory_live.png`, `docs/observatory_vitals_mmwave.png`.
- Fixtures (`<repo>\fixtures\`, kept as parser fixtures): `com11_{115200,person,still,breath,dbg,capture,zero}.bin`, `ruview_ld2450_6s.bin` (3792 B), `ruview_ld2450_24s.bin` (4 loops — keeps the LD2450 side alive while the LD6002 fixture reaches its Measuring window at ~10–23 s); helpers `comcapture.ps1`, `capture_com9.py`, `tools/ld2450/rv_stream_probe.py`.

**Screenshot technique:** `QT_QPA_PLATFORM=offscreen` + `--capture-at <stream-seconds>` delays *arming* the readiness poll so the shot lands on a chosen moment (LD6002 `Measuring` at 10–23 s); `--capture-timeout 20` bounds the wait; measured ~4–5 s per fixture at `--speed 4–8` (was 257 s when readiness demanded breath, which a still capture never has).

---

## 0.7 Debug history — every bug and how it was found/fixed

1. **1382400 oversampling zero-flood** — the multi-day "radar is silent" saga: 115200 read at 1382400 (12× oversampling) → pure `0x00` flood. Fix: verify 115200 8N1; probe 115200 first; accept only on ≥20 checksum-valid frames in 2 s.
2. **Vendor `RadarGui.exe` crashes** (wxWidgets unhandled exception) even with charts disabled — it expects point-cloud data the vitals-only module never sends → abandoned; our app replaced it.
3. **CP210x adapters fail silently at 1382400** — looks like "no radar"; FTDI-class required for vendor validation.
4. **usbipd/WSL flakiness** — `vhci_hcd` disconnects, URB −104; uploads squeak through but streaming reads die → **flash from Windows esptool, read on Windows**.
5. **Power brown-outs** — sharing the C3's 3V3 with the LD6002 caused brown-out resets + truncated frames → dedicated AMS1117 ≥1 A rail; LD2450 from VBUS 5 V.
6. **Intermittent links** — breadboard wiring week → all radar wires soldered, common ground mandatory.
7. **Frozen exe `--port` caveat** (user deprioritised): exe replays fixtures fine but `--port COM11` reported "port not found"; one launch left a stale process. Suspects: `serial.tools.list_ports_windows` hidden import timing vs first port refresh. Supported runtime = `uv run python -m ruview_vitals`.
8. **"Disconnect reconnects itself"** — queued signals from the dying worker resurrected the link. Fix: `_user_stopped` raised before anything stops **and** per-kind generation tokens so every handler ignores stale-generation signals.
9. **Port auto-select Bluetooth bug** — auto-pick chose a Bluetooth/virtual COM port; probing timed out. Fix: `RADAR_PORT_TAGS` whitelist (FTDI/CP210x/CH340/Espressif/USB) — virtual ports listed but never auto-selected.
10. **Offscreen tofu fonts** — Qt `offscreen` plugin on Windows starts with an empty font database → `theme.ensure_fonts()` registers `segoeui.ttf`/`consola.ttf`/`seguisb.ttf`.
11. **Capture `IndexError`** — readiness tick indexed `samples[2]` (breath excluded) → raised every tick, stalled captures. Fixed + documented.
12. **Replay stats always 0.0 kB/s** — `RuViewReplayWorker` published no windowed rates; status bar contradicted the live header. Fixed with windowed rates.
13. **Charts showing fake zero dips** — 0 bpm/0 rpm/no-target pushed as samples caused false drops. Fix: zero filtering + NaN gaps (>2 s break the line instead of bridging).
14. **Negative-y phantom / ±31986 mm junk** — mid-frame LD2450 `y_raw < 0x8000` decodes to −31986 and passed the all-zero-only activity test. Fix: `valid_target()` physical gate (P0).
15. **Frozen numbers during blackout** — tracking tiles stayed fresh-looking at 11 fps. Fix: `TRACK_STALE_S=0.5` (vitals stay 3 s) → dims map, shows `no target`.
16. **Stale `FUSED` badge / phantom targets** — provenance latched at ingest; tracks expired only on ingest. Fix: recompute + expire inside `snapshot()`.
17. **Coordinate-unit scare** — "10× wrong" reading of wire values; investigation proved no bug: wire is mm + cm/s, consistent everywhere.
18. **Upstream semantic mismatches (documented live):** S1 `motion_energy` cm/s vs required 0..1; S2 `0xC5110003` carries coordinates vs normalized ADR-069 vector (server drops silently); S3 RSSI=0 vs ≤−10 gate; S4 `mmwave_type` had no LD2450 member. All addressed host-side by `bridge.py`; firmware source switched to types 3/4 (board needs reflash to report 3).
19. **Old `ld6002_view.py` stale endianness docstring** — reads u16 BE and reports 256 for `01 00`; the verified rule is LE. Reference only, never import (vendor `tinyFrame.py` also locked up after a frame and dropped LEN=0).
20. **Tooling noise** — `uv` progress on stderr surfaces as PowerShell `NativeCommandError`; `Win32_SerialPort` omits real ports (trust pyserial); `provision.py --help` crashes on cp1252 without `PYTHONUTF8=1`; `assertIn(float("nan"), xs)` always fails (NaN ≠ NaN).
21. **4 working-tree files "modified" with zero content diff** — LF→CRLF line endings only.

---

## 0.8 Decisions & rationale (every notable "why")

- **Own AMS1117 ≥1 A rail for LD6002** — 3V3 current spikes brown the rail; ripple spec ≤50 mV. **VBUS 5 V for LD2450** — >200 mA bursts.
- **P19→GND** — Boot1 low at power-on = run from internal flash.
- **Soldered wiring + common ground** — breadboards caused a week of intermittent links.
- **115200 with 1382400 fallback + probe** — vendor doc conflict; a wrong baud cannot fake 20 checksum-valid frames.
- **Zero filtering / gaps not dips** — `distance==0 ⟺ flag==0`; pushing zeros draws false drops.
- **Tracking staleness 0.5 s vs vitals 3 s** — at 11–15 packets/s, half a second of silence is a blackout; vitals legitimately pauses for seconds.
- **No Kalman on the tracking page** — `IdentityTracker` is intentionally greedy-NN (0.6 m gate, 0.5 s coast, 6-track cap) so dots keep stable ids; the CV Kalman stays fusion-only (user directive, 2026-10-27).
- **Generation tokens + `_user_stopped`** — deterministic teardown; prevents resurrection and cross-generation races.
- **View exclusivity + per-kind registries** — switching views never tears down a stream; fusion keeps both alive with independent counters.
- **Range default 0–150 cm; tracking chart 0–200 auto-grow** — old 0–300 wasted 85 % of the plot (live data 28–92 cm).
- **Radar range default 6 m, 8 m labelled beyond spec** — official max is 6 m.
- **FOV shading ±60°, bearing `atan2(x,y)` (+right), convention labelled** — protocol defines no angle sign; mounting yaw must be explicit.
- **Colour by track id (`id % 3`) + trails keyed by id** — colour follows the person, not the slot.
- **Two-radar division (LD6002 vitals + LD2450 geometry)** — 24 GHz physics allows vitals, but LD2450 product firmware has **no vitals message**; this is the only correct arrangement with these SKUs.
- **Late/feature-level fusion with track-level association** — raw cross-modal phase fusion is meaningless on COTS ESP32s; Kalman + range-gated vitals matches the replicated literature pattern (ADR-012/ADR-029).
- **`COAST_FLAG_S = TRACK_STALE_S = 0.5`** — one freshness number; fusion coasting, provenance and UI dimming all agree.
- **Firmware emits only upstream packet magics** — user directive: no project-specific wire format; one decoder shared by server and app.
- **`mmwave_type=3/4`** — upstream enum lacked LD2450; patched upstream and in source (flashed board reports 2 until reflash).
- **USB CDC only for packets** — console moved to UART0 so CDC carries binary + `#` replies and nothing else.
- **Async firmware (event queue → parser → queue → publisher)** — publisher never blocks on UART, UART task never touches USB; slow host can't stall capture.
- **Host bridge rewrites instead of reflash for S1/S3** — server correctness didn't wait on a reflash.
- **Bridge drops `0xC5110003` by default** — upstream has no parser; forwarding would be silently wasted bandwidth.
- **PySide6-Essentials, src-layout uv package, model Qt-free** — size, testability, no display needed in CI.
- **`--capture-at` + 300 ms grab deferral** — deterministic screenshots; no empty-chart PNGs.
- **Evidence discipline** — vendor "90 %" accuracy graded CLAIMED (no tolerance defined); realistic envelope ±5 bpm (literature); UI shows "n/a" for tracking-only heart/breath, never 0 bpm.

## 0.9 Operational constraints

- **Permission gate:** allowed — authoring code/docs, tests, research. **Needs explicit user approval per step:** flashing firmware, `idf.py`/`arduino-cli`, `usbipd`, installing packages, purchases. No git commits/pushes unless asked; no secrets in files; prices in INR (₹).
- **Research rule:** web search **before and after** any task/bug hunt/protocol guess/API decision; cite URLs; never rely on memory for protocol/pinout/baud facts.
- **COM etiquette:** don't touch COM11 while the LD6002 streams; enumerate + check `303a:1001` before opening COM9; opening COM9 resets the C3.
- **Windows is the workspace:** ESP-IDF build only in WSL; flash from Windows esptool.

---

## 0.10 Project Q&A — questions someone could actually ask

**Q1. Why two radars instead of one?** The LD6002 is the only SKU with a vitals output (heart/breath), but it reports one distance and no occupancy geometry. The LD2450 gives x/y/speed/position for up to 3 targets but its product firmware has **no vitals message**. Fusion of their outputs is the only correct arrangement.

**Q2. Why 60 GHz for vitals and 24 GHz for tracking?** Phase sensitivity to chest displacement is $\Delta\varphi = 4\pi\,\Delta R/\lambda$ — at 60 GHz ($\lambda \approx 5$ mm) a 0.5 mm chest motion moves phase by ~0.25 rad×4π/λ ≈ 25°, ~2.5× more than at 24 GHz ($\lambda \approx 12.5$ mm). Details in Part 2 section 7.2–7.3.

**Q3. Why does the LD6002 need its own power rail?** ≤600 mA peaks with ≤50 mV ripple tolerance. The C3 devkit's 3V3 LDO sagged during radar current spikes → brown-out resets and mid-frame UART truncation. AMS1117-3.3 on a 5 V charger with ≥1 A capability fixed it (Part 3 section 6.4).

**Q4. Why did the radar seem "silent" for days?** Wrong baud: listening at 1382400 on a 115200 stream oversamples 12× and turns framing errors into a pure `0x00` flood. Verified by the fixture: 32 098 zero bytes, 0 valid frames.

**Q5. Why can't you just use `int16` for LD2450 coordinates?** The encoding is **sign-magnitude with a bit-15 flag**, not two's complement: `bit15=1 → +（raw−0x8000)`, `bit15=0 → −raw`; y is always `raw−0x8000`. Plain int16 gives nonsense like −31986 mm.

**Q6. Why is `distance == 0 ⟺ flag == 0` important?** Zero means "not measuring", not "at 0 cm". Without filtering, charts would show false plunges to zero every time the sensor loses the person. The model inserts NaN gaps instead.

**Q7. Why does the checksum design make scopes unnecessary?** Every 100 ms message group has header+payload checksums with byte counters (`frames_ok/bad/dropped`). 1550 frames with 0 bad checksums is stronger evidence than eyeballing a scope, and it works headless.

**Q8. Why does opening COM9 reset the ESP32-C3?** The native USB-Serial/JTAG peripheral ties DTR/RTS to the reset/boot straps on most devkits — opening the port asserts those lines. Known consequence: serial-console resets and auto-flash entry.

**Q9. Why is tracking staleness 0.5 s but vitals staleness 3 s?** Tracking data arrives at 11–15 fps; 0.5 s of silence already means the target vanished. Vitals legitimately pause (breath settling 30–60 s), so 3 s avoids flicker.

**Q10. Why is the tracking page non-Kalman?** `IdentityTracker` is greedy-nearest-neighbour purely for **stable IDs** (0.6 m gate, 0.5 s coast, six-track cap); the four-state Kalman stays in `fusion.py` where measurement noise models matter. Applied by user directive, 2026-10-27.

**Q11. Why does the app run Qt-free models?** Unit-testing a headless CI/agent environment cannot open a display. Parts 3 section 9 assume deterministic CPU models feeding a thin UI.

**Q12. Why PyInstaller onefile at 53.8 MB?** Freezes the whole PySide6 runtime; onefile simplifies distribution; size is the accepted trade-off for a windowed exe with icon. Known caveat: in-exe `--port COM11` enumeration still fails (device blocked while LD6002 streams).

**Q13. What still doesn't work?** (a) Frozen-exe `--port` enumeration caveat; (b) LD2450 firmware still reports `mmwave_type=2` (needs reflash for type 3); (c) upstream server has **no parser** for `0xC5110003` (silently dropped); (d) Wi-Fi/UDP to 5005 still off (needs firewall rule).

**Q14. What's the biggest protocol surprise?** Both observed frame types violate naive assumptions: TinyFrame mixes BE headers with LE payloads; the LD2450 y-field is *offset* binary while x/speed are sign-magnitude — a subtle asymmetry you'd only catch with official examples.

<!-- PART0-END -->

