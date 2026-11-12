# RVIEW — Complete Technical Reference

**Project:** RuView Vitals — mmWave radar vital-signs + tracking system.
**Stack:** HLK-LD6002 (60 GHz vitals) + HLK-LD2450 (24 GHz tracking) → ESP32-C3 / FTDI → Python PySide6 desktop app → optional RuView sensing server.
**Document date:** 2026-10-27.

**Contents (four parts):**

| Part | Title | What it covers |
|---|---|---|
| **0** | The RuView Project: Complete Dossier | End-to-end architecture, hardware BOM & design principles, protocols field-by-field, firmware, Python app, verified numbers, debug history, decisions, project Q&A |
| **1** | Fundamental Physics: From Atoms to Waves | Energy/charge/mass, atom-level emission, Maxwell & wave equation, plane waves, boundaries (Fresnel/VSWR), scattering, RF–matter interaction, thermal & quantum noise |
| **2** | RF Engineering & Radar Theory | Bands, transmission lines, antennas, propagation, radar equation, RCS, FMCW deep dive, vital-signs phase detection, noise & sensitivity |
| **3** | Electronics, Circuits & Signal Processing | Circuit laws, RLC, filters, diodes/transistors, power electronics, ADC theory, UART timing, Kalman/tracking algorithms, noise engineering, measurement practice |

**Math rendering:** all equations are standard LaTeX — inline `$…$`, display `$$…$$`. Every formula states its symbols with SI units, physical meaning, and a worked numeric example.

**Ground truth sources for Part 0:** `AGENTS.md`, `docs/*-notes.md`, `docs/ruview-runbook.md`, live hardware sessions on COM9/COM11, and 139 unit tests on disk.


---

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



---

# Part 1 — Fundamental Physics: From Atoms to Waves

*Physics background for the RuView radar-vitals reference: HLK-LD6002 (≈60 GHz class) and HLK-LD2450 (24 GHz) mmWave radars with ESP32 nodes.*

**Conventions used throughout**

- All quantities are in SI base units unless explicitly stated otherwise (angles in radians unless marked $^\circ$).
- The imaginary unit is written $\mathrm{i}$, with the physics phasor convention $e^{\mathrm{i}(kz-\omega t)}$; the engineering convention $e^{\mathrm{j}\omega t}$ gives identical final results — pick one and stay with it.
- Every formula below is given as: **statement → symbol definitions with units → physical meaning → a worked numeric example with real SI numbers.**
- Constants are CODATA 2018 / SI-2019 exact values (see the appendix table).

### Reading map

| section  | Question it answers | Exam-style prompt it prepares |
|---|---|---|
| 1 | What are energy/charge/mass, and which level of description applies when? | "Why is classical EM enough for radar?" |
| 2 | How does an atom emit/absorb, how does an oscillator radiate, how does a wave drive bound electrons? | "Explain how an EM wave is produced at the atomic level." |
| 3 | Maxwell's equations, the wave equation, $c$ and $Z_0$, energy and power in fields | "Derive the wave speed from Maxwell." |
| 4 | Plane-wave kinematics, $\lambda f = c$, phase/group velocity, polarization | "Compute $\lambda$ at 24 GHz and 60 GHz." |
| 5 | What happens at an interface: Fresnel, TIR, VSWR | "Why is there reflection at all? Give the coefficient." |
| 6 | Refraction, diffraction, scattering regimes, dB, inverse square, extinction | "Why does 24 GHz attenuate more than 3 GHz in rain?" |
| 7 | Permittivity, conductors, skin depth, body reflection, material tables | "Why does radar see through paint but not metal?" |
| 8 | Blackbody, $kTB$, noise temperature, SNR-limited range, $k$ at the atomic level | "Where does −174 dBm/Hz come from?" |
| 9 | Time–bandwidth product, shot noise, zero-point energy | "State the uncertainty principle as used in signal processing." |
| 10 | Photon counts vs classical fields, correspondence | "Why can we ignore photons in radar?" |

---

## 1. Physical foundations

### 1.1 The three quantities radar engineering actually consumes

Radar reduces, in the end, to three kinds of physical quantity:

| Quantity | Symbol | Unit | Why radar cares |
|---|---|---|---|
| Energy | $E$ | joule (J) | Photon energy $hf$, thermal energy $kT$, stored field energy |
| Charge | $q$ | coulomb (C) | Source of $\vec{E}$; quantized in units of $e=1.602176634\times10^{-19}$ C (exact) |
| Mass | $m$ | kilogram (kg) | Sets how fast a charge responds: $a=qE/m$; electron $m_e=9.1093837015\times10^{-31}$ kg |

Everything else in this document is built from these three plus the two field constants $\varepsilon_0$ and $\mu_0$.

**Charge is quantized.** There is no half-electron. This single fact is the origin of *all* noise floors discussed in section 8–section 9 (shot noise, zero-point energy): if charge were continuous and fields classical, a perfectly quiet receiver would exist. It does not.

**Energy is exchanged in quanta.** An atom can only absorb or emit a photon whose energy equals a difference of its allowed energy levels (section 2.1):

$$E_{\text{photon}} = hf = \frac{hc}{\lambda}$$

- $E_{\text{photon}}$ — photon energy, J (or eV, $1\ \text{eV}=1.602176634\times10^{-19}$ J)
- $h = 6.62607015\times10^{-34}$ J·s — Planck constant (exact)
- $f$ — frequency, Hz ($= \text{s}^{-1}$)
- $\lambda$ — vacuum wavelength, m; $c = 2.99792458\times10^8$ m/s (exact)

**How to use it:** a 24.0 GHz photon carries

$$E = (6.62607015\times10^{-34})(2.40\times10^{10}) = 1.590\times10^{-23}\ \text{J} = 9.93\times10^{-5}\ \text{eV} \approx 99.3\ \mu\text{eV}.$$

Chemical bonds break at ~1 eV, DNA damage needs >4 eV. 99 µeV is ~10 000× too small: **mmWave radar is non-ionizing** by construction. Contrast: a 121.6 nm UV photon (hydrogen Lyman-α, section 2.1) is 10.2 eV — ionizing.

### 1.2 Levels of description

Physics describes the same radar at four nested levels. Knowing *which level you are standing on* prevents most conceptual errors:

1. **Quantum level** — atoms, electron orbitals, photons, $\hbar$. Needed for: emission/absorption spectra, noise floors, the fact that current is made of discrete electrons.
2. **Mesoscopic / device level** — band structure, transistors, Gunn diodes, plasma frequency. Needed for: how a 60 GHz oscillator is built, why copper shields, why skin depth exists.
3. **Classical field level** — Maxwell's equations, $\vec{E}$ and $\vec{H}$, wave equations, Fresnel coefficients, scattering integrals. Needed for: essentially all radar link budget, propagation and imaging work.
4. **Engineering level** — dB, VSWR, radar equation, kTB, RCS. Needed for: every number in a datasheet.

The **correspondence principle** connects them: quantum theory must reproduce classical electrodynamics whenever action $\gg \hbar$, i.e. whenever the number of photons in the relevant mode is huge (section 10).

### 1.3 Why classical EM is sufficient for radar

Three independent quantitative arguments, all checkable:

**(a) Photon occupation is enormous.** From section 10.1, 1 mW at 24 GHz is $6.29\times10^{19}$ photons/s. Over one coherence time $\tau_c \approx 1/B = 1\ \mu$s (B = 1 MHz) that is $6.29\times10^{13}$ photons in the mode. Relative intensity fluctuation of a coherent field is $1/\sqrt{N}$:

$$\frac{1}{\sqrt{6.29\times10^{13}}} = 4.0\times10^{-7}.$$

Quantum granularity is 130 dB below the signal — invisible.

**(b) Photon energy is far below thermal energy.** From section 8.5, $kT = 4.00\times10^{-21}$ J at 290 K:

$$\frac{hf}{kT}\bigg|_{24\ \text{GHz}} = \frac{1.590\times10^{-23}}{4.004\times10^{-21}} = 3.97\times10^{-3} \ll 1.$$

When $hf \ll kT$ the Planck distribution collapses to the classical Rayleigh–Jeans law (section 8.1) and *stimulated emission completely dominates absorption* — the field, not the photon, is the right object.

**(c) The source is macroscopic and coherent.** An antenna at 24 GHz drives $\sim10^{21}$ electrons with a common phase (worked example in section 2.3). Their far fields add *in phase*; the result is a classical plane wave whose quantum description is a coherent state with a sharply defined phase.

**Conclusion:** for transmit powers (mW), bandwidths (MHz–GHz) and temperatures (≥0 K) of any real radar, Maxwell's equations are exact to ~$10^{-7}$ relative. Quantum mechanics enters only through the *noise* (section 9), never through the *signal*.

---

## 2. The atom-level picture: how waves are made and how matter answers them

### 2.1 Electron energy levels and quantization

An electron bound in an atom cannot have arbitrary energy. In the Bohr model (historically decisive, still the fastest route to the numbers) the centripetal force is provided by Coulomb attraction and the angular momentum is restricted to integer multiples of $\hbar$:

$$\frac{m_e v_n^2}{r_n} = \frac{e^2}{4\pi\varepsilon_0 r_n^2}, \qquad m_e v_n r_n = n\hbar,\quad n=1,2,3,\dots$$

- $v_n$ — orbital speed, m/s; $r_n$ — orbital radius, m; $n$ — principal quantum number (dimensionless)
- $e$ — elementary charge, C; $\varepsilon_0 = 8.8541878128\times10^{-12}$ F/m

Solving for $r_n$ and the total energy $E_n = \tfrac12 m_e v_n^2 - e^2/(4\pi\varepsilon_0 r_n)$ gives the **Bohr energy levels**:

$$E_n = -\frac{m_e e^4}{2(4\pi\varepsilon_0)^2\hbar^2}\cdot\frac{1}{n^2} = -\frac{13.6\ \text{eV}}{n^2}$$

- $E_n$ — total energy of level $n$, J or eV (negative = bound; 0 = ionized)
- $\hbar = h/2\pi = 1.054571817\times10^{-34}$ J·s

**Physical meaning:** only a discrete ladder of energies is allowed; an electron must "jump" the whole rung, so the emitted/absorbed photon must carry exactly the rung difference. This is why atoms have line spectra instead of a continuum.

**How to use it:** hydrogen $n=2 \to n=1$:

$$\Delta E = 13.6\left(1 - \tfrac{1}{4}\right) = 10.2\ \text{eV} = 1.634\times10^{-18}\ \text{J}$$

$$f = \frac{\Delta E}{h} = \frac{1.634\times10^{-18}}{6.626\times10^{-34}} = 2.466\times10^{15}\ \text{Hz}, \qquad \lambda = \frac{c}{f} = 121.6\ \text{nm (ultraviolet)}.$$

Correct to 4 digits against the measured Lyman-α line at 121.567 nm.

**Relation to radar frequencies.** A microwave photon of 24 GHz ($1.59\times10^{-23}$ J $=9.9\times10^{-5}$ eV) is *ten thousand times* smaller than the smallest atomic transition in ordinary molecules (far-IR rotational lines start around $10^{-4}$–$10^{-3}$ eV, vibrational lines ~0.1 eV). At 24–60 GHz you are **far below** every electronic resonance of the target's atoms — which is exactly why the response is the smooth, lossy, classical dielectric behaviour of section 7 rather than sharp absorption lines.

### 2.2 Photon emission and absorption

$$|\Delta E| = |E_f - E_i| = hf = \frac{hc}{\lambda}$$

- $E_i, E_f$ — initial/final level energies, J
- $h$ — Planck constant, J·s; $f$ — photon frequency, Hz; $\lambda$ — vacuum wavelength, m

**Physical meaning:** energy conservation applied to a single transition. $E_f<E_i$ → emission; $E_f>E_i$ → absorption. Einstein's 1917 A/B coefficient analysis ([OpenStax Chemistry 2e section 6.2](https://openstax.org/books/chemistry-2e/pages/6-2-the-bohr-model)) shows that in thermal equilibrium at temperature $T$ the ratio of stimulated to spontaneous emission is

$$\frac{N_{\text{stim}}}{N_{\text{spont}}} = \frac{1}{e^{hf/kT}-1} \equiv \bar{n},$$

the mean photon number of a blackbody mode.

**How to use it:** at 24 GHz and $T=300$ K, $hf/kT = 3.9\times10^{-3}$, so $e^{hf/kT}-1 \approx hf/kT$ and $\bar{n} \approx kT/hf = 252$. Stimulated emission outnumbers spontaneous emission 252:1 — the medium *amplifies* an existing classical wave rather than emitting random phase noise. At optical frequencies ($hf\gg kT$) $\bar{n}\to e^{-hf/kT}\ll 1$ and spontaneous emission dominates: that is the distinction between a lamp/laser and a microwave oscillator.

### 2.3 How a Gunn / klystron / CMOS oscillator at 24 or 60 GHz "makes photons"

This is the classical–quantum bridge, and the honest answer has three layers.

**Layer 1 — the circuit (classical).** Every microwave oscillator is an energy reservoir plus a loss-compensating active device plus a frequency-selecting resonator ([Microwave Journal, "Microwave Oscillators: The State of the Technology"](https://www.microwavejournal.com/articles/1169-microwave-oscillators-the-state-of-the-technology)):

- **LC tank / VCO:** a parallel $L$–$C$ circuit oscillates at
  $$f_0 = \frac{1}{2\pi\sqrt{LC}} \;\Rightarrow\; \omega_0 = \frac{1}{\sqrt{LC}}.$$
  $f_0$ in Hz, $L$ in H, $C$ in F. A varactor (voltage-variable $C$) makes it a VCO ([Mini-Circuits VCO tutorial](https://www.minicircuits.com/pages/pdfs/vco5-4.pdf)); a cross-coupled CMOS pair supplies negative resistance to cancel the tank's finite $Q$ ([Voicu et al., mm-wave CMOS oscillators](https://doi.org/10.1155/2013/312618)).
- **Gunn diode:** bulk GaAs/InP biased into its *negative differential-resistance* region cancels the cavity's loss and sustains oscillation ([Wikipedia: Gunn diode](https://en.wikipedia.org/wiki/Gunn_diode)); the frequency is set by the waveguide/cavity it is mounted in.
- **Klystron:** a DC electron beam is velocity-modulated by a gap cavity, drifts until it **bunches**, then gives energy to an output cavity — a classical bunching amplifier turned oscillator.

  **How to use it:** pick $L = 50$ pH (a realistic on-chip inductor at 60 GHz, cf. [Cambridge HF VCO chapter](https://www.cambridge.org/hn/files/5413/6698/2360/HFIC_chapter_10_HF_VCO_design.pdf)); for $f_0=60$ GHz, $\omega_0 = 2\pi\times6\times10^{10} = 3.770\times10^{11}$ rad/s:
  $$C = \frac{1}{\omega_0^2 L} = \frac{1}{(3.770\times10^{11})^2(5.0\times10^{-14})} = \frac{1}{7.107\times10^{9}} = 1.41\times10^{-13}\ \text{F} = 141\ \text{fF}.$$
  141 fF is two fingers of transistor gate — which is why 60 GHz VCOs are built in 65 nm/40 nm CMOS with all parasitics counted.

**Layer 2 — the radiation (classical electrodynamics).** Charges that accelerate radiate. The Larmor power of a point charge $q$ with acceleration $a$ is

$$P = \frac{q^2 a^2}{6\pi\varepsilon_0 c^3}$$

- $P$ — radiated power, W; $q$ — charge, C; $a$ — acceleration magnitude, m/s²; $c$ — m/s
- $\varepsilon_0$ — F/m

An oscillating current in the tank/antenna is exactly an oscillating acceleration; the antenna's far field is the coherent sum of the Larmor fields of $\sim10^{21}$ electrons.

**How to use it:** one conduction electron in a 60 GHz antenna oscillating with amplitude $A = 1$ nm has $a_{\max}=\omega^2 A = (3.770\times10^{11})^2(10^{-9}) = 1.42\times10^{14}$ m/s², so

$$P_1 = \frac{(1.602\times10^{-19})^2(1.42\times10^{14})^2}{6\pi(8.854\times10^{-12})(2.998\times10^{8})^3} = \frac{5.18\times10^{-10}}{4.50\times10^{15}} = 1.15\times10^{-25}\ \text{W}.$$

**Layer 3 — the photons (quantum).** Quantize the classical radiated field. Each emitted photon at 60 GHz has $E = hf = 3.976\times10^{-23}$ J, so one electron radiates

$$\frac{P_1}{hf} = \frac{1.15\times10^{-25}}{3.976\times10^{-23}} = 2.9\times10^{-3}\ \text{photons/s}.$$

To radiate **1 mW** you therefore need

$$N_e = \frac{10^{-3}}{1.15\times10^{-25}} = 8.7\times10^{21}\ \text{electrons oscillating in phase}.$$

**Meaning:** the oscillator does not "emit a photon" the way an atom does; it produces a *coherent state* of the electromagnetic field — the quantum state whose expectation value is exactly the classical wave, with $N \gg 1$ photons per coherence time (section 10). Stimulated emission inside a laser/maser is a *different* mechanism (population inversion, section 2.2); a Gunn diode or CMOS VCO does not use it. The classical and quantum descriptions agree because $N$ is astronomically large.

Stored tank energy check: $U = \tfrac12 C V_0^2$ with $C = 141$ fF, $V_0 = 1$ V gives $U = 7.0\times10^{-11}$ J $= 1.8\times10^{12}$ photons at 60 GHz — again, a macroscopic photon number.

### 2.4 Atomic polarization: the Lorentz oscillator model

When an EM wave arrives, its $\vec{E}$ pushes the bound electrons of the target's atoms. The simplest model that gets the physics right is a damped harmonic oscillator ([Wikipedia: Lorentz oscillator model](https://en.wikipedia.org/wiki/Lorentz_oscillator_model); [van Driel, Modulated-Optical lecture notes section 1.7](https://www.physics.utoronto.ca/~phy485/LaserPhysics/dloads/ModOptNotes2010.pdf)):

$$m_e \frac{d^2\vec{r}}{dt^2} + \frac{m_e}{\tau}\frac{d\vec{r}}{dt} + m_e\omega_0^2 \vec{r} = -e\vec{E}(t)$$

- $\vec{r}$ — electron displacement from equilibrium, m
- $\tau$ — damping (scattering) time, s; $\gamma = 1/\tau$ — damping rate, rad/s
- $\omega_0$ — resonance angular frequency of the bound electron, rad/s
- $m_e$ — kg; $e$ — C; $\vec{E}$ — driving field, V/m

With $\vec{E} = \vec{E}_0 e^{-\mathrm{i}\omega t}$ the steady-state displacement is $\vec{r}(\omega) = \frac{-e/m_e}{\omega_0^2-\omega^2-\mathrm{i}\omega\gamma}\vec{E}(\omega)$, giving one electron's **complex polarizability**

$$\hat\alpha(\omega) = \frac{e^2/m_e}{(\omega_0^2-\omega^2) - \mathrm{i}\omega\gamma} \quad [\text{C·m}^2/\text{V} = \text{F·m}^2]$$

and, for $N$ oscillators per m³, the macroscopic **polarization** $\vec{P} = N\hat\alpha\vec{E}$ and **relative permittivity**

$$\varepsilon_r(\omega) = 1 + \frac{N\hat\alpha(\omega)}{\varepsilon_0} = 1 + \frac{N e^2}{\varepsilon_0 m_e}\frac{1}{\omega_0^2-\omega^2-\mathrm{i}\omega\gamma}$$

- $\vec{P}$ — polarization density, C/m²; $\varepsilon_r$ — dimensionless (complex if lossy)

**Physical meaning:**

- $\omega \ll \omega_0$: response is **in phase** with the field, $\varepsilon_r$ real and $>1$ → transparent dielectric, wave slowed ($v = c/\sqrt{\varepsilon_r}$). This is the case for *all* radar frequencies acting on ordinary matter, because $\omega_0$ for electronic transitions sits in the UV ($\sim10^{15}$–$10^{16}$ rad/s) while $\omega_{24\,\text{GHz}} = 1.51\times10^{11}$ rad/s.
- $\omega \approx \omega_0$: resonance, large imaginary part → **absorption** and anomalous dispersion.
- $\omega \gg \omega_0$: electron cannot follow, $\varepsilon_r \to 1$ → transparent again.

**How to use it:** take a dilute solid with $N = 10^{28}$ m⁻³ and an electronic resonance at $f_0 = 10^{15}$ Hz ($\omega_0 = 6.28\times10^{15}$ rad/s), negligible damping, driven at 24 GHz ($\omega = 1.51\times10^{11}$ rad/s $\ll\omega_0$):

$$\varepsilon_r \approx 1 + \frac{N e^2}{\varepsilon_0 m_e \omega_0^2} = 1 + \frac{(10^{28})(1.602\times10^{-19})^2}{(8.854\times10^{-12})(9.109\times10^{-31})(6.28\times10^{15})^2}$$

$$= 1 + \frac{2.57\times10^{-10}}{(8.065\times10^{-42})(3.95\times10^{31})} = 1 + \frac{2.57\times10^{-10}}{3.19\times10^{-10}} = 1.81.$$

A real, positive, essentially lossless dielectric constant — exactly the behaviour measured for plastics ($\varepsilon_r \approx 2$–4, section 7.5).

**How much does the electron actually move?** In the $\omega\ll\omega_0$ limit the displacement is $r \approx eE/(m_e\omega_0^2)$. With the same $\omega_0 = 6.28\times10^{15}$ rad/s and a field of $E = 100$ V/m (a strong radar field at range):

$$r = \frac{(1.602\times10^{-19})(100)}{(9.109\times10^{-31})(6.28\times10^{15})^2} = \frac{1.602\times10^{-17}}{3.60\times10^{1}} = 4.4\times10^{-19}\ \text{m}.$$

That is $8\times10^{-9}$ of the Bohr radius ($a_0 = 5.29\times10^{-11}$ m). **The electron barely moves** — the response is a tiny, perfectly linear, in-phase wobble of $\sim10^{-19}$ m. This is why (a) the dielectric response is linear in $E$ for any practical field strength (no saturation until fields an astronomically larger), (b) matter is not destroyed by radar fields, and (c) $\varepsilon_r$ is a *measurable constant* rather than a field-dependent function.

**Bound vs free electrons.** The restoring force $-m_e\omega_0^2\vec r$ is what makes an electron *bound*. Set $\omega_0 \to 0$ (no restoring force — a conduction electron) and you get the Drude response of section 7.2/section 7.4: conduction, skin effect, plasma reflection. Same equation, opposite limit.

### 2.5 Plasma frequency (brief)

For free electrons ($\omega_0=0$, damping neglected),

$$\varepsilon_r(\omega) = 1 - \frac{\omega_p^2}{\omega^2}, \qquad \omega_p = \sqrt{\frac{N_f e^2}{m_e \varepsilon_0}}$$

- $\omega_p$ — plasma angular frequency, rad/s; $N_f$ — free-electron density, m⁻³

**Meaning:** for $\omega < \omega_p$, $\varepsilon_r < 0$, the wave number $k = \tfrac{\omega}{c}\sqrt{\varepsilon_r}$ becomes imaginary → the field is evanescent (exponentially decaying), and the surface **reflects** almost everything. For $\omega > \omega_p$ the metal becomes transparent (this happens in the UV for metals — see [U Alberta optical properties of metals](https://sites.ualberta.ca/~khchow/phys362_related/lec18_no3.pdf)).

**How to use it — copper:** $N_f = 8.5\times10^{28}$ m⁻³,

$$\omega_p = \sqrt{\frac{(8.5\times10^{28})(1.602\times10^{-19})^2}{(9.109\times10^{-31})(8.854\times10^{-12})}} = \sqrt{\frac{2.18\times10^{-9}}{8.07\times10^{-42}}} = 1.64\times10^{16}\ \text{rad/s},$$

$$f_p = \frac{\omega_p}{2\pi} = 2.6\times10^{15}\ \text{Hz} \ \ (\text{ultraviolet}).$$

Compare $f_{24\,\text{GHz}}/f_p = 2.4\times10^{10}/2.6\times10^{15} = 9.2\times10^{-6}$. Deep below plasma frequency → copper is an essentially perfect mirror at radar frequencies (section 7.3 quantifies "essentially").

---

## 3. Maxwell's equations

### 3.1 The four equations — differential form

$$\nabla\cdot\vec{D} = \rho_f \qquad\text{(Gauss, electricity)}$$
$$\nabla\times\vec{E} = -\frac{\partial\vec{B}}{\partial t} \qquad\text{(Faraday induction)}$$
$$\nabla\cdot\vec{B} = 0 \qquad\text{(Gauss, magnetism — no magnetic charge)}$$
$$\nabla\times\vec{H} = \vec{J}_f + \frac{\partial\vec{D}}{\partial t} \qquad\text{(Ampère–Maxwell)}$$

| Symbol | Meaning | Unit |
|---|---|---|
| $\vec{E}$ | electric field | V/m |
| $\vec{D} = \varepsilon_0\varepsilon_r\vec{E}$ | electric displacement | C/m² |
| $\vec{B} = \mu_0\mu_r\vec{H}$ | magnetic flux density | T (tesla) |
| $\vec{H}$ | magnetic field | A/m |
| $\rho_f$ | free charge density | C/m³ |
| $\vec{J}_f$ | free current density | A/m² |
| $\varepsilon_0,\ \mu_0$ | vacuum permittivity/permeability | F/m, H/m |

**Meaning, one line each:** charges create $\vec{D}$; changing $\vec{B}$ creates a curly $\vec{E}$; magnetic poles don't exist; currents *and* changing $\vec{D}$ create a curly $\vec{H}$.

**The displacement current $\partial\vec{D}/\partial t$ is Maxwell's addition** and it is the entire reason light exists. Ampère's original law ($\nabla\times\vec{H}=\vec{J}_f$) in a charge-free region gives $\nabla\cdot\vec{J}_f=0$ and no time-derivative term — no wave equation, no propagation in vacuum. With $\partial\vec{D}/\partial t$ the two curl equations become self-sustaining.

### 3.2 Integral form

$$\oint_S \vec{D}\cdot d\vec{A} = \int_V \rho_f\, dV$$
$$\oint_C \vec{E}\cdot d\vec{l} = -\frac{d}{dt}\int_S \vec{B}\cdot d\vec{A}$$
$$\oint_S \vec{B}\cdot d\vec{A} = 0$$
$$\oint_C \vec{H}\cdot d\vec{l} = \int_S \vec{J}_f\cdot d\vec{A} + \frac{d}{dt}\int_S \vec{D}\cdot d\vec{A}$$

- $\oint_S(\cdot)\,d\vec{A}$ — surface integral over a closed surface, units (field)×m²
- $\oint_C(\cdot)\,d\vec{l}$ — line integral around a closed loop, units (field)×m
- $\int_V \rho_f dV$ — total free charge in the volume, C; $\int_S \vec{J}_f\cdot d\vec{A}$ — total current through the surface, A

**Meaning:** the microscopic curl/divergence statements re-expressed as *measurable totals* — flux through a can, EMF around a loop. Stokes' and divergence theorems convert one form into the other; they are the same physics.

**How to use it (capacitor displacement current):** a 1 pF capacitor driven at 60 GHz with 1 V amplitude carries conduction current only in the wires, but between the plates $\partial D/\partial t$ acts exactly like a current of

$$I_D = \omega C V = (3.77\times10^{11})(10^{-12})(1) = 0.377\ \text{A},$$

which is why a "gap" in a circuit at mmWave is not an open circuit.

### 3.3 Derivation of the wave equation

Work in a source-free ($\rho_f=0,\ \vec{J}_f=0$), homogeneous, isotropic, linear, non-conducting region: $\vec{D}=\varepsilon\vec{E}$, $\vec{B}=\mu\vec{H}$.

1. Take the curl of Faraday: $\nabla\times(\nabla\times\vec{E}) = -\mu\,\partial(\nabla\times\vec{H})/\partial t$.
2. Substitute Ampère–Maxwell: $= -\mu\varepsilon\,\partial^2\vec{E}/\partial t^2$.
3. Vector identity $\nabla\times(\nabla\times\vec{E}) = \nabla(\nabla\cdot\vec{E}) - \nabla^2\vec{E}$; Gauss gives $\nabla\cdot\vec{E}=0$.
4. Therefore

$$\boxed{\ \nabla^2\vec{E} = \mu\varepsilon\frac{\partial^2\vec{E}}{\partial t^2}\ }$$

and identically $\nabla^2\vec{H} = \mu\varepsilon\,\partial^2\vec{H}/\partial t^2$.

- $\nabla^2$ — Laplacian, m⁻²; $\partial^2/\partial t^2$ — s⁻²; $\mu\varepsilon$ has units (H/m)(F/m) = s²/m²

**Meaning:** this is the classic 3D wave equation $\nabla^2\psi = v^{-2}\partial_t^2\psi$ with speed $v = 1/\sqrt{\mu\varepsilon}$ ([Feynman Lectures Vol. II Ch. 20](https://www.feynmanlectures.caltech.edu/II_20.html); [MIT 6.776 lecture notes](https://ocw.mit.edu/courses/6-776-high-speed-communication-circuits-spring-2005/05126e43ce52f3dc8ba9809b0692eadb_lec3.pdf)). Any function $\vec{E}(\vec r \pm \vec v t)$ solves it; the plane-wave ansatz $\vec{E} = \vec{E}_0 e^{\mathrm{i}(\vec k\cdot\vec r-\omega t)}$ gives the **dispersion relation**

$$k^2 = \mu\varepsilon\omega^2, \qquad k = \frac{2\pi}{\lambda},\ \omega = 2\pi f.$$

### 3.4 Speed of light from the constants

$$c = \frac{1}{\sqrt{\mu_0\varepsilon_0}}$$

- $\mu_0 = 1.25663706127\times10^{-6}$ H/m, $\varepsilon_0 = 8.8541878128\times10^{-12}$ F/m

$$\mu_0\varepsilon_0 = (1.25663706\times10^{-6})(8.85418781\times10^{-12}) = 1.11265006\times10^{-17}\ \text{s}^2/\text{m}^2$$

$$\sqrt{\mu_0\varepsilon_0} = 3.3356410\times10^{-9}\ \text{s/m} \;\Rightarrow\; c = 2.99792458\times10^{8}\ \text{m/s}.$$

**Meaning:** the speed of light is not a postulate about light — it is *forced* on you by the measured values of two static electrical constants. Before 1865 nobody knew $c$ was an electromagnetic constant; after Maxwell, optics became a branch of electromagnetism.

**How to use it (in a medium):** in a plastic with $\varepsilon_r = 2.5$, $\mu_r = 1$:

$$v = \frac{1}{\sqrt{\mu_0\mu_r\varepsilon_0\varepsilon_r}} = \frac{c}{\sqrt{\varepsilon_r}} = \frac{2.998\times10^{8}}{1.581} = 1.896\times10^{8}\ \text{m/s},$$

i.e. the wave is 1.58× slower, wavelength shrinks by the same factor, frequency unchanged.

### 3.5 Wave impedance of free space and the E–H–B triangle

From the plane-wave solution of Maxwell (section 3.3), $\vec E\perp\vec H\perp\vec k$ and

$$Z_0 \equiv \frac{E}{H} = \sqrt{\frac{\mu_0}{\varepsilon_0}}, \qquad B = \mu_0 H = \frac{E}{c}$$

$$Z_0 = \sqrt{\frac{1.25663706\times10^{-6}}{8.85418781\times10^{-12}}} = \sqrt{1.4192695\times10^{5}} = 376.7303\ \Omega$$

- $Z_0$ — intrinsic (wave) impedance of vacuum, Ω (ohm) — a *ratio of fields*, not a resistor
- $H$ — A/m; $E$ — V/m; $B$ — T

**Note on the famous "377 Ω":** in the pre-2019 SI, $\mu_0=4\pi\times10^{-7}$ was exact and $c$ exact, giving $Z_0 = \mu_0 c = 120\pi = 376.9911\ \Omega$. Since 2019 $\mu_0$ is a measured constant and CODATA gives $376.7303\ \Omega$. Both round to "377 Ω"; the difference (0.07 %) never matters in radar budgets ([Zahn, MIT OCW Ch. 7](https://ocw.mit.edu/courses/res-6-002-electromagnetic-field-theory-a-problem-solving-approach-spring-2008/85a1dfee83863a0bad0dee5c7305ec30_MITRES_6_002S08_chapter7.pdf), [CERN RF Basics](https://doi.org/10.5170/cern-2013-001.71)).

**Physical meaning:** $Z_0$ converts between the two field amplitudes of a plane wave, exactly as a characteristic impedance converts voltage and current on a transmission line. In a medium $Z = \sqrt{\mu/\varepsilon} = Z_0/\sqrt{\varepsilon_r}$ (non-magnetic).

**How to use it:** if an antenna terminal sees $E_0 = 30$ V/m, then

$$H_0 = \frac{E_0}{Z_0} = \frac{30}{376.73} = 7.96\times10^{-2}\ \text{A/m}, \qquad B_0 = \frac{E_0}{c} = \frac{30}{2.998\times10^{8}} = 1.00\times10^{-7}\ \text{T} = 0.10\ \mu\text{T}.$$

### 3.6 Energy density, Poynting vector, power flow

**Energy density (electric + magnetic):**

$$w = \frac{1}{2}\varepsilon_0 E^2 + \frac{B^2}{2\mu_0}$$

- $w$ — energy density, J/m³; instantaneous fields V/m and T

For a plane wave $B = E/c$ so the two terms are *equal* (energy is shared 50/50 between the fields) and $w = \varepsilon_0 E^2$. Averaging over one cycle of $E = E_0\cos(\omega t-kz)$:

$$\langle w \rangle = \frac{1}{2}\varepsilon_0 E_0^2 = \frac{E_0^2}{2Z_0 c}$$

**Poynting vector (power flow density):**

$$\vec{S} = \vec{E}\times\vec{H} \quad [\text{W/m}^2], \qquad \langle S\rangle = \frac{E_0^2}{2Z_0}$$

- $\vec S$ — instantaneous power per unit area, W/m²; direction = energy flow direction

**Poynting theorem (conservation of field energy):**

$$-\frac{\partial w}{\partial t} = \nabla\cdot\vec{S} + \vec{J}\cdot\vec{E}$$

Meaning: the decrease of stored field energy equals the energy flowing out plus the work done on charges (Joule heating). ([Mansuripur, arXiv:1404.2526](https://arxiv.org/pdf/1404.2526); [Berkeley EE117 lecture 22](https://rfic.eecs.berkeley.edu/courses/ee117/pdf/lecture22.pdf))

**How to use it — 1 mW isotropic at 1 m.** A 1 mW source radiating uniformly fills a sphere of area $4\pi r^2$:

$$S = \frac{P}{4\pi r^2} = \frac{1.0\times10^{-3}}{4\pi(1)^2} = 7.96\times10^{-5}\ \text{W/m}^2$$

$$E_0 = \sqrt{2Z_0 S} = \sqrt{2(376.73)(7.96\times10^{-5})} = \sqrt{5.99\times10^{-2}} = 0.245\ \text{V/m}$$

$$H_0 = \frac{0.245}{376.73} = 6.50\times10^{-4}\ \text{A/m}.$$

Sanity: 0.245 V/m at 1 m from a 1 mW isotropic source — the familiar "field strength of a milliwatt" number, and the seed of the inverse-square law derived in section 6.5.

**Worked example (single value of $\langle S\rangle$):** $E_0 = 10$ V/m gives $\langle S\rangle = 10^2/(2\times376.73) = 13.3$ W/m².

---

## 4. Plane waves

### 4.1 Phase, angular frequency, wave number, $\lambda$–$f$ relation

The canonical travelling plane wave (propagating in $+z$):

$$E_x(z,t) = E_0\cos(\omega t - kz + \phi)$$

$$\omega = 2\pi f = \frac{2\pi}{T}, \qquad k = \frac{2\pi}{\lambda}, \qquad c = \lambda f = \frac{\omega}{k}$$

| Symbol | Name | Unit |
|---|---|---|
| $E_0$ | field amplitude | V/m |
| $\omega$ | angular frequency | rad/s |
| $f$ | ordinary frequency | Hz |
| $T=1/f$ | period | s |
| $k$ | wave number (phase constant) | rad/m |
| $\lambda$ | wavelength | m |
| $\phi$ | initial phase | rad |

**Meaning:** $\omega$ = how fast the wave oscillates in time at a fixed point; $k$ = how fast it oscillates in space at a fixed instant; $c=\omega/k$ = how fast a constant phase (e.g. a crest) travels. The relation $\lambda f = c$ in vacuum is the definition of the band.

**How to use it — the two radar wavelengths (compute explicitly):**

$$\lambda_{24} = \frac{c}{f} = \frac{2.99792458\times10^{8}}{2.40\times10^{10}} = 1.2491\times10^{-2}\ \text{m} = \mathbf{12.49\ mm}$$

$$\lambda_{60} = \frac{2.99792458\times10^{8}}{6.00\times10^{10}} = 4.9965\times10^{-3}\ \text{m} = \mathbf{4.997\ mm \approx 5.0\ mm}$$

and for comparison $\lambda_{3\,\text{GHz}} = 99.93$ mm ≈ 10 cm.

Companion numbers for the same two bands:

| | 24.0 GHz | 60.0 GHz |
|---|---|---|
| $\omega = 2\pi f$ | $1.5080\times10^{11}$ rad/s | $3.7699\times10^{11}$ rad/s |
| $k = 2\pi/\lambda$ | 503.1 rad/m | 1257.6 rad/m |
| $T = 1/f$ | 41.67 ps | 16.67 ps |
| $hf$ | $1.590\times10^{-23}$ J (99.3 µeV) | $3.976\times10^{-23}$ J (248 µeV) |

**Why 5 mm matters for vitals:** a chest-wall displacement $\Delta R$ produces a *round-trip* phase shift

$$\Delta\varphi = \frac{2\pi}{\lambda}\,(2\Delta R) = \frac{4\pi \Delta R}{\lambda}$$

- $\Delta\varphi$ — rad; $\Delta R$ — displacement, m; $\lambda$ — m

**How to use it:** 1 mm of chest motion at 60 GHz: $\Delta\varphi = 4\pi(1)/4.997 = 2.515$ rad $= 144.1^\circ$. At 24 GHz: $4\pi(1)/12.491 = 1.006$ rad $= 57.6^\circ$. **60 GHz is 2.50× more phase-sensitive to the same motion** — one reason LD6002-class sensors target sub-mm vital signs. (The factor 2 is because the wave travels to the chest and back.)

### 4.2 Phase velocity vs group velocity

$$v_p = \frac{\omega}{k} \quad\text{(speed of a constant phase / crest)}, \qquad v_g = \frac{d\omega}{dk} \quad\text{(speed of the envelope / information)}$$

- $v_p, v_g$ — m/s; $\omega$ rad/s; $k$ rad/m

In a dispersive medium with refractive index $n(\omega)$ (so $\omega = ck/n$):

$$v_p = \frac{c}{n(\omega)}, \qquad v_g = \frac{c}{n(\omega) + \omega\,\dfrac{dn}{d\omega}}$$

**Meaning:** crests can outrun the packet. For **normal dispersion** ($dn/d\omega>0$) $v_g < v_p$ and $v_g<c$ always; near a resonance (**anomalous dispersion**, $dn/d\omega<0$, $n$ complex) the naive $d\omega/dk$ can exceed $c$ — but then the wave is also strongly attenuated and the "envelope" of a single frequency is not a signal ([UT Austin dispersion notes](https://web2.ph.utexas.edu/~vadim/Classes/2024s-g/dispersion.pdf); [UIUC Phase and Group Velocity](https://courses.physics.illinois.edu/phys436/sp2014/Phase_group_vel.html)). In vacuum $n=1$ exactly, $v_p = v_g = c$.

**How to use it:** medium with $n=1.50$ at the carrier and $dn/d\omega = 1.0\times10^{-12}$ s/rad at $\omega = 1.508\times10^{11}$ rad/s (24 GHz):

$$v_g = \frac{2.998\times10^{8}}{1.50 + (1.508\times10^{11})(1.0\times10^{-12})} = \frac{2.998\times10^{8}}{1.50+0.151} = \frac{2.998\times10^{8}}{1.651} = 1.816\times10^{8}\ \text{m/s}.$$

$v_p = c/1.5 = 1.999\times10^{8}$ m/s, so $v_g < v_p < c$ as required for normal dispersion.

### 4.3 Polarization

Polarization = the trajectory traced by the tip of $\vec{E}$ in the plane transverse to propagation.

- **Linear:** $\vec{E}$ stays along one line. Two orthogonal components in phase.
- **Circular:** two equal orthogonal components, exactly $90^\circ$ apart → tip traces a circle. Handness set by which component leads.
- **Elliptical:** general case (unequal amplitudes and/or phase difference $\ne 90^\circ$).

Jones-vector description (monochromatic wave along $z$):

$$\vec{E} = \begin{pmatrix} E_x \\ E_y \end{pmatrix} = \begin{pmatrix} E_{0x}e^{\mathrm{i}\delta_x} \\ E_{0y}e^{\mathrm{i}\delta_y}\end{pmatrix}, \qquad \delta = \delta_y - \delta_x$$

- $E_{0x}, E_{0y}$ — V/m; $\delta$ — relative phase, rad

| Condition | State |
|---|---|
| $\delta = 0$ or $\pi$ | linear (angle $\alpha = \arctan(E_{0y}/E_{0x})$) |
| $\delta = \pm\pi/2$ and $E_{0x}=E_{0y}$ | circular |
| otherwise | elliptical (axial ratio $= E_{\max}/E_{\min}$) |

**Polarization-mismatch loss** (antenna or reflector):

$$L_{\text{pol}} = -20\log_{10}\left|\hat{e}_t\cdot\hat{e}_r\right| \quad [\text{dB}]$$

- $\hat e_t, \hat e_r$ — unit polarization vectors of transmit and receive antennas (dimensionless); for circular use the Jones vectors and the full overlap $|\hat t^*\cdot\hat r|^2$

**Meaning:** an antenna only collects the component of $\vec{E}$ along its own polarization. Crossed polarizations ideally receive nothing.

**How to use it:** (a) transmit vertical, receive tilted $30^\circ$: $|\hat t\cdot\hat r| = \cos30^\circ = 0.866$, $L = -20\log_{10}(0.866) = 1.25$ dB. (b) transmit linear, receive circular: overlap $=1/\sqrt2$, $L = -20\log_{10}(0.707) = 3.01$ dB — the classic "3 dB loss" of a circular/linear mismatch.

**Why it matters for radar:** (i) every antenna has a polarization and every target rotates it (a tilted chest wall, a wet surface, double-bounce paths); (ii) rain is non-spherical (oblate drops) and *depolarizes* the wave differently for H and V — this is why ITU rain attenuation is tabulated separately for horizontal and vertical polarization (section 6.3); (iii) LD2450's patch antennas are linearly polarized, so target orientation modulates the return as much as distance does.

---

### 4.4 Near field and far field (why the radar equation assumes "far")

An antenna aperture of greatest dimension $D$ has a **radiating near field / far field boundary** at the Fraunhofer distance

$$d_F = \frac{2D^2}{\lambda}$$

- $d_F$ — far-field (Fraunhofer) distance, m; $D$ — largest linear dimension of the antenna aperture, m; $\lambda$ — m

**Meaning:** for $r < d_F$ the wavefronts are spherical-but-distorted (reactive components present, amplitude and phase pattern not yet frozen); for $r > d_F$ the pattern shape settles and the $1/r$ field, $E/H = Z_0$ plane-wave relations used in section 3.6 and the radar equation (section 8.4) hold to within $\lambda/16$ of phase across the aperture.

**How to use it:** (a) a 12 mm patch antenna at 24 GHz: $d_F = 2(0.012)^2/0.01249 = 0.023$ m — 2.3 cm, so every practical LD2450 link is far-field. (b) A 30 cm lens array at 60 GHz: $d_F = 2(0.30)^2/0.004997 = 36.0$ m — at the LD6002's 1–2 m vital-signs stand-off the target sits in the *radiating near field*, which is why short-range mmWave work sometimes uses near-field focusing instead of the plain free-space $1/R^2$ model. (c) The same 30 cm aperture at 24 GHz: $d_F = 2(0.3)^2/0.01249 = 14.4$ m — dropping the frequency quadruples the far-field distance for a fixed physical aperture, since $d_F \propto 1/\lambda \propto f$.

---

## 5. Wave behaviour at boundaries

### 5.1 The impedance analogy: a wave is a voltage divider

When a wave crosses an interface between media of wave impedances $Z_1$ and $Z_2$, the boundary conditions ($\vec E_\parallel$ and $\vec H_\parallel$ continuous) give exactly the transmission-line result:

$$\Gamma = \frac{Z_2 - Z_1}{Z_2 + Z_1}, \qquad t = \frac{2Z_2}{Z_2+Z_1} = 1 + \Gamma$$

- $\Gamma$ — (voltage/field) reflection coefficient, dimensionless, generally complex
- $t$ — field transmission coefficient at the boundary, dimensionless
- $Z_1, Z_2$ — wave impedances of the two media, Ω ($Z = \sqrt{\mu/\varepsilon}$; for non-magnetic media $Z = Z_0/\sqrt{\varepsilon_r}$)

**Meaning:** a wave "sees" an impedance step exactly as a voltage wave on a 50 Ω cable sees a 75 Ω load: part reflects, part transmits, and the *field* obeys Kirchhoff-style addition at the boundary. If $Z_1 = Z_2$, $\Gamma = 0$ — **impedance matching = no reflection.**

**How to use it:** air ($Z_1 = 376.73$ Ω) onto a plastic radome with $\varepsilon_r = 2.5$ ($Z_2 = 376.73/1.581 = 238.3$ Ω):

$$\Gamma = \frac{238.3 - 376.73}{238.3 + 376.73} = \frac{-138.4}{615.0} = -0.225,\qquad |\Gamma|^2 = 0.0507.$$

5.1 % of the *power* reflects off each radome face; two faces ≈ 10 % — a real, budget-visible number.

### 5.2 Fresnel equations at normal incidence

With refractive indices $n_1, n_2$ ($n = c/v = \sqrt{\varepsilon_r\mu_r}$, dimensionless), normal incidence ($\theta_i=0$):

$$r = \frac{n_1 - n_2}{n_1 + n_2}, \qquad t = \frac{2n_1}{n_1+n_2}, \qquad R = |r|^2, \qquad T = \frac{n_2}{n_1}|t|^2 = 1-R$$

- $r, t$ — field (amplitude) coefficients, dimensionless
- $R$ — reflectance (fraction of *power* reflected), dimensionless
- $T$ — transmittance (fraction of power transmitted), dimensionless; $R+T=1$ for lossless media

([Wikipedia: Fresnel equations](https://en.wikipedia.org/wiki/Fresnel_equations); [HyperPhysics: Fresnel's equations](http://hyperphysics.phy-astr.gsu.edu/hbase/phyopt/freseq.html))

**Meaning:** $r$ is a *field* ratio (can be negative = 180° phase flip); $R$ is the power ratio you measure with a power meter. Never square $r$ twice.

**How to use it — air → glass:** $n_1=1$, $n_2=1.5$:

$$r = \frac{1-1.5}{1+1.5} = -0.200, \qquad R = (-0.2)^2 = 0.040 = 4.0\%, \qquad T = 96.0\%.$$

4 % per surface — the reason an antireflection-coated window and a radar radome both exist.

**How to use it — air → human skin at 60 GHz:** skin relative permittivity $\varepsilon_r \approx 8$ (real part at 60 GHz, [Acconeer radar principles](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)) gives $n_2 = \sqrt{8} = 2.828$:

$$r = \frac{1 - 2.828}{1 + 2.828} = -0.478, \qquad R = 0.228 = \mathbf{22.8\ \%}.$$

**The body reflects ~23 % of incident 60 GHz power at normal incidence** — that is why it is a good radar target (and why the skin is a *lossy* mirror, section 7.4).

### 5.3 Fresnel equations at oblique incidence

**Snell's law** (refraction):

$$n_1\sin\theta_i = n_2\sin\theta_t$$

- $\theta_i$ — angle of incidence from the normal, rad or degrees; $\theta_t$ — angle of transmission, same units

**Fresnel amplitude coefficients** (non-magnetic media, $\mu_1=\mu_2=\mu_0$):

$$r_s = \frac{n_1\cos\theta_i - n_2\cos\theta_t}{n_1\cos\theta_i + n_2\cos\theta_t} \qquad (\vec{E}\ \text{perpendicular to the plane of incidence})$$

$$r_p = \frac{n_2\cos\theta_i - n_1\cos\theta_t}{n_2\cos\theta_i + n_1\cos\theta_t} \qquad (\vec{E}\ \text{parallel to the plane of incidence})$$

$$R_s = |r_s|^2, \qquad R_p = |r_p|^2$$

- Subscripts $s$ (German *senkrecht*) and $p$ — the two independent linear polarizations; any oblique wave is a superposition of them
- Sign conventions for $r_p$ differ between textbooks by an overall minus; magnitudes $R_p$ are convention-independent

**Brewster's angle** — the angle at which $r_p = 0$ exactly:

$$\theta_B = \arctan\!\left(\frac{n_2}{n_1}\right)$$

**Meaning:** at $\theta_B$ a $p$-polarized wave is *fully transmitted*; the reflected wave is therefore purely $s$-polarized. This is polarization-by-reflection, used in polarizing sheets, and (with complex $\varepsilon$) as a *pseudo*-Brewster angle in lossy media such as skin.

**How to use it — air → glass at $\theta_i = 60^\circ$:**

$$\sin\theta_t = \frac{1\cdot\sin 60^\circ}{1.5} = \frac{0.8660}{1.5} = 0.5774 \;\Rightarrow\; \theta_t = 35.26^\circ,\ \cos\theta_i = 0.500,\ \cos\theta_t = 0.8165$$

$$r_s = \frac{(1)(0.500) - (1.5)(0.8165)}{(1)(0.500) + (1.5)(0.8165)} = \frac{-0.7247}{1.7247} = -0.420 \;\Rightarrow\; R_s = 17.7\%$$

$$r_p = \frac{(1.5)(0.500) - (1)(0.8165)}{(1.5)(0.500) + (1)(0.8165)} = \frac{-0.0665}{1.5665} = -0.0425 \;\Rightarrow\; R_p = 0.18\%$$

Nearly 100× difference between the two polarizations at the same angle — at $\theta_i=\theta_B=\arctan 1.5 = 56.31^\circ$, $R_p$ is exactly 0.

**How to use it — Brewster for air→skin** ($n_2 = 2.828$): $\theta_B = \arctan(2.828) = 70.5^\circ$. Grazing-ish incidence on a body therefore transmits $p$-polarization best and reflects $s$-polarization best.

### 5.4 Total internal reflection

Only possible going from dense to rare ($n_1 > n_2$). Set $\theta_t = 90^\circ$ in Snell's law:

$$\sin\theta_c = \frac{n_2}{n_1}$$

- $\theta_c$ — critical angle of incidence, rad/degrees

For $\theta_i > \theta_c$ there is no real $\theta_t$: the transmitted wave becomes evanescent (section 6.4), $|r| = 1$ but with a phase shift, and **all power returns** ([HyperPhysics: total internal reflection](https://hyperphysics.gsu.edu/hbase/phyopt/totint.html)).

**How to use it:**

| Interface | $n_1$ | $\theta_c = \arcsin(1/n_1)$ |
|---|---|---|
| glass → air | 1.50 | $\arcsin(0.667) = 41.8^\circ$ |
| water → air | 1.333 | $\arcsin(0.750) = 48.6^\circ$ |
| skin → air (60 GHz, $n=\sqrt{8}$) | 2.828 | $\arcsin(0.354) = 20.7^\circ$ |

Note the geometry: for *air → skin* (the radar's actual direction) total internal reflection is impossible ($n_1<n_2$); what happens instead is the "grazing-incidence threshold" — beyond ~75–80° incidence almost everything reflects anyway because $\cos\theta_i\to0$ in the Fresnel formulas ([Adekola et al., mmWave air–skin reflectance](https://doi.org/10.1590/2179-10742026v25i1297205)).

### 5.5 Standing waves and VSWR

Incident + reflected waves on the same side of the boundary interfere:

$$E_{\text{tot}} = E_0e^{\mathrm{i}kz}\left(1 + \Gamma e^{-2\mathrm{i}kz}\right) \;\Rightarrow\; |E|_{\max} = |E_0|(1+|\Gamma|),\quad |E|_{\min} = |E_0|(1-|\Gamma|)$$

maxima and minima are spaced $\lambda/2$ apart.

$$\text{VSWR} = \frac{|E|_{\max}}{|E|_{\min}} = \frac{1+|\Gamma|}{1-|\Gamma|}, \qquad |\Gamma| = \frac{\text{VSWR}-1}{\text{VSWR}+1}$$

$$\text{Return loss: } RL = -20\log_{10}|\Gamma| \ \ [\text{dB}], \qquad \text{Mismatch loss: } ML = -10\log_{10}(1-|\Gamma|^2)\ \ [\text{dB}]$$

- VSWR — voltage standing-wave ratio, dimensionless (1 = perfect match, ∞ = total reflection)
- $RL$ — dB, positive for passive loads; $RL = 20$ dB means reflected power is 1 % of incident
- $ML$ — dB of *delivered* power lost to reflection (not dissipated anywhere — it just goes back)

([Analog Devices: VSWR definition](https://www.analog.com/en/resources/technical-articles/voltage-standing-wave-ratio-definition-and-formula.html); [RF Cafe VSWR/RL tables](https://www.rfcafe.com/references/electrical/vswr.htm); [RF Engineer Network](https://rfengineer.net/vswr-return-loss/))

**Meaning:** VSWR is the standing-wave depth on the line/antenna; it is the impedance mismatch expressed as a measurable voltage ratio. The antenna band is conventionally where VSWR < 2.

**How to use it:**

| Given | Compute | Result |
|---|---|---|
| $\|\Gamma\| = 0.20$ | VSWR $=1.2/0.8$; $RL = -20\log_{10}0.2$; $ML = -10\log_{10}(0.96)$ | VSWR $=1.50$, $RL = 13.98$ dB, $ML = 0.18$ dB |
| VSWR $=2.0$ | $\|\Gamma\| = 1/3$; $RL = -20\log_{10}(1/3)$ | $\|\Gamma\| = 0.333$, $RL = 9.54$ dB |
| $\|\Gamma\| = 0.50$ | VSWR $=1.5/0.5$; $ML = -10\log_{10}0.75$ | VSWR $=3.00$, $RL = 6.02$ dB, $ML = 1.25$ dB |

The VSWR = 2 / $RL\approx9.5$ dB row is the universal "acceptable antenna match" rule of thumb.

---

### 5.6 Surface roughness: when does a boundary stop being a mirror?

A real wall or target is not a plane. The **Rayleigh criterion** declares a surface *specular* (mirror-like) when the extra path length from the bump relative to the smooth surface is below $\lambda/8$:

$$h_{\text{rms}} < \frac{\lambda}{8\cos\theta_i}$$

- $h_{\text{rms}}$ — root-mean-square surface height deviation, m
- $\theta_i$ — incidence angle from the normal, rad; $\lambda$ — m

Equivalently, the phase jitter $\Delta\varphi = (4\pi h_{\text{rms}}\cos\theta_i)/\lambda < \pi/2$. A rougher surface scatters energy into many directions (diffuse scattering) instead of a single specular reflection; in a roughness-modified Fresnel model the specular coefficient is damped by a factor $\rho_s = \exp[-8(\pi h_{\text{rms}}\cos\theta_i/\lambda)^2]$ ([Utah ECE 5325 lecture 8](https://span.ece.utah.edu/uploads/lecture08-s13.pdf)).

**Meaning for radar:** roughness is *relative to the wavelength*. The same painted wall is a mirror at 3 GHz and a diffuse scatterer at 60 GHz.

**How to use it:** a concrete wall with $h_{\text{rms}} = 2$ mm at normal incidence:

| Band | $\lambda$ | $\lambda/8$ | Roughness verdict |
|---|---|---|---|
| 3 GHz | 99.9 mm | 12.5 mm | 2 mm ≪ 12.5 mm → **specular** |
| 24 GHz | 12.49 mm | 1.56 mm | 2 mm > 1.56 mm → marginally **diffuse** |
| 60 GHz | 4.997 mm | 0.62 mm | 2 mm ≫ 0.62 mm → **diffuse scatterer** |

A 2 mm-rough concrete face therefore reflects coherently at 3 GHz but scatters incoherently at 60 GHz — the mmWave "specular glint from smooth objects only" behaviour seen in real radar data.

---

## 6. Propagation phenomena

### 6.1 Refraction

Refraction is the bending of a ray when the wave speed changes with position. At a single flat interface it is Snell's law (section 5.3); in a *graded* medium $\theta(z)$, the ray equation follows from Fermat's principle:

$$n_1\sin\theta_1 = n_2\sin\theta_2 = \text{const along a ray}$$

- $n$ — refractive index, dimensionless; $\theta$ — angle from the local normal, rad

**Meaning:** waves bend *toward* the slower (higher-$n$) medium. In the atmosphere, temperature/humidity gradients make $n$ depend on height (typically $n-1 \approx 3\times10^{-4}$ at the surface, decreasing with altitude), so rays curve downward — which is why radar "sees" slightly beyond the geometric horizon. Engineers fold this into an **equivalent Earth radius** $k_e = 4/3$ ([ITU-R P.526](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf): "an equivalent Earth radius of 8 500 km may be taken", i.e. $\tfrac43\times6371$ km).

**How to use it:** a ray leaving an antenna at $0.5^\circ$ depression with $k_e=4/3$ reaches the horizon at

$$d \approx \sqrt{2 k_e R_e h} = \sqrt{2(1.333)(6.371\times10^{6})(10)} = 4.12\times10^{3}\ \text{m} = 4.12\ \text{km}$$

for a 10 m antenna height — 14 % farther than the flat-Earth $\sqrt{2R_e h}=3.57$ km. Irrelevant for an 8 m LD2450 link, decisive for a 100 km link.

**Snell worked example (flat interface):** air → water ($n_2 = 1.333$) at $\theta_i = 30^\circ$:

$$\sin\theta_t = \frac{\sin 30^\circ}{1.333} = \frac{0.5}{1.333} = 0.3751 \;\Rightarrow\; \theta_t = 22.03^\circ.$$

### 6.2 Diffraction: Huygens–Fresnel

**Huygens–Fresnel principle:** every point on a wavefront is a secondary source of spherical wavelets; the field at any later point is the coherent sum (integral) of all wavelets reaching it ([Wikipedia: Huygens–Fresnel principle](https://en.wikipedia.org/wiki/Huygens%E2%80%93Fresnel_principle)). This is why waves bend around corners into the geometric shadow.

The quantitative version divides the wavefront into **Fresnel zones**: the $n$-th zone is the locus of points whose path from the source is $n\lambda/2$ longer than the direct path. Zone radius at distance $d_1$ from the source and $d_2$ from the observer:

$$r_n \approx \sqrt{\frac{n\lambda d_1 d_2}{d_1+d_2}}$$

- $r_n$ — radius of the $n$-th Fresnel zone, m; $\lambda$ — m; $d_1, d_2$ — m

**Meaning:** the first Fresnel zone must be clear of obstructions or the direct and diffracted fields interfere destructively. The classic rule: keep 60 % of the first Fresnel zone clear for "line of sight to behave like line of sight" ([UBC ECE 7860 lecture 3](https://people.ece.ubc.ca/~edc/7860/lectures/lec3.pdf); [ITU-R P.526 section 2.1](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf)).

**How to use it — 24 GHz vs 3 GHz clearance:** $d_1 = d_2 = 5$ m.

$$r_1(24\ \text{GHz}, \lambda=0.01249\ \text{m}) = \sqrt{\frac{(0.01249)(5)(5)}{10}} = \sqrt{0.03123} = 0.177\ \text{m}$$

$$r_1(3\ \text{GHz}, \lambda=0.09993\ \text{m}) = \sqrt{\frac{(0.09993)(25)}{10}} = \sqrt{0.2498} = 0.500\ \text{m}.$$

At 24 GHz you must keep the path clear to **±17.7 cm**; at 3 GHz, ±50 cm. Higher frequency = tighter clearance requirement — the exact opposite of the usual "higher frequency diffracts less" statement, and both are true: the *zone* shrinks with $\sqrt{\lambda}$, and the *shadow* behind an obstacle sharpens as $\lambda$ shrinks.

**Knife-edge diffraction.** For a single sharp obstacle of height $h$ above the TX–RX line, with distances $d_1$ (TX→edge) and $d_2$ (edge→RX), the dimensionless **Fresnel–Kirchhoff parameter** is

$$\nu = h\sqrt{\frac{2(d_1+d_2)}{\lambda\, d_1 d_2}}$$

- $\nu$ — dimensionless; $h$ — clearance of the edge above the line of sight, m (negative if the edge is below)

The diffracted field is the complex Fresnel integral $F(\nu) = \frac{1+\mathrm{i}}{2}\int_\nu^\infty e^{-\mathrm{i}\pi t^2/2}dt$, giving loss $G_d = 20\log_{10}|F(\nu)|$ dB, with the landmark values $G_d(0) = -6$ dB (edge exactly on the line of sight → half power), $G_d(\nu\lesssim-1)\approx0$, and $\approx-20\log_{10}(0.5-0.4\nu)$ deep in shadow ([Utah ECE 5325 lecture 8](https://span.ece.utah.edu/uploads/lecture08-s13.pdf); [UBC lecture 3](https://people.ece.ubc.ca/~edc/7860/lectures/lec3.pdf)).

**How to use it:** 24 GHz ($\lambda = 0.01249$ m), $d_1 = d_2 = 10$ m, edge height $h = 1$ m:

$$\nu = 1\cdot\sqrt{\frac{2(20)}{(0.01249)(100)}} = \sqrt{\frac{40}{1.249}} = \sqrt{32.0} = 5.66 \;\Rightarrow\; \text{deep shadow, } G_d \lesssim -20\ \text{dB}.$$

With $h = 0.3$ m: $\nu = 1.70$, loss ≈ −10 dB. With $h=0$: −6 dB. Doubling the frequency at fixed geometry multiplies $\nu$ by $\sqrt2$, i.e. roughly 1.4× the diffraction loss — mmWave links are much less forgiving of obstacle grazing.

### 6.3 Scattering regimes: Rayleigh, Mie, geometric optics

When a wave meets an object of radius $r$, the regime is set by the **size parameter**

$$x = \frac{2\pi r}{\lambda} = \frac{2\pi r f}{c}$$

- $x$ — dimensionless size parameter; $r$ — scatterer radius, m; $\lambda$ — m (some texts use $x = \pi D/\lambda$ with diameter $D$ — identical)

| Regime | Condition | Behaviour | Cross-section scaling |
|---|---|---|---|
| **Rayleigh** | $x \ll 1$ | induced dipole re-radiates; isotropic-ish, strong $\lambda$ dependence | $\sigma_s = \frac{8\pi}{3}k^4 r^6\left|\frac{m^2-1}{m^2+2}\right|^2 \propto \frac{r^6}{\lambda^4}$ |
| **Mie (resonance)** | $x \sim 1$ | complex multipole resonances, strong forward scattering | oscillates around $\sim2\pi r^2$ |
| **Geometric optics** | $x \gg 1$ | specular reflection + shadowing; ray methods valid | $\sigma \to \pi r^2$; $Q_{\text{ext}}\to2$ (extinction paradox) |

- $\sigma_s$ — scattering cross-section, m²; $k = 2\pi/\lambda$ rad/m; $m$ — complex refractive index of the particle relative to the host (dimensionless); $Q_{\text{ext}} = \sigma_{\text{ext}}/(\pi r^2)$ — extinction efficiency

([Durham rain-attenuation paper](https://durham-repository.worktribe.com/preview/1206086/35895.pdf) section 3.2.2 for the $X=\pi D/\lambda$ regime map; [ITU-R P.838-3](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf) for the fitted engineering form; [TelecomCalculators regime summary](https://telecomcalculators.com/calculators/rf-wireless-propagation/rain-attenuation/))

**Why 24 GHz attenuates in rain more than 3 GHz — full worked answer.**

*Step 1 — locate the regimes.* Raindrop radii span 0.25–2.5 mm (Marshall–Palmer distribution). Take $r = 1$ mm.

$$x_{3\,\text{GHz}} = \frac{2\pi(10^{-3})}{0.09993} = 0.063 \ (\text{Rayleigh}), \qquad x_{24\,\text{GHz}} = \frac{2\pi(10^{-3})}{0.01249} = 0.503 \ (\text{Mie transition})$$

*Step 2 — Rayleigh cross-sections.* With $| (m^2-1)/(m^2+2)|^2 \approx 0.9$ for liquid water at microwaves (from $\varepsilon \approx 34-\mathrm{i}36$ at 24 GHz, section 7.4):

$$\sigma_s(3\ \text{GHz}) = \frac{8\pi}{3}(62.9)^4(10^{-3})^6(0.9) = 8.38\times1.56\times10^{7}\times10^{-18}\times0.9 = 1.18\times10^{-10}\ \text{m}^2$$

$$\sigma_s(24\ \text{GHz}) = \frac{8\pi}{3}(503.1)^4(10^{-3})^6(0.9) = 8.38\times6.41\times10^{10}\times10^{-18}\times0.9 = 4.84\times10^{-7}\ \text{m}^2$$

$$\frac{\sigma_s(24)}{\sigma_s(3)} = 4.1\times10^{3} \approx \left(\frac{24}{3}\right)^4 = 4096.$$

The $f^4$ law alone gives a **4000× larger scattering cross-section** at 24 GHz — and at 24 GHz the drop is leaving the Rayleigh regime so Mie resonance pushes it even higher.

*Step 3 — the engineering number (ITU-R P.838-3).* Specific attenuation follows the power law

$$\gamma_R = k R^{\alpha} \quad [\text{dB/km}]$$

- $\gamma_R$ — specific attenuation, dB/km; $R$ — rain rate, mm/h; $k,\alpha$ — frequency- and polarization-dependent coefficients (dimensionless)

From [ITU-R P.838-3 Table 5](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf), horizontal polarization: at 3 GHz $k = 1.390\times10^{-4}$, $\alpha = 1.2322$; at 24 GHz $k = 0.1425$, $\alpha = 1.0101$. For heavy rain $R = 25$ mm/h:

$$\gamma_R(3\ \text{GHz}) = 1.390\times10^{-4}\times25^{1.2322} = 1.390\times10^{-4}\times52.8 = 7.3\times10^{-3}\ \text{dB/km}$$

$$\gamma_R(24\ \text{GHz}) = 0.1425\times25^{1.0101} = 0.1425\times25.8 = 3.68\ \text{dB/km}$$

$$\frac{\gamma_R(24)}{\gamma_R(3)} = 505.$$

**Answer to the exam question:** because at 3 GHz raindrops are electrically small ($x=0.063$, Rayleigh, $\sigma\propto f^4$) while at 24 GHz they are comparable to the wavelength ($x\approx0.5$, Mie), the scattering cross-section per drop grows by ~4000× and the fitted ITU coefficients grow by ~500× in $\gamma_R$ for the same rain rate. Over a 1 km path that is 3.7 dB vs 0.007 dB.

**Why the human body is Mie/geometric, not Rayleigh:** a torso of radius $r \approx 0.25$ m gives

$$x_{24\,\text{GHz}} = \frac{2\pi(0.25)}{0.01249} = 126, \qquad x_{60\,\text{GHz}} = \frac{2\pi(0.25)}{0.004997} = 314.$$

Both $\gg1$ → **geometric optics**: specular-ish reflection from the front surface, a shadow behind it, $\sigma \approx \pi r^2 \approx 0.20$ m² for a 25 cm-radius cylinder cross-section (actual chest RCS at mmWave is typically 0.2–1 m² depending on aspect and wetness). A 1 mm chest-wall displacement is $x_{\text{motion}} = 2\pi(0.5\ \text{mm})/\lambda = 0.25$ at 60 GHz — small compared with the target but *large compared with the wavelength in phase terms* (section 4.1: 144° of phase), which is precisely how a vital-signs radar works.

### 6.4 Absorption, attenuation in dB, Beer–Lambert

A lossy medium has complex permittivity $\hat\varepsilon = \varepsilon' - \mathrm{i}\varepsilon''$ (section 7.1), so the wave number becomes complex $k = \beta - \mathrm{i}\alpha$ and the field decays as $e^{-\alpha z}$:

$$E(z) = E_0 e^{-\alpha z} \quad\Rightarrow\quad \text{power} \propto e^{-2\alpha z}$$

$$A_{\text{dB}} = 10\log_{10}\frac{P_{\text{in}}}{P_{\text{out}}} = 20\log_{10}e^{\alpha L} = 8.686\,\alpha L = \frac{4.343\,L}{d_a}$$

- $A_{\text{dB}}$ — attenuation, dB; $\alpha$ — amplitude attenuation constant, Np/m; $L$ — path length, m; $d_a = 1/\alpha$ — amplitude decay length, m
- 1 neper = 8.686 dB (amplitude), so 4.343 = $10\log_{10}e$

**Decibel definition (memorize both forms):**

$$P\text{ in dB: } \Delta = 10\log_{10}\frac{P_2}{P_1}, \qquad \text{field in dB: } \Delta = 20\log_{10}\frac{E_2}{E_1}$$

**How to use it:** (a) 10 dB/km over a 250 m indoor link: $A = 10\times0.25 = 2.5$ dB → power ratio $10^{0.25} = 1.78$, i.e. 44 % of the power lost. (b) A field falling from 10 V/m to 1 V/m: $20\log_{10}(0.1) = -20$ dB (power ratio 0.01 — 100×). (c) $e^{-\alpha L}$ with $\alpha L = 1$ Np → 8.686 dB.

### 6.5 Inverse square law (derived)

An isotropic source of power $P$ [W] radiates uniformly in all directions. By energy conservation, the same total power crosses any concentric sphere ([Northwestern radiative-transfer notes](https://faculty.wcas.northwestern.edu/yoram/teaching/23astron441CP2013/00web/01papers/rlChap1.pdf); [MIT 2.71 optics solutions](https://ocw.mit.edu/courses/2-71-optics-spring-2009/cccec858e2885efcddc225f264f58530_MIT2_71S09_gsol1.pdf)):

$$P = \oint_S \vec{S}\cdot d\vec{A} = S(r)\cdot 4\pi r^2 = \text{const}$$

$$\boxed{S(r) = \frac{P}{4\pi r^2}}$$

- $S(r)$ — power flux density at radius $r$, W/m²; $P$ — radiated power, W; $r$ — m

Because $S \propto E_0^2$ (section 3.6), the **field amplitude** falls as $1/r$:

$$E_0(r) = \frac{\sqrt{2 Z_0 P}}{2\sqrt{\pi}\, r} \propto \frac{1}{r}$$

**Meaning:** $1/r^2$ in *intensity* is just geometry — the same energy spread over a sphere whose area grows as $r^2$. It is not a property of light; it is a property of three-dimensional space.

**How to use it:** 1 mW at 1 m → $S = 7.96\times10^{-5}$ W/m² (computed in section 3.6). At 3 m:

$$S = \frac{10^{-3}}{4\pi(3)^2} = 8.84\times10^{-6}\ \text{W/m}^2 = \frac{7.96\times10^{-5}}{9}$$

exactly 1/9 (−9.54 dB) of the 1 m value: doubling/tripling distance costs $20\log_{10}n$ dB for amplitude $\propto1/r$ — 6.02 dB per doubling. In *radar* the wave makes the trip twice, so received power goes as $1/R^4$ (section 8.4): 12.04 dB per doubling.

### 6.6 Extinction

Extinction = scattering + absorption of power from the beam:

$$\sigma_{\text{ext}} = \sigma_{\text{sca}} + \sigma_{\text{abs}} \quad [\text{m}^2], \qquad Q_{\text{ext}} = \frac{\sigma_{\text{ext}}}{\pi r^2}$$

For a population with number density $n(r)$ [m⁻³ m⁻¹] the volume extinction coefficient is

$$\beta_{\text{ext}} = \int_0^\infty n(r)\,\sigma_{\text{ext}}(r)\,dr \quad [\text{m}^{-1}]$$

and the beam obeys **Beer–Lambert**:

$$I(L) = I_0 e^{-\beta_{\text{ext}} L}, \qquad A_{\text{dB}} = 4.343\,\beta_{\text{ext}} L$$

- $I$ — irradiance, W/m²; $\beta_{\text{ext}}$ — m⁻¹; $L$ — m

**Meaning:** "extinction" is what a *transmission* link measures (how much beam is lost); "scattering cross-section" is what a *radar* measures (how much is redirected back). Same $\sigma_{\text{ext}}$, two different questions.

**How to use it:** rain with $\beta_{\text{ext}} = 4\times10^{-4}$ m⁻¹ (from section 6.3 step 3: 3.68 dB/km = $4.343\times\beta\times1000$ → $\beta = 8.5\times10^{-4}$ m⁻¹ at 24 GHz, 25 mm/h). Over a 500 m path:

$$A = 4.343\times(8.5\times10^{-4})\times500 = 1.84\ \text{dB}.$$

Also note the **extinction paradox**: as $x\to\infty$, $Q_{\text{ext}}\to2$, not 1 — a large particle removes twice its geometric cross-section from the beam (one "shadow" worth of absorption/reflection plus one worth of diffraction).

---

### 6.7 Atmospheric gas absorption (the 60 GHz oxygen band)

Molecules with permanent magnetic dipole moments (O₂) or permanent electric dipoles (H₂O) absorb at discrete rotational lines; at sea-level pressure collisional (pressure) broadening smears neighbouring lines into bands. ITU-R [P.676](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.676-13-202208-I%21%21PDF-E.pdf) gives the specific attenuation as a line-by-line sum:

$$\gamma = \gamma_O + \gamma_W = 0.1820\,f\,N''(f)\quad [\text{dB/km}]$$

- $\gamma$ — total gaseous specific attenuation, dB/km; $\gamma_O$ — dry-air (O₂ + pressure-induced N₂ + Debye) part, dB/km; $\gamma_W$ — water-vapour part, dB/km
- $f$ — frequency, GHz; $N''(f)$ — imaginary part of the frequency-dependent complex refractivity (dimensionless)

**Meaning:** between ~57 and 64 GHz the oxygen fine-structure lines merge into one broad absorption complex peaking right at 60 GHz; water vapour has its own resonance at 22.2 GHz and rises again above 150 GHz. ([ITU-R P.676 benchmark values](https://telecomcalculators.com/calculators/rf-wireless-propagation/atmospheric-attenuation/); [Grass et al., 60 GHz ISM overview](https://doi.org/10.1017/s1759078711000249))

**Standard atmosphere (1013.25 hPa, 15 °C, 7.5 g/m³) benchmark:**

| $f$ | $\gamma_O$ | $\gamma_W$ | $\gamma_{\text{total}}$ | Character |
|---|---|---|---|---|
| 10 GHz | 0.008 dB/km | 0.005 dB/km | 0.013 dB/km | window |
| 24 GHz | ~0.03 dB/km | ~0.06 dB/km | **≈0.1 dB/km** | between the 22.2 GHz H₂O peak and the 28 GHz window |
| 60 GHz | 15.10 dB/km | 0.22 dB/km | **15.32 dB/km** | O₂ absorption peak |
| 94 GHz | 0.06 dB/km | 0.45 dB/km | 0.51 dB/km | W-band window |

**How to use it:** over a **10 m** indoor vitals-sensing path at 60 GHz,

$$A_{\text{gas}} = 15.32\ \text{dB/km} \times 0.010\ \text{km} = 0.15\ \text{dB}$$

— irrelevant (1.5 % of power). Over **1 km**: $15.3$ dB — an insurmountable link-budget penalty, and over 5 km, 77 dB. At 24 GHz the same 10 m costs $0.001$ dB. **Two consequences for this project:** (i) LD6002 (≈60 GHz) is inherently a *short-range* sensor — the atmosphere itself enforces it, on top of the $1/R^4$ radar law; (ii) the O₂ band is the reason 60 GHz was chosen for short-range, spatially reuseable, low-intercept links (attenuation is a feature, not a bug). LD2450 (24 GHz) sits in a near-transparent atmospheric window, which is why 24 GHz is the automotive/presence band.

---

## 7. Interaction of RF with matter

### 7.1 Dielectric constant and permittivity

$$\vec{D} = \varepsilon_0\varepsilon_r\vec{E}, \qquad \varepsilon_r(\omega) = \varepsilon'(\omega) - \mathrm{i}\varepsilon''(\omega), \qquad \tan\delta = \frac{\varepsilon''}{\varepsilon'}$$

- $\varepsilon_r$ — relative permittivity (dielectric constant), dimensionless
- $\varepsilon'$ — storage (real) part; $\varepsilon''$ — loss (imaginary) part
- $\tan\delta$ — loss tangent, dimensionless (material "how lossy am I" figure of merit)
- $n = \sqrt{\varepsilon_r\mu_r}$ — refractive index (non-magnetic: $n\approx\sqrt{\varepsilon_r}$)

**Meaning:** $\varepsilon'$ tells you how much the material polarizes (slows the wave, sets reflection), $\varepsilon''$ tells you how much field energy it converts to heat. Convention note: some engineering texts write $\varepsilon_r = \varepsilon' + \mathrm{i}\varepsilon''$ with $e^{-\mathrm{i}\omega t}$; check the sign convention before trusting a tabulated imaginary part.

**How to use it:** $\varepsilon_r = 8$ at 60 GHz for skin → $n = 2.83$, $Z = 376.73/2.83 = 133$ Ω, and $R = |(1-2.83)/(1+2.83)|^2 = 22.8\%$ (section 5.2).

### 7.2 Conductors vs dielectrics

| Property | Conductor (Cu, Al, body fluids) | Dielectric (plastic, drywall, air) |
|---|---|---|
| Free carriers | many ($N_f\sim10^{28}$ m⁻³) | essentially none |
| $\sigma$ | $\sim10^{7}$ S/m | $\lesssim10^{-10}$ S/m |
| $\varepsilon_r$ | not meaningful as a real constant; use $\sigma$ | 1.0–10 real, small $\tan\delta$ |
| Behaviour at 24/60 GHz | reflective, skin-effect limited | transmissive, small reflection |
| Model | Drude ($\omega_0=0$) | Lorentz ($\omega_0\gg\omega$, section 2.4) |

The crossover criterion for "good conductor" at frequency $\omega$ is $\sigma/(\omega\varepsilon_0\varepsilon_r) \gg 1$. **How to use it:** copper at 60 GHz: $\sigma/(\omega\varepsilon_0) = 5.8\times10^{7}/(3.77\times10^{11}\times8.85\times10^{-12}) = 5.8\times10^{7}/3.34 = 1.7\times10^{7} \gg1$ → excellent conductor. Drywall ($\sigma\approx10^{-4}$ S/m) at 60 GHz: $10^{-4}/3.34 = 3\times10^{-5}\ll1$ → pure dielectric.

### 7.3 Skin depth

Inside a good conductor the field (and current density) decays exponentially:

$$J(z) = J_0 e^{-z/\delta}, \qquad \boxed{\ \delta = \sqrt{\frac{2\rho}{\omega\mu}} = \sqrt{\frac{1}{\pi f \mu \sigma}}\ }$$

- $\delta$ — skin depth (1/e depth for *amplitude*), m
- $\rho$ — resistivity, Ω·m ($\rho = 1/\sigma$)
- $\omega = 2\pi f$ — rad/s; $f$ — Hz
- $\mu = \mu_0\mu_r$ — permeability, H/m ($\mu_r\approx1$ for Cu/Al)
- $\sigma$ — conductivity, S/m

Related: **surface resistance** $R_s = \dfrac{1}{\sigma\delta} = \sqrt{\dfrac{\pi f\mu}{\sigma}}$ [Ω/sq]; absorption through thickness $t$: $A_{\text{dB}} \approx 8.686\,t/\delta$.

([Wikipedia: skin effect](https://en.wikipedia.org/wiki/Skin_effect); [turn2engineering skin-depth calculator](https://turn2engineering.com/calculators/skin-depth-calculator); [engicalchub guide](https://engicalchub.com/guides/skin-depth-guide/); [RF Engineer Network](https://rfengineer.net/rf-fundamentals/skin-effect/))

**Meaning:** time-varying fields induce eddy currents whose own field cancels the driving field inside the metal; only a thin surface layer carries current. The depth scales as $1/\sqrt{f}$: ten times the frequency → 3.16× thinner layer.

**How to use it — copper,50 Hz (mains) vs 60 GHz (LD6002), $\rho = 1.68\times10^{-8}$ Ω·m, $\mu_r = 1$:**

At 50 Hz, $\omega\mu = 2\pi(50)(1.2566\times10^{-6}) = 3.948\times10^{-4}$:

$$\delta_{50} = \sqrt{\frac{2(1.68\times10^{-8})}{3.948\times10^{-4}}} = \sqrt{8.51\times10^{-5}} = 9.23\times10^{-3}\ \text{m} = \mathbf{9.23\ mm}$$

At 60 GHz, $\omega\mu = 2\pi(6\times10^{10})(1.2566\times10^{-6}) = 4.738\times10^{5}$:

$$\delta_{60} = \sqrt{\frac{2(1.68\times10^{-8})}{4.738\times10^{5}}} = \sqrt{7.09\times10^{-14}} = 2.66\times10^{-7}\ \text{m} = \mathbf{0.266\ \mu m}$$

Check by scaling: $\delta_{60} = \delta_{50}/\sqrt{1.2\times10^{9}} = 9.23\ \text{mm}/3.46\times10^{4} = 0.267$ µm ✓ (values in µm for copper: 9 220 at 50 Hz, 65 at 1 MHz, 2.06 at 1 GHz, 0.266 at 60 GHz).

**Consequences:**
- A **1 µm** copper film at 60 GHz gives $A = 8.686\times10^{-6}/2.66\times10^{-7} = 32.7$ dB of absorption alone — before counting reflection (which is ~99.9 % anyway). Metal is opaque.
- A 35 µm PCB trace at 60 GHz uses only $35/0.266 = 132$ skin depths of its thickness — effectively the whole trace, but at 50 Hz the same trace uses 0.0038 δ and the current fills it uniformly.
- $R_s$(60 GHz) $= 1/[(5.8\times10^{7})(2.66\times10^{-7})] = 0.065$ Ω/sq — why RF traces are plated and why hollow waveguides are legal.

### 7.4 Why the human body reflects mmWave: water and complex permittivity

The body is ~60 % water by mass, and water is a *polar* molecule: its permanent dipole moment $\approx1.85$ D tries to follow the field. The follow-up fails as frequency approaches the dipolar relaxation rate — described by the **Debye relaxation** ([LSBU water complex dielectric](https://water.lsbu.ac.uk/water/complex_dielectric.html); [Ellison et al. 2007](https://doi.org/10.1063/1.2360986); [Kaatze & Uhlendorf 1981](https://doi.org/10.1524/zpch.1981.126.2.151)):

$$\hat\varepsilon_r(\omega) = \varepsilon_\infty + \frac{\varepsilon_s - \varepsilon_\infty}{1 + \mathrm{i}\omega\tau_D}$$

- $\varepsilon_s = 78.4$ — static (low-frequency) relative permittivity of water at 25 °C, dimensionless
- $\varepsilon_\infty = 5.16$ — high-frequency ("optical") limit of the microwave dispersion
- $\tau_D = 8.27$ ps — Debye relaxation time at 25 °C, s
- $\omega$ — rad/s; relaxation frequency $f_R = 1/(2\pi\tau_D) = 19.3$ GHz

**How to use it — water at 24 GHz:** $\omega\tau_D = (1.508\times10^{11})(8.27\times10^{-12}) = 1.247$

$$\hat\varepsilon_r = 5.16 + \frac{73.24}{1 + \mathrm{i}1.247} = 5.16 + \frac{73.24(1-\mathrm{i}1.247)}{2.555} = \mathbf{33.8 - \mathrm{i}35.7}$$

**Water at 60 GHz:** $\omega\tau_D = (3.770\times10^{11})(8.27\times10^{-12}) = 3.118$

$$\hat\varepsilon_r = 5.16 + \frac{73.24(1-\mathrm{i}3.118)}{10.72} = \mathbf{12.0 - \mathrm{i}21.3}$$

Both are large, lossy complex numbers. Consequences:

1. **Big impedance mismatch with air** → strong reflection. Using $n=\sqrt{|\hat\varepsilon|}$: at 24 GHz $|\hat\varepsilon| = 49.2 \Rightarrow n\approx7.0$; at 60 GHz $|\hat\varepsilon| = 24.4 \Rightarrow n\approx4.9$. Then $R = |(1-n)/(1+n)|^2$ gives ≈59 % and ≈50 % respectively — the same order as the published air–skin values of **~48 % at 24 GHz** and **37–48 % across 24–94 GHz** from Cole–Cole tissue modelling ([Adekola et al. 2026](https://doi.org/10.1590/2179-10742026v25i1297205)) and the measured **~61.5 % at 80–100 GHz** skin reflectance ([PMC7085580](https://pmc.ncbi.nlm.nih.gov/articles/PMC7085580/)). Practical radar tables use the real part only: skin $\varepsilon'\approx8$ at 60 GHz → 22 % ([Acconeer](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)).
2. **Enormous loss tangent** ($\tan\delta \approx 1.06$ at 24 GHz) → the wave is absorbed within a fraction of a millimetre. Penetration depth at 60 GHz is **0.5–1 mm** ([Adekola et al.](https://doi.org/10.1590/2179-10742026v25i1297205)); at 24 GHz a few mm. Radar sees the *surface* of the body, not inside it — but that surface moves with the chest wall, which is all a vital-signs radar needs.
3. **Dispersion across the band:** $\hat\varepsilon$ changes markedly between 24 and 60 GHz, so reflectivity and penetration are frequency-dependent — you cannot carry a 24 GHz calibration to a 60 GHz sensor.

### 7.5 Reflectivity of materials: the table concept

For a wave crossing from medium 1 to medium 2 at normal incidence, the *power* reflectivity is

$$\gamma = \left(\frac{\sqrt{\varepsilon_1} - \sqrt{\varepsilon_2}}{\sqrt{\varepsilon_1} + \sqrt{\varepsilon_2}}\right)^2 = \left(\frac{n_1-n_2}{n_1+n_2}\right)^2$$

([Acconeer radar principles, Table 1](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html) — values below at 60 GHz, air on the left)

| Material | $\text{Re}(\varepsilon_r)$ @ 60 GHz | $\gamma$ vs air |
|---|---|---|
| Air | 1 | 0 |
| Textile (clothing) | 2.0 | 0.029 |
| Polypropylene | 2.2 | 0.038 |
| Polyethylene | 2.3 | 0.042 |
| Wood | 2.4 | 0.046 |
| ABS plastic | 2.5–4.0 | 0.05–0.11 |
| Plaster / drywall | 2.7 | 0.059 |
| Polycarbonate | 2.75 | 0.06 |
| Concrete | 4.0 | 0.11 |
| Phone glass | 6.9 | 0.20 |
| Human skin | 8 | 0.22 |
| Water | 11.1 | 0.28 |
| Metal | (conductor) | 1.00 |

**How to use it — verify two rows.** Textile $\varepsilon_r = 2$: $\sqrt2 = 1.414$, $\gamma = [(1-1.414)/(1+1.414)]^2 = (0.414/2.414)^2 = 0.1715^2 = 0.0294$ ✓. Concrete $\varepsilon_r = 4$: $\sqrt4 = 2$, $\gamma = [(1-2)/(1+2)]^2 = (1/3)^2 = 0.111$ ✓.

**Reading the table:** every air→material boundary costs a few percent of power; the *material itself* then absorbs according to $\varepsilon''$ (not shown). Clothing, plaster and plastic are nearly transparent; skin and water are the strong reflectors; metal is total.

### 7.6 Why radar sees through paint and clothing but not through metal

**(a) Through clothing:** a shirt is $\varepsilon_r\approx2$ with tiny $\tan\delta$ — 2.9 % reflection at the fabric face, negligible absorption over 1 mm of cloth. The wave continues to the skin, which reflects 22–48 %. Net: clothing is an anti-reflection-coating-sized nuisance, not a barrier. (Airport mmWave body scanners exploit exactly this: they image the skin and any concealed object with different $\varepsilon$.)

**(b) Through wall paint / plaster / drywall:** $\varepsilon_r\approx2.7$, low loss. Two interfaces (air→paint, paint→air inside) cost ~12 % total power; a 12 mm plasterboard sheet at 24 GHz adds well under 1 dB of absorption. This is why mmWave presence sensors work through enclosures ([TI, "Leveraging the 60-GHz RF band"](https://www.ti.com/lit/wp/spry328/spry328.pdf): "detect people and objects through a variety of materials such as glass and drywall").

**(c) Not through metal:** for $\omega\ll\omega_p$ (section 2.5) $\varepsilon_r<0$, so $k$ is imaginary and the field decays over $\delta = 0.266$ µm at 60 GHz (section 7.3). Reflection is $R = 1-4Z_1/|Z_2|\to1$ (essentially 100 %), and what little enters dies within a quarter micron. A metal foil 1 µm thick is already a 99.99 % mirror at 60 GHz. **There is no "seeing through metal" at these frequencies** — the only routes are diffraction around the object (section 6.2) or a much lower frequency (below ~100 MHz for thin steel).

**(d) The trade-off, stated once:** lower frequency penetrates obstacles better but diffracts more, resolves worse, and needs bigger antennas; higher frequency (60 GHz) reflects more from surfaces, penetrates less, but gives $\lambda/2 \approx 2.5$ mm angular resolution and 2.5× the phase sensitivity to chest motion (section 4.1). This is the central design axis between LD2450 (24 GHz, longer range, better penetration) and LD6002-class (60 GHz, shorter range, finer resolution).

---

### 7.7 Penetration depth in a lossy dielectric (not the same as skin depth)

For a *dielectric* (not a good conductor) the decay comes from $\varepsilon''$, and the field attenuation constant at normal incidence into a lossy half-space is

$$\alpha = \frac{\omega}{c}\,\text{Im}\!\left(\sqrt{\hat\varepsilon_r}\right), \qquad \delta_{\text{pen}} = \frac{1}{\alpha} \quad\text{(field 1/e depth)}$$

- $\alpha$ — amplitude attenuation constant, Np/m; $\delta_{\text{pen}}$ — penetration depth, m
- $\hat\varepsilon_r = \varepsilon'-\mathrm{i}\varepsilon''$ — complex relative permittivity (section 7.1); $\omega$ — rad/s

Note the two conventions to keep straight: in a **conductor** the same mathematics gives $\delta = \sqrt{2\rho/\omega\mu}$ (section 7.3) because loss is *conduction* ($\sigma$ dominates); in a **dielectric** loss is $\varepsilon''$ (dipolar relaxation). And $1/\alpha$ is the *field* 1/e depth; the *intensity* falls as $e^{-2\alpha z}$, so the power 1/e depth is $\delta_{\text{pen}}/2$. Vendor datasheets mix these freely — always check which one a "penetration depth" number uses.

**How to use it — 60 GHz into skin:** with $\hat\varepsilon_r \approx 12-\mathrm{i}21$ from section 7.4, take the principal square root (polar form, then Cartesian):

$$|\hat\varepsilon_r| = \sqrt{12^2+21^2} = 24.2,\quad \arg = \arctan(-21/12) = -60.3^\circ \;\Rightarrow\; \sqrt{\hat\varepsilon_r} = 4.92\,e^{-30.1^\circ} = 4.26 - \mathrm{i}2.47$$

$$\alpha = \frac{(3.770\times10^{11})}{(2.998\times10^{8})}(2.47) = 1258\times2.47 = 3107\ \text{Np/m}$$

$$\delta_{\text{pen}} = \frac{1}{3107} = 3.2\times10^{-4}\ \text{m} = \mathbf{0.32\ mm\ (field)},\quad \text{power 1/e depth} = 0.16\ \text{mm}.$$

Published dosimetry for skin at 60 GHz gives **0.5–1 mm** penetration ([Adekola et al.](https://doi.org/10.1590/2179-10742026v25i1297205)) — same order, with the difference explained by the shallower $\varepsilon''$ of the cornified outer layer versus bulk water (section 7.4 note 3). **The operational consequence:** 60 GHz radar interacts only with the skin surface and its motion; 24 GHz penetrates several millimetres. Neither reaches the lungs or blood directly — vital signs are read from the *mechanical displacement* of the reflecting surface (section 4.1), not from absorbed energy.

---

## 8. Thermal physics of sensing

### 8.1 Blackbody radiation, Planck's law, Wien, Stefan–Boltzmann

A blackbody is a perfect absorber/emitter. **Planck's law** (spectral radiance per unit frequency):

$$B_\nu(\nu, T) = \frac{2h\nu^3}{c^2}\frac{1}{e^{h\nu/kT}-1} \quad [\text{W}\,\text{m}^{-2}\text{Hz}^{-1}\text{sr}^{-1}]$$

- $B_\nu$ — spectral radiance, W per m² per Hz per steradian
- $\nu$ — frequency, Hz; $T$ — absolute temperature, K; $h$ — J·s; $k$ — J/K; $c$ — m/s

([OpenStax University Physics Vol. 3 section 6.1](https://openstax.org/books/university-physics-volume-3/pages/6-1-blackbody-radiation); [Wikipedia: Planck's law](https://en.wikipedia.org/wiki/Planck%27s_law))

**Two limits you must know by heart:**

- **Rayleigh–Jeans (classical)**: $hf \ll kT$ → $e^{hf/kT}-1 \approx hf/kT$, so $B_\nu \approx \dfrac{2\nu^2 kT}{c^2}$ — linear in $T$, independent of $h$. Valid for all radar frequencies at room temperature.
- **Wien**: $hf \gg kT$ → $B_\nu \approx \dfrac{2h\nu^3}{c^2}e^{-hf/kT}$.

**Wien displacement law** (peak of the spectrum vs temperature):

$$\lambda_{\max} T = 2.8978\times10^{-3}\ \text{m·K}$$

**Stefan–Boltzmann law** (total emitted power per unit area):

$$\langle S\rangle = \sigma_{\text{SB}} T^4, \qquad \sigma_{\text{SB}} = \frac{2\pi^5k^4}{15c^2h^3} = 5.670374\times10^{-8}\ \text{W}\,\text{m}^{-2}\text{K}^{-4}$$

**How to use them:**

1. *Peak of human thermal emission:* $\lambda_{\max} = 2.8978\times10^{-3}/310 = 9.35\ \mu$m (mid/far IR) — the design band of thermal cameras, and utterly unrelated to 24 GHz radar.
2. *Rayleigh–Jeans check at 24 GHz:* $hf/kT$ at 300 K $=1.590\times10^{-23}/(1.381\times10^{-23}\times300) = 3.84\times10^{-3}\ll1$ ✓, so $B_\nu \approx 2(2.4\times10^{10})^2(4.14\times10^{-21})/(8.99\times10^{16}) = 5.3\times10^{-17}$ W m⁻² Hz⁻¹ sr⁻¹.
3. *Net radiative loss of a person:* skin $T_s = 310$ K, room $T_a = 293$ K, area $A = 1.7$ m², emissivity $\epsilon\approx0.98$:
   $$\sigma_{\text{SB}}T_s^4 = 5.670\times10^{-8}(310)^4 = 524\ \text{W/m}^2,\quad \sigma_{\text{SB}}T_a^4 = 466\ \text{W/m}^2$$
   $$P_{\text{net}} = \epsilon A(524-466) = 0.98\times1.7\times58 = 97\ \text{W}.$$
   Gross emission is huge, but the room radiates back almost as much — the net ~100 W matches the textbook human heat balance.

**Why this section is in a radar document:** the same $kT$ that drives radiative heat balance *is* the receiver noise floor (section 8.2). Thermal physics and radar range are the same subject.

### 8.2 Johnson–Nyquist noise: the $kTB$ derivation sketch

**Statement (one-sided, available power):**

$$\boxed{P_n = kTB} \qquad \Longleftrightarrow \qquad \overline{v_n^2} = 4kTRB$$

- $P_n$ — available noise power from a resistor into a matched load, W
- $k = 1.380649\times10^{-23}$ J/K — Boltzmann constant (exact)
- $T$ — absolute temperature of the resistor, K
- $B$ — measurement bandwidth, Hz
- $\overline{v_n^2}$ — mean-square noise voltage (open circuit), V²; $R$ — resistance, Ω

**Derivation sketch (Nyquist 1928):** chop a lossless transmission line of length $L$ into thermal equilibrium with a resistor. The line supports standing modes spaced $\Delta f = c/(2L)$ apart; in bandwidth $B$ there are $2LB/c$ modes; classical equipartition gives each mode $kT$ of energy; the power delivered to a matched termination is energy × (escape rate) and works out to $kTB$, independent of $L$, $R$ and $c$. Equivalently, for the voltage form: $\overline{v_n^2}=4kTRB$ follows from the fluctuation–dissipation theorem, and a matched load absorbs half the open-circuit voltage, so

$$P_n = \frac{\overline{v_n^2}}{4R} = \frac{4kTRB}{4R} = kTB.$$

([Wikipedia: Johnson–Nyquist noise](https://en.wikipedia.org/wiki/Johnson%E2%80%93Nyquist_noise); [Conyso verified table](https://conyso.com/johnson-nyquist-thermal-noise.html); [W1GHZ noise notes](http://www.w1ghz.org/QEX/Noise_Measurement_and_Generation.pdf); [Mahafza radar appendix](https://dsp-book.narod.ru/RSAD/C1828_PDF_AppA.pdf))

**Meaning:** every resistor at $T>0$ generates white noise because its charge carriers jiggle randomly. It is *unavoidable* — it is thermodynamics, not a defect. The reference temperature $T_0 = 290$ K (17 °C) was chosen so that $kT_0 \approx 4.00\times10^{-21}$ J and the noise density comes out to a round $-174$ dBm/Hz.

**How to use it — the required worked example, $B = 1$ MHz, $T = 290$ K:**

$$kTB = (1.380649\times10^{-23})(290)(10^{6}) = 4.004\times10^{-15}\ \text{W}$$

$$P_n[\text{dBm}] = 10\log_{10}\!\big(4.004\times10^{-15}\times10^{3}\big) = 10\log_{10}(4.004\times10^{-12}) = \mathbf{-113.98\ dBm}$$

Spectral density: $kT_0 = 4.004\times10^{-21}$ W/Hz $= -173.99$ dBm/Hz ≈ **−174 dBm/Hz**.

Noise voltage across 50 Ω: $v_n = \sqrt{4kTRB} = \sqrt{4(4.004\times10^{-15})(50)} = \sqrt{8.01\times10^{-13}} = 8.95\times10^{-7}$ V $= \mathbf{0.895\ \mu V_{rms}}$ (matches published tables to 4 digits).

**Rule of thumb:** noise floor in dBm $= -174 + 10\log_{10}B[\text{Hz}] + \text{NF}$. For $B = 1$ MHz: $-174 + 60 = -114$ dBm, + noise figure.

### 8.3 Noise temperature

Every noise source in a receiver can be referred back to an equivalent input temperature:

$$P_n = kT_s B, \qquad T_e = (F-1)T_0$$

- $T_s$ — system noise temperature, K (antenna temperature + receiver equivalent)
- $T_e$ — receiver noise temperature, K; $F$ — noise factor (linear, $F\ge1$); $T_0 = 290$ K
- Noise figure $\text{NF} = 10\log_{10}F$ dB

**Meaning:** "how much hotter would the input have to be to produce the noise this amplifier adds?" A perfect amplifier has $F=1$, $T_e=0$ K; a decent LNA has NF ≈ 1.5 dB → $F = 1.41$ → $T_e = (1.41-1)(290) = 119$ K.

**How to use it:** an LNA with NF = 3 dB ($F = 2.00$) followed by a mixer with NF = 8 dB ($F = 6.31$) and mixer gain $G_2$ — Friis cascade:

$$F_{\text{total}} = F_1 + \frac{F_2-1}{G_1}$$

With $G_1 = 20$ dB (100): $F_{\text{total}} = 2.00 + 5.31/100 = 2.053$ → NF = 3.12 dB, $T_e = 305$ K. **The first stage dominates** — the classic reason the LNA goes right after the antenna.

### 8.4 Why SNR limits radar range: the radar equation

$$\text{SNR} = \frac{P_r}{kT_s B\,F} = \frac{P_t G_t G_r \lambda^2 \sigma}{(4\pi)^3 R^4 L} \cdot \frac{1}{kT_s B F}$$

- $P_t$ — transmit power, W; $G_t, G_r$ — antenna gains (linear, dimensionless); $\lambda$ — m
- $\sigma$ — target radar cross-section, m²; $R$ — range, m; $L$ — miscellaneous system losses (linear)
- $P_r$ — received power, W; $kT_sBF$ — noise power, W (section 8.2/section 8.3)

([Mahafza, radar textbook appendix](https://dsp-book.narod.ru/RSAD/C1828_PDF_AppA.pdf))

**Meaning:** $P_r \propto 1/R^4$ because of two inverse-square legs (section 6.5) while noise is fixed at $kTB$. Therefore **range is not set by power alone but by SNR** — and the $R^{-4}$ exponent means doubling range costs 12 dB of SNR, not 6.

**How to use it — a plausible 24 GHz presence sensor:** $P_t = 10$ mW, $G_t = G_r = 10$ dBi (×10 linear), $\lambda = 0.01249$ m, $\sigma = 1$ m² (human torso), $R = 3$ m, $B = 1$ MHz, $T_s = 290$ K, $F = 1$ (ideal), $L = 1$.

$$P_r = \frac{(10^{-2})(10)(10)(0.01249)^2(1)}{(4\pi)^3(3)^4} = \frac{(1)(1.560\times10^{-4})}{1984.4\times81} = \frac{1.560\times10^{-4}}{1.607\times10^{5}} = 9.71\times10^{-10}\ \text{W} = -60.1\ \text{dBm}$$

$$N = kTB = 4.004\times10^{-15}\ \text{W} = -114.0\ \text{dBm} \;\Rightarrow\; \text{SNR} = -60.1 - (-114.0) = \mathbf{53.9\ dB}.$$

Comfortable. Now hold everything fixed and solve for the SNR-limited maximum range at SNR = 10 dB (a typical detection threshold): $R_{\max} = R\cdot[(53.9-10)/1]^{1/4}$ in dB terms → $R_{\max} = 3\times10^{43.9/40} = 3\times10^{1.098} = 3\times12.5 = 37.6$ m. **The entire system performance collapses onto one ratio, $P_r/N$** — which is why every radar spec sheet leads with SNR, and why section 8.2's $kTB$ is the fundamental limit.

### 8.5 The Boltzmann constant at the atomic level

$$k_B = 1.380649\times10^{-23}\ \text{J/K (exact)}$$

- $k_B$ converts *temperature* (a statistical property of many particles) into *energy per degree of freedom* (a mechanical quantity)

Equipartition: each quadratic degree of freedom of a classical system carries $\tfrac12 kT$ on average. In a resistor at temperature $T$:

$$\langle E\rangle_{\text{mode}} = kT, \qquad \frac{1}{2}kT \text{ kinetic} + \frac{1}{2}kT \text{ potential}$$

**How to use it:** at $T = 290$ K,

$$kT = (1.380649\times10^{-23})(290) = 4.004\times10^{-21}\ \text{J} = \frac{4.004\times10^{-21}}{1.602\times10^{-19}} = 0.0250\ \text{eV} = 25.0\ \text{meV}.$$

Compare with:
- a 24 GHz photon: $99.3\ \mu$eV → $hf/kT = 3.97\times10^{-3}$ (section 1.3)
- a 60 GHz photon: $248\ \mu$eV → $hf/kT = 9.9\times10^{-3}$
- a chemical bond: ~1–4 eV

So at radar frequencies **thermal energy beats photon energy by a factor of ~250**, which is simultaneously (a) why the Rayleigh–Jeans classical field description is valid, (b) why thermal noise — not quantum noise — sets the receiver floor, and (c) why $kTB$, not $hfB$, is the number to put in a link budget.

---

## 9. Quantum limits that survive into signal processing

### 9.1 Time–bandwidth product (Heisenberg in the DSP lab)

The Fourier uncertainty principle: a signal cannot be simultaneously narrow in time and narrow in frequency. With duration and bandwidth defined as normalized second moments of $|x(t)|^2$ and $|X(f)|^2$:

$$\boxed{\ \Delta t\,\Delta f \ge \frac{1}{4\pi}\ }$$

- $\Delta t$ — effective time duration, s
- $\Delta f$ — effective spectral bandwidth, Hz
- Equality holds **only** for a Gaussian pulse/window

([DSPRelated: Spectral Audio Signal Processing, Uncertainty Principle](https://www.dsprelated.com/freebooks/sasp/Uncertainty_Principle.html); the same bound appears as $\Delta t\,\Delta f\ge 1/(4\pi)$ in [arXiv:2101.06707](https://ar5iv.labs.arxiv.org/html/2101.06707))

**Practical form (Gaussian pulse, FWHM of *intensity*):** $\Delta t\,\Delta f = \dfrac{2\ln 2}{\pi} = 0.441$.

**Meaning for radar:** range resolution comes from bandwidth, Doppler resolution from observation time, and you cannot have both arbitrarily. A short pulse has a wide spectrum; a long pulse has a narrow one. **Pulse compression** breaks the naive trade-off by *chirping* a long pulse so that $T B \gg 1$ and the matched filter compresses it back to $\tau \approx 1/B$ with SNR gain $= TB$ ([Wikipedia: chirp compression](https://en.wikipedia.org/wiki/Chirp_compression); [Mahafza Ch. 7](https://dsp-book.narod.ru/RSAD/C1828_PDF_C07.pdf)):

$$\Delta R = \frac{c}{2B}, \qquad \text{compression gain} = T\cdot B$$

- $\Delta R$ — range resolution, m; $B$ — swept/measured bandwidth, Hz; $T$ — pulse duration, s

**How to use it:**

| Bandwidth $B$ | Range resolution $\Delta R = c/(2B)$ |
|---|---|
| 1 MHz (LD6002-style narrowband phase measurement) | 150 m |
| 100 MHz | 1.5 m |
| 1 GHz | 0.15 m = 15 cm |
| 4 GHz | 0.037 m = 3.75 cm |

And a chirp: $T = 100\ \mu$s, $B = 1$ GHz → $TB = 10^5$ → compressed pulse $\tau \approx 1/B = 1$ ns, peak-voltage gain $\sqrt{TB} \approx 316$ (50 dB in power terms, before weighting losses). The same $TB$ product appears as the matched-filter SNR improvement — Heisenberg's inequality wearing an engineering hat.

**Vital-signs corollary:** to measure a 1 Hz breathing modulation you must integrate ≥ ~1 s of phase history ($\Delta t \gtrsim 1$ s), which by the uncertainty principle limits your frequency resolution to ≲1 Hz — exactly why the LD6002 reports heart rate only after several seconds of stable data and why the app's 60 s rolling window exists (AGENTS.md section 2: "breath needs 30–60 s of stillness").

### 9.2 Shot noise

Thermal noise comes from *equilibrium* agitation; shot noise comes from the *discreteness of charge* in a directed current. Poisson statistics of independent carriers crossing a barrier give the Schottky (1918) result:

$$S_I(f) = 2q\bar{I} \quad [\text{A}^2/\text{Hz}], \qquad i_{n,\text{rms}} = \sqrt{2q\bar{I}B}$$

- $S_I$ — one-sided current noise spectral density, A²/Hz
- $q = 1.602176634\times10^{-19}$ C — carrier charge (exact)
- $\bar I$ — average DC current, A; $B$ — bandwidth, Hz

([UC Davis shot-noise notes](https://123.physics.ucdavis.edu/shot_files/ShotNoise.pdf); [Schoelkopf, quantum noise lecture](https://boulderschool.yale.edu/sites/default/files/files/Schoelkopf_Extra_Shot_Noise_Lecture.pdf); [arXiv:cond-mat/0605025](https://arxiv.org/html/cond-mat/0605025))

**Meaning:** current is not a smooth fluid — it is a stream of bullets. If $\bar I$ is large the bullets average out; if it is small, the granularity shows. Shot noise is *white* (flat in $f$ up to $1/\tau_{\text{transit}}$, ~100 GHz for a diode) and *temperature independent* — unlike thermal noise. It sets the floor for any detector that counts discrete carriers (photodiodes, mixer diodes, the ADC's own sampling of a signal).

**How to use it:** a detector biased at $\bar I = 1\ \mu$A with $B = 1$ MHz:

$$i_n = \sqrt{2(1.602\times10^{-19})(10^{-6})(10^{6})} = \sqrt{3.20\times10^{-19}} = 5.66\times10^{-10}\ \text{A} = 0.566\ \text{nA}_{rms}$$

Compare with thermal noise current in the same 50 Ω, 290 K, 1 MHz (section 8.2): $i_{\text{th}} = v_n/R = 0.895\ \mu\text{V}/50\ \Omega = 17.9$ nA — **30× larger** than shot noise at 1 µA. So for ordinary radar receivers at realistic bias currents, thermal noise dominates; shot noise only takes over when the signal-induced photocurrent becomes large or the temperature is cryogenic.

Also relevant: **flicker ($1/f$) noise** dominates below ~10 kHz in CMOS ([arXiv:cond-mat/0605025](https://arxiv.org/html/cond-mat/0605025)) — the reason FMCW radars demodulate to a *beat frequency* above the $1/f$ corner rather than measuring DC.

### 9.3 The quantum noise floor: zero-point energy

Every electromagnetic mode of frequency $f$ has a ground-state energy

$$E_0 = \frac{1}{2}hf \quad \text{per mode (zero-point energy)}$$

- $E_0$ — J; $h$ — J·s; $f$ — Hz; "mode" = one standing-wave/field configuration (one polarization × one spatial pattern × one frequency bin)

**How to use it:** at 24 GHz, $E_0 = \tfrac12(1.590\times10^{-23}) = 7.95\times10^{-24}$ J $= 49.6\ \mu$eV. This is the energy that remains in a mode even at $T=0$ — the reason a perfectly cooled amplifier still has noise.

**Quantum-limited noise power per Hz:**

$$N_q = hf \quad [\text{W/Hz}]$$

**How to use it — compare quantum vs thermal at radar frequencies:**

| | 24 GHz | 60 GHz |
|---|---|---|
| $hf$ (quantum floor) | $1.590\times10^{-23}$ W/Hz $= -198.0$ dBm/Hz | $3.976\times10^{-23}$ W/Hz $= -194.0$ dBm/Hz |
| $kT_0$ (thermal floor, 290 K) | $4.004\times10^{-21}$ W/Hz $= -174.0$ dBm/Hz | same |
| Excess of thermal over quantum | **24.0 dB** | **20.0 dB** |

So even an *ideal* quantum-limited receiver would be 20–24 dB quieter than any room-temperature receiver — and real receivers are worse than room temperature by their noise figure. **Thermal noise, not quantum noise, is the binding constraint at 24–60 GHz** (consistent with section 8.5: $kT \gg hf$).

**Where the quantum limit does bite — photon counting.** For a coherent signal of power $P$ detected over bandwidth $B$, the number of photons per resolution cell is

$$N_{\text{cell}} = \frac{P}{hfB}$$

and a quantum-limited (shot-noise-limited) coherent receiver achieves $\text{SNR} \le N_{\text{cell}}$. **How to use it:** $P = 1$ nW at 24 GHz, $B = 1$ MHz:

$$N_{\text{cell}} = \frac{10^{-9}}{(1.590\times10^{-23})(10^{6})} = 6.29\times10^{7} \;\Rightarrow\; \text{SNR}_{\max} = 78.0\ \text{dB}.$$

The corresponding *thermal* SNR would be $P/kTB = 10^{-9}/4.004\times10^{-15} = 2.50\times10^{5} = 54.0$ dB. Thermal is 24 dB worse — again the 24 dB gap of the table above. Quantum limits matter for optical/radar *hybrids*, single-photon LIDAR and quantum illumination; not for an LD6002.

---

## 10. Wave–particle duality: photon counting vs the classical field

### 10.1 Photon flux — the number that decides which description to use

$$N_\gamma = \frac{P}{E_{\text{photon}}} = \frac{P}{hf} \quad [\text{photons/s}]$$

- $N_\gamma$ — photon rate, s⁻¹; $P$ — average optical/RF power, W; $E_{\text{photon}} = hf$ — J

([Photon flux calculator with worked examples](https://cdfoley.com/tools/photon-flux/); [Photonica photon-energy glossary](https://www.photonica.io/glossary/photon-energy); [COSSETI photon-count table](http://www.coseti.org/9202-003.htm))

**The required worked example — 1 mW at 24 GHz:**

$$E_{\text{photon}} = hf = (6.62607015\times10^{-34})(2.40\times10^{10}) = 1.590\times10^{-23}\ \text{J}$$

$$\boxed{N_\gamma = \frac{1.0\times10^{-3}}{1.590\times10^{-23}} = 6.29\times10^{19}\ \text{photons/s}}$$

Companion values:

| Power / frequency | Photon energy | Photons per second |
|---|---|---|
| 1 mW @ 24.0 GHz | $1.590\times10^{-23}$ J = 99.3 µeV | $6.29\times10^{19}$ |
| 1 mW @ 60.0 GHz | $3.976\times10^{-23}$ J = 248 µeV | $2.52\times10^{19}$ |
| 1 mW @ 532 nm (green) | $3.734\times10^{-19}$ J = 2.33 eV | $2.68\times10^{15}$ |
| 1 µW @ 24 GHz | $1.590\times10^{-23}$ J | $6.29\times10^{16}$ |

A milliwatt at 24 GHz carries **23 000× more photons** than a milliwatt of green light — because the photons are 16 000× cheaper in energy.

### 10.2 Why the classical field description is not just adequate but exact

Put the numbers together:

1. **Photons per coherence time:** with $B = 1$ MHz, $\tau_c \approx 1/B = 1\ \mu$s, so 1 mW at 24 GHz contains
   $$N = (6.29\times10^{19})(10^{-6}) = 6.29\times10^{13}\ \text{photons per coherence cell}.$$
   The relative shot-to-signal fluctuation of a coherent state is
   $$\frac{\sqrt{N}}{N} = \frac{1}{\sqrt{N}} = \frac{1}{8.0\times10^{6}} = 1.2\times10^{-7} = -138\ \text{dB}.$$
   Quantum granularity sits 138 dB below the signal — under any conceivable radar dynamic range.

2. **Photon energy vs thermal energy:** $hf/kT = 3.97\times10^{-3}$ at 24 GHz (section 8.5). Planck's law is then indistinguishable from the classical Rayleigh–Jeans law, and stimulated emission dominates ($\bar n \approx 252$, section 2.2): the field *is* the correct dynamical variable.

3. **Source size:** section 2.3 showed $8.7\times10^{21}$ electrons oscillating in phase to make 1 mW at 60 GHz. A classical current distribution $\vec J(\vec r,t)$ with $\sim10^{21}$ emitters, phase-locked over centimetres, has a well-defined classical field whose quantum state is a coherent state $|\alpha\rangle$ with $\langle \hat n\rangle = |\alpha|^2 = N \gg 1$ and $\Delta n = \sqrt N$.

**When the classical picture fails (for completeness):**

| Regime | Photon number | Correct description |
|---|---|---|
| Radar at 24/60 GHz, mW–W, room temp | $10^{13}$–$10^{21}$ per coherence cell | **classical Maxwell** |
| Single-photon LIDAR / QKD receiver | $10^{-2}$–$10^{0}$ | photon counting, Poisson statistics |
| Thermal imaging at 94 GHz, cooled | $\bar n \approx kT/hf \sim 1$ | quantum/semi-classical statistics |
| Laboratory cavity, $T\to0$ | $\bar n \to 0$, energy $\to \tfrac12 hf$ | zero-point field (section 9.3) |

**The exam answer, in one paragraph:** *an EM wave is produced at the atomic level by accelerating charges — in an oscillator, by bunching electrons (klystron), by negative-resistance oscillation in a Gunn diode, or by a resonant LC tank with an active device — and each accelerating charge radiates according to the Larmor formula; the quantization of that radiated field gives photons of energy $E=hf$, but because a radar oscillator locks $\sim10^{21}$ electrons into phase, the resulting state contains $\sim10^{19}$ photons per milliwatt per second (or $\sim10^{13}$ per coherence time), so its fluctuations are $\sim10^{-7}$ relative and the classical Maxwell description is exact for all practical purposes. Quantum mechanics survives only in the noise floors: $kTB$ from equipartition, $2qI$ from charge discreteness, $\tfrac12 hf$ zero-point energy — and at 24–60 GHz even those are 20–24 dB below the thermal floor, so classical thermal noise sets the radar's range.*

---

## Appendix A — Constants (CODATA 2018 / SI 2019)

| Constant | Symbol | Value | Unit |
|---|---|---|---|
| Speed of light (exact) | $c$ | $2.99792458\times10^{8}$ | m/s |
| Planck constant (exact) | $h$ | $6.62607015\times10^{-34}$ | J·s |
| Reduced Planck constant | $\hbar$ | $1.054571817\times10^{-34}$ | J·s |
| Boltzmann constant (exact) | $k$ | $1.380649\times10^{-23}$ | J/K |
| Elementary charge (exact) | $e$ | $1.602176634\times10^{-19}$ | C |
| Electron mass | $m_e$ | $9.1093837015\times10^{-31}$ | kg |
| Vacuum permittivity | $\varepsilon_0$ | $8.8541878128\times10^{-12}$ | F/m |
| Vacuum permeability | $\mu_0$ | $1.25663706127\times10^{-6}$ | H/m |
| Free-space impedance | $Z_0=\sqrt{\mu_0/\varepsilon_0}$ | $376.7303$ | Ω |
| Stefan–Boltzmann constant | $\sigma_{\text{SB}}$ | $5.670374419\times10^{-8}$ | W m⁻² K⁻⁴ |
| Wien displacement constant | $b$ | $2.897771955\times10^{-3}$ | m·K |
| Electronvolt | eV | $1.602176634\times10^{-19}$ | J |
| Standard noise temperature | $T_0$ | 290 | K |
| Noise density at $T_0$ | $kT_0$ | $4.004\times10^{-21}$ (−174.0 dBm/Hz) | W/Hz |

## Appendix B — Exam-question drill sheet

**Q1. Explain how an EM wave is produced at the atomic level.**
A charge at rest has a static field; a charge *accelerating* radiates (Larmor, $P = q^2a^2/6\pi\varepsilon_0c^3$). In an atom, an electron dropping between quantized levels $E_i\to E_f$ emits a photon of exactly $hf = E_i-E_f$ (section 2.1–2.2). In an oscillator, the mechanism is *not* a single atomic transition: a Gunn diode's negative resistance, a klystron's electron bunching, or a CMOS LC tank drives a macroscopic current that accelerates charges coherently; the radiated classical field corresponds to a coherent state with $N = P/hf$ photons (section 2.3). Answer both halves — quantized atomic emission *and* classical oscillator radiation — and connect them with $E=hf$ and $N\gg1$.

**Q2. Derive the wave speed from Maxwell.**
Take $\nabla\times\vec E = -\mu\partial_t\vec H$ and $\nabla\times\vec H = \varepsilon\partial_t\vec E$ in a source-free homogeneous medium; curl the first, substitute the second, use $\nabla\cdot\vec E=0$ and $\nabla\times(\nabla\times\vec E)=\nabla(\nabla\cdot\vec E)-\nabla^2\vec E$ to get $\nabla^2\vec E = \mu\varepsilon\,\partial_t^2\vec E$; compare with $\nabla^2\psi = v^{-2}\partial_t^2\psi$ → $v = 1/\sqrt{\mu\varepsilon}$; in vacuum $c = 1/\sqrt{\mu_0\varepsilon_0} = 2.998\times10^8$ m/s (section 3.3–3.4).

**Q3. Why does 24 GHz attenuate more than 3 GHz in rain?**
Size parameter $x = 2\pi r/\lambda$: 0.063 at 3 GHz (Rayleigh, $\sigma\propto f^4$) vs 0.50 at 24 GHz (Mie transition) for a 1 mm drop → cross-section ratio ≈ 4096 (section 6.3). Engineering form: ITU-R P.838-3 $\gamma = kR^\alpha$ gives 3.68 dB/km vs 0.0073 dB/km at 25 mm/h — a factor of ~500.

**Q4. Why does the human body reflect mmWave?**
Water's Debye relaxation ($\varepsilon_s=78.4$, $\tau=8.27$ ps, $f_R=19.3$ GHz) puts $\hat\varepsilon \approx 34-\mathrm{i}36$ at 24 GHz and $\approx12-\mathrm{i}21$ at 60 GHz — large and lossy → strong impedance mismatch with air ($R\approx22$–48 %) and sub-millimetre penetration (section 7.4).

**Q5. Why can radar see through clothing but not metal?**
Clothing/plaster have $\varepsilon_r\approx2$–3 with tiny loss → a few percent reflection and negligible absorption (section 7.5 table). Metal has $\omega_p\sim10^{15}$ Hz $\gg\omega$ → $\varepsilon_r<0$, evanescent field, skin depth 0.266 µm at 60 GHz → >99.99 % reflection (section 7.3, section 7.6).

**Q6. Where does the $-174$ dBm/Hz number come from?**
$kT_0 = (1.380649\times10^{-23})(290) = 4.004\times10^{-21}$ W/Hz; $10\log_{10}(4.004\times10^{-18}\text{ mW}) = -174.0$ dBm/Hz (section 8.2). For $B = 1$ MHz: $-114$ dBm.

**Q7. Why is classical EM valid for radar?**
$N = P/hf = 6.29\times10^{19}$ photons/s per mW at 24 GHz; $1/\sqrt{N_{\text{coh}}} \sim10^{-7}$; $hf/kT = 4\times10^{-3}\ll1$ → Rayleigh–Jeans regime and stimulated-emission-dominated field (section 1.3, section 10).

**Q8. What sets radar range?**
SNR: $P_r \propto \sigma G^2\lambda^2/R^4$ vs fixed noise $kTB F$ → $R_{\max}\propto (P_t\sigma)^{1/4}$; each doubling of range costs 12 dB (section 8.4).

**Q9. State and use the time–bandwidth product.**
$\Delta t\,\Delta f\ge1/4\pi$ (Gaussian equality 0.441 FWHM); range resolution $\Delta R = c/2B$ (1 GHz → 15 cm); pulse compression $TB\gg1$ gives SNR gain $TB$ (section 9.1).

**Q10. Compare skin depth in copper at 50 Hz and 60 GHz.**
$\delta = \sqrt{2\rho/\omega\mu}$ → 9.23 mm at 50 Hz, 0.266 µm at 60 GHz; a 1 µm film gives 32.7 dB absorption at 60 GHz (section 7.3).

## Appendix C — Formula index (name only)

1. Photon energy $E = hf = hc/\lambda$
2. Bohr energy levels $E_n = -13.6\ \text{eV}/n^2$
3. Bohr quantization of angular momentum $mvr = n\hbar$
4. Photon transition energy $|\Delta E| = hf$
5. Mean photon number / stimulated-to-spontaneous ratio $\bar n = 1/(e^{hf/kT}-1)$
6. LC tank resonance $f_0 = 1/(2\pi\sqrt{LC})$
7. Larmor radiated power $P = q^2a^2/(6\pi\varepsilon_0c^3)$
8. Lorentz-oscillator equation of motion
9. Lorentz complex polarizability $\hat\alpha(\omega)$
10. Lorentz relative permittivity $\varepsilon_r(\omega)$
11. Plasma frequency $\omega_p = \sqrt{N_fe^2/(m_e\varepsilon_0)}$
12. Maxwell's equations (differential form)
13. Maxwell's equations (integral form)
14. Electromagnetic wave equation $\nabla^2\vec E = \mu\varepsilon\,\partial_t^2\vec E$
15. Dispersion relation $k^2 = \mu\varepsilon\omega^2$
16. Speed of light $c = 1/\sqrt{\mu_0\varepsilon_0}$
17. Free-space impedance $Z_0 = \sqrt{\mu_0/\varepsilon_0}$
18. Plane-wave field relation $B = E/c$, $H = E/Z_0$
19. Electromagnetic energy density $w = \tfrac12\varepsilon_0E^2 + B^2/2\mu_0$
20. Poynting vector $\vec S = \vec E\times\vec H$ and $\langle S\rangle = E_0^2/2Z_0$
21. Poynting theorem $-\partial_t w = \nabla\cdot\vec S + \vec J\cdot\vec E$
22. Wavelength–frequency relation $c = \lambda f$, $\omega = 2\pi f$, $k = 2\pi/\lambda$
23. Round-trip vital-sign phase shift $\Delta\varphi = 4\pi\Delta R/\lambda$
24. Phase and group velocities $v_p = \omega/k$, $v_g = d\omega/dk$
25. Group velocity in a dispersive medium $v_g = c/(n+\omega\,dn/d\omega)$
26. Jones vector / polarization states
27. Polarization mismatch loss $L = -20\log_{10}|\hat e_t\cdot\hat e_r|$
28. Wave-impedance reflection (transmission-line) coefficient $\Gamma = (Z_2-Z_1)/(Z_2+Z_1)$
29. Field transmission coefficient $t = 2Z_2/(Z_1+Z_2)$
30. Fresnel normal-incidence amplitude coefficients $r, t$
31. Normal-incidence reflectance/transmittance $R = |r|^2$, $T = 1-R$
32. Snell's law $n_1\sin\theta_i = n_2\sin\theta_t$
33. Fresnel oblique coefficients $r_s, r_p$
34. Brewster angle $\theta_B = \arctan(n_2/n_1)$
35. Critical angle / total internal reflection $\sin\theta_c = n_2/n_1$
36. Standing-wave maxima/minima $|E|_{\max,\min} = |E_0|(1\pm|\Gamma|)$
37. VSWR $= (1+|\Gamma|)/(1-|\Gamma|)$
38. Return loss $RL = -20\log_{10}|\Gamma|$
39. Mismatch loss $ML = -10\log_{10}(1-|\Gamma|^2)$
40. Equivalent-Earth-radius refraction $k_e = 4/3$
41. Fresnel zone radius $r_n = \sqrt{n\lambda d_1d_2/(d_1+d_2)}$
42. Fresnel–Kirchhoff knife-edge parameter $\nu$
43. Complex Fresnel integral $F(\nu)$ and knife-edge loss
44. Size parameter $x = 2\pi r/\lambda$
45. Rayleigh scattering cross-section $\sigma_s = \tfrac{8\pi}{3}k^4r^6|(m^2-1)/(m^2+2)|^2$
46. ITU-R rain power law $\gamma_R = kR^\alpha$
47. Decibel definitions (power $10\log_{10}$, field $20\log_{10}$)
48. Beer–Lambert law $I = I_0e^{-\beta L}$
49. Neper–dB conversion $1\ \text{Np} = 8.686$ dB
50. Inverse-square law $S = P/4\pi r^2$
51. Extinction $\sigma_{\text{ext}} = \sigma_{\text{sca}} + \sigma_{\text{abs}}$, $Q_{\text{ext}} = \sigma_{\text{ext}}/\pi r^2$
52. Complex permittivity and loss tangent $\tan\delta = \varepsilon''/\varepsilon'$
53. Skin depth $\delta = \sqrt{2\rho/\omega\mu}$
54. Surface resistance $R_s = 1/(\sigma\delta) = \sqrt{\pi f\mu/\sigma}$
55. Conductor absorption $A_{\text{dB}} = 8.686\,t/\delta$
56. Conductor-vs-dielectric criterion $\sigma/(\omega\varepsilon_0\varepsilon_r) \gg 1$ vs $\ll 1$
57. Debye relaxation permittivity $\hat\varepsilon = \varepsilon_\infty + (\varepsilon_s-\varepsilon_\infty)/(1+\mathrm{i}\omega\tau_D)$
58. Material reflectivity $\gamma = [(\sqrt{\varepsilon_1}-\sqrt{\varepsilon_2})/(\sqrt{\varepsilon_1}+\sqrt{\varepsilon_2})]^2$
59. Planck's law $B_\nu(\nu,T)$
60. Rayleigh–Jeans limit $B_\nu \approx 2\nu^2kT/c^2$
61. Wien approximation $B_\nu \approx (2h\nu^3/c^2)e^{-hf/kT}$
62. Wien displacement law $\lambda_{\max}T = 2.898\times10^{-3}$ m·K
63. Stefan–Boltzmann law $\langle S\rangle = \sigma_{\text{SB}}T^4$
64. Net grey-body radiative exchange $P = \epsilon\sigma_{\text{SB}}A(T_s^4-T_a^4)$
65. Johnson–Nyquist available power $P_n = kTB$
66. Johnson–Nyquist voltage $\overline{v_n^2} = 4kTRB$
67. Noise-density rule of thumb $-174 + 10\log_{10}B + \text{NF}$
68. Noise temperature $T_e = (F-1)T_0$
69. Friis cascade noise factor $F = F_1 + (F_2-1)/G_1$
70. Radar equation $\text{SNR} = P_tG_tG_r\lambda^2\sigma/[(4\pi)^3R^4LkT_sBF]$
71. Equipartition energy $kT$ per mode
72. Time–bandwidth product $\Delta t\,\Delta f \ge 1/4\pi$
73. Gaussian pulse time–bandwidth product $\Delta t\,\Delta f = 2\ln2/\pi = 0.441$
74. Radar range resolution $\Delta R = c/2B$
75. Chirp compression gain $= TB$, compressed width $\tau \approx 1/B$
76. Shot noise spectral density $S_I = 2q\bar I$
77. Shot-noise RMS current $i_n = \sqrt{2q\bar IB}$
78. Zero-point energy per mode $E_0 = \tfrac12 hf$
79. Quantum noise power per Hz $N_q = hf$
80. Photons per resolution cell $N_{\text{cell}} = P/(hfB)$
81. Photon flux $N_\gamma = P/hf$
82. Rayleigh roughness criterion $h_{\text{rms}} < \lambda/(8\cos\theta_i)$
83. Roughness damping factor $\rho_s = \exp[-8(\pi h_{\text{rms}}\cos\theta_i/\lambda)^2]$
84. Atmospheric gaseous attenuation $\gamma = \gamma_O + \gamma_W = 0.1820\,f\,N''(f)$ (ITU-R P.676)
85. Dielectric penetration depth $\delta_{\text{pen}} = c/[\omega\,\text{Im}(\sqrt{\hat\varepsilon_r})]$
86. Fraunhofer (far-field) distance $d_F = 2D^2/\lambda$

## Appendix D — Unit conversions and quick identities

Every one of these is used repeatedly in the sections above; each row is verifiable in one line.

| From | To | Identity | Worked value |
|---|---|---|---|
| dBm | W | $P[\text{W}] = 10^{(P[\text{dBm}]-30)/10}$ | 0 dBm = 1 mW; −60.1 dBm = 9.7 µW; −114 dBm = 4.0 fW |
| W | dBm | $P[\text{dBm}] = 10\log_{10}(P[\text{W}]) + 30$ | 10 mW → +10 dBm; 1 W → +30 dBm; 1 µW → −30 dBm |
| field ratio | dB | $\Delta[\text{dB}] = 20\log_{10}(E_2/E_1)$ | ×2 → +6.02 dB; ×10 → +20 dB; ×0.5 → −6.02 dB |
| power ratio | dB | $\Delta[\text{dB}] = 10\log_{10}(P_2/P_1)$ | ×2 → +3.01 dB; ×1000 → +30 dB; 1/1000 → −30 dB |
| neper | dB | $1\ \text{Np} = 8.686$ dB; $10\log_{10}e = 4.343$ | $e^{-1}$ in field = −8.686 dB in power |
| frequency | wavelength | $\lambda[\text{m}] = 0.299792458/f[\text{GHz}]$ | 24 GHz → 12.491 mm; 60 GHz → 4.997 mm |
| wavelength | frequency | $f[\text{GHz}] = 299.792458/\lambda[\text{mm}]$ | 5 mm → 59.96 GHz |
| $f$ | $\omega$ | $\omega = 2\pi f$ | 24 GHz → $1.508\times10^{11}$ rad/s |
| $\lambda$ | $k$ | $k = 2\pi/\lambda$ | 12.491 mm → 503.1 rad/m |
| time | energy (photon) | $E[\text{eV}] = 4.135667\times10^{-15} \cdot f[\text{Hz}]$ | 24 GHz → $9.93\times10^{-5}$ eV |
| wavelength | energy | $E[\text{eV}] = 1239.842/\lambda[\text{nm}]$ | 121.6 nm → 10.20 eV |
| $T$ (K) | energy | $kT[\text{eV}] = 8.617333\times10^{-5}\,T$ | 290 K → 0.0250 eV = 25.0 meV |
| $\varepsilon_r$ | $n$ | $n = \sqrt{\varepsilon_r}$ (non-magnetic) | $\varepsilon_r = 8$ → $n = 2.828$ |
| $n$ | $Z$ | $Z = Z_0/n = 376.73/n\ \Omega$ | $n=2.828$ → 133.2 Ω |
| $\delta$ (Cu) | any $f$ | $\delta[\mu\text{m}] = 2.06/\sqrt{f[\text{GHz}]}$ | 1 GHz → 2.06 µm; 60 GHz → 0.266 µm |
| $\delta$ (Cu) | any $f$ | $\delta[\text{mm}] = 0.066/\sqrt{f[\text{MHz}]}$ | 1 MHz → 0.066 mm; 50 Hz ($5\times10^{-5}$ MHz) → 9.33 mm |
| noise floor | bandwidth | $N[\text{dBm}] = -174 + 10\log_{10}B[\text{Hz}] + \text{NF}$ | 1 MHz, NF 0 → −114 dBm |
| $kTB$ | voltage | $v_n = \sqrt{4kTRB}$ | 50 Ω, 290 K, 1 MHz → 0.895 µV rms |
| range resolution | bandwidth | $\Delta R[\text{m}] = 149.9/B[\text{MHz}]$ | 1000 MHz → 0.150 m |
| far field | aperture | $d_F = 2D^2/\lambda$ | $D=30$ cm @ 60 GHz → 36.0 m |
| VSWR | $\|\Gamma\|$ | $\|\Gamma\| = (\text{VSWR}-1)/(\text{VSWR}+1)$ | 1.5:1 → 0.20 → 14.0 dB return loss |
| rain rate | attenuation | $\gamma = kR^\alpha$ [ITU-R P.838-3] | 25 mm/h @ 24 GHz → 3.68 dB/km |

---

### Sources used (in addition to inline links above)

- [Feynman Lectures Vol. II Ch. 20 — Solutions of Maxwell's Equations in Free Space](https://www.feynmanlectures.caltech.edu/II_20.html)
- [MIT OCW 6.776 — Maxwell's equations in free space, wave equation](https://ocw.mit.edu/courses/6-776-high-speed-communication-circuits-spring-2005/05126e43ce52f3dc8ba9809b0692eadb_lec3.pdf)
- [CERN RF Basics I & II — wave impedance, $Z_0\approx377\ \Omega$](https://doi.org/10.5170/cern-2013-001.71)
- [Mansuripur — Foundational Equations of Classical Electrodynamics](https://arxiv.org/pdf/1404.2526)
- [Wikipedia — Fresnel equations](https://en.wikipedia.org/wiki/Fresnel_equations) · [HyperPhysics — Fresnel / TIR](http://hyperphysics.phy-astr.gsu.edu/hbase/phyopt/freseq.html)
- [ITU-R P.838-3 — Specific attenuation model for rain](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf)
- [ITU-R P.526 — Propagation by diffraction](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf)
- [Wikipedia — Skin effect](https://en.wikipedia.org/wiki/Skin_effect) · [turn2engineering skin-depth calculator](https://turn2engineering.com/calculators/skin-depth-calculator)
- [Adekola et al. — Reflectance and transmittance of mmWaves at the air-human skin interface, 24–94 GHz](https://doi.org/10.1590/2179-10742026v25i1297205)
- [Alabaster — Permittivity of human skin in the mmWave band](https://whitehorseradar.co.uk/PublicationsUPDAT/jrnl_2003_IEEelecletters_skin.pdf) · [PMC7085580 — Reflectance of human skin](https://pmc.ncbi.nlm.nih.gov/articles/PMC7085580/)
- [Acconeer — mmWave radar principles, material reflectivity table](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)
- [Texas Instruments — Leveraging the 60-GHz RF band for mmWave sensing](https://www.ti.com/lit/wp/spry328/spry328.pdf)
- [LSBU — Water complex dielectric and polarization](https://water.lsbu.ac.uk/water/complex_dielectric.html) · [Ellison et al. 2007 — Permittivity of pure water](https://doi.org/10.1063/1.2360986)
- [OpenStax — Blackbody radiation](https://openstax.org/books/university-physics-volume-3/pages/6-1-blackbody-radiation) · [Wikipedia — Planck's law](https://en.wikipedia.org/wiki/Planck%27s_law)
- [Wikipedia — Johnson–Nyquist noise](https://en.wikipedia.org/wiki/Johnson%E2%80%93Nyquist_noise) · [W1GHZ — Noise measurement and generation](http://www.w1ghz.org/QEX/Noise_Measurement_and_Generation.pdf)
- [DSPRelated — Uncertainty Principle](https://www.dsprelated.com/freebooks/sasp/Uncertainty_Principle.html) · [Wikipedia — Chirp compression](https://en.wikipedia.org/wiki/Chirp_compression)
- [UC Davis — Shot noise](https://123.physics.ucdavis.edu/shot_files/ShotNoise.pdf) · [Schoelkopf — Quantum shot-noise lecture](https://boulderschool.yale.edu/sites/default/files/files/Schoelkopf_Extra_Shot_Noise_Lecture.pdf)
- [Microwave Journal — Microwave Oscillators: State of the Technology](https://www.microwavejournal.com/articles/1169-microwave-oscillators-the-state-of-the-technology) · [Wikipedia — Gunn diode](https://en.wikipedia.org/wiki/Gunn_diode)
- [Voicu, Pepe & Zito — Millimetre-wave CMOS oscillators](https://doi.org/10.1155/2013/312618) · [Mini-Circuits — VCO concepts](https://www.minicircuits.com/pages/pdfs/vco5-4.pdf)
- [Wikipedia — Lorentz oscillator model](https://en.wikipedia.org/wiki/Lorentz_oscillator_model) · [van Driel — Classical model for the dielectric function](https://www.physics.utoronto.ca/~phy485/LaserPhysics/dloads/ModOptNotes2010.pdf)
- [OpenStax Chemistry 2e — The Bohr model](https://openstax.org/books/chemistry-2e/pages/6-2-the-bohr-model) · [PhysicsLAB — Bohr model derivation](https://physicslab.org/Document.aspx?doctype=3&filename=AtomicNuclear_BohrModelDerivation.xml)
- [Photon flux calculator](https://cdfoley.com/tools/photon-flux/) · [Photonica — photon energy](https://www.photonica.io/glossary/photon-energy)




---

# Part 2 — RF Engineering & Radar Theory

*Technical reference for the RuView vital-signs project: HLK-LD6002 (60 GHz FMCW vitals radar) + HLK-LD2450 (24 GHz FMCW tracking radar), both feeding an ESP32-C3 and a Python desktop app.*

This section builds, from first principles, every RF and radar concept the project depends on: why these two frequency bands, how a chirp turns a time delay into a number an MCU can read, why a 60 GHz radar resolves a 1 mm chest motion that a 24 GHz radar barely sees, and how much power actually comes back from a human chest at 1 m. Every formula is stated, every symbol is defined with units and physical meaning, and every formula is followed by a worked numeric example with real SI numbers at **24.0 GHz** and **60.0 GHz**.

**Conventions used throughout**

- Speed of light: $c = 2.99792458 \times 10^{8}\,\mathrm{m/s}$ (rounded to $3.00 \times 10^{8}\,\mathrm{m/s}$ in worked examples where the third digit does not matter).
- Boltzmann constant: $k = 1.380649 \times 10^{-23}\,\mathrm{J/K}$.
- Standard temperature for noise work: $T_0 = 290\,\mathrm{K}$ (17 °C).
- Gains are in **dBi** (decibels relative to an isotropic radiator); powers in **dBm** (decibels relative to 1 mW) unless noted.
- "How to use it" blocks always carry real numbers; a formula without one is a definition, not a result.

---

## Table of contents

1. [RF fundamentals](#1-rf-fundamentals) — spectrum map, bands, why mmWave, wavelength, ISM, EIRP
2. [Transmission lines and impedance](#2-transmission-lines-and-impedance) — $Z_0$, $\Gamma$, VSWR, 50 Ω, S-parameters
3. [Antennas](#3-antennas) — radiation, gain, aperture, dipole, patch, beamwidth, polarisation, Friis
4. [Propagation and link budget](#4-propagation-and-link-budget) — FSPL, atmosphere, multipath, two-ray, radar equation, sensitivity
5. [Radar cross section (RCS)](#5-radar-cross-section-rcs) — definition, sphere regions, human body, short-range returns
6. [FMCW radar deep dive](#6-fmcw-radar-deep-dive) — chirp, beat frequency, range, resolution, Doppler, range–Doppler, angle
7. [Vital-signs radar specifics](#7-vital-signs-radar-specifics) — phase detection, 24 vs 60 GHz, bands, pipeline, on-chip DSP
8. [Modulation and interference](#8-modulation-and-interference) — FSK/PSK/OFDM, linearity, mutual interference, hopping, duty cycle
9. [Noise figure, sensitivity and SNR](#9-noise-figure-sensitivity-and-snr) — $kTB$, NF, sensitivity, UART bandwidth
10. [mmWave module design context](#10-mmwave-module-design-context) — inside the LD2450/LD6002, UART vs raw IF
11. [Exam prep: the four canonical questions](#11-exam-prep-the-four-canonical-questions)
12. [Sources](#12-sources)

---

# 1. RF fundamentals

## 1.1 The radio spectrum map

Radio engineering starts with the observation that the usable electromagnetic spectrum is a finite, regulated resource, carved into bands by international agreement (ITU Radio Regulations) and national regulators (FCC in the US, ETSI/CEPT in Europe). The map below spans broadcast radio to the mmWave radars used in this project.

| Band | Frequency range | Wavelength range | Typical uses |
|---|---|---|---|
| LF | 30–300 kHz | 10 km – 1 km | Navigation, time signals |
| MF | 300 kHz – 3 MHz | 1 km – 100 m | AM broadcast |
| HF | 3 – 30 MHz | 100 m – 10 m | Shortwave, amateur |
| VHF | 30 – 300 MHz | 10 m – 1 m | FM broadcast, TV, airband |
| UHF | 300 MHz – 1 GHz | 1 m – 30 cm | TV, LTE, GNSS |
| L band | 1 – 2 GHz | 30 cm – 15 cm | GNSS (L1 = 1.575 GHz), LTE |
| S band | 2 – 4 GHz | 15 cm – 7.5 cm | Wi-Fi 2.4 GHz, weather radar |
| C band | 4 – 8 GHz | 7.5 cm – 3.75 cm | Satellite, 5 GHz Wi-Fi |
| X band | 8 – 12 GHz | 3.75 cm – 2.5 cm | Maritime radar, weather |
| Ku band | 12 – 18 GHz | 2.5 cm – 1.67 cm | Satellite TV, radar altimeters |
| **K band** | **18 – 27 GHz** | **1.67 cm – 1.11 cm** | **24.0–24.25 GHz ISM radar — the HLK-LD2450 lives here** |
| Ka band | 27 – 40 GHz | 1.11 cm – 7.5 mm | 5G mmWave, satellite, cloud radar |
| V band | 40 – 75 GHz | 7.5 mm – 4 mm | **60 GHz — the HLK-LD6002 lives here** |
| W band | 75 – 110 GHz | 4 mm – 2.7 mm | 77–81 GHz automotive radar, 94 GHz imaging |

Two allocation facts matter for this project:

- **The 24 GHz radar band is inside K band**, specifically the ISM allocation 24.0–24.25 GHz — a globally harmonised licence-exempt band used by countless short-range radars and motion sensors ([HLK-LD2450 datasheet](https://www.hlktech.com/Goods-352.html)).
- **The 60 GHz radar band is inside V band**: allocation 57–64 GHz for unlicensed operation in the US (FCC section 15.255), with a high-power ISM segment at 61.0–61.5 GHz ([Federal Register, FCC 60 GHz radar rules](https://www.federalregister.gov/documents/2023/07/24/2023-15367/fcc-empowers-short-range-radars-in-the-60-ghz-band)). The LD6002 operates 58–62 GHz ([HLK-LD6002 specifications](https://www.hlktech.net/index.php?id=1180)), comfortably inside this envelope.

Regulators also allocate dedicated radar bands: 76–77 GHz and 77–81 GHz for automotive radar worldwide ([ITU-R M.2057-1](https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.2057-1-201801-I!!PDF-E.pdf)), where up to 4 GHz of bandwidth is permitted for high-resolution sensing. The pattern is universal: **more bandwidth is allocated higher in the spectrum**, because absolute bandwidth availability grows with frequency.

## 1.2 IEEE radar bands: S, K, Ka, V, W

IEEE Std 521 defines letter designations for microwave bands. The ones relevant here:

- **S band (2–4 GHz)** — legacy short-range weather and surveillance radar. Large antennas, coarse resolution.
- **K band (18–27 GHz)** — contains the 24 GHz ISM band. A historical compromise: small antennas, licence-free operation, moderate bandwidth (250 MHz in the LD2450's case).
- **Ka band (27–40 GHz)** — satellite links and cloud radars; higher bandwidth than K, still manageable atmospheric loss.
- **V band (40–75 GHz)** — contains 60 GHz. Strong oxygen absorption (Section 4.2) makes it ideal for short-range, interference-limited links.
- **W band (75–110 GHz)** — 77–81 GHz automotive radar, 94 GHz imaging radar. Best resolution, worst atmospheric penetration, most expensive silicon.

The trade ladder is: **frequency up → antenna size down, available bandwidth up, atmospheric loss up, silicon cost up, phase noise harder**. This project sits at two points on that ladder: 24 GHz (cheap, licence-free, 250 MHz bandwidth) and 60 GHz (high phase sensitivity for vitals, GHz-class bandwidth potential, oxygen-limited range that is harmless at 0.4–1.5 m).

## 1.3 Why millimetre waves for radar

Four physical properties make mmWave attractive for radar, and all follow from short wavelength:

1. **Small antennas for a given gain.** Antenna aperture scales as $\lambda^{2}$ for fixed gain (Section 3.4). Halving the wavelength quarters the physical size of a given-gain antenna. A 15 dBi antenna at 24 GHz needs a few cm²; at 77 GHz it fits in a few mm² — small enough to print on PCB next to the MMIC, which is exactly what the LD2450 and LD6002 do ([TI, Getting Started with mmWave Sensors](https://www.ti.com/lit/an/spradm3/spradm3.pdf)).

2. **Fine range resolution for a given fractional bandwidth.** Range resolution depends on *absolute* bandwidth, $\Delta R = c/(2B)$ (Section 6.5). Absolute bandwidth is easier to obtain at higher frequency: 1 % fractional bandwidth is 240 MHz at 24 GHz, 600 MHz at 60 GHz, 770 MHz at 77 GHz. The LD2450 sweeps 250 MHz (≈1 % fractional); the LD6002's 58–62 GHz span permits multi-GHz sweeps.

3. **Fine angular resolution for a given physical aperture.** Beamwidth $\theta \approx 0.886\,\lambda/D$ (Section 3.7): shorter $\lambda$ means narrower beams from the same physical size $D$ — how a 44 mm-long module achieves a usable azimuth estimate.

4. **Phase sensitivity to tiny motion.** Displacement appears in carrier phase as $\Delta\phi = 4\pi\Delta R/\lambda$ (Section 7.2). Higher frequency → larger phase swing per nanometre of motion. This is the decisive advantage for vital signs and is quantified in Section 7.3.

The counterweight is atmospheric absorption, which peaks near 60 GHz (Section 4.2), and path loss, which rises as $f^{2}$ for fixed-gain antennas (Section 4.1). At this project's ranges (0.4–6 m) neither is a problem.

## 1.4 Wavelength

**Formula.**

$$\lambda = \frac{c}{f}$$

**Symbols.**

- $\lambda$ — wavelength, metres (m): the spatial period of the wave; distance between consecutive crests.
- $c$ — speed of light in vacuum, $2.99792458 \times 10^{8}\,\mathrm{m/s}$.
- $f$ — carrier frequency, hertz (Hz): oscillations per second.

**How to use it.**

- LD2450 centre frequency, 24.0 GHz $= 2.40 \times 10^{10}$ Hz:
  $$\lambda = \frac{2.99792458 \times 10^{8}}{2.40 \times 10^{10}} = 1.2491 \times 10^{-2}\,\mathrm{m} = 12.49\,\mathrm{mm}.$$
- LD6002 centre frequency, 60.0 GHz $= 6.00 \times 10^{10}$ Hz:
  $$\lambda = \frac{2.99792458 \times 10^{8}}{6.00 \times 10^{10}} = 4.9965 \times 10^{-3}\,\mathrm{m} = 5.00\,\mathrm{mm}.$$

Everything downstream — antenna size, phase sensitivity, absorption, resolution per hertz — flows from these two numbers: **12.5 mm and 5.0 mm**.

## 1.5 ISM bands

ISM (Industrial, Scientific and Medical) bands are licence-exempt allocations where any device may operate subject to power and interference rules. The two that matter here:

- **24.0–24.25 GHz** — a 250 MHz-wide global ISM allocation: the LD2450's home ([HLK-LD2450 manual](https://www.easymanua.ls/hi-link/hlk-ld2450/manual?p=17)). The same 250 MHz is also its swept bandwidth, i.e. the *entire* ISM channel is used for the chirp.
- **61.0–61.5 GHz** — a 500 MHz ISM segment inside the wider 57–71 GHz unlicensed band ([FCC section 15.255 summary](https://www.federalregister.gov/documents/2023/07/24/2023-15367/fcc-empowers-short-range-radars-in-the-60-ghz-band)). The LD6002's 58–62 GHz span straddles it.

The contract of an ISM band: **you get the spectrum free, but you must tolerate interference from everyone else and keep power low.** That contract is why Section 8 (interference) and Section 1.6 (EIRP limits) exist.

## 1.6 EIRP and regulatory basics

Regulators limit **EIRP** (Equivalent Isotropically Radiated Power) — the power an isotropic antenna would need to produce the same field strength in the main-lobe direction.

**Formula (EIRP).**

$$\mathrm{EIRP} = P_t + G_t \quad [\mathrm{dBm}]$$

**Symbols.**

- $\mathrm{EIRP}$ — effective isotropically radiated power, dBm: the regulatory currency of radiated power; what a spectrum monitor measures.
- $P_t$ — conducted transmit power at the antenna port, dBm: power the PA delivers to the feedline.
- $G_t$ — transmit antenna gain in the main-lobe direction, dBi: how much the antenna concentrates power versus isotropic (Section 3.2).

**How to use it.**

- LD6002 datasheet: $P_t = 12\,\mathrm{dBm}$, $G_t = 4\,\mathrm{dBi}$ ([specs](https://www.hlktech.net/index.php?id=1180)):
  $$\mathrm{EIRP} = 12 + 4 = 16\,\mathrm{dBm} = 39.8\,\mathrm{mW}.$$
  (The English datasheet table also lists "EIRP 12 dBm" directly; treat 12–16 dBm as the envelope — both are far below the FCC 60 GHz limits of 20–40 dBm EIRP depending on segment and duty cycle.)

**Formula (field strength ↔ EIRP).** For an isotropic radiator in free space at distance $d$:

$$E = \frac{\sqrt{30 \cdot \mathrm{EIRP}_{\mathrm{W}}}}{d}$$

**Symbols.**

- $E$ — RMS electric field strength, volts per metre (V/m).
- $\mathrm{EIRP}_{\mathrm{W}}$ — EIRP in watts (W).
- $d$ — distance from the radiator, metres (m).

**How to use it (regulatory limit at 24 GHz).** FCC section 15.249 permits 250 mV/m at 3 m in 24.0–24.25 GHz ([eCFR 47 CFR 15.249](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/subject-group-ECFR2f2e5828339709e/section-15.249)). Inverting:

$$\mathrm{EIRP}_{\mathrm{W}} = \frac{E^{2} d^{2}}{30} = \frac{(0.25)^{2} \times 3^{2}}{30} = \frac{0.0625 \times 9}{30} = 1.875 \times 10^{-2}\,\mathrm{W} = 18.75\,\mathrm{mW} = 12.7\,\mathrm{dBm}.$$

So **a 24 GHz ISM radar may radiate about +12.7 dBm EIRP** — exactly why the LD2450 is a milliwatt-class device, and why its 6 m range (not 60 m) is a regulatory outcome as much as a technical one. The 60 GHz limits are much higher (up to +40 dBm average EIRP in the 61.0–61.5 GHz ISM segment for fixed devices), but the LD6002 uses only +12…+16 dBm because its application range is 0.4–1.5 m.

---

# 2. Transmission lines and impedance

## 2.1 A wave on a wire: telegrapher's equations

A wire carrying RF is not a lumped conductor — it is a waveguide for a transverse electromagnetic (TEM) wave. Two distributed parameters govern it:

- $L$ — inductance per unit length, henries per metre (H/m): energy stored in the magnetic field around the conductors.
- $C$ — capacitance per unit length, farads per metre (F/m): energy stored in the electric field between the conductors.

Maxwell's equations applied to a differential slice of line give the **telegrapher's equations**:

$$\frac{\partial v}{\partial x} = -L\,\frac{\partial i}{\partial t}, \qquad \frac{\partial i}{\partial x} = -C\,\frac{\partial v}{\partial t}$$

Combining them yields a wave equation with propagation velocity

$$v_p = \frac{1}{\sqrt{LC}}$$

**How to use it.** Polyethylene-filled coax ($\epsilon_r = 2.25$) has typical $L = 250\,\mathrm{nH/m}$, $C = 100\,\mathrm{pF/m}$:

$$v_p = \frac{1}{\sqrt{250 \times 10^{-9} \times 100 \times 10^{-12}}} = \frac{1}{\sqrt{2.5 \times 10^{-17}}} = \frac{1}{5.0 \times 10^{-9}} = 2.0 \times 10^{8}\,\mathrm{m/s} = \frac{c}{1.5}.$$

which equals $c/\sqrt{\epsilon_r} = c/1.5$ as expected. **The wave on a wire travels at a finite speed set by the dielectric** — the origin of all time-of-flight measurement in radar.

## 2.2 Characteristic impedance

**Formula.**

$$Z_0 = \sqrt{\frac{L}{C}}$$

**Symbols.**

- $Z_0$ — characteristic impedance, ohms (Ω): the impedance a travelling wave "sees" on an infinitely long line; the voltage-to-current ratio of the forward wave, $v^{+}/i^{+}$. A property of *line geometry and dielectric*, not of length or of the termination.
- $L$ — inductance per unit length, H/m.
- $C$ — capacitance per unit length, F/m.

**How to use it.** With $L = 250\,\mathrm{nH/m}$, $C = 100\,\mathrm{pF/m}$:

$$Z_0 = \sqrt{\frac{250 \times 10^{-9}}{100 \times 10^{-12}}} = \sqrt{2500} = 50.0\,\Omega.$$

For a coaxial line of inner radius $a$, outer radius $b$, dielectric constant $\epsilon_r$:

$$Z_0 = \frac{60}{\sqrt{\epsilon_r}}\ln\!\left(\frac{b}{a}\right)\ [\Omega] \qquad (\text{air-filled: } Z_0 = 60\ln(b/a)).$$

Air-filled 50 Ω requires $b/a = e^{50/60} = 2.3$; a typical 50 Ω coax has $b/a \approx 2.3$ with a plastic spacer.

## 2.3 Reflection coefficient

When a wave reaches a load $Z_L \neq Z_0$, part of it reflects.

**Formula.**

$$\Gamma = \frac{Z_L - Z_0}{Z_L + Z_0}$$

**Symbols.**

- $\Gamma$ — voltage reflection coefficient, dimensionless complex number: reflected voltage-wave amplitude ÷ incident voltage-wave amplitude at the load plane. $|\Gamma| \in [0,1]$ for passive loads; its phase says where the standing-wave minimum sits.
- $Z_L$ — load impedance, Ω: complex impedance presented by the load (antenna, amplifier input), $Z_L = R + jX$.
- $Z_0$ — characteristic impedance of the feeding line, Ω.

**How to use it.**

- Matched load, $Z_L = 50\,\Omega$: $\Gamma = 0$ — no reflection, all power delivered.
- Open circuit, $Z_L \to \infty$: $\Gamma \to +1$ — total reflection, phase 0°.
- Short circuit, $Z_L = 0$: $\Gamma = -1$ — total reflection, phase 180°.
- 75 Ω video cable on a 50 Ω port (the classic mismatch):
  $$\Gamma = \frac{75 - 50}{75 + 50} = \frac{25}{125} = 0.20.$$
  So $|\Gamma| = 0.2$: reflected wave is 20 % of incident voltage amplitude.

**Worked example at 24 GHz.** An LD2450 antenna feed designed for 50 Ω drifts to 60 Ω from a radome thickness error:

$$\Gamma = \frac{60 - 50}{60 + 50} = \frac{10}{110} = 0.0909.$$

$|\Gamma| = 0.091$ → about 0.8 % of power reflected (Section 2.5). Tolerable.

**Worked example at 60 GHz.** The same 10 Ω absolute error against a 25 Ω design impedance (some mmWave feeds use low $Z_0$):

$$\Gamma = \frac{35 - 25}{35 + 25} = \frac{10}{60} = 0.167 \Rightarrow 2.8\%\ \text{power reflected}.$$

The lesson: **at mmWave, absolute impedance tolerance is set by wavelength** — one millimetre of trace is a large fraction of $\lambda/4$ (at 60 GHz, $\lambda/4 = 1.25$ mm).

## 2.4 VSWR

**Formula.**

$$\mathrm{VSWR} = \frac{1 + |\Gamma|}{1 - |\Gamma|}$$

**Symbols.**

- $\mathrm{VSWR}$ — voltage standing-wave ratio, dimensionless (quoted as a ratio, e.g. 1.5:1): ratio of maximum to minimum voltage amplitude along the line, caused by interference between forward and reflected waves.
- $|\Gamma|$ — magnitude of the reflection coefficient (Section 2.3).

**How to use it.**

- $\Gamma = 0$ → VSWR = 1 (perfect match, "1:1").
- $\Gamma = 0.2$ (75 Ω on 50 Ω) → $\mathrm{VSWR} = 1.2/0.8 = 1.50$.
- $\Gamma = 1/3$ → $\mathrm{VSWR} = (4/3)/(2/3) = 2.0$ — the classic "2:1 is acceptable" limit.
- $\Gamma = 1$ (open/short) → VSWR $= \infty$.

**Inverse form** — recover $|\Gamma|$ from a VSWR spec:

$$|\Gamma| = \frac{\mathrm{VSWR} - 1}{\mathrm{VSWR} + 1}.$$

- VSWR 1.5 → $|\Gamma| = 0.5/2.5 = 0.20$.
- VSWR 2.0 → $|\Gamma| = 1/3 = 0.333$.
- VSWR 1.2 → $|\Gamma| = 0.2/2.2 = 0.0909$ — roughly what a well-designed 24 GHz patch achieves across its 250 MHz ISM band.

## 2.5 Power lost to mismatch

**Formula.**

$$\frac{P_{\mathrm{reflected}}}{P_{\mathrm{incident}}} = |\Gamma|^{2}, \qquad \frac{P_{\mathrm{delivered}}}{P_{\mathrm{incident}}} = 1 - |\Gamma|^{2}$$

**Symbols.**

- $P_{\mathrm{reflected}}$ — power carried back toward the source by the reflected wave, watts (W).
- $P_{\mathrm{incident}}$ — power in the forward-travelling wave at the load plane, W.
- $P_{\mathrm{delivered}}$ — net power absorbed by the load, W.
- $|\Gamma|^{2}$ — power reflection coefficient: voltage ratio squared gives power ratio (power $\propto V^{2}$ at fixed impedance).

**How to use it.**

- $|\Gamma| = 0.20$ → $|\Gamma|^{2} = 0.04$ → **4 % reflected, 96 % delivered**; mismatch loss $= -10\log_{10}(0.96) = 0.18\,\mathrm{dB}$.
- $|\Gamma| = 1/3$ → $|\Gamma|^{2} = 0.111$ → **11.1 % reflected**; loss $= -10\log_{10}(0.889) = 0.51\,\mathrm{dB}$.
- $|\Gamma| = 0.5$ → 25 % reflected; loss $= 1.25\,\mathrm{dB}$ — half the power gone.

**Return loss** expresses the same thing as a positive dB number:

$$\mathrm{RL} = -20\log_{10}|\Gamma| \quad [\mathrm{dB}]$$

- $|\Gamma| = 0.2$ → RL = 13.98 dB (typical antenna spec: "return loss > 10 dB", i.e. $|\Gamma| < 0.316$, < 10 % power reflected).
- $|\Gamma| = 0.1$ → RL = 20 dB, 1 % power reflected.

**Why mismatch matters in radar.** In the LD6002, mismatch at the PA output means: (a) power the regulator already paid for never reaches the chest; (b) reflected power heats the PA and can pull its frequency, destabilising the chirp (Section 8.2); (c) the standing wave on the feed makes the radiated pattern frequency-dependent across the GHz sweep. In a 12 dBm device, every 0.5 dB of mismatch loss is 11 % of link budget you cannot recover elsewhere.

## 2.6 Why 50 Ω?

Nothing is magic about 50 Ω — it is a historical compromise between three competing optima in coaxial cable ([LibreTexts, Ellingson section 7.5 "Why 50 Ohms?"](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electro-Optics/Book%3A_Electromagnetics_II_(Ellingson)/07%3A_Transmission_Lines_Redux/7.05%3A_Why_50_Ohms); [Microwaves101](https://www.microwaves101.com/encyclopedias/why-fifty-ohms)):

| Objective | Optimal $Z_0$ (air coax) | Mechanism |
|---|---|---|
| Minimum attenuation | ≈ 77 Ω (60–77 Ω) | dielectric/conductor loss vs current density trade-off |
| Maximum power handling | ≈ 30 Ω | breakdown field peaks near $b/a \approx 1.65$ |
| Maximum voltage handling | ≈ 60 Ω | field concentration between conductors |

50 Ω sits near the middle of 30 and 77 Ω — a "least-regret" choice from the 1930s–40s, locked in by connector standards (SMA, N, BNC) and instrument ports. 75 Ω won for television (receive-only CATV cares about loss, not power), which is why TV coax and radar bench live in different impedance worlds.

**Consequence for this project:** every instrument and cable in the bench chain (VNA, signal generator, spectrum analyser, the MMIC's own ports) is 50 Ω. The LD2450 and LD6002 expose no RF ports — their antennas are printed — but the *internal* RF chain is 50 Ω-referenced, and on-board feedlines are designed to it.

## 2.7 S-parameters

At microwave frequencies voltages and currents are hard to measure directly (probes disturb the wave), so networks are characterised by **scattering parameters** — ratios of travelling-wave amplitudes ([CERN, Caspers, "RF engineering basic concepts: S-parameters"](https://doi.org/10.5170/cern-2011-007.67); [UVM S-parameter notes](https://www.uvm.edu/~muse/modules/RFH/MUSE_S-parameters_081003.pdf)).

For a two-port with incident waves $a_1, a_2$ and outgoing waves $b_1, b_2$:

**Formulas.**

$$S_{11} = \left.\frac{b_1}{a_1}\right|_{a_2 = 0}, \qquad S_{21} = \left.\frac{b_2}{a_1}\right|_{a_2 = 0}$$

**Symbols.**

- $a_1$ — wave incident on port 1, units $\sqrt{\mathrm{W}}$ (normalised so $|a|^{2}$ = power in W).
- $b_1$ — wave leaving port 1, $\sqrt{\mathrm{W}}$.
- $b_2$ — wave leaving port 2, $\sqrt{\mathrm{W}}$.
- $S_{11}$ — input reflection coefficient: how much of the signal injected into port 1 comes straight back out of port 1, **with port 2 terminated in $Z_0$**. Equals $\Gamma$ (Section 2.3) when the far port is matched.
- $S_{21}$ — forward transmission coefficient: how much injected at port 1 exits port 2 (gain if > 0 dB, insertion loss if < 0 dB).
- $a_2 = 0$ means port 2 is perfectly absorbed — no signal re-enters from the load side.

**How to use it.**

- Filter with $S_{21} = -0.5\,\mathrm{dB}$ at 24.125 GHz transmits $10^{-0.05} = 0.891$ of power: 89.1 % through, 10.9 % lost.
- Antenna with $S_{11} = -15\,\mathrm{dB}$ at 60 GHz: $|\Gamma| = 10^{-15/20} = 0.178$ → VSWR $= 1.178/0.822 = 1.43$, reflected power $= 0.178^{2} = 3.2\,\%$.
- $S_{11} = -10\,\mathrm{dB}$ is the usual "acceptable match" line: $|\Gamma| = 0.316$, 10 % power reflected.

**dB conversions.**

$$|S_{11}|_{\mathrm{dB}} = 20\log_{10}|S_{11}|, \qquad |S_{21}|_{\mathrm{dB}} = 20\log_{10}|S_{21}|.$$

$S_{11}$ and $S_{21}$ are complex (magnitude *and* phase); a VNA plots both. The phase of $S_{21}$ gives electrical length, the phase of $S_{11}$ tells you whether the load is inductive or capacitive — the raw data for any matching-network design.


---

# 3. Antennas

## 3.1 Radiation from accelerating charges

An antenna radiates because accelerating charges produce a time-varying electromagnetic field that detaches from the source and propagates outward. The fundamental radiator is the **Hertzian dipole** — a short current element $I\,dl$ oscillating at frequency $f$. Its time-averaged radiated power is

$$P_{\mathrm{rad}} = \frac{\eta_0 \pi I^2}{3}\left(\frac{dl}{\lambda}\right)^{2}$$

**Symbols.**

- $P_{\mathrm{rad}}$ — time-averaged radiated power, watts (W).
- $\eta_0$ — impedance of free space, $376.73\,\Omega \approx 120\pi\,\Omega$: the ratio $E/H$ of a plane wave in vacuum, volts per ampere.
- $I$ — RMS current amplitude in the element, amperes (A).
- $dl$ — element length, metres (m).
- $\lambda$ — wavelength, metres (m).

**How to use it.** A 1 mm wire element at 60 GHz ($\lambda = 5.0$ mm) carrying 100 mA:

$$P_{\mathrm{rad}} = \frac{376.73 \times \pi \times (0.1)^2}{3}\left(\frac{0.001}{0.005}\right)^{2} = 3.945 \times 0.04 = 0.158\,\mathrm{W}.$$

At 24 GHz ($\lambda = 12.5$ mm) the same wire radiates $\left(\frac{0.001}{0.0125}\right)^2 = 0.0064$ of the same prefactor: $P_{\mathrm{rad}} = 3.945 \times 0.0064 = 0.0253\,\mathrm{W}$ — **6.3× less** for the same physical element. Radiated power rises steeply with electrical length $dl/\lambda$; this is why antennas shrink with frequency and why a "wire" at mmWave is a printed patch only a few millimetres long.

Physical meaning: radiation is not mysterious — it is the far-field part of the near-field energy that the oscillating current fails to keep. Every antenna formula in this section is bookkeeping for that fact.

## 3.2 Patterns, directivity and gain

An antenna's **radiation pattern** $U(\theta,\phi)$ maps radiated intensity versus direction. Two figures of merit compare it to an isotropic radiator (one that radiates equally in all directions):

$$D = \frac{4\pi\, U_{\max}}{P_{\mathrm{rad}}}, \qquad G = \eta_{\mathrm{rad}}\, D$$

**Symbols.**

- $D$ — directivity, dimensionless (quoted in dBi): how concentrated the pattern is, ignoring losses. $D = 1$ (0 dBi) for isotropic.
- $U_{\max}$ — maximum radiation intensity, watts per steradian (W/sr).
- $P_{\mathrm{rad}}$ — total radiated power, W; the integral $\oint U\,d\Omega$ over the full sphere ($4\pi$ steradians).
- $G$ — gain, dimensionless (dBi): directivity *including* ohmic/dielectric losses.
- $\eta_{\mathrm{rad}}$ — radiation efficiency, dimensionless: fraction of accepted power that actually radiates ($0 < \eta_{\mathrm{rad}} \le 1$).
- $d\Omega$ — solid-angle element, steradians (sr).

**How to use it.** An antenna radiating 1 W total with peak intensity 3.18 W/sr:

$$D = \frac{4\pi \times 3.18}{1} = 40.0 \Rightarrow 10\log_{10}(40.0) = 16.0\,\mathrm{dBi}.$$

If $\eta_{\mathrm{rad}} = 0.7$ (30 % lost as heat in the copper/substrate), $G = 0.7 \times 40 = 28 \Rightarrow 14.5\,\mathrm{dBi}$. **Gain always ≤ directivity**; the difference is loss. On the LD6002's FR-4-class PCB at 60 GHz, dielectric loss is significant, so the vendor's 4 dBi figure already includes it.

The physical meaning of the "isotropic comparison": it answers "how much better is this antenna at putting watts *toward the chest* than a hypothetical perfect sphere would?" Every dBi of gain is a multiplier on both transmitted power density and received aperture in the radar equation (Section 4.6).

## 3.3 Effective aperture

An antenna in a plane wave of power density $S$ (W/m²) delivers power $P_r = S\,A_e$ to a matched load. $A_e$ is the **effective aperture**:

$$A_e = \frac{\lambda^{2}}{4\pi}\,G$$

**Symbols.**

- $A_e$ — effective (aperture) area, square metres (m²): the *electrical* collecting area — not the physical metal area, but the area that really intercepts power. Always smaller than physical area for a lossy antenna, and it shrinks as $\lambda^{2}$ for fixed gain.
- $\lambda$ — wavelength, m.
- $G$ — antenna gain (linear, not dB), dimensionless.

**How to use it.**

- LD6002 patch, $G = 4\,\mathrm{dBi} = 2.51$, $\lambda = 0.0050$ m:
  $$A_e = \frac{(0.0050)^{2}}{4\pi} \times 2.51 = \frac{2.5 \times 10^{-5}}{12.566} \times 2.51 = 4.97 \times 10^{-6}\,\mathrm{m^2} = 0.0497\,\mathrm{cm^2}.$$
- LD2450-style patch, $G = 8\,\mathrm{dBi} = 6.31$, $\lambda = 0.0125$ m:
  $$A_e = \frac{(0.0125)^{2}}{4\pi} \times 6.31 = \frac{1.5625 \times 10^{-4}}{12.566} \times 6.31 = 7.84 \times 10^{-5}\,\mathrm{m^2} = 0.784\,\mathrm{cm^2}.$$

Note the counter-intuitive result: **the 24 GHz antenna collects 16× more area than the 60 GHz one despite being "the same kind" of patch**, because $A_e \propto \lambda^{2}$ at fixed gain. This is exactly compensated in the radar equation by the $\lambda^{2}$ term in the numerator — a cancellation that only holds for fixed *gain*; for fixed *physical size*, higher frequency wins (Section 4.6).

## 3.4 Gain from aperture

The inverse relation — how much gain a physical aperture delivers:

$$G = \frac{4\pi A_e}{\lambda^{2}}$$

**Symbols.**

- $G$ — gain, dimensionless (dBi).
- $A_e$ — effective aperture, m² (for an efficient antenna, ≈ physical aperture area × aperture efficiency $\eta_a$, typically 0.5–0.8).
- $\lambda$ — wavelength, m.

**How to use it.**

- Same 1 cm² ($10^{-4}$ m²) aperture at 24 GHz:
  $$G = \frac{4\pi \times 10^{-4}}{(0.0125)^{2}} = \frac{1.2566 \times 10^{-3}}{1.5625 \times 10^{-4}} = 8.04 \Rightarrow 9.05\,\mathrm{dBi}.$$
- The *same* 1 cm² aperture at 60 GHz:
  $$G = \frac{4\pi \times 10^{-4}}{(0.0050)^{2}} = \frac{1.2566 \times 10^{-3}}{2.5 \times 10^{-5}} = 50.3 \Rightarrow 17.0\,\mathrm{dBi}.$$

**This is the core "why mmWave" result:** identical physical size gives **+8 dB more gain** at 60 GHz than at 24 GHz (exactly $20\log_{10}(60/24) = 7.96$ dB). Small antennas, big gain — the reason a 15 × 44 mm module can do anything useful at all.

## 3.5 Half-wave dipole

The half-wave dipole ($L = \lambda/2$) is the reference antenna of all RF work: a centre-fed straight wire whose length is half a wavelength, resonant with a real input impedance.

**Formulas.**

$$L = \frac{\lambda}{2}, \qquad R_{\mathrm{rad}} \approx 73\,\Omega, \qquad D = 1.64 = 2.15\,\mathrm{dBi}$$

**Symbols.**

- $L$ — physical length of the dipole, m.
- $\lambda$ — wavelength, m.
- $R_{\mathrm{rad}}$ — radiation resistance, Ω: the equivalent lumped resistance that would dissipate the same power the antenna radiates; it appears as the real part of input impedance.
- $D$ — directivity, dimensionless (dBi): 1.64 means 64 % more focused than isotropic; 0 dBd (decibels relative to a dipole) by definition.

**How to use it.**

- 24 GHz: $L = 12.49/2 = 6.25$ mm — a wire you can barely see.
- 60 GHz: $L = 5.00/2 = 2.50$ mm — smaller than a grain of rice.

Exact-length input impedance is $Z_{\mathrm{in}} = 73 + j42.5\,\Omega$ (slightly inductive); the *resonant* length (imaginary part zero) is ~5 % shorter, giving $Z_{\mathrm{in}} \approx 70 + j0\,\Omega$. This is why 75 Ω coax (Section 2.6) mates naturally to a dipole — the historical accident that put TV antenna lead-in at 75 Ω.

Practical relevance: the LD2450/LD6002 use *patch* antennas (Section 3.6), but every patch is analysed as an assembly of magnetic-current slots whose impedance behaviour mirrors the dipole's. The 73 Ω / 2.15 dBi pair is the yardstick every other antenna spec is quoted against.

## 3.6 Patch antennas

A microstrip patch antenna is a flat metal rectangle on a grounded dielectric substrate; it radiates from fringing fields at its two open edges. It is *the* antenna of mmWave radar modules ([Park et al., wide-angle FoV radar module](https://jees.kr/journal/view.php?doi=10.26866%2Fjees.2024.5.r.249); [Aziz et al., 24 GHz patch array](https://doi.org/10.23919/eucap48036.2020.9135772)) because it is low-profile, PCB-printable, cheap, and trivially arrayed.

**Formulas (transmission-line model).**

$$W = \frac{c}{2f_r}\sqrt{\frac{2}{\epsilon_r + 1}}, \qquad L = \frac{c}{2f_r\sqrt{\epsilon_{\mathrm{eff}}}} - 2\Delta L$$

**Symbols.**

- $W$ — patch width, m: chosen for efficient radiation and input impedance; not critical to resonance.
- $L$ — patch length, m: the resonant dimension, slightly shorter than a half-wavelength *in the substrate* because fringing fields make each open end look electrically longer.
- $f_r$ — resonant frequency, Hz.
- $\epsilon_r$ — relative permittivity of the substrate, dimensionless (FR-4 ≈ 4.4, PTFE ≈ 2.2, radar laminates 2.2–3.5).
- $\epsilon_{\mathrm{eff}}$ — effective permittivity, dimensionless: the field straddles substrate and air, so it sees something between $\epsilon_r$ and 1; for $W/h > 1$, $\epsilon_{\mathrm{eff}} \approx (\epsilon_r+1)/2 + (\epsilon_r-1)/2\,(1+12h/W)^{-1/2}$.
- $\Delta L$ — fringing length extension at each open end, m (Hammerstad expression, ~0.3–0.5× substrate height $h$).
- $h$ — substrate thickness, m.

**How to use it at 24 GHz.** Substrate $\epsilon_r = 3.55$, $h = 0.5$ mm, $f_r = 24.125$ GHz:

$$W = \frac{3 \times 10^{8}}{2 \times 24.125 \times 10^{9}}\sqrt{\frac{2}{4.55}} = 6.218 \times 10^{-3} \times 0.664 = 4.13\,\mathrm{mm}.$$
$$\epsilon_{\mathrm{eff}} \approx \frac{3.55+1}{2} = 2.28 \ \text{(thin substrate first guess)}, \quad L \approx \frac{3\times10^{8}}{2 \times 24.125\times10^{9} \times \sqrt{2.28}} - 2(0.3h) = 4.12 - 0.30 \approx 3.8\,\mathrm{mm}.$$

So a 24 GHz patch is about **4.1 × 3.8 mm** — you can fit a 1×2 or 2×2 array inside the LD2450's 15 mm width.

**How to use it at 60 GHz.** Same substrate, $f_r = 60$ GHz: $W$ scales as $1/f_r$, so $W \approx 4.13 \times 24.125/60 = 1.66$ mm, $L \approx 1.5$ mm. **A 60 GHz patch is 2.5× smaller in each dimension than a 24 GHz patch** — 6.25× less board area for the same electrical behaviour.

**Why these modules use patches** (the exam answer):

1. **Low profile** — etched on the PCB itself, zero assembly steps, mm thick.
2. **Array-able** — identical elements at $\lambda/2$ spacing form the 1T2R (LD2450) and 2T2R (LD6002) arrays; gain adds, beamwidth narrows (Section 3.7).
3. **Matches the MMIC** — direct microstrip feed from the chip's launch, no connector.
4. **Conformal** — hidden behind a plastic radome, no aperture cut in the enclosure. The LD2450 datasheet devotes a whole section to radome design: cover height should be a multiple of $\lambda/2$ in air (at 24.125 GHz, ≈6.2 mm) and thickness a multiple of half-wavelength *in the radome material* (ABS $\epsilon_r = 2.5$ → ≈3.9 mm), otherwise reflections wreck $S_{11}$ and gain ([LD2450 manual section 9](https://www.easymanua.ls/hi-link/hlk-ld2450/manual?p=17)).

**Trade-offs:** patches are narrowband (VSWR < 2 bandwidth ≈ 1–3 % for thin substrates — fine for the LD2450's 1 % ISM sweep, tight for a GHz-wide 60 GHz chirp), lossy on cheap laminates at mmWave (why $\eta_{\mathrm{rad}}$ hurts $G$), and have higher cross-polarisation than horns ([IET, rhombic patch array for 24 GHz](https://digital-library.theiet.org/doi/pdf/10.1049/iet-map.2015.0086?download=true)).

## 3.7 Beamwidth

The half-power beamwidth (HPBW) is the angular width of the main lobe 3 dB below its peak:

$$\theta_{3\mathrm{dB}} \approx 0.886\,\frac{\lambda}{D} \quad [\mathrm{rad}] \qquad\Longleftrightarrow\qquad \theta_{3\mathrm{dB}} \approx 50.8\,\frac{\lambda}{D} \quad [\mathrm{deg}]$$

**Symbols.**

- $\theta_{3\mathrm{dB}}$ — half-power beamwidth, radians or degrees: angular separation between the two directions where power is half the peak; defines the antenna's "field of view" and, multiplied by range, its cross-range resolution.
- $\lambda$ — wavelength, m.
- $D$ — aperture width (array length or dish diameter), m. The 0.886 constant is for a uniformly illuminated rectangular aperture; tapering (to lower sidelobes) widens it.

**How to use it.**

- LD2450 array: $D = 15$ mm (module width), $\lambda = 12.5$ mm:
  $$\theta_{3\mathrm{dB}} = 0.886 \times \frac{12.5}{15} = 0.738\,\mathrm{rad} = 42.3^\circ.$$
  With a 1×2 array ($D \approx 2 \times \lambda/2 = \lambda = 12.5$ mm effective) it narrows toward ~30–35°, consistent with the ±60° azimuth spec being the *element* pattern edge, not the HPBW.
- LD6002: vendor spec ±60° in both planes ([specs](https://www.hlktech.net/index.php?id=1180)) — a deliberately **wide** beam because a vitals radar must see a person who may not be centred. Inverted, that implies an aperture $D \approx 0.886 \times 5.0/2.09 = 2.1$ mm — i.e. the 4 dBi figure corresponds to a very small effective aperture (Section 3.3).
- Same 4 cm aperture at 60 GHz: $\theta_{3\mathrm{dB}} = 0.886 \times 5.0/40 = 0.111\,\mathrm{rad} = 6.3^\circ$, versus $0.886 \times 12.5/40 = 0.277\,\mathrm{rad} = 15.9^\circ$ at 24 GHz. **Same physical size → 2.5× narrower beam at 60 GHz.**

For an $N$-element uniform linear array at spacing $d$:

$$\theta_{3\mathrm{dB}} \approx \frac{0.886\,\lambda}{N d\cos\theta_0}$$

where $\theta_0$ is the scan angle from broadside ([RFLab, antenna arrays](https://rfstudiolabs.com/theory/antenna-arrays.html)). At $\lambda/2$ spacing, broadside: $\theta_{3\mathrm{dB}} \approx 101^\circ/N$. An 8-element array → 12.6°.

**Cross-range resolution** follows directly: $\delta_{\mathrm{cross}} = R\,\theta_{3\mathrm{dB}}$. At $R = 1$ m, a 15.9° beam blurs targets 28 cm apart; a 6.3° beam separates 11 cm. For the LD2450 tracking three people in a room, angular sharpness is what turns range bins into (x, y) coordinates.

## 3.8 Polarisation mismatch loss

A receiving antenna captures full power only if its polarisation matches the incoming wave's:

$$\mathrm{PLF} = |\hat{e}_i \cdot \hat{e}_a|^{2} = \cos^{2}\psi \quad (\text{linear waves})$$

**Symbols.**

- $\mathrm{PLF}$ — polarisation loss factor, dimensionless (0 to 1): fraction of incident power the antenna can extract given the polarisation geometry.
- $\hat{e}_i$ — unit polarisation vector of the incident wave, dimensionless (direction of its $\mathbf{E}$ field).
- $\hat{e}_a$ — unit polarisation vector of the antenna (as if transmitting), dimensionless.
- $\psi$ — angle between the two polarisation directions, degrees or radians.

**How to use it.**

- Co-polarised ($\psi = 0$): $\mathrm{PLF} = 1$ → 0 dB loss.
- $\psi = 45^\circ$: $\mathrm{PLF} = \cos^2 45^\circ = 0.5$ → $10\log_{10}(0.5) = -3.01$ dB — **half the power**.
- Cross-polarised ($\psi = 90^\circ$): $\mathrm{PLF} = 0$ → $-\infty$ dB, total blindness.
- Linear wave on a circular antenna (either handedness): always 3 dB — a circular antenna only captures the co-rotating component.

**Radar relevance.** In monostatic radar the same antenna transmits and receives, so TX and RX polarisation always match each other (PLF = 1 on the return path) *unless the target rotates the polarisation*. A human chest is a lossy, curved, dielectric scatterer: it partially depolarises. For the LD2450/LD6002, both elements of each pair are identically oriented (linear, along the array axis), so the design assumption is co-polar reflection — reasonable for a front-on torso, degraded at oblique orientations. A 3 dB polarisation loss from a body roll is a real term in the link budget of a vitals radar.

## 3.9 Friis transmission equation

The Friis equation gives received power between two antennas in free space:

$$P_r = P_t\, G_t\, G_r \left(\frac{\lambda}{4\pi R}\right)^{2}$$

**Symbols.**

- $P_r$ — received power delivered to the matched load, watts (W).
- $P_t$ — transmitted power into the antenna, W.
- $G_t$ — transmit antenna gain toward the receiver, linear (dBi → linear via $10^{G_{\mathrm{dB}}/10}$).
- $G_r$ — receive antenna gain toward the transmitter, linear.
- $\lambda$ — wavelength, m.
- $R$ — distance between antennas, m (must be in the far field of both: $R > 2D^2/\lambda$).
- The factor $(\lambda/4\pi R)^{2}$ is the **free-space path gain**; its reciprocal is FSPL (Section 4.1).

**How to use it — two patch antennas at 24 GHz, 1 m apart.** $P_t = 100$ mW, $G_t = G_r = 8$ dBi $= 6.31$, $\lambda = 0.0125$ m, $R = 1$ m:

$$P_r = 0.100 \times 6.31 \times 6.31 \times \left(\frac{0.0125}{4\pi \times 1}\right)^{2} = 0.100 \times 39.8 \times \left(9.95 \times 10^{-4}\right)^{2}$$
$$= 3.98 \times 9.90 \times 10^{-7} = 3.94 \times 10^{-6}\,\mathrm{W} = 3.94\,\mu\mathrm{W} = -24.0\,\mathrm{dBm}.$$

In dB bookkeeping (the way engineers actually do it):

$$P_r[\mathrm{dBm}] = P_t[\mathrm{dBm}] + G_t[\mathrm{dBi}] + G_r[\mathrm{dBi}] - \mathrm{FSPL}[\mathrm{dB}]$$
$$= 20 + 8 + 8 - 60.05 = -24.05\,\mathrm{dBm} \ \checkmark$$

(Using FSPL = 60.05 dB at 24 GHz / 1 m, derived in Section 4.1.)

**Same link at 60 GHz, 1 m** ($\lambda = 0.0050$ m, same gains and power):

$$P_r = 0.100 \times 39.8 \times \left(\frac{0.0050}{4\pi}\right)^{2} = 3.98 \times 1.58 \times 10^{-7} = 6.29 \times 10^{-7}\,\mathrm{W} = -32.0\,\mathrm{dBm}.$$

**8 dB worse** — purely because $\lambda$ shrank while gain stayed at 8 dBi. But recall Section 3.4: the *same physical* antennas would have 8 dB more gain at 60 GHz, cancelling this exactly. The Friis equation's $\lambda^{2}$ and the aperture-gain law's $1/\lambda^{2}$ are the same physics seen from two sides.

**Polarisation-aware form** (when TX and RX polarisations differ):

$$P_r = P_t\, G_t\, G_r\, \mathrm{PLF} \left(\frac{\lambda}{4\pi R}\right)^{2}$$

with PLF from Section 3.8 — e.g. a 45° polarisation mismatch between two linear patches costs another 3.01 dB on top of the -24.0 dBm above, giving -27.1 dBm.


---

# 4. Propagation and link budget

## 4.1 Free-space path loss

Free-space path loss (FSPL) is the geometric spreading loss of a spherical wave between two antennas in vacuum, with no obstruction, reflection or absorption:

$$\mathrm{FSPL} = \left(\frac{4\pi R}{\lambda}\right)^{2}$$

**Symbols.**

- $\mathrm{FSPL}$ — free-space path loss, dimensionless power ratio (quoted in dB): how much weaker the power density is at distance $R$ than at 1 m, *after* accounting for the receiving antenna's shrinking effective aperture with distance.
- $R$ — distance between antennas, m.
- $\lambda$ — wavelength, m.

**Derivation in one line.** Power density at $R$ from an isotropic source is $P_t/(4\pi R^2)$; the receiver's aperture is $A_e = \lambda^2 G_r/4\pi$; the ratio $P_r/P_t = G_t G_r \lambda^2/(4\pi R)^2$ leaves the path factor $(4\pi R/\lambda)^2$ when gains are stripped out. It is *not* "energy spread over a sphere" alone — the $\lambda^2$ (aperture) term is why FSPL grows with frequency at fixed gain.

**dB form (the engineering workhorse).**

$$\mathrm{FSPL}[\mathrm{dB}] = 20\log_{10}\!\left(\frac{4\pi R}{\lambda}\right) = 32.45 + 20\log_{10} f_{\mathrm{MHz}} + 20\log_{10} R_{\mathrm{km}}$$

**How to use it — the exam question: FSPL at 24 GHz, 10 m.**

$f = 24\,000$ MHz, $R = 0.01$ km:

$$\mathrm{FSPL} = 32.45 + 20\log_{10}(24000) + 20\log_{10}(0.01) = 32.45 + 87.60 - 40.00 = 80.05\,\mathrm{dB}.$$

Cross-check with the linear form: $\lambda = 0.0125$ m, $4\pi R/\lambda = 4\pi \times 10/0.0125 = 10\,053$, $20\log_{10}(10\,053) = 80.05$ dB ✓.

**More worked examples:**

| $f$ | $R$ | FSPL | One-line calculation |
|---|---|---|---|
| 24.0 GHz | 1 m | **60.05 dB** | $32.45 + 87.60 + 0 = 120.05$? No: $R_{\mathrm{km}} = 0.001$ → $20\log_{10}(0.001) = -60$ → $32.45+87.60-60 = 60.05$ |
| 24.0 GHz | 6 m | **75.61 dB** | $60.05 + 20\log_{10}(6) = 60.05 + 15.56$ |
| 60.0 GHz | 1 m | **68.01 dB** | $32.45 + 20\log_{10}(60000) - 60 = 32.45 + 95.56 - 60$ |
| 60.0 GHz | 1.5 m | **71.53 dB** | $68.01 + 20\log_{10}(1.5) = 68.01 + 3.52$ |

**Physical meaning.** FSPL is the "tax" every link pays for distance and frequency. Note the 20 dB/decade law: 10× distance costs 100× power. And 24 → 60 GHz costs $20\log_{10}(60/24) = 7.96$ dB at equal gain — the same 8 dB that antenna aperture gain recovers (Section 3.4). FSPL alone is why radar range budgets are done in dB: additions and subtractions replace multiplications by 10⁸.

## 4.2 Atmospheric absorption

Gases absorb RF energy through molecular resonances. The dominant mechanism below 100 GHz is **oxygen** (a magnetic-dipole transition near 60 GHz) plus **water vapour** (a rotational line at 22.2 GHz and a continuum rising with frequency). ITU-R P.676 models the total as a line-by-line sum ([ITU-R P.676-12](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.676-12-201908-S!!PDF-E.pdf)).

**Formula (specific attenuation along a path).**

$$A_{\mathrm{gas}} = \gamma_{\mathrm{O_2}} \cdot d + \gamma_{\mathrm{H_2O}} \cdot d \quad [\mathrm{dB}]$$

**Symbols.**

- $A_{\mathrm{gas}}$ — total gaseous absorption, decibels (dB).
- $\gamma_{\mathrm{O_2}}$ — oxygen-specific attenuation, dB/km: pressure-broadened O₂ resonance lines; near 60 GHz dozens of lines merge into one broad band peaking around **10–15 dB/km at sea level** ([ITU-R P.676](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.676-12-201908-S!!PDF-E.pdf); [Luini et al., Ka-to-W band propagation](https://doi.org/10.5772/66660)).
- $\gamma_{\mathrm{H_2O}}$ — water-vapour attenuation, dB/km: ~0.2 dB/km near the 22.2 GHz line in reference conditions (7.5 g/m³), rising toward ~1 dB/km by 100 GHz; strongly humidity-dependent ([Luini et al.](https://doi.org/10.5772/66660)).
- $d$ — path length, km.

**How to use it.**

- **60 GHz over 10 m** (peak O₂, $\gamma \approx 15$ dB/km): $A = 15 \times 0.01 = 0.15$ dB — negligible.
- **60 GHz over 100 m**: $A = 1.5$ dB — noticeable but survivable.
- **60 GHz over 1 km**: $A = 15$ dB — this is why 60 GHz is a *short-range* band: the atmosphere itself enforces cell reuse.
- **24 GHz over 6 m** ($\gamma_{\mathrm{O_2}} \approx 0.02$ dB/km, $\gamma_{\mathrm{H_2O}} \approx 0.18$ dB/km at 10 g/m³, per [PA0EHG propagation notes](http://pa0ehg.com/propagat.htm)): $A \approx 0.20 \times 0.006 = 0.0012$ dB — utterly negligible.

**Why 24 GHz is a "sweet spot."** Between the 22.2 GHz water line and the 60 GHz oxygen wall there is a relative atmospheric window: total gas loss stays ≈0.1–0.2 dB/km — a fraction of a dB even over hundreds of metres — while the band still offers mmWave-small antennas and a licence-free 250 MHz chunk. The LD2450's 6 m indoor range never sees an atmosphere; the LD6002's 1.5 m range likewise (0.02 dB). **For this project, atmospheric absorption is a non-issue — but it explains why the same technology cannot be scaled to 100 m at 60 GHz without raising power or dropping frequency.**

**The other side of the coin:** the 60 GHz oxygen peak is a *feature* for dense deployments — two rooms apart, the O₂ wall attenuates interference, so many LD6002 units can coexist in a building without coordinating ([TI, 60 GHz sensing white paper](https://www.ti.com/lit/wp/spry328/spry328.pdf)).

## 4.3 Multipath fading

In real rooms the receiver gets not one wave but a sum: direct path plus reflections off floor, walls, furniture, and the person's own body. The sum's amplitude fluctuates as phases add constructively or destructively — **multipath fading**.

**Formula (two-path interference).**

$$E_{\mathrm{tot}} = E_0\left(1 + \rho\, e^{-j\Delta\phi}\right), \qquad \Delta\phi = \frac{2\pi\,\Delta r}{\lambda}$$

**Symbols.**

- $E_{\mathrm{tot}}$ — resultant field amplitude, V/m.
- $E_0$ — direct-path field amplitude, V/m.
- $\rho$ — reflection coefficient magnitude of the secondary path (0–1; $\rho = 1$ for a perfect conductor).
- $\Delta\phi$ — phase difference between paths, radians.
- $\Delta r$ — path-length difference between the two rays, m.
- $\lambda$ — wavelength, m.

**How to use it.** Direct and floor-reflected rays differ by $\Delta r = \lambda/2 = 6.25$ mm at 24 GHz:

$$\Delta\phi = \frac{2\pi \times 6.25\times10^{-3}}{12.5\times10^{-3}} = \pi \ \Rightarrow\ E_{\mathrm{tot}} = E_0(1 - 1) = 0 \ \text{(with } \rho = 1\text{)}.$$

Total cancellation: a **deep fade**. At 60 GHz the same 6.25 mm path difference is $1.25\lambda$ → $\Delta\phi = 2.5\pi$ → partial cancellation. Key insight: **fade positions are spaced ~$\lambda/2$ apart**, so at 60 GHz the fade pattern has 5 mm granularity vs 12.5 mm at 24 GHz — a person walking 2 cm through the beam at 60 GHz crosses ~4 fade cycles, at 24 GHz ~1.6.

**Consequences for this project:**

- The LD2450's (x, y) track can jump when the target moves through a fade — the *range* is stable (range comes from beat frequency, not amplitude) but SNR dips.
- FMCW radars mitigate amplitude fading by processing **phase** (Sections 6.7, 7.2), which fades far more gracefully than magnitude.
- In statistics, the sum of many random phasors → Rayleigh-distributed amplitude; with a dominant direct path → Rician (K-factor > 0). A vitals radar 1 m from a chest in LOS has a strong direct component: Rician with high K — the *favourable* case.

## 4.4 Two-ray ground-reflection model

The simplest deterministic multipath model: one direct ray, one reflection off the ground plane between two antennas at heights $h_t$, $h_r$ ([Wikipedia, two-ray ground-reflection model](https://en.wikipedia.org/wiki/Two-ray_ground-reflection_model)).

**Formula (far-field two-ray received power).**

$$P_r \approx P_t G_t G_r \frac{(h_t h_r)^2}{R^4} \qquad (R \gg R_{\mathrm{bp}})$$

**Symbols.**

- $P_r$ — received power, W.
- $P_t$ — transmitted power, W.
- $G_t, G_r$ — antenna gains toward each other, linear.
- $h_t, h_r$ — transmit and receive antenna heights above the reflecting plane, m.
- $R$ — horizontal distance between antennas, m.
- Valid only beyond the **breakpoint distance** $R_{\mathrm{bp}} = 4h_t h_r/\lambda$; below it, free-space ($R^{-2}$) applies.

**Breakpoint formula.**

$$R_{\mathrm{bp}} = \frac{4\, h_t\, h_r}{\lambda}$$

**How to use it.** Two modules at $h_t = h_r = 1.5$ m (typical wall-mount height, per LD2450 install guidance):

- At 24 GHz ($\lambda = 12.5$ mm): $R_{\mathrm{bp}} = 4 \times 1.5 \times 1.5 / 0.0125 = 720$ m.
- At 60 GHz ($\lambda = 5.0$ mm): $R_{\mathrm{bp}} = 4 \times 1.5 \times 1.5 / 0.0050 = 1800$ m.

**Both far beyond this project's 0.4–6 m operating range.** So indoors at mmWave, the two-ray $R^{-4}$ regime is *never reached* for module-to-module or module-to-chest links — propagation is effectively free-space ($R^{-2}$) plus small-scale fading (Section 4.3). This is a genuinely counter-intuitive mmWave result: **shorter wavelength pushes the two-ray breakpoint *farther* away**, because the first Fresnel zone stays clear longer.

**Where the model does bite:** when $R$ approaches hundreds of metres (outdoor vehicle-to-vehicle at 24 GHz), $P_r$ falls as $1/R^4$ instead of $1/R^2$ — twice the dB-per-decade slope, cutting range hard. The two-slope model (20 dB/decade then 40 dB/decade, joined at $R_{\mathrm{bp}}$) is the standard engineering approximation ([Stanford EE359 lecture notes](https://web.stanford.edu/class/ee359/pdfs/lecture2_handout.pdf)).

## 4.5 Indoor propagation

Rooms are not free space: walls, partitions and furniture add loss and scattering. The empirical workhorse is the **log-distance path-loss model**:

$$\mathrm{PL}[\mathrm{dB}] = \mathrm{PL}_0 + 10\, n\, \log_{10}\!\left(\frac{d}{d_0}\right) + X_\sigma$$

**Symbols.**

- $\mathrm{PL}$ — path loss at distance $d$, dB.
- $\mathrm{PL}_0$ — path loss at a reference distance $d_0$, dB (usually taken as FSPL at $d_0$ = 1 m).
- $n$ — path-loss exponent, dimensionless: $n = 2$ is free space; measured indoor mmWave values run 1.8–2.4 for LOS, 2.5–4 for NLOS through walls.
- $d$ — actual distance, m; $d_0$ — reference distance, m (1 m).
- $X_\sigma$ — zero-mean Gaussian shadowing random variable, dB, with standard deviation $\sigma$ (typically 3–8 dB indoors).

**How to use it.** With $\mathrm{PL}_0 = 60.05$ dB (FSPL at 24 GHz, 1 m), $n = 2.2$ (measured LOS office), at $d = 6$ m:

$$\mathrm{PL} = 60.05 + 10 \times 2.2 \times \log_{10}(6/1) = 60.05 + 22 \times 0.778 = 60.05 + 17.1 = 77.2\,\mathrm{dB}.$$

Free space would give 75.6 dB (Section 4.1) — the excess is only 1.6 dB over 6 m because $n$ is close to 2. **At these ranges indoor mmWave behaves almost like free space in LOS**, which is why the radar equation (Section 4.6) with no extra loss term predicts the LD2450/LD6002 ranges correctly to within a few dB.

The shadowing term $X_\sigma$ explains why a person walking behind a partition occasionally drops off the LD2450's display: a 6 dB shadowing dip is a factor of 4 in received power, and near the detection threshold that is the difference between a track and a miss.

## 4.6 The radar range equation — full derivation

This is the derivation exam question. Four steps, each one line of physics ([Keysight, "A Framework for Understanding: Deriving the Radar Range Equation"](https://hallaweb.jlab.org/tech/Detectors/public_html/manuals/data_sheets-manuals/J-L/K/keysight/measurement_techniques/Content/Aerospace_Defense%20Radar%20Measurements/1.Radar%20Measurements%20Part%201.pdf); [USAF Academy ECE 495](https://usafa-ece.github.io/ece-495-ew/decks/L03_RadarRangeEquation.html)).

**Step 1 — power density at the target.** A transmitter radiates $P_t$ through an antenna of gain $G_t$; the sphere of radius $R$ has area $4\pi R^2$:

$$S_t = \frac{P_t G_t}{4\pi R^{2}} \qquad [\mathrm{W/m^2}]$$

**Step 2 — the target re-radiates.** The target intercepts power $S_t \sigma$ and scatters it; $\sigma$ (RCS, Section 5) is *defined* so that the power re-radiated isotropically equals $S_t \sigma$. The echo spreads over another sphere:

$$S_r = \frac{S_t\, \sigma}{4\pi R^{2}} = \frac{P_t G_t \sigma}{(4\pi R^{2})^{2}} \qquad [\mathrm{W/m^2}]$$

**Step 3 — the receiver collects it.** The receive antenna with gain $G_r$ has effective aperture $A_e = G_r\lambda^2/4\pi$ (Section 3.3):

$$P_r = S_r\, A_e = \frac{P_t G_t \sigma}{(4\pi)^2 R^4} \cdot \frac{G_r \lambda^{2}}{4\pi}$$

**Step 4 — assemble.**

$$\boxed{P_r = \frac{P_t\, G_t\, G_r\, \lambda^{2}\, \sigma}{(4\pi)^{3}\, R^{4}}}$$

**Symbols (every one).**

- $P_r$ — received signal power at the receiver input, watts (W): the echo power available before noise is added.
- $P_t$ — transmitted power, watts (W).
- $G_t$ — transmit antenna gain toward the target, linear (dimensionless).
- $G_r$ — receive antenna gain toward the target, linear.
- $\lambda$ — wavelength, m.
- $\sigma$ — radar cross section of the target, m² (Section 5).
- $R$ — range to the target, m (same path out and back: monostatic).
- $(4\pi)^3 = 1984.4$ — the three spreading/aperture constants: two spheres ($4\pi$ each) plus the aperture-to-gain conversion ($4\pi$).

For a monostatic radar (one antenna, as in both HLK modules) $G_t = G_r = G$:

$$P_r = \frac{P_t\, G^{2}\, \lambda^{2}\, \sigma}{(4\pi)^{3}\, R^{4}}$$

**Worked example — realistic module numbers at 24 GHz, 1 m.** $P_t = 10$ mW, $G = 8$ dBi $= 6.31$, $\sigma = 1$ m² (human), $R = 1$ m, $\lambda = 0.0125$ m:

$$P_r = \frac{0.010 \times 6.31 \times 6.31 \times (0.0125)^{2} \times 1}{1984.4 \times 1^{4}} = \frac{0.010 \times 39.8 \times 1.5625\times10^{-4}}{1984.4}$$
$$= \frac{6.22 \times 10^{-5}}{1984.4} = 3.13 \times 10^{-8}\,\mathrm{W} = 3.13 \times 10^{-5}\,\mathrm{mW} = -45.0\,\mathrm{dBm}.$$

**Same example at 60 GHz, 1 m** ($\lambda = 0.0050$ m, everything else equal):

$$P_r = \frac{0.010 \times 39.8 \times (0.0050)^{2}}{1984.4} = \frac{9.95 \times 10^{-6}}{1984.4} = 5.01 \times 10^{-9}\,\mathrm{W} = -53.0\,\mathrm{dBm}.$$

8 dB weaker — but if the 60 GHz antennas use the *same physical aperture*, Section 3.4 gives +8 dB gain each (+16 dB in $G^2$, −8 dB in $\lambda^2$) → **net +8 dB**. Fixed gain favors 24 GHz; fixed size favors 60 GHz.

**dB form** (how radar engineers carry it):

$$P_r[\mathrm{dBm}] = P_t[\mathrm{dBm}] + G_t[\mathrm{dBi}] + G_r[\mathrm{dBi}] + 10\log_{10}\sigma_{\mathrm{m^2}} + 20\log_{10}\lambda_{\mathrm{m}} - 33.0 - 40\log_{10}R_{\mathrm{m}}$$

where $10\log_{10}(4\pi)^3 = 33.0$ dB. Check the worked example: $10 + 8 + 8 + 0 + 20\log_{10}(0.0125) - 33 - 0 = 10+16-38.1-33 = -45.1$ dBm ✓.

## 4.7 Why $R^{4}$ and not $R^{2}$

**The one-sentence answer:** a communication link spreads once (transmitter → receiver); a radar spreads twice (transmitter → target, then target → receiver), and $R^{-2} \times R^{-2} = R^{-4}$.

**The derivation, physically.** Step 1 of Section 4.6 contributes one $1/(4\pi R^2)$: spherical spreading of the outgoing wave. Step 2's re-radiation contributes the second $1/(4\pi R^2)$: the echo spreads over a sphere too. The target does not "focus" the return — it re-radiates (that is what $\sigma$ models). Two independent spreading losses multiply, so power falls as $1/R^4$, and range sensitivity doubles in dB: **40 dB per decade of distance instead of 20**.

**Consequences:**

1. **Doubling range costs 16× the power** (or 12 dB of link budget). Inverting: $R_{\max} \propto (P_t G^2 \sigma)^{1/4}$ — to double range you need 16× transmit power, 16× antenna gain-product, or 16× target RCS ([USAF ECE 495](https://usafa-ece.github.io/ece-495-ew/decks/L03_RadarRangeEquation.html)).
2. **The fourth root is brutal.** +30 dB of radar engineering (bigger antenna, lower noise figure, coherent integration) buys only $10^{30/40} = 4.2\times$ the range.
3. **It is why vital-signs radar is a *short-range* discipline.** At 1 m the example returns −45 dBm; at 6 m: $-45 - 40\log_{10}(6) = -45 - 31.0 = -76$ dBm; at 60 m: −116 dBm — below any practical mmWave receiver's sensitivity without enormous integration. The LD2450's 6 m and LD6002's 1.5 m are not arbitrary: they are where the $R^4$ cliff meets milliwatt EIRP.

**Contrast with one-way links:** a Wi-Fi phone at 6 m loses $20\log_{10}(6) = 15.6$ dB versus 1 m; the radar loses $40\log_{10}(6) = 31.0$ dB. Same metres, double the dB.

## 4.8 Detection sensitivity and the SNR threshold

The radar equation gives $P_r$; detection requires $P_r$ to exceed the receiver's minimum detectable signal $S_{\min}$, which is set by noise (Section 9):

$$S_{\min} = k\, T_0\, B\, F\, \mathrm{SNR}_{\min}$$

Setting $P_r = S_{\min}$ and solving for range gives the **maximum detection range**:

$$R_{\max} = \left[\frac{P_t\, G_t\, G_r\, \lambda^{2}\, \sigma}{(4\pi)^{3}\, k\, T_0\, B\, F\, \mathrm{SNR}_{\min}}\right]^{1/4}$$

**Symbols.**

- $R_{\max}$ — maximum detection range, m: beyond it the echo sits under the noise floor.
- $S_{\min}$ — minimum detectable signal, W (Section 9.3 derives it in dBm).
- $k$ — Boltzmann constant, $1.380649 \times 10^{-23}$ J/K.
- $T_0$ — system noise temperature, K (290 K nominal).
- $B$ — receiver noise bandwidth, Hz (for FMCW, the beat-signal bandwidth, not the RF sweep).
- $F$ — receiver noise factor, linear (Section 9.2; $F = 10^{\mathrm{NF}/10}$).
- $\mathrm{SNR}_{\min}$ — minimum signal-to-noise ratio for a declared detection, linear (typically 10–15 dB for $P_d = 0.9$, $P_{fa} = 10^{-6}$; the MATLAB radar toolbox gives 11.76 dB for those probabilities — [MathWorks radar equation](https://www.mathworks.com/help/radar/ug/radar-equation.html)).
- All other symbols as in Section 4.6.

**Worked example.** 24 GHz, $P_t = 10$ dBm (10 mW), $G = 8$ dBi, $\sigma = 1$ m², $B = 1$ MHz, $\mathrm{NF} = 10$ dB ($F = 10$), $\mathrm{SNR}_{\min} = 12$ dB (15.8):

$$S_{\min} = 1.38\times10^{-23} \times 290 \times 10^{6} \times 10 \times 15.8 = 6.35 \times 10^{-13}\,\mathrm{W} = -92.0\,\mathrm{dBm}.$$

$$R_{\max}^{4} = \frac{0.010 \times 6.31^{2} \times (0.0125)^{2} \times 1}{1984.4 \times 6.35\times10^{-13}} = \frac{6.22\times10^{-5}}{1.26\times10^{-9}} = 4.94\times10^{4}$$

$$R_{\max} = (4.94\times10^{4})^{1/4} = 14.9\,\mathrm{m}.$$

With $B = 10$ MHz instead (10× worse sensitivity, $S_{\min} = -82$ dBm): $R_{\max} = 14.9 / 10^{1/4} = 14.9/1.78 = 8.4$ m. **Bandwidth buys resolution (Section 6.5) but costs range** — the central FMCW design trade-off. The LD2450 splits it at 250 MHz for 6 m; the LD6002 uses whatever sweep its vitals DSP needs inside 0.4–1.5 m.

**The exam-summary form of the whole section:** every dB of $P_t$, $G_t$, $G_r$ or $\sigma$ enters linearly in $P_r$ but only as the *fourth root* in $R_{\max}$; every dB of $S_{\min}$ (better sensitivity) likewise. Design levers ranked by efficiency: coherent integration (improves $S_{\min}$ for free in power), antenna gain (size-limited), transmit power (regulator-limited), RCS (target's choice, not yours).


---

# 5. Radar cross section (RCS)

## 5.1 Definition

RCS answers: *how brightly does this object glow back at the radar?* It is defined by the IEEE as the equivalent isotropic area that would scatter back the same power the real target does ([Imperial College EE3.27 notes](https://skynet.ee.ic.ac.uk/notes/Radar_4_RCS.pdf)):

$$\sigma = \lim_{R \to \infty} 4\pi R^{2} \frac{|E_s|^{2}}{|E_i|^{2}}$$

**Symbols.**

- $\sigma$ — radar cross section, square metres (m²): the hypothetical area which, if it intercepted the incident power and re-radiated it *isotropically*, would produce the same echo field at the radar as the actual target. Also quotable in dBsm: $\sigma_{\mathrm{dBsm}} = 10\log_{10}(\sigma/\mathrm{m^2})$.
- $R$ — distance from radar to target, m (the limit $R \to \infty$ enforces the far-field / plane-wave condition).
- $E_s$ — scattered electric field strength at the radar, V/m.
- $E_i$ — incident electric field strength at the target, V/m.

**Physical meaning.** $\sigma$ is *not* physical area. It folds together physical size, shape, material, frequency and viewing angle into one number that drops straight into the radar equation. A metal sphere 1 m across has $\sigma \approx 0.785$ m²; a human torso has $\sigma \approx 0.5$–1 m²; a corner reflector 30 cm across can have $\sigma > 10$ m² — bigger than its shadow.

**How to use it.** If a target at 1 m returns $|E_s| = 0.01\,|E_i|$:

$$\sigma = 4\pi (1)^{2} \times (0.01)^{2} = 4\pi \times 10^{-4} = 1.26 \times 10^{-3}\,\mathrm{m^2} = -29\,\mathrm{dBsm}.$$

**dBsm conversion examples:** 1 m² → 0 dBsm; 0.5 m² → −3.0 dBsm; 0.1 m² → −10 dBsm; 0.01 m² → −20 dBsm. Every dB of RCS is a dB of received power, dollar-for-dollar (Section 4.6).

## 5.2 Sphere: optical, Mie and Rayleigh regions

The sphere is the calibration target of RCS work because it is the only shape whose exact solution (Mie series) is known for all sizes. Its behaviour splits into three regimes by electrical size $ka = 2\pi a/\lambda$ ([Manikas, Imperial](https://skynet.ee.ic.ac.uk/notes/Radar_4_RCS.pdf); [COMSOL RCS sphere documentation](https://doc.comsol.com/6.4/doc/com.comsol.help.models.rf.rcs_sphere/rcs_sphere.html)):

| Region | Condition | $\sigma$ behaviour |
|---|---|---|
| Rayleigh | $ka \ll 1$ (object ≪ λ) | $\sigma \propto a^{6}/\lambda^{4}$ — steep frequency dependence |
| Mie (resonance) | $ka \sim 1$ | oscillates: direct return interferes with the "creeping wave" that wraps the sphere |
| Optical | $ka \gg 1$ (object ≫ λ; conventionally $2\pi a/\lambda > 10$) | $\sigma = \pi a^{2}$ — flat with frequency, equals the geometric shadow |

**Formulas.**

$$\sigma_{\mathrm{optical}} = \pi a^{2}, \qquad \sigma_{\mathrm{Rayleigh}} = 9\pi a^{2}(ka)^{4} = \frac{144\,\pi^{5} a^{6}}{\lambda^{4}}$$

**Symbols.**

- $\sigma$ — RCS, m².
- $a$ — sphere radius, m.
- $k = 2\pi/\lambda$ — wavenumber, rad/m.
- $\lambda$ — wavelength, m.

**How to use it — optical region.** A 10 cm-radius metal sphere at 24 GHz: $ka = 2\pi \times 0.10/0.0125 = 50.3 \gg 1$ (optical):

$$\sigma = \pi (0.10)^{2} = 3.14 \times 10^{-2}\,\mathrm{m^2} = -15.0\,\mathrm{dBsm}.$$

At 60 GHz: $ka = 2\pi \times 0.10/0.0050 = 126 \gg 1$, same $\sigma = 3.14 \times 10^{-2}$ m². **In the optical region RCS is frequency-independent** — the sphere "looks" the same size to both radars.

**How to use it — Rayleigh region.** A 1 mm-radius raindrop at 24 GHz: $ka = 2\pi \times 0.001/0.0125 = 0.503$ (borderline Rayleigh):

$$\sigma = 9\pi (10^{-3})^{2} (0.503)^{4} = 2.83 \times 10^{-5} \times 0.064 = 1.81 \times 10^{-6}\,\mathrm{m^2} = -57.4\,\mathrm{dBsm}.$$

At 60 GHz the *same* drop: $ka = 2\pi \times 0.001/0.0050 = 1.257$ (entering Mie), $\sigma = 9\pi \times 10^{-6} \times (1.257)^4 = 2.83\times10^{-5} \times 2.49 = 7.0 \times 10^{-5}$ m² — **39× bigger**, following the $f^{4}$ law ($(60/24)^4 = 39.1$). Tiny scatterers light up dramatically at higher frequency — the reason rain attenuates 60 GHz links so much more than 24 GHz ones.

**Relevance to this project:** the human body at 12.5 mm and 5 mm wavelength is firmly in the **optical/Mie** regime (torso dimensions ≫ λ), so its RCS is set by shape and orientation, not by the $f^4$ Rayleigh law. That is a lucky break: a vital-signs radar does not have to fight a vanishing target cross-section as frequency rises.

## 5.3 Human-body RCS at mmWave

Measured and modelled values for an adult human at radar frequencies:

| Target | $\sigma$ | Source |
|---|---|---|
| Man (whole body, typical) | ≈ 1 m² (0.5–3 m² spread) | [Imperial RCS table](https://skynet.ee.ic.ac.uk/notes/Radar_4_RCS.pdf); [Ahmed et al., Sensors 2022](https://doi.org/10.3390/s22186877) |
| Human body (general range) | 0.5 – 3 m² | [Ahmed et al.](https://doi.org/10.3390/s22186877) |
| Cardio-pulmonary reflection (chest patch) | **< 0.5 m²** | [Ahmed et al.](https://doi.org/10.3390/s22186877) |
| Heart-muscle sphere model @ 60 GHz | ≈ $3.2 \times 10^{-3}$ m² | [Chuang et al., IEEE BioCAS 2019](https://doi.org/10.1109/imbioc.2019.8777913) |

**Interpretation.**

1. **A whole standing person is a ~1 m² target** — comparable to a small car's corner, which is why even milliwatt radars detect presence at several metres. This is the LD2450's job: track gross motion of a 1 m² object.
2. **The chest-surface return that carries vital signs is much smaller** — under 0.5 m² for the moving cardio-pulmonary region, and the *heart alone* scatters like a ~3 mm² sphere at 60 GHz (the Chuang muscle-sphere model, validated against pig-heart measurements). The radar equation with $\sigma = 3.2 \times 10^{-3}$ m², $G = 4$ dBi, $P_t = 12$ dBm at 1 m, 60 GHz:

$$P_r = \frac{0.158 \times 2.51^{2} \times (0.0050)^{2} \times 3.2\times10^{-3}}{1984.4} = \frac{0.158 \times 6.30 \times 2.5\times10^{-5} \times 3.2\times10^{-3}}{1984.4}$$
$$= \frac{8.0 \times 10^{-8}}{1984.4} = 4.0 \times 10^{-11}\,\mathrm{W} = -74.0\,\mathrm{dBm}.$$

3. **Near-field caveat.** At 0.4–1.5 m the radar is not really in the far field of a 0.5 m-wide torso at 60 GHz ($2D^2/\lambda = 2 \times 0.25/0.005 = 100$ m — the far-field boundary is *far* away). The classical RCS concept partially breaks down: measured echo depends on antenna distance and orientation, not just the target. [Tegowski et al., IEEE TAP 2025](https://doi.org/10.1109/tap.2025.3641214) show that displacing the antenna by less than 1 mm can shift received power by 30 dB at 24 and 61 GHz in this regime. **Practical translation:** a vital-signs radar's SNR is set as much by *geometry stability* as by the link budget — mounting vibration and multipath matter at the same level as $\sigma$.

## 5.4 Why vital-signs radar needs strong returns at short range

Combining Sections 4.6 and 5.3 into one argument — the exam answer:

1. **The target is weak where it matters.** Whole-body $\sigma \approx 1$ m² is fine for presence; the *modulated* return carrying heartbeat comes from a chest patch with $\sigma < 0.5$ m², and the heart itself behaves like a $3 \times 10^{-3}$ m² scatterer. Inserting the heart's $\sigma$ into the radar equation costs **25 dB** versus the full body ($10\log_{10}(1/0.0032) = 25.0$ dB).

2. **The modulation is tiny.** Respiration moves the chest 1–10 mm, heartbeat 0.01–0.04 mm (Section 7.1). The information is in a *phase* modulation of an already-weak echo — so the carrier echo must sit well above the noise floor before phase can be read at all.

3. **$R^{4}$ punishes distance** (Section 4.7): −12 dB going from 1 m to 2 m, −24 dB to 4 m. The LD6002's 0.4–1.5 m window exists because that is where a 12–16 dBm EIRP, 4 dBi antenna, sub-0.5 m² target chain still leaves tens of dB of margin for phase measurement.

4. **Short range is also the *only* way to get a stable phase reference.** In the near-field multipath environment, standing still at a fixed geometry is what lets the pipeline (Section 7.5) distinguish a 30 µm heartbeat from a 5 mm body sway.

**Numbers that close the argument.** From Section 4.6's worked example (10 mW, 8 dBi, 1 m², 1 m, 60 GHz): $P_r = -53$ dBm for the *whole body*. Subtract 25 dB for the heart's RCS → −78 dBm. Against a −92 dBm sensitivity (Section 4.8) that is 14 dB SNR — enough to detect, marginal to *measure phase* to 0.01 rad, which is why the LD6002 integrates over ~1 minute of data before declaring a heart rate (vendor spec: establishment time 1 min, refresh 50 ms; [HLK-LD6002 specs](https://www.hlktech.net/index.php?id=1180)).

---

# 6. FMCW radar deep dive

This is the core theory of both HLK modules: both are FMCW (Frequency-Modulated Continuous-Wave) radars.

## 6.1 CW vs pulse vs FMCW

| | Continuous wave (CW) | Pulsed radar | FMCW radar |
|---|---|---|---|
| Waveform | single tone | short bursts of tone | continuous chirp (frequency ramps) |
| Range info | none (needs external modulation) | time-of-flight of pulse | beat frequency of dechirped echo |
| Range resolution | n/a | $c\tau/2$ (pulse length) | $c/(2B)$ (sweep bandwidth) |
| Peak power | equals average | must be ≫ average (duty cycle) | equals average — **mW-class suffices** |
| Receiver bandwidth | tiny | $\sim 1/\tau$, must be wide | beat-signal bandwidth only (kHz–MHz) |
| Hardware cost | lowest | high (fast switching, high peak power) | low (mixer + ADC, no pulse modulator) |
| Used by | simple motion sensors, CW doppler | air-traffic, weather, military | **LD2450, LD6002, all automotive radar** |

**Why FMCW wins for these modules:** it obtains metres of range resolution from a *mW-level* transmitter by trading peak power for sweep bandwidth, and it keeps the ADC input at the low beat frequency so a cheap MCU-class converter suffices. The whole range measurement becomes an FFT of a slowly-sampled signal — perfect for a chip that must retail for a few dollars.

## 6.2 The chirp

An FMCW transmitter sweeps its frequency linearly over a bandwidth $B$ in a time $T_c$ (chirp period), then repeats:

$$f(t) = f_c + \alpha\, t, \qquad 0 \le t < T_c, \qquad \alpha = \frac{B}{T_c}$$

**Symbols.**

- $f(t)$ — transmitted instantaneous frequency, Hz.
- $f_c$ — start (carrier) frequency, Hz: 24.0 GHz for the LD2450's sweep start region, 58 GHz for the LD6002.
- $\alpha$ — chirp slope (sweep rate), Hz/s: how fast the frequency climbs. Also written $S$ or $\mu$ in the literature.
- $B$ — swept bandwidth, Hz: $B = f_{\max} - f_c = \alpha T_c$. **The single most important number for range resolution.**
- $T_c$ — chirp duration (period), s: time for one full ramp.

**Diagram description (the exam asks you to draw this):** plot frequency on the y-axis, time on the x-axis. The transmitted signal is a **sawtooth**: a straight line rising from $f_c$ to $f_c + B$ over $T_c$, then instantly dropping back and repeating — like a shark's teeth. The received echo from a target at range $R$ is the *same sawtooth, shifted right* by the round-trip delay $\tau = 2R/c$ (a few nanoseconds at metre ranges, so visually almost overlapping). The mixer multiplies TX × RX*, and the difference of the two instantaneous frequencies is a **constant-height horizontal line** at frequency $f_b$ — the *beat frequency* — because two parallel ramps always differ by a constant. Two targets produce two horizontal lines at different heights; an FFT of the beat signal turns those heights into range bins.

**How to use it — LD2450 numbers.** $f_c = 24.0$ GHz, $B = 250$ MHz (datasheet sweep bandwidth), $T_c = 100\,\mu$s (illustrative — the vendor does not publish $T_c$):

$$\alpha = \frac{250 \times 10^{6}}{100 \times 10^{-6}} = 2.5 \times 10^{12}\,\mathrm{Hz/s} = 2.5\,\mathrm{MHz/\mu s}.$$

**How to use it — LD6002 numbers.** $f_c = 58$ GHz start of a 58–62 GHz span; if the vitals DSP sweeps $B = 4$ GHz in $T_c = 100\,\mu$s:

$$\alpha = \frac{4 \times 10^{9}}{10^{-4}} = 4.0 \times 10^{13}\,\mathrm{Hz/s} = 40\,\mathrm{MHz/\mu s}.$$

16× steeper than the LD2450's — the slope is what turns a 1 ns delay difference into a measurable frequency.

## 6.3 Beat frequency

**Derivation from time delay.** A target at range $R$ returns the chirp delayed by $\tau = 2R/c$. At time $t$, the transmitted frequency is $f(t) = f_c + \alpha t$; the received frequency is what was transmitted $\tau$ earlier, $f(t-\tau) = f_c + \alpha(t - \tau)$. The mixer outputs the difference:

$$f_b = f(t) - f(t-\tau) = \alpha\,\tau = \frac{2\alpha R}{c}$$

**Symbols.**

- $f_b$ — beat (intermediate) frequency, Hz: the constant tone produced by mixing the delayed echo with the live chirp; its height on an FFT is the range measurement.
- $\tau$ — round-trip delay, s: time for light out and back, $\tau = 2R/c$.
- $\alpha$ — chirp slope, Hz/s (Section 6.2).
- $R$ — target range, m.
- $c$ — speed of light, m/s.

Equivalently, in terms of bandwidth: $\alpha = B/T_c$ so

$$f_b = \frac{2BR}{c\,T_c} \qquad\Longleftrightarrow\qquad f_b = \frac{2R}{c} \cdot \frac{B}{T_c}$$

Note the compact form quoted in some texts, $f_b = 2BR/c$, is dimensionally consistent only when $B$ denotes the *slope* (Hz/s); with $B$ as bandwidth (Hz) the correct form carries $T_c$ in the denominator. This document keeps $B$ = bandwidth and $\alpha$ = slope throughout.

**How to use it — LD2450 at 3 m.** $\alpha = 2.5 \times 10^{12}$ Hz/s, $R = 3$ m:

$$f_b = \frac{2 \times 2.5\times10^{12} \times 3}{3\times10^{8}} = \frac{1.5\times10^{13}}{3\times10^{8}} = 5.0 \times 10^{4}\,\mathrm{Hz} = 50\,\mathrm{kHz}.$$

**How to use it — LD6002 at 1 m.** $\alpha = 4.0 \times 10^{13}$ Hz/s, $R = 1$ m:

$$f_b = \frac{2 \times 4.0\times10^{13} \times 1}{3\times10^{8}} = 2.67 \times 10^{5}\,\mathrm{Hz} = 267\,\mathrm{kHz}.$$

Both are **audio-frequency signals** — tens to hundreds of kHz from a 24–60 GHz carrier. This is the entire trick of FMCW: GHz of RF motion compressed into kHz of baseband a cheap ADC can sample.

## 6.4 Range from beat frequency

Invert Section 6.3:

$$R = \frac{c\, f_b}{2\alpha} = \frac{c\, f_b\, T_c}{2B}$$

**Symbols.** $R$ (m), $c$ (m/s), $f_b$ (Hz), $\alpha$ (Hz/s), $T_c$ (s), $B$ (Hz) — all as defined above.

**How to use it.** An FFT of the LD2450's beat signal shows a peak at 50 kHz:

$$R = \frac{3\times10^{8} \times 5.0\times10^{4}}{2 \times 2.5\times10^{12}} = \frac{1.5\times10^{13}}{5.0\times10^{12}} = 3.0\,\mathrm{m} \ \checkmark$$

Every range bin in the app's tracking view is this formula applied to one FFT bin index. The Python `ruview_proto` decoder never sees $f_b$ — the LD2450's on-chip DSP already did this FFT and shipped the resulting (x, y) coordinates (Section 10).

## 6.5 Range resolution

**Formula.**

$$\Delta R = \frac{c}{2B}$$

**Symbols.**

- $\Delta R$ — range resolution, m: the minimum separation at which two targets at nearly the same angle appear as two distinct peaks instead of one; also the width of one range bin.
- $c$ — speed of light, m/s.
- $B$ — swept bandwidth, Hz.

**Derivation sketch.** Two targets $\Delta R$ apart produce beat tones separated by $\Delta f_b = 2\alpha \Delta R/c$. An FFT over the chirp duration $T_c$ can only resolve frequencies separated by $1/T_c$. Setting $\Delta f_b = 1/T_c$ and substituting $\alpha = B/T_c$ gives $\Delta R = c/(2B)$ — **resolution depends only on bandwidth, not on chirp duration, slope, or carrier frequency.**

**How to use it — the exam's B = 1 GHz example:**

$$\Delta R = \frac{3\times10^{8}}{2 \times 1\times10^{9}} = \frac{3\times10^{8}}{2\times10^{9}} = 0.15\,\mathrm{m}.$$

**1 GHz of sweep → 15 cm resolution.** (This is the automotive-radar rule of thumb: 4 GHz → 3.75 cm.)

**How to use it — LD2450, B = 250 MHz:**

$$\Delta R = \frac{3\times10^{8}}{2 \times 2.5\times10^{8}} = 0.60\,\mathrm{m}.$$

The datasheet quotes 0.75 m resolution ([HLK-LD2450 manual](https://www.easymanua.ls/hi-link/hlk-ld2450/manual?p=17)) — slightly worse than the 0.60 m theoretical value because windowing (applied to suppress FFT sidelobes) widens the main lobe by ~25 %. **Consequence for the app:** two people closer than ~0.6–0.75 m in the same direction merge into one peak — matching the LD2450's spec of up to 3 targets only when they are well separated.

**How to use it — LD6002 with B = 4 GHz (58–62 GHz span):**

$$\Delta R = \frac{3\times10^{8}}{2 \times 4\times10^{9}} = 0.0375\,\mathrm{m} = 3.75\,\mathrm{cm}.$$

3.75 cm bins at chest distance mean **the chest sits in its own range bin, separated from the chair back and the wall behind** — the range-FFT clutter rejection that Section 7.5 depends on. A 24 GHz radar with only 250 MHz cannot do this: its 60 cm bin swallows chest + chair + wall in one peak. (This is a real, second reason 60 GHz is better for vitals beyond the phase-sensitivity argument of Section 7.3.)

## 6.6 Chirp period, maximum range and sweep linearity

**Maximum range from chirp duration.** The echo must return *within* the chirp, else its delay aliases into the next sweep:

$$R_{\max}^{\mathrm{(chirp)}} = \frac{c\, T_c}{2}$$

**How to use it.** $T_c = 100\,\mu$s → $R_{\max} = 3\times10^{8} \times 10^{-4}/2 = 15$ km — chirp duration is never the binding constraint at these ranges; it exists to bound $f_b$.

**Maximum range from ADC sampling.** The beat tone must satisfy Nyquist: $f_b \le f_s/2$. With $f_b = 2\alpha R/c$:

$$R_{\max}^{\mathrm{(ADC)}} = \frac{c\, f_s}{4\alpha} = \frac{c\, f_s\, T_c}{4B}$$

**Symbols.**

- $f_s$ — ADC sampling rate, Hz: samples per second of the beat signal.
- Other symbols as before.

**How to use it — LD2450.** $f_s = 1$ MHz, $\alpha = 2.5\times10^{12}$ Hz/s:

$$R_{\max} = \frac{3\times10^{8} \times 1\times10^{6}}{4 \times 2.5\times10^{12}} = \frac{3\times10^{14}}{10^{13}} = 30\,\mathrm{m}.$$

Comfortably beyond the 6 m spec — the 6 m limit comes from EIRP and RCS (Section 4.8), not from the waveform. Doubling $f_s$ doubles $R_{\max}$ but buys no resolution (that needs more $B$).

**Chirp period vs Doppler.** $T_c$ also sets velocity measurement (Sections 6.7–6.8): shorter $T_c$ → more chirps per second → better velocity resolution but larger unambiguous velocity *per pair* — and the frame structure ($N$ chirps) governs the rest. The three FMCW design variables ($B$, $T_c$, $N$) map one-to-one onto ($\Delta R$, $\Delta v$ window, velocity resolution) — the classic ambiguity-function trade.

**Sweep linearity.** The derivation assumed $f(t)$ is *perfectly* linear. Real VCOs/PLLs deviate by an rms frequency error $\delta f$; this widens the beat peak by roughly $(\delta f / B)\cdot R$ in range terms:

$$\Delta R_{\mathrm{actual}} = \sqrt{\left(\frac{c}{2B}\right)^{2} + \left(\frac{\delta f}{B}\,R\right)^{2}}$$

**How to use it.** $B = 250$ MHz, $\delta f = 0.1\,\%$ of $B = 250$ kHz, at $R = 6$ m:

$$\frac{\delta f}{B} R = \frac{250\times10^{3}}{250\times10^{6}} \times 6 = 6\times10^{-3}\,\mathrm{m} = 6\,\mathrm{mm} \ll 0.60\,\mathrm{m}.$$

Linearity is a non-issue at 6 m for 0.6 m resolution. But for 1 cm resolution at 250 m (automotive), $\delta f/B$ must be $< 0.004$ % — an extreme PLL specification ([Zhang et al., IEICE Electronics Express 2024](https://doi.org/10.1587/elex.21.20240085)). **For this project: linearity is cheap; for cars: it is the hard problem.**

## 6.7 Doppler effect across chirps

A moving target changes its range between chirps, and that change appears as a **phase progression** of the beat signal from chirp to chirp — this is how FMCW measures velocity without needing the beat frequency to shift much.

**Derivation.** The complex beat signal for chirp $m$ (start time $mT_c$) from a target at range $R_m$ carries the carrier phase term $\phi_m = 4\pi R_m/\lambda$ (factor 4π = round trip × 2π). If the target moves at radial velocity $v$:

$$R_m = R_0 + v\, m\, T_c \qquad\Rightarrow\qquad \phi_m = \frac{4\pi}{\lambda}(R_0 + v\, m\, T_c)$$

**Phase increment per chirp:**

$$\Delta\phi = \phi_{m+1} - \phi_m = \frac{4\pi\, v\, T_c}{\lambda}$$

**Symbols.**

- $\phi_m$ — phase of the beat signal at the start of chirp $m$, radians: a direct proxy for target range at that instant ($\phi = 4\pi R/\lambda$ — one wavelength of range motion costs $4\pi$ of phase, because the wave travels the distance twice).
- $\Delta\phi$ — phase change between consecutive chirps, radians.
- $v$ — radial velocity, m/s (positive = receding; sign conventions vary by literature, magnitudes do not).
- $T_c$ — chirp period, s.
- $\lambda$ — carrier wavelength, m.
- $R_0$ — initial range, m.

**How to use it — 1 m/s pedestrian at 24 GHz, $T_c = 100\,\mu$s:**

$$\Delta\phi = \frac{4\pi \times 1 \times 10^{-4}}{0.0125} = \frac{4\pi \times 10^{-4}}{1.25\times10^{-2}} = 4\pi \times 0.008 = 0.1005\,\mathrm{rad} = 5.76^\circ.$$

At 60 GHz: $\Delta\phi = 4\pi \times 10^{-4}/0.0050 = 4\pi \times 0.02 = 0.251\,\mathrm{rad} = 14.4^\circ$ — **2.5× larger phase step for the same physical motion**, the same $\lambda^{-1}$ advantage that makes vitals work (Section 7).

**Doppler frequency.** The phase ramp across chirps is a frequency in "slow time":

$$f_d = \frac{\Delta\phi}{2\pi\, T_c} = \frac{2v}{\lambda} \qquad\Longleftrightarrow\qquad v = \frac{\lambda\, f_d}{2}$$

**Symbols.**

- $f_d$ — Doppler frequency, Hz: the slow-time frequency at which the target's phase rotates; measured by a second FFT across chirps (Section 6.9).
- $v$ — radial velocity, m/s; $\lambda$, $T_c$ as above.

**How to use it.** Target at 1.5 m/s, 24 GHz:

$$f_d = \frac{2 \times 1.5}{0.0125} = 240\,\mathrm{Hz}.$$

Inverting a measured $f_d = 240$ Hz at 60 GHz: $v = 0.0050 \times 240/2 = 0.60$ m/s — note the *same* Doppler frequency means a *different* velocity at each band; the app must know $\lambda$.

## 6.8 Velocity and velocity resolution

**Unambiguous velocity.** Phase must not rotate more than $\pi$ between chirps (Nyquist in slow time), else velocity aliases:

$$v_{\max} = \frac{\lambda}{4\, T_c}$$

**How to use it.** $T_c = 100\,\mu$s:

- 24 GHz: $v_{\max} = 0.0125/(4 \times 10^{-4}) = 31.25$ m/s (112 km/h — cars OK, rockets not).
- 60 GHz: $v_{\max} = 0.0050/4\times10^{-4} = 12.5$ m/s (45 km/h).

Shorter $T_c$ raises $v_{\max}$ — another reason automotive radars use tens-of-microseconds chirps.

**Velocity resolution.** From a frame of $N$ chirps (total observation $T_{\mathrm{obs}} = N T_c$), slow-time frequencies resolve at $1/T_{\mathrm{obs}}$:

$$\Delta v = \frac{\lambda}{2\, N\, T_c} = \frac{\lambda}{2\, T_{\mathrm{obs}}}$$

**How to use it.** $N = 100$, $T_c = 100\,\mu$s → $T_{\mathrm{obs}} = 10$ ms:

- 24 GHz: $\Delta v = 0.0125/(2 \times 0.010) = 0.625$ m/s.
- 60 GHz: $\Delta v = 0.0050/0.020 = 0.250$ m/s.

To separate a stationary person from a 0.3 m/s sway you need $\Delta v < 0.3$ → a 60 GHz frame of 10 ms does it, a 24 GHz one needs ~17 ms of coherent integration. **Same $\lambda^{-1}$ leverage as everything else in this section.**

For reference, TI's mmWave FAQ states the identical relations in its notation: $v_{\max} = \lambda/(4\,T_c)$ and $v_{\mathrm{res}} = \lambda/(2\,\text{frame time})$ ([TI E2E FAQ](https://e2e.ti.com/support/sensors-group/sensors/f/sensors-forum/1050220/faq-computing-maximum-range-velocity-and-resolution-mmwave-system)).

## 6.9 The range–Doppler map and the 2-D FFT

A single chirp gives range; a *frame* of $N$ chirps gives range **and** velocity, computed by a 2-D FFT:

1. **Range FFT (fast time):** for each chirp $m$, FFT the $K$ ADC samples → a range profile $X_m[k]$, $k = 1\ldots K$ bins (Section 6.4's $R = cf_b/2\alpha$ per bin).
2. **Doppler FFT (slow time):** for each range bin $k$, take the FFT of the $N$ complex values $X_1[k], \ldots, X_N[k]$ → the slow-time frequency $f_d$ → velocity (Section 6.7).
3. The result is the **range–Doppler map**: a 2-D image with range on one axis, velocity on the other, bright spots = detections ([Busche, FMCW processing fundamentals](http://hdl.handle.net/2142/106289); [Patole et al., MIMO FMCW](https://ietresearch.onlinelibrary.wiley.com/doi/full/10.1049/rsn2.12063)).

**Why two FFTs:** they separate *orthogonal* physical dimensions — within-chirp frequency encodes range, chirp-to-chirp phase encodes velocity — so a fast approaching target and a slow distant one land in different map cells even if their beat frequencies collide in one chirp.

**How to use it — cell size.** With the LD2450-style frame ($B = 250$ MHz, $N = 100$, $T_c = 100\,\mu$s): cells are $\Delta R = 0.60$ m × $\Delta v = 0.625$ m/s. Each cell's complex value carries amplitude (for detection thresholding, CFAR) and phase (for the vital-signs pipeline, Section 7.5 — the LD6002's chest bin is exactly one such cell, tracked over minutes).

## 6.10 MTI / two-chirp clutter cancellation

Static clutter (walls, furniture) sits at zero velocity with huge amplitude relative to a moving target's echo. **Moving Target Indication** subtracts consecutive chirps:

$$Y_m[k] = X_m[k] - X_{m-1}[k]$$

**Symbols.**

- $Y_m[k]$ — MTI output for chirp $m$, range bin $k$, complex.
- $X_m[k]$ — range-FFT complex sample of chirp $m$ at bin $k$.
- $m$ — chirp index within the frame.

**How to use it.** A static reflector returns the identical complex value every chirp: $X_m = X_{m-1}$ → $Y = 0$ — perfectly cancelled. A target moving at 1 m/s at 24 GHz rotates phase by 0.1005 rad per chirp (Section 6.7):

$$|Y| = |X|\,|1 - e^{j0.1005}| = |X| \times 2\sin(0.1005/2) = |X| \times 0.1004.$$

So the moving target survives at ~10 % of its original amplitude while the static world vanishes — a **clutter rejection of potentially 40–60 dB** for slow clutter (limited by how stable the clutter's phase actually is). At 60 GHz the same 1 m/s target retains $2\sin(0.251/2) = 0.249$ — 2.5× larger residue, again the $\lambda$ advantage.

**In this project:** the LD2450's firmware does equivalent clutter suppression internally (it reports only moving targets' x/y). The LD6002's vitals DSP *cannot* simply subtract — the chest's slow-time signal is itself quasi-static in range — so it uses the DC-offset methods of Section 7.6 instead.

## 6.11 Angle estimation

With two or more receive antennas spaced by $d$, a wave arriving at angle $\theta$ from broadside reaches one element earlier, producing a phase difference:

$$\Delta\phi_{\mathrm{ant}} = \frac{2\pi\, d\, \sin\theta}{\lambda} \qquad\Longleftrightarrow\qquad \theta = \arcsin\!\left(\frac{\lambda\, \Delta\phi_{\mathrm{ant}}}{2\pi\, d}\right)$$

**Symbols.**

- $\Delta\phi_{\mathrm{ant}}$ — phase difference between adjacent receive channels, radians: the spatial analogue of the Doppler phase, but across *space* instead of *time*.
- $d$ — element spacing, m (design rule: $d \le \lambda/2$ to avoid grating lobes — ambiguous angles).
- $\theta$ — angle of arrival from array broadside, radians or degrees.
- $\lambda$ — wavelength, m.

**How to use it — LD2450's 1T2R array at half-wavelength spacing.** $d = \lambda/2 = 6.25$ mm at 24 GHz:

$$\Delta\phi_{\mathrm{ant}} = \frac{2\pi (\lambda/2) \sin\theta}{\lambda} = \pi \sin\theta \qquad\Rightarrow\qquad \theta = \arcsin\!\left(\frac{\Delta\phi_{\mathrm{ant}}}{\pi}\right).$$

Measured $\Delta\phi = 1.571$ rad ($90^\circ$): $\theta = \arcsin(1.571/3.1416) = \arcsin(0.5) = 30.0^\circ$.

**Angular resolution** with $N$ elements follows the array beamwidth of Section 3.7: $\Delta\theta \approx \lambda/(N d \cos\theta)$. Two elements at $\lambda/2$ give ~50–60° resolution per se — coarse, but combined with range and Doppler it is enough to place 3 targets in a 2-D plane, which is exactly the LD2450's product claim (azimuth ±60°, up to 3 targets). The LD6002's 2T2R similarly supports a 4-channel virtual array for its internal presence/vitals beam selection — though for vitals it mainly needs *one* good chest bin, not an image.


---

# 7. Vital-signs radar specifics

## 7.1 Chest displacement magnitudes

The physical signal a vital-signs radar must detect is the mechanical motion of the chest wall:

| Physiological motion | Surface displacement | Frequency band | Rate |
|---|---|---|---|
| Respiration (chest) | **1 – 10 mm** peak-to-peak (typical ~4 mm quiet breathing) | 0.1 – 0.5 Hz | 6 – 30 breaths/min |
| Heartbeat (chest wall) | **0.01 – 0.04 mm** (10–40 µm) | 0.8 – 2.0 Hz | 48 – 120 beats/min |
| Reference test values used in the literature | respiration 1.2 mm, heartbeat 0.03 mm | 0.5 Hz phantom | — |

Sources: [Marty et al., IEEE TIM 2024](https://doi.org/10.1109/tim.2024.3381692) (0.01–0.04 mm heartbeat, 1–10 mm respiration, 0.03/1.2 mm phantom amplitudes); [ACM TOSN mmWave vital-signs review](https://dlnext.acm.org/doi/10.1145/3627161).

**Scale intuition.** Respiration moves the chest by roughly a *fifth of a millimetre per beat-to-beat amplitude at the skin for the heart* — no: let us be precise. Respiration is visible to the naked eye (mm-scale); heartbeat is 30–100× smaller (tens of µm — thinner than a human hair's diameter, ~70 µm). A radar must therefore resolve displacements **three to five orders of magnitude smaller than its own wavelength** (12.5 mm at 24 GHz, 5 mm at 60 GHz). No amplitude measurement can do that — which is why the entire field runs on *phase*.

**LD6002 vendor bands.** The module outputs respiration 9–48 bpm (0.15–0.8 Hz) and heart rate 60–150 bpm (1.0–2.5 Hz) with ≥90 % accuracy claim, detection range 0.4–1.5 m, one person ([HLK-LD6002 specs](https://www.hlktech.net/index.php?id=1180)). These are slightly wider than the textbook bands — the firmware must reject harmonics of respiration that land in the cardiac band (Section 7.5).

## 7.2 Phase-based displacement detection

A wave reflected from a target displaced by $\Delta R$ travels $2\Delta R$ extra path length (out and back). Each metre of path is $2\pi/\lambda$ radians of carrier phase, so:

$$\Delta\phi = \frac{4\pi\, \Delta R}{\lambda} \qquad\Longleftrightarrow\qquad \Delta R = \frac{\lambda\, \Delta\phi}{4\pi}$$

**Symbols.**

- $\Delta\phi$ — measured phase change of the received (beat) signal, radians: this is what the radar actually observes; phase is extracted from the complex FFT bin via `angle()`.
- $\Delta R$ — target displacement along the radar's line of sight, metres (radial only — motion perpendicular to the beam is invisible).
- $\lambda$ — carrier wavelength, m. The factor $4\pi = 2 \times 2\pi$ is the round trip: the wave crosses the displacement twice.

**How to use it — 1 mm chest motion at 60 GHz:**

$$\Delta\phi = \frac{4\pi \times 1.0\times10^{-3}}{5.0\times10^{-3}} = \frac{4\pi}{5} = 2.513\,\mathrm{rad} = 144.0^\circ.$$

**How to use it — 1 mm chest motion at 24 GHz:**

$$\Delta\phi = \frac{4\pi \times 1.0\times10^{-3}}{12.5\times10^{-3}} = \frac{4\pi}{12.5} = 1.005\,\mathrm{rad} = 57.6^\circ.$$

**The ratio is exactly $60/24 = 2.5$** — 60 GHz produces 2.5× (7.96 dB) more phase per millimetre. This single line is the quantitative heart of "why 60 GHz for vitals."

**Heartbeat-level numbers (0.03 mm):**

- 60 GHz: $\Delta\phi = 4\pi \times 3\times10^{-5}/5\times10^{-3} = 0.0754$ rad $= 4.32^\circ$.
- 24 GHz: $\Delta\phi = 4\pi \times 3\times10^{-5}/1.25\times10^{-2} = 0.0302$ rad $= 1.73^\circ$.

**Inverse use — displacement resolution.** If the receiver's phase noise is $\sigma_\phi = 0.01$ rad (0.57°), the resolvable displacement is:

- 60 GHz: $\Delta R = 5\times10^{-3} \times 0.01/(4\pi) = 4.0\,\mu$m.
- 24 GHz: $\Delta R = 1.25\times10^{-2} \times 0.01/(4\pi) = 10.0\,\mu$m.

Both are below the 10–40 µm heartbeat — *in principle* both can see it. The empirical question is whether real hardware holds that phase noise; Section 7.3 shows it does not equally well.

**Phase wrapping caveat.** Respiration of 10 mm at 60 GHz gives $\Delta\phi = 4\pi \times 0.010/0.005 = 25.1$ rad ≈ 4 full turns. Phase is measured mod $2\pi$, so the pipeline must **unwrap** it (Section 7.5) — at 60 GHz one breath wraps ~4×, at 24 GHz ~1.6×. Higher frequency costs more unwrapping work but earns more phase per µm.

## 7.3 Why 60 GHz sees 1 mm but 24 GHz needs more gain

The exam question, answered with four independent mechanisms:

**1. Phase sensitivity (2.5×, 8 dB).** From Section 7.2, $\Delta\phi \propto 1/\lambda$: 60 GHz yields 2.5× the phase swing for the same motion. To match it, a 24 GHz system needs 2.5× better *phase* SNR — obtained as +8 dB of link budget: more antenna gain, more power, more coherent integration, or lower noise figure.

**2. Measured displacement noise (4×, 12 dB).** In a controlled phantom comparison of otherwise-similar low-power FMCW modules, baseline displacement noise at normal incidence was **0.04 mm at 24 GHz vs 0.01 mm at 60 GHz** — and range-estimation error 3.45 ± 1.88 cm vs 0.64 ± 0.01 cm at 60 cm distance ([Marty et al., MEMEA 2023](https://doi.org/10.1109/memea57477.2023.10171940)). The 24 GHz system's noise floor sits *at* the heartbeat amplitude (10–40 µm); the 60 GHz system's sits well below it.

**3. Range resolution / clutter separation (16×).** With $B_{24} = 250$ MHz vs $B_{60} \approx 4$ GHz: $\Delta R$ = 0.60 m vs 0.0375 m (Section 6.5). The 60 GHz radar isolates the chest in its own 3.75 cm bin; the 24 GHz radar's 60 cm bin mixes chest with chair and wall — the cardiac phase gets diluted by static reflections (Section 7.6). Effectively this costs the 24 GHz system several more dB of *effective* SNR on the cardiac component.

**4. Outcome on human subjects.** Same study family, 24 subjects: heart-rate mean absolute error **9.0 bpm at 24 GHz vs 1.8 bpm at 60 GHz** (and 3.2 bpm at 120 GHz), while *respiration* was accurate at all three (MAE < 2 brpm) — because respiration's 1–10 mm amplitude is 25–100× the heartbeat's and survives every one of the penalties above ([Marty et al., IEEE TIM 2024](https://doi.org/10.1109/tim.2024.3381692)).

**Synthesis for the exam answer.** A 24 GHz radar *can* physically see 1 mm motion (Δφ = 57.6° is large), but a **heartbeat** (0.03 mm → 1.73°) needs: phase noise ≪ 1.7°, chest isolated from clutter, and integration long enough to lift a sub-dBm echo above the noise. 60 GHz wins on all three axes simultaneously — 8 dB phase leverage, 12 dB lower measured displacement noise, 16× finer range bins — while 24 GHz must pay for each with antenna gain, transmit power, or DSP time. The vendor's own numbers reflect this: the LD6002 (60 GHz) claims ≥90 % heartbeat accuracy; there is no equivalent 24 GHz vitals module in the Hi-Link line — the LD2450 does *tracking*, not vitals.

## 7.4 Respiration and heartbeat frequency bands

$$f_{\mathrm{resp}} \in [0.1,\ 0.5]\ \mathrm{Hz} \ (6\text{–}30\ \mathrm{brpm}), \qquad f_{\mathrm{heart}} \in [0.8,\ 2.0]\ \mathrm{Hz} \ (48\text{–}120\ \mathrm{bpm})$$

**Symbols.**

- $f_{\mathrm{resp}}$ — respiration frequency band, Hz: the spectral window where breathing peaks live; chosen wide enough for infants (up to ~60 brpm in distress → 1 Hz) and exercise recovery.
- $f_{\mathrm{heart}}$ — heartbeat frequency band, Hz: cardiac fundamental; 0.8 Hz = 48 bpm (bradycardia edge), 2.0 Hz = 120 bpm (tachycardia edge).
- Units: Hz = cycles per second; bpm/brpm = beats/breaths per minute = 60 × Hz.

**How to use it.** A subject breathes at 15 brpm: $f = 15/60 = 0.25$ Hz — inside $[0.1, 0.5]$ ✓. Heart at 72 bpm: $f = 72/60 = 1.2$ Hz — inside $[0.8, 2.0]$ ✓.

**The band-pass filters in the pipeline** (Section 7.5) are built directly on these edges: a 0.1–0.5 Hz band-pass isolates breathing; a 0.8–2.0 Hz (some designs 0.7–3.0 Hz) band-pass isolates heartbeat. **The gap between 0.5 and 0.8 Hz is deliberate** — it is where the strongest respiration *harmonics* fall. Breathing is a non-sinusoidal sawtooth-like waveform, so its 2nd harmonic at 0.5 Hz (for 0.25 Hz breathing) and 3rd at 0.75 Hz can leak into the cardiac band. The standard mitigation: detect the cardiac peak, then check whether it is exactly $n \times f_{\mathrm{resp}}$ for integer $n$ and halve/downshift if so ([benchflow vital-signs skill, harmonic rejection rule](https://github.com/benchflow-ai/skillsbench/blob/main/tasks/radar-vital-signs/environment/skills/radar-vital-signs/SKILL.md)).

**LD6002's vendor windows** (9–48 brpm, 60–150 bpm) are slightly offset from the textbook bands above — they prioritise the adult resting range and let the on-chip DSP reject out-of-band motion rather than report it.

## 7.5 The vital-extraction pipeline

End-to-end signal chain from raw ADC samples to bpm/rpm ([ACM TOSN review, section 5](https://dlnext.acm.org/doi/10.1145/3627161); [MDPI Sensors DC-offset study](https://www.mdpi.com/1424-8220/22/24/9697); [benchflow skill](https://github.com/benchflow-ai/skillsbench/blob/main/tasks/radar-vital-signs/environment/skills/radar-vital-signs/SKILL.md)):

1. **Range FFT (fast time).** For each chirp, FFT the beat samples → range profile. This is Section 6.4 executed $N$ times per frame.
2. **Target-bin selection.** Pick the range bin containing the chest — either by prior knowledge, or by the bin with maximum slow-time variance (the chest *moves*, furniture does not). At 60 GHz with 3.75 cm bins this is unambiguous; at 24 GHz it is the weak step of Section 7.3.
3. **Slow-time phase extraction.** From the complex value of that bin across chirps: $\phi_m = \mathrm{unwrap}(\mathrm{angle}(X_m))$ — the phase series of Section 7.2, unwrapped to recover the multi-$2\pi$ respiration swings.
4. **Clutter/DC removal.** Static reflectors in the same bin add a constant complex offset that displaces the phase trajectory's centre — see Section 7.6 for the fix (mean subtraction, arc/ellipse fitting, linear demodulation).
5. **Band-pass filtering.** Two filters per Section 7.4: 0.1–0.5 Hz → respiration series; 0.8–2.0 Hz → cardiac series.
6. **Rate estimation.** FFT/Welch PSD of each series, take the peak frequency in-band → multiply by 60 → bpm/brpm. Alternatives: autocorrelation (find the dominant lag), or least-squares/PCA fitting of a sum of sinusoids when SNR is marginal.
7. **Harmonic rejection + quality gates.** Sub-harmonic check (Section 7.4); reject when total motion exceeds the band (person moved); require $K$ seconds of clean data before reporting (the LD6002's "establishment time 1 min").

**PCA / least-squares variants.** When the range bin contains several scatterers (chest + belly + arm), the phase series is a mixture. Principal Component Analysis across multiple bins/angles picks the component with the largest variance (the breathing chest) and discards the rest; least-squares fitting of $a\sin(2\pi f t + \varphi)$ directly to the phase series estimates $f$ without an FFT — better for short windows, worse when $f$ drifts. Both appear in the literature as upgrades over plain band-pass+FFT; all share steps 1–4 unchanged.

**Where each project component fits.** The **LD6002 performs steps 1–6 on-chip** and ships only the results (Section 7.7). The **Python app** is a *consumer* of step 6's output: it parses the TinyFrame frames (`0x0A15` heart bpm f32, `0x0A14` breath rpm f32, `0x0A38` status, …), applies the zero-filtering and staleness rules from the workspace AGENTS notes, and plots. It never sees an I/Q sample — the entire chain above lives inside the ADT6101P.

## 7.6 Clutter, leakage and DC offset

Three artefacts corrupt the phase series before physiology can be read:

1. **Direct leakage (TX→RX coupling).** Some transmitted power reaches the mixer without bouncing off anything — in these modules, through antenna coupling and board substrate. It is a *constant* complex vector that beats with the target echo and drags the observed phase around.
2. **Static clutter.** The chair, wall and floor in the same range bin add another constant vector (Section 6.10 would remove it, but the chest bin is quasi-static in range so MTI would remove the chest too).
3. **DC offset.** The sum of the two constants appears as a non-zero mean in the slow-time series. Because phase = $\mathrm{atan2}(\mathrm{Im}, \mathrm{Re})$, an offset vector shifts the arc's centre — the chest's small circular trajectory is then cut into an asymmetric crescent, **distorting the extracted waveform** and biasing rates ([Gouveia et al., MDPI Sensors 2021](https://doi.org/10.3390/rs13204079)).

**The model:**

$$z_m = \underbrace{c}_{\text{clutter+leakage (const)}} + \underbrace{A\, e^{\,j\,4\pi R_m/\lambda}}_{\text{chest echo (moving phase)}}, \qquad R_m = R_0 + x(m)$$

**Symbols.**

- $z_m$ — complex sample of the chest range bin at chirp $m$, dimensionless (I/Q).
- $c$ — constant complex offset from leakage and static clutter, dimensionless.
- $A$ — chest echo amplitude, dimensionless (slowly varying).
- $x(m)$ — chest displacement time series, m — *the* signal of interest.
- $R_0$ — nominal chest distance, m.

**Removal methods compared** ([MDPI Sensors 2022](https://www.mdpi.com/1424-8220/22/24/9697)):

| Method | Idea | Best regime |
|---|---|---|
| Mean subtraction | $z \mathrel{-}= \langle z\rangle$ over slow time | any quick pass; biased if chest moves the mean |
| Linear demodulation | fit/remove the linear trend of Re/Im separately | sub-10 GHz radars (their finding) |
| Arc/ellipse fitting | fit a circle to the I/Q trajectory, re-centre it | mmWave (their finding — best accuracy at 60 GHz) |

**How to use it (ellipse fit intuition).** The chest's motion traces a short *arc* on the complex plane (radius $A$, angle span $4\pi x_{\max}/\lambda$ — at 60 GHz, 144° for 1 mm). Fit a circle centre $c$ to that arc, subtract $c$: the arc is re-centred on the origin and $\mathrm{angle}$ now tracks $x$ linearly. The wider the arc (60 GHz > 24 GHz for equal motion), the better the fit — another quiet advantage of the higher band.

**Practical check in this workspace.** The LD6002's datasheet outputs "total phase, respiration phase, heartbeat phase, respiration rate, heart rate" — i.e. the vendor performs steps 1–5 internally and exposes both the cleaned phase series *and* the rates. The TinyFrame decoder in `protocol.py` maps `0x0A04`/`0x0A13`/`0x0100` frames accordingly; the zero-distance invariant (`distance == 0 ⟺ flag == 0`) is exactly the DSP saying "no valid chest bin this frame" — its version of a DC-offset/quality gate.

## 7.7 Why the LD6002 does it all on-chip

The vendor's choice to integrate the entire Section 7.5 pipeline into the ADT6101P (ARM Cortex-M3 + radar DSP + 1 MB flash) rather than exporting raw I/O is driven by five hard numbers:

1. **Raw data rate.** A 4 GHz sweep sampled at $f_s = 4$ Msps, 16-bit I/Q (2 channels), 1000 chirps/s:
   $$4\times10^{6} \times 32\,\mathrm{bit} \times 10^{3} = 128\times10^{9}\,\mathrm{bit/s} = 16\,\mathrm{GB/s}.$$
   Even a 100× reduction (128 ksps effective for a 1.5 m range window) is 4 MB/s — **30× more than a 1382400-baud UART carries** ($1382400/10 \approx 138$ kB/s with start/stop bits).

2. **The information content after step 6 is tiny.** Two floats (bpm, rpm) + three phases + status at 50 ms refresh ≈ 30–40 bytes per frame, ~102 frames/s ≈ 4 kB/s. The DSP has compressed ~16 GB/s of physics into **4 kB/s of physiology** — a 4-million-to-one reduction that only an on-chip processor can perform in real time.

3. **Algorithm IP is the product.** The phase-unwrapping, ellipse fitting and harmonic rejection tuned on thousands of subjects is what Hi-Link sells. Exporting raw I/Q would export the hard part and commoditise the module.

4. **Latency and determinism.** A heart-rate *trend* needs no low-latency link, but dropping frames would corrupt the phase continuity the unwrap depends on. Keeping FFT and unwrap on-chip guarantees a gap-free phase series regardless of the host's UART behaviour.

5. **Host simplicity.** The ESP32-C3 and Python app need only parse ASCII/binary frames (which is exactly what `protocol.py`'s 29 protocol tests verify) — no FFT, no float DSP, no 16 GB/s pipe. The module reduces a hard RF problem to a serial-protocol problem.

**The design rule generalised:** *process where the data is born.* FMCW radar generates far more data than its answers; every mmWave module (LD2450, LD6002, TI AWR series) therefore ships tracks/physiology, not samples — and Section 9.4 shows the resulting wire needs almost no bandwidth at all.


---

# 8. Modulation and interference

## 8.1 FSK, PSK and OFDM in brief

FMCW is *one* modulation choice among several. The exam wants the contrasts:

**FSK (Frequency-Shift Keying)** — bits encoded as discrete frequency tones:

$$s(t) = A\cos\!\big(2\pi (f_c + \Delta f\, b(t))\, t\big), \qquad b(t) \in \{-1, +1\}$$

**Symbols.**

- $s(t)$ — transmitted signal, volts (V).
- $A$ — amplitude, V.
- $f_c$ — carrier frequency, Hz.
- $\Delta f$ — frequency deviation between the two tones, Hz: must satisfy $\Delta f \ge 1/(2T)$ (coherent) or $\ge 1/T$ (non-coherent) so the tones stay orthogonal over a symbol of duration $T$.
- $b(t)$ — bit stream, dimensionless (±1).
- $T$ — symbol duration, s.

**How to use it.** Bluetooth at 2.4 GHz uses GFSK with $\Delta f \approx 500$ kHz and 1 Mbit/s ($T = 1\,\mu$s): $\Delta f\,T = 0.5$ — exactly the orthogonal limit. FSK is constant-envelope (power-amplifier friendly) but spectrally inefficient (~1 bit/s/Hz).

**PSK (Phase-Shift Keying)** — bits encoded as constellation phases:

$$s(t) = A\cos\!\big(2\pi f_c t + \varphi_k\big), \qquad \varphi_k = \frac{2\pi k}{M}, \ k = 0\ldots M-1$$

**Symbols.** $\varphi_k$ — phase of the $k$-th symbol, radians; $M$ — constellation size (BPSK $M=2$, QPSK $M=4$, 8-PSK $M=8$). Spectral efficiency $\approx \log_2 M$ bit/s/Hz: BPSK 1, QPSK 2, 8-PSK 3. QPSK doubles FSK's data rate in the same bandwidth; higher $M$ buys more bits but needs higher SNR (constellation points crowd together).

**OFDM (Orthogonal Frequency-Division Multiplexing)** — many overlapping subcarriers, orthogonal by design:

$$\Delta f_{\mathrm{sub}} = \frac{1}{T_{\mathrm{sym}}} \qquad \Rightarrow \qquad s(t) = \sum_{k=0}^{N-1} a_k\, e^{\,j2\pi k \Delta f_{\mathrm{sub}} t}$$

**Symbols.**

- $\Delta f_{\mathrm{sub}}$ — subcarrier spacing, Hz: exactly the inverse of the useful symbol duration guarantees neighbouring subcarriers' spectral nulls land on each other's centres — no guard bands needed.
- $T_{\mathrm{sym}}$ — useful OFDM symbol duration, s.
- $N$ — number of subcarriers, dimensionless.
- $a_k$ — complex data symbol on subcarrier $k$ (QAM points).

**How to use it.** Wi-Fi 802.11a: $N = 52$, $T_{\mathrm{sym}} = 3.2\,\mu$s → $\Delta f_{\mathrm{sub}} = 312.5$ kHz; total occupied bandwidth $52 \times 312.5$ kHz ≈ 16.25 MHz inside a 20 MHz channel. OFDM resists multipath (a cyclic prefix absorbs delay spread) and is the *communications* standard — but radar-OFDM (one subcarrier per chirp-like sweep, or phase-coded OFDM) is a research alternative to FMCW ([Krachten, TUM NET 2023](https://www.net.in.tum.de/fileadmin/TUM/NET/NET-2023-11-1/NET-2023-11-1_06.pdf)). **Neither HLK module uses it** — FMCW's analog simplicity wins at radar-module price points ([Oliveira et al., IEEE TMTT 2021](https://doi.org/10.1109/tmtt.2021.3126887) compares chirp-sequence, PMCW and OFDM radar-communication schemes).

**One-line exam contrast:** FSK moves *frequency*, PSK moves *phase*, OFDM *parallelises both across N carriers*; FMCW moves frequency *continuously and linearly* to encode *time delay* rather than bits.

## 8.2 Chirp linearity

Section 6.6 gave the resolution penalty $\Delta R \approx \sqrt{(c/2B)^2 + (\delta f R/B)^2}$. Linearity is specified two ways:

- **rms FM error $\delta f$** — standard deviation of the actual frequency from the ideal ramp, Hz (or as a % of $B$).
- **Fractional slope variation (FSV)** — how much $\alpha$ wanders across the sweep ([Brennan et al., IEEE TAES 2011](https://doi.org/10.1109/taes.2011.5937252)).

**Requirement derivation.** To keep the nonlinearity term below half the ideal resolution at range $R$:

$$\frac{\delta f}{B}\,R \le \frac{c}{4B} \qquad\Rightarrow\qquad \delta f \le \frac{c}{4R}$$

**How to use it.** For 1 cm-class accuracy at 250 m: $\delta f \le 3\times10^{8}/(4\times250) = 300$ kHz — on a 4 GHz chirp that is 0.0075 % (state-of-the-art PLLs achieve 0.0035 % rms FM error — [Zhang et al. 2024](https://doi.org/10.1587/elex.21.20240085)). For this project at 6 m with 0.6 m bins: $\delta f \le 3\times10^{8}/24 = 12.5$ MHz — a 5 % error budget on 250 MHz. **The LD2450/LD6002's short ranges make linearity nearly free; their vendors can use cheap VCOs.**

Nonlinearity also smears energy *between* range bins (sidelobe growth), which matters more than the raw resolution number for the vitals pipeline: a smeared chest peak leaks phase into neighbouring static bins, worsening the DC-offset problem of Section 7.6.

## 8.3 Mutual interference between radars

Two FMCW radars operating in the same band produce two failure modes ([TI, Interference Mitigation for AWR/IWR Devices, SWRA662](https://www.ti.com.cn/lit/an/swra662a/swra662a.pdf); [Jin et al., VTC2021](https://doi.org/10.1109/vtc2021-fall52928.2021.9625437); [Son et al., Sensors 2018](https://doi.org/10.3390/s18092831)):

1. **Parallel interference (same slope, overlapping in time).** The victim's mixer downconverts the aggressor's chirp along with its own. Because both sweep at similar slopes, the aggressor appears as a *coherent tone* at a constant beat frequency — indistinguishable from a real target: a **ghost target** at a phantom range.

2. **Crossed-slope interference.** Different slopes → the aggressor's beat sweeps across the victim's IF band as a chirped splash — raising the noise floor across all range bins rather than creating one ghost.

**Mitigations (all proactive, no inter-radar coordination):**

| Technique | Mechanism | Cost |
|---|---|---|
| Chirp-phase dithering | random start phase per chirp → ghost loses coherence across the frame, spreads in Doppler by $10\log_{10}N$ dB | needs phase pre-compensation before Doppler FFT |
| Idle-time dithering | random inter-chirp delay → shifts collision times | raises Doppler noise floor |
| Slope/frequency randomisation | per-chirp $\alpha$ or $f_c$ hops → ghost lands in different bins each chirp | reassembly complexity |
| Blanking/windowing | detect corrupted ADC regions, zero or interpolate them before FFT | sidelobes if naively zeroed; windowed blanking preferred |
| Frame-start randomisation | random frame offsets decorrelate collisions over time | only helps if LOs drift apart |

TI's analysis: without randomisation, a parallel interferer appears as a stable ghost; with per-chirp phase + idle-time dithering the ghost peak is destroyed and CFAR can then clean the rest ([SWRA662](https://www.ti.com.cn/lit/an/swra662a/swra662a.pdf)).

**Relevance here.** Two LD2450s in adjacent rooms both sweeping 24.0–24.25 GHz at ~identical slopes is exactly the ghost-generating geometry — and the 24 GHz ISM band hosts *thousands* of such devices (door sensors, speed radars, smart lighting). The LD2450's proprietary firmware must therefore already include some dithering/collision handling; from the app's side, the symptom of interference would be phantom (x, y) tracks appearing and vanishing — a diagnostic worth knowing when a "target" moves at impossible speeds. At 60 GHz the oxygen wall (Section 4.2) plus the LD6002's 0.4–1.5 m range makes cross-unit interference a non-issue indoors.

## 8.4 Frequency hopping

Randomising the carrier over time is the classic interference-avoidance move, borrowed from Bluetooth (79 channels, 1600 hops/s). For radars:

- **Frame-by-frame carrier hopping** spreads collisions: an aggressor overlapping one frame misses the next.
- **Chirp-by-chirp hopping** is more effective but requires reassembly of the range FFT per hop set ([Bazzi et al., IEEE TRS 2026](https://doi.org/10.1109/trs.2026.3670939) — chirp-by-chirp emerged best *only when paired with sufficient bandwidth*).
- **Sub-chirp permutation (BlueFMCW)** divides a chirp into $N$ sub-sweeps and permutes their order pseudo-randomly; a true target's beat frequency is delay-based and survives any permutation, while an interferer's does not — spreading its ghost energy across FFT bins ([Moon et al., EURASIP JWCN 2022](https://doi.org/10.1186/s13634-022-00838-7)).

**Constraint for this project:** hopping is only legal *inside* your allocation. The LD2450's entire world is 250 MHz (24.000–24.250 GHz) — hopping there means re-tuning within 250 MHz, which is easy for a PLL but does not escape band-wide congestion. The LD6002 has 58–62 GHz (4000 MHz) to play with — **80× more hopping room** — yet at 1.5 m range and with O₂ attenuation isolating neighbours, it does not need to.

## 8.5 Duty cycle

Radar chirps are not continuous: the transmitter works $T_c$ of every $T_{\mathrm{frame}}$:

$$\eta_{\mathrm{duty}} = \frac{T_c}{T_{\mathrm{frame}}} \times 100\,\% \qquad\Rightarrow\qquad P_{\mathrm{avg}} = \eta_{\mathrm{duty}} \cdot P_{\mathrm{peak}}$$

**Symbols.**

- $\eta_{\mathrm{duty}}$ — transmit duty cycle, dimensionless (or %): fraction of time the PA is on.
- $T_c$ — chirp duration, s; $T_{\mathrm{frame}}$ — frame period, s (chirp + idle time).
- $P_{\mathrm{avg}}$ — average radiated power, W (or dBm: $P_{\mathrm{avg,dBm}} = P_{\mathrm{peak,dBm}} + 10\log_{10}\eta_{\mathrm{duty}}$).
- $P_{\mathrm{peak}}$ — power during the chirp, W.

**How to use it.** $T_c = 100\,\mu$s, frame 10 ms: $\eta_{\mathrm{duty}} = 100\,\mu\mathrm{s}/10\,\mathrm{ms} = 1\,\%$. A 12 dBm peak transmitter then averages $12 + 10\log_{10}(0.01) = 12 - 20 = -8$ dBm — 100× below peak.

**Regulatory role.** Many band rules constrain *average* EIRP via duty cycle: FCC's 60 GHz rules permit, e.g., +14 dBm peak over 57–64 GHz only with ≥25.5 ms off-time per 33 ms window (≈22.7 % duty), or +20 dBm with a 50 % duty constraint, while the 61.0–61.5 GHz ISM segment allows up to +40 dBm average for fixed devices ([Federal Register, 2023](https://www.federalregister.gov/documents/2023/07/24/2023-15367/fcc-empowers-short-range-radars-in-the-60-ghz-band)). **Duty cycle is how regulators let radar have high peak power (needed for $R^4$ links) without heating the band on average** — and it is also why FMCW radars average only milliwatts despite their instantaneous EIRP.

For the LD6002 at 50 ms refresh and its internal frame structure, the average power is a small fraction of the 12 dBm peak — consistent with the module's 600 mA × 3.3 V ≈ 2 W *total* electrical budget, most of which goes to the DSP, not the PA.

---

# 9. Noise figure, sensitivity and SNR

## 9.1 Thermal noise floor

Every receiver faces the Johnson–Nyquist noise of its own termination:

$$N = k\, T_0\, B$$

**Symbols.**

- $N$ — available thermal noise power in bandwidth $B$, watts (W): the irreducible floor; nothing cools the room below it without cryogenics.
- $k$ — Boltzmann constant, $1.380649 \times 10^{-23}$ J/K.
- $T_0$ — noise temperature, K (290 K nominal = 17 °C).
- $B$ — noise bandwidth, Hz: the bandwidth over which noise is integrated — for FMCW, the *beat-signal* bandwidth, not the RF sweep (Section 6).

In dBm per Hz: $10\log_{10}(k T_0/10^{-3}) = -174.0$ dBm/Hz at 290 K.

**How to use it.**

- $B = 1$ Hz: $N = 1.38\times10^{-23} \times 290 \times 1 = 4.0\times10^{-21}$ W $= -174.0$ dBm.
- $B = 1$ MHz: $N = -174 + 10\log_{10}(10^{6}) = -174 + 60 = -114.0$ dBm.
- $B = 250$ MHz (full LD2450 sweep, worst case): $N = -174 + 10\log_{10}(2.5\times10^{8}) = -174 + 84.0 = -90.0$ dBm.
- $B = 4$ MHz (LD6002 beat bandwidth at 1.5 m, $\alpha = 4\times10^{13}$: $f_b = 2\alpha R/c = 400$ kHz → ~1 MHz): $N = -174 + 60 = -114$ dBm.

**The design rule hidden here:** noise grows with bandwidth, so *narrowing* $B$ buys sensitivity — which is why FMCW integrates over chirps (FFT processing gain) instead of detecting in the raw sweep. The $-174$ dBm/Hz constant is the same one Keysight's radar-equation derivation starts from ([Keysight AN](https://hallaweb.jlab.org/tech/Detectors/public_html/manuals/data_sheets-manuals/J-L/K/keysight/measurement_techniques/Content/Aerospace_Defense%20Radar%20Measurements/1.Radar%20Measurements%20Part%201.pdf)).

## 9.2 Noise figure

Real receivers add their own noise on top of $kTB$ — the LNA, mixer and ADC all contribute. **Noise factor** $F$ quantifies it:

$$F = \frac{\mathrm{SNR}_{\mathrm{in}}}{\mathrm{SNR}_{\mathrm{out}}} \ge 1, \qquad \mathrm{NF} = 10\log_{10} F \quad [\mathrm{dB}]$$

**Symbols.**

- $F$ — noise factor, dimensionless: ratio of input SNR to output SNR; how much the receiver degrades the signal-to-noise ratio it was handed.
- $\mathrm{SNR}_{\mathrm{in}}$ — signal-to-noise ratio at the receiver input (from the antenna), dimensionless.
- $\mathrm{SNR}_{\mathrm{out}}$ — SNR at the receiver output (detector/ADC input), dimensionless.
- $\mathrm{NF}$ — noise figure, dB: the same quantity in decibels; $F = 1$ (NF = 0 dB) is a noiseless receiver.

**Effective noise temperature** (useful for system budgets): $T_e = (F-1)\,T_0$.

**How to use it.** An LNA chain with $\mathrm{SNR}_{\mathrm{in}} = 20$ dB and $\mathrm{SNR}_{\mathrm{out}} = 14$ dB:

$$F = 10^{20/10}/10^{14/10} = 100/25 = 4.0 \qquad\Rightarrow\qquad \mathrm{NF} = 10\log_{10}4 = 6.02\,\mathrm{dB}.$$

Typical values: low-noise mmWave LNA 6–10 dB NF at 24 GHz; complete radar receivers 10–15 dB including mixer and ADC noise. **Cascaded NF** is dominated by the first stage (Friis noise formula): a good LNA upfront makes later stages almost irrelevant — the reason every radar front-end leads with its best transistor.

## 9.3 Sensitivity

**Sensitivity (minimum detectable signal)** is the weakest echo the receiver can reliably pull out of its own noise:

$$S_{\min}[\mathrm{dBm}] = \underbrace{-174 + 10\log_{10} B}_{kTB} + \mathrm{NF} + \mathrm{SNR}_{\min}$$

**Symbols.**

- $S_{\min}$ — sensitivity / minimum detectable signal, dBm.
- $-174$ — thermal noise density, dBm/Hz (Section 9.1).
- $B$ — receiver noise bandwidth, Hz.
- $\mathrm{NF}$ — receiver noise figure, dB (Section 9.2).
- $\mathrm{SNR}_{\min}$ — minimum SNR for the required detection performance, dB: set by $P_d$ and $P_{fa}$; 10–15 dB is typical for radar (11.76 dB for $P_d = 0.9$, $P_{fa} = 10^{-4}$ per [MathWorks](https://www.mathworks.com/help/radar/ug/radar-equation.html)).

**How to use it — worked example.** $B = 1$ MHz, $\mathrm{NF} = 10$ dB, $\mathrm{SNR}_{\min} = 12$ dB:

$$S_{\min} = -174 + 60 + 10 + 12 = -92\,\mathrm{dBm} = 6.3 \times 10^{-13}\,\mathrm{W}.$$

Sanity check against Section 4.6: the 24 GHz example at 1 m returns −45 dBm → SNR $= -45 - (-92) = 47$ dB — a strong detection; at 6 m the echo is −76 dBm → SNR 16 dB, still above the 12 dB threshold; at 8 m: −79.5 dBm → 12.5 dB, right at the edge. **This reproduces the LD2450's ~6 m specification from first principles** — a satisfying closure of Sections 4.6–4.8 and 9.1–9.3.

**The full detection chain in one line:** $P_r$ (radar equation) must exceed $S_{\min}$ (this section) for SNR $\ge \mathrm{SNR}_{\min}$ — link budget meets noise budget.

## 9.4 Why a 102 frames/s UART stream needs almost no bandwidth

The LD6002's measured stream (this workspace's live capture: 1702 B/s ≈ 13.6 kbit/s, 102.6 frames/s) looks nothing like the GHz-scale RF inside the module. Quantify the gap:

**Step 1 — information rate of the output.** 102 frames/s × ~17 bytes/frame ≈ 1734 B/s → with 8N1 framing (10 bits/byte) ≈ 17.3 kbit/s. A 115200-baud UART carries 11.5 kB/s — **6.6× headroom**; even the datasheet's 1382400-baud default is 40× the payload.

**Step 2 — noise floor on that bandwidth.** $B = 17.3$ kHz:

$$N = -174 + 10\log_{10}(17.3\times10^{3}) = -174 + 42.4 = -131.6\,\mathrm{dBm}.$$

With $\mathrm{NF} = 10$ dB: sensitivity $= -121.6$ dBm at $\mathrm{SNR}_{\min} = 10$ dB.

**Step 3 — the actual signal level.** UART logic swings 0 ↔ 3.3 V into the ESP32-C3's input — millivolts of noise immunity are enough. In RF terms a 3.3 V square wave into 50 Ω is $V^2/2R = 10.9/100 = 109$ mW ≈ **+20 dBm**, i.e. **140 dB above the −121.6 dBm sensitivity**. The serial link is not merely adequate; it is absurdly over-specified — by design.

**Step 4 — the contrast that matters.** Inside the module, a *single* range-FFT frame processes $B = 4$ GHz of RF (Section 6.5) sampled at multi-MHz rates — gigabytes per second (Section 7.7). Outside, 17 kB/s carries all of it after DSP. **The bandwidth lives on-chip; the wire carries only answers.** That is why:

- the ESP32-C3's 115200-baud serial link never drops frames (AGENTS.md: 1550 frames, 0 bad checksums, 0 dropped bytes);
- the Python app needs no RF knowledge to parse vitals — only the TinyFrame structure;
- and "RF bandwidth" (250 MHz / 4 GHz) and "data bandwidth" (17 kB/s) are entirely different budgets that must never be confused in a link-budget exam question.

**Formula summary for the exam:**

$$B_{\mathrm{data}} = \text{frame rate} \times \text{bytes/frame} \times 10\ \text{(8N1)} \ \ [\mathrm{bit/s}]$$

$$N_{\mathrm{serial}} = -174 + 10\log_{10} B_{\mathrm{data}} + \mathrm{NF} + \mathrm{SNR}_{\min} \ \ [\mathrm{dBm}]$$

---

# 10. mmWave module design context

## 10.1 What is inside the HLK-LD2450

| Block | Implementation | Notes |
|---|---|---|
| RF transceiver (MMIC) | single-chip 24 GHz FMCW transceiver, 1 Tx / 2 Rx | integrated VCO/PLL, LNA, mixer, ADC |
| Antenna | 1T2R microstrip patch array printed on PCB | azimuth ±60°, elevation ±35°; 15 × 44 mm module |
| Baseband/DSP | on-chip radar signal processor | range FFT, Doppler, angle, CFAR, tracking |
| MCU + firmware | low-cost MCU running proprietary algorithms | 3-target tracking, FMCW waveform control |
| Host interface | one UART, 3.3 V logic, default **256000** baud, 8N1 | 10 Hz refresh, ~10 frames/s of x/y/speed per target |
| Power | 5 V, ≥200 mA supply capability, ~120 mA average | |
| Extras | BLE antenna + OTA firmware upgrade (app) | BLE is for configuration, not data |

Key datasheet numbers: operating band 24.0–24.25 GHz, FMCW modulation, **sweep bandwidth 250 MHz**, detection distance 6 m, up to 3 targets, data refresh 10 Hz, −40…+85 °C ([HLK-LD2450 performance table](https://www.easymanua.ls/hi-link/hlk-ld2450/manual?p=17); [product page](https://www.hlktech.com/Goods-352.html)).

The signal path in words: the MMIC ramps 24.0→24.25 GHz; patches radiate; the chest/body echo is dechirped to a ≤50 kHz beat; the ADC samples it; the DSP runs the range FFT (0.60 m bins), Doppler across chirps, and a 2-element angle estimate (Section 6.11); a tracker associates detections across frames; the MCU serialises three (x, y, speed) tuples at 10 Hz. **Everything through the tracker is invisible to the ESP32** — it receives only coordinates.

## 10.2 What is inside the HLK-LD6002

| Block | Implementation | Notes |
|---|---|---|
| SoC | **ADT6101P** (Anda Micro): 57–64 GHz RF transceiver + radar DSP + ARM Cortex-M3 | single-chip vital-signs radar |
| Antenna | 2T2R PCB microstrip array | gain 4 dBi, ±60° H and V beams |
| Memory | 1 MB flash | holds DSP firmware + calibration |
| Host interface | UART, 3.3 V, datasheet default **1382400** baud (our bench unit streams at 115200) | ~102 frames/s, TinyFrame-style binary protocol |
| Power | 3.1–3.5 V (typ 3.3 V), ≤600 mA (supply must deliver ≥1 A, ripple ≤50 mV, DCDC ≥2 MHz) | |
| Output data | total phase, respiration phase, heart phase, respiration rate, heart rate, status, distance | **not** raw I/Q, not tracks |

Functional spec: respiratory+heartbeat detection 0.4–1.5 m, ≥90 % accuracy, respiration 9–48 bpm, heart 60–150 bpm, refresh 50 ms, establishment time 1 min, max 1 person, −20…+85 °C ([HLK-LD6002 specifications](https://www.hlktech.net/index.php?id=1180); [V1.0 English datasheet](http://gbppr.ddns.net/hlk/HLK-LD6002-Respiratory-Heart-Rate-Detection-Radar-Module-Specifications-V1.0.pdf)).

**Note the architectural difference from the LD2450:** the LD6002 exports *physiology plus raw-ish phase series*; the LD2450 exports *kinematics* (x/y). Both hide the RF entirely; neither exposes I/Q. The 60 GHz module's 2T2R array serves beam diversity and internal channel selection rather than a user-facing angle estimate — its product output is a heart rate, not a map.

## 10.3 Why vendors integrate everything

1. **mmWave interconnects are lossy and unforgiving.** At 60 GHz a 1 cm microstrip on FR-4 loses ~1 dB; every connector and package transition costs more. Integrating PA/LNA/mixer/ADC in one die and putting the antenna *on the package* (TI's antenna-on-package / launch-on-package concepts — [TI SWRA801](https://www.ti.com/lit/wp/swra801/swra801.pdf)) removes the transitions entirely. A discrete 60 GHz chain simply cannot match the SNR.

2. **Calibration is per-unit and continuous.** IQ imbalance, PA nonlinearity, temperature drift of the PLL — these are calibrated in production and at boot by firmware. No external host could perform the calibration loop without owning the RF.

3. **Cost.** The whole point of the HLK modules is a few-dollar BOM: one SoC, one PCB with printed copper as the antenna, a flash, a UART. Discrete alternatives (synthesizer + mixer + ADC + FPGA) cost 10× more.

4. **IP protection and product definition.** The tracking/vitals algorithms *are* the product (Section 7.7). Integration also fixes the feature set: Hi-Link sells "3 targets at 10 Hz" and "bpm at 50 ms", not a radio.

5. **Regulatory certification.** The module ships pre-certified for FCC/CE ISM operation (the LD2450 datasheet says "Comply with FCC, CE, Commission-free certification standards"). The integrator inherits the certification *as long as the radome and enclosure follow the vendor's mechanical rules* — which is why the LD2450 manual's section 9 radome guidance is legally, not just RF, important.

## 10.4 UART output of processed tracks vs raw IF

The design decision visible from the wire:

| | Raw IF/I/Q export | Processed UART output (both HLK modules) |
|---|---|---|
| Data rate | ~MB/s–GB/s (Section 7.7) | ~17 kB/s (LD6002), ~2 kB/s (LD2450) |
| Host needs | FPGA-class DSP, FFT capability | UART parser only |
| Latency | zero (host decides) | module's frame period (10–100 ms) |
| Flexibility | full research freedom (custom algorithms) | fixed feature set |
| Used by | TI AWR1642 raw-capture EVMs, research rigs | consumer/prosumer products — **our project** |

**What this project's firmware does with it.** The ESP32-C3 node firmware (`firmware/c3_ld2450_node`) is a *transport*, not a signal processor: it reads the module's UART, repackages the vendor frames into RuView upstream packets (`0xC5110002` vitals, `0xC5110003` ADR-069 features with x/y mm and mean speed, `0xC5110004` fused vitals), and optionally ships them over Wi-Fi UDP. The Python app then decodes those packets (`ruview_proto.py`, 24 decoder tests) and renders tracks/vitals. **Four layers deep — antenna → MMIC DSP → MCU firmware → ESP32 → Python — and not one I/Q sample crosses any boundary.** That is the practical meaning of Sections 7.7 and 10.3: at mmWave, *all* RF bandwidth is consumed before the first wire.

**When you would break this rule:** if the project ever needed raw data (custom vital algorithms, ML training, interference research), the path exists — TI-style EVMs expose LVDS/CSI raw capture, and the LD2450's BLE/OTA hints at a debug mode — but the bandwidth math of Section 9.4 says the ESP32-C3 UART would be the first bottleneck, followed by the Python host's ability to store GB/s.

---

# 11. Exam prep: the four canonical questions

**Q1 — "Derive the radar equation."**
Four steps (Section 4.6): (1) power density at target $S_t = P_t G_t/4\pi R^2$; (2) target re-radiates $S_t\sigma$ spreading over a second sphere → $S_r = P_t G_t\sigma/(4\pi R^2)^2$; (3) receiver aperture $A_e = G_r\lambda^2/4\pi$ collects $P_r = S_r A_e$; (4) assemble → $P_r = P_t G_t G_r \lambda^2\sigma/(4\pi)^3 R^4$. State every symbol with units; note monostatic $G_t = G_r = G$; note the $R^4$ comes from *two* independent $1/R^2$ spreadings (Q2's corollary); quote the dB form and one worked number (10 mW, 8 dBi, 1 m², 1 m, 24 GHz → −45 dBm).

**Q2 — "Explain FMCW range measurement with a diagram description."**
Draw frequency-vs-time: transmitted sawtooth from $f_c$ to $f_c+B$ over $T_c$ (slope $\alpha = B/T_c$); the echo is the same ramp delayed by $\tau = 2R/c$; the mixer takes the frequency difference → constant beat tone $f_b = \alpha\tau = 2\alpha R/c$; an FFT of the beat signal puts each target at its own frequency bin; invert $R = cf_b/2\alpha$. Resolution $\Delta R = c/2B$ (1 GHz → 15 cm; LD2450's 250 MHz → 0.60 m). Mention constraints: $f_b \le f_s/2$ → $R_{\max} = cf_s/4\alpha$; echo must arrive within the chirp → $R_{\max} = cT_c/2$.

**Q3 — "Why can a 60 GHz radar see 1 mm chest motion but a 24 GHz one needs more gain?"**
Four-part answer (Section 7.3): (a) $\Delta\phi = 4\pi\Delta R/\lambda$ → 1 mm = 144° at 60 GHz vs 57.6° at 24 GHz — 2.5× (8 dB) phase leverage; (b) measured displacement noise 0.01 vs 0.04 mm (12 dB); (c) available bandwidth 4 GHz vs 250 MHz → 3.75 cm vs 60 cm range bins, so the 60 GHz chest is isolated from clutter (16× resolution); (c′) same-frequency aperture gain: same physical antenna is +8 dBi at 60 GHz; (d) empirical: HR MAE 1.8 bpm (60 GHz) vs 9.0 bpm (24 GHz). Conclusion: 24 GHz must buy back ~8–20 dB with gain/power/integration — or stay out of the vitals business, which is exactly what the product lines show (LD2450 = tracking, LD6002 = vitals).

**Q4 — "Compute FSPL at 24 GHz, 10 m."**
$\mathrm{FSPL} = 20\log_{10}(4\pi R/\lambda)$ with $\lambda = 12.49$ mm: $4\pi \times 10/0.01249 = 10\,053$ → $20\log_{10}(10\,053) = 80.05$ dB. Equivalent: $32.45 + 20\log_{10}(24000) + 20\log_{10}(0.01) = 32.45 + 87.60 - 40.00 = 80.05$ dB. Then optionally: with 8 dBi antennas and 100 mW, $P_r = 20 + 8 + 8 - 80.05 = -44.05$ dBm at 10 m (one-way); for radar at 10 m add another one-way loss → −44.05 − 60.05 + ... better: use the radar equation directly: $-45.05 - 40\log_{10}(10) = -85.05$ dBm echo (24 GHz, 1 m², 10 mW, 8 dBi).

**Bonus rapid-fire facts worth memorising:**

- $\lambda$: 12.5 mm @ 24 GHz, 5.0 mm @ 60 GHz.
- FSPL: 60.05 dB @ 24 GHz/1 m, 80.05 dB @ 24 GHz/10 m, 68.01 dB @ 60 GHz/1 m.
- Radar eq. worked: −45 dBm @ 24 GHz/1 m (10 mW, 8 dBi, 1 m²); −53 dBm @ 60 GHz/1 m same gains.
- $\Delta R$: 0.60 m (250 MHz), 0.15 m (1 GHz), 0.0375 m (4 GHz).
- Phase: 1 mm → 144° (60 GHz) / 57.6° (24 GHz); heartbeat 0.03 mm → 4.3° / 1.7°.
- Half-wave dipole: $L = \lambda/2$, 73 Ω, 2.15 dBi.
- 50 Ω ≈ compromise of 77 Ω (min loss) and 30 Ω (max power).
- O₂ absorption peak ≈ 15 dB/km at 60 GHz; negligible at both bands over ≤6 m.
- Sensitivity: $-174 + 10\log B + \mathrm{NF} + \mathrm{SNR}_{\min}$ → −92 dBm at 1 MHz/10 dB/12 dB.
- $v_{\max} = \lambda/4T_c$, $\Delta v = \lambda/2NT_c$, $f_d = 2v/\lambda$.

---

# 12. Sources

**Standards and regulation**

- ITU-R M.2057-1 — automotive radar 76–81 GHz characteristics: <https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.2057-1-201801-I!!PDF-E.pdf>
- ITU-R P.676-12 — attenuation by atmospheric gases: <https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.676-12-201908-S!!PDF-E.pdf>
- ITU-R P.525-2 / P.525-5 — free-space attenuation: <https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.525-2-199408-I!!PDF-E.pdf>
- FCC 47 CFR section 15.249 — 24.0–24.25 GHz field-strength limits: <https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15/subpart-C/subject-group-ECFR2f2e5828339709e/section-15.249>
- Federal Register — FCC 60 GHz radar (FDS) rules, 2023: <https://www.federalregister.gov/documents/2023/07/24/2023-15367/fcc-empowers-short-range-radars-in-the-60-ghz-band>

**Radar equation and RCS**

- Keysight — deriving the radar range equation: <https://hallaweb.jlab.org/tech/Detectors/public_html/manuals/data_sheets-manuals/J-L/K/keysight/measurement_techniques/Content/Aerospace_Defense%20Radar%20Measurements/1.Radar%20Measurements%20Part%201.pdf>
- USAFA ECE 495 — radar range equation lecture: <https://usafa-ece.github.io/ece-495-ew/decks/L03_RadarRangeEquation.html>
- Imperial College EE3.27 — RCS definition, sphere regions, target tables: <https://skynet.ee.ic.ac.uk/notes/Radar_4_RCS.pdf>
- WPI — radar cross section notes: <https://ece.wpi.edu/radarcourse/Radar%202010%20PDFs/Radar%202009%20A%20_4%20Radar%20Cross%20Section%201.pdf>
- Chuang et al., IEEE BioCAS 2019 — muscle-sphere heart RCS at 60 GHz: <https://doi.org/10.1109/imbioc.2019.8777913>
- Ahmed et al., Sensors 2022 — human RCS 0.5–3 m², MIMO vitals: <https://doi.org/10.3390/s22186877>
- Tegowski et al., IEEE TAP 2025 — near-field radar-channel variability: <https://doi.org/10.1109/tap.2025.3641214>

**FMCW and signal processing**

- Busche — FMCW processing fundamentals (thesis): <http://hdl.handle.net/2142/106289>
- Milovanović et al., FACTA UNIVERSITATIS 2018 — FMCW principles, beat frequency, range-Doppler: <https://doi.org/10.2298/fuee1804547m>
- Wireless Pi — FMCW design guidelines (range resolution): <https://wirelesspi.com/fmcw-radar-part-3-design-guidelines/>
- TI — fundamentals of mmWave radar sensors: <https://www.ti.com/lit/wp/spyy005a/spyy005a.pdf>
- TI — getting started with mmWave sensors: <https://www.ti.com/lit/an/spradm3/spradm3.pdf>
- TI E2E FAQ — max range, velocity, resolution equations: <https://e2e.ti.com/support/sensors-group/sensors/f/sensors-forum/1050220/faq-computing-maximum-range-velocity-and-resolution-mmwave-system>
- TI SWRA662 — interference mitigation for AWR/IWR: <https://www.ti.com.cn/lit/an/swra662a/swra662a.pdf>
- Brennan et al., IEEE TAES 2011 — sweep linearity requirements: <https://doi.org/10.1109/taes.2011.5937252>
- Zhang et al., IEICE Electron. Express 2024 — 0.0035 % rms FM error PLL: <https://doi.org/10.1587/elex.21.20240085>
- MathWorks — radar equation / required SNR: <https://www.mathworks.com/help/radar/ug/radar-equation.html>

**Vital-signs radar**

- Marty et al., IEEE TIM 2024 — 24/60/120 GHz comparison, displacement noise, HR MAE: <https://doi.org/10.1109/tim.2024.3381692>
- Marty et al., IEEE MEMEA 2023 — phantom noise floors 0.04 mm vs 0.01 mm: <https://doi.org/10.1109/memea57477.2023.10171940>
- Wu et al., ACM TOSN 2023 — mmWave vital-signs review, phase model, processing chain: <https://dlnext.acm.org/doi/10.1145/3627161>
- MDPI Sensors 2022 — DC-offset rejection of static reflectors: <https://www.mdpi.com/1424-8220/22/24/9697>
- Gouveia et al., RS 2021 — arc/ellipse fitting for CW vital extraction: <https://doi.org/10.3390/rs13204079>
- Weizmann Institute — mmWave FMCW remote vital monitoring: <https://www.weizmann.ac.il/math/yonina/sites/math.yonina/files/Remote_Monitoring_of_Human_Vital_Signs_Using_mm-Wave_FMCW_Radar.pdf>
- benchflow-ai — radar vital-sign extraction pipeline skill: <https://github.com/benchflow-ai/skillsbench/blob/main/tasks/radar-vital-signs/environment/skills/radar-vital-signs/SKILL.md>

**Antennas and transmission lines**

- Ellingson, LibreTexts section 7.5 — why 50 Ω: <https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electro-Optics/Book%3A_Electromagnetics_II_(Ellingson)/07%3A_Transmission_Lines_Redux/7.05%3A_Why_50_Ohms>
- Microwaves101 — why fifty ohms: <https://www.microwaves101.com/encyclopedias/why-fifty-ohms>
- All About Circuits — reflection coefficient and VSWR: <https://www.allaboutcircuits.com/textbook/radio-frequency-analysis-design/real-life-rf-signals/the-50-question-impedance-matching-in-rf-design/>
- Caspers, CERN — RF engineering concepts: S-parameters: <https://doi.org/10.5170/cern-2011-007.67>
- Antenna-theory.com — Friis equation: <https://www.antenna-theory.com/basics/friis.php>
- Ellingson, LibreTexts section 10.14 — Friis transmission equation: <https://phys.libretexts.org/Bookshelves/Electricity_and_Magnetism/Electromagnetics_II_(Ellingson)/10%3A_Antennas/10.14%3A_Friis_Transmission_Equation>
- U. Toronto ECE422 — half-wave dipole (73 Ω, 2.15 dBi): <https://radiance.ece.utoronto.ca/ece422/notes/07-halfwave.pdf>
- RF Engineer Network — patch antenna design equations: <https://rfengineer.net/antennas/patch-antenna-design/>
- RFLab — antenna arrays, HPBW ≈ 0.886λ/D: <https://rfstudiolabs.com/theory/antenna-arrays.html>
- McMaster L05 — polarisation loss factor: <https://www.ece.mcmaster.ca/faculty/nikolova/antenna%5Fdload/current%5Flectures/L05%5FPolar.pdf>

**Propagation**

- Wikipedia — free-space path loss: <https://en.wikipedia.org/wiki/Free-space_path_loss>
- Wikipedia — two-ray ground-reflection model: <https://en.wikipedia.org/wiki/Two-ray_ground-reflection_model>
- Stanford EE359 — path loss, two-ray, breakpoint: <https://web.stanford.edu/class/ee359/pdfs/lecture2_handout.pdf>
- Luini et al., Radio Science 2017 — Ka-to-W band tropospheric attenuation: <https://doi.org/10.5772/66660>
- PA0EHG — 24 GHz oxygen/water-vapour attenuation figures: <http://pa0ehg.com/propagat.htm>
- Infineon Community — 24 GHz vs 60 GHz radar comparison: <https://community.infineon.com/t5/Knowledge-Base-Articles/A-comparative-analysis-of-24-GHz-vs-60-GHz-for-radar-applications/ta-p/1043715>
- TI SPRY328 — leveraging the 60 GHz band for sensing: <https://www.ti.com/lit/wp/spry328/spry328.pdf>

**Modules (Hi-Link)**

- HLK-LD2450 product page: <https://www.hlktech.com/Goods-352.html>
- HLK-LD2450 manual (performance table, radome guide): <https://www.easymanua.ls/hi-link/hlk-ld2450/manual?p=17>
- HLK-LD6002 product page: <https://www.hlktech.net/index.php?id=1180>
- HLK-LD6002 V1.0 English datasheet: <http://gbppr.ddns.net/hlk/HLK-LD6002-Respiratory-Heart-Rate-Detection-Radar-Module-Specifications-V1.0.pdf>

**Interference and modulation**

- Moon et al., EURASIP JWCN 2022 — BlueFMCW random hopping: <https://doi.org/10.1186/s13634-022-00838-7>
- Jin et al., VTC2021 — slow-time randomisation under incoherent interference: <https://doi.org/10.1109/vtc2021-fall52928.2021.9625437>
- Son et al., Sensors 2018 — per-vehicle chirp sequences: <https://doi.org/10.3390/s18092831>
- Bazzi et al., IEEE TRS 2026 — chirp-by-chirp hopping effectiveness: <https://doi.org/10.1109/trs.2026.3670939>
- Oliveira et al., IEEE TMTT 2021 — radar-communication modulation comparison: <https://doi.org/10.1109/tmtt.2021.3126887>
- Krachten, TUM — joint OFDM radar and communications: <https://www.net.in.tum.de/fileadmin/TUM/NET/NET-2023-11-1/NET-2023-11-1_06.pdf>
- Electronic Design — modern digital modulation techniques: <https://www.electronicdesign.com/technologies/communications/article/21798737/electronic-design-understanding-modern-digital-modulation-techniques>



---

# Part 3 — Electronics, Circuits & Signal Processing

**Project:** RuView Vitals — HLK-LD6002 + HLK-LD2450 radars → ESP32-C3 (USB CDC) / FTDI serial → Python PySide6 desktop app.

This part is the engineering foundation behind every hardware and software choice in the project: why the radar gets its own AMS1117 rail, why UART runs at 115200 with no RC filter, why 0.1 µF ceramics sit next to power pins, why the app's Kalman filter is 4-state, and why protocol verification used byte counters instead of an oscilloscope. Every formula below is stated, its symbols are defined with SI units and physical meaning, and a worked numeric example follows using real numbers from this bench or realistic lab values.

**Contents:** section 1 charge/drift/resistivity → section 2 KCL-KVL, Thévenin, max-power → section 3 C, L, RC/RL transients, impedance, resonance → section 4 filters, Bode, anti-aliasing → section 5 diodes, BJT/MOSFET, CMOS power, logic levels → section 6 linear vs switching regulation, decoupling, PDN → section 7 sampling, quantization, jitter, ADC architectures → section 8 UART timing, BER, baud tolerance, USB/FTDI gotchas → section 9 windows, decimation, Kalman (1-D and 4-state), alpha-beta, data association → section 10 thermal noise, ground loops, EMI, ESD, error statistics → section 11 Joule heating, derating, Arrhenius, MTBF → section 12 oscilloscope bandwidth, logic analyzers, why counters won → Appendix: ten exam-style problems, fully worked.

---

## 1. Charge, Current, Voltage from Physics

### 1.1 Electric charge is quantized

$$Q = n\,e$$

- $Q$ — total electric charge, coulombs ($\mathrm{C}$). Physical meaning: the amount of charge on a body; one coulomb is the charge transported by a constant current of one ampere in one second.
- $n$ — integer number of elementary charges (dimensionless). Physical meaning: charge cannot be divided below the electron; it comes in discrete packets.
- $e$ — elementary charge, $e = 1.602\times10^{-19}\ \mathrm{C}$. Physical meaning: magnitude of the charge on a proton or (negatively) on an electron.

**How to use it:** A capacitor plate charged by a 1 mA current for 1 ms holds $Q = I\,t = 10^{-3}\times10^{-3} = 10^{-6}\ \mathrm{C}$, which is $n = 10^{-6}/1.602\times10^{-19} \approx 6.24\times10^{12}$ elementary charges — about six trillion electrons, a perfectly countable, discrete amount on a macroscopic scale.

### 1.2 Drift velocity — how slowly charge actually moves

Current is not electrons racing down the wire; it is a slow drift superimposed on random thermal motion.

$$v_d = \frac{I}{n\,q\,A}$$

- $v_d$ — drift velocity of charge carriers, metres per second ($\mathrm{m/s}$). Physical meaning: the average net velocity of electrons along the conductor under an applied field.
- $I$ — electric current, amperes ($\mathrm{A}$). Physical meaning: rate of charge flow, $I = \mathrm{d}Q/\mathrm{d}t$.
- $n$ — free carrier number density, per cubic metre ($\mathrm{m^{-3}}$). For copper, $n \approx 8.5\times10^{28}\ \mathrm{m^{-3}}$.
- $q$ — carrier charge magnitude, $q = e = 1.602\times10^{-19}\ \mathrm{C}$ for electrons.
- $A$ — conductor cross-sectional area, square metres ($\mathrm{m^2}$).

**How to use it:** 1 A through 1 mm² ($A = 10^{-6}\ \mathrm{m^2}$) of copper:
$$v_d = \frac{1}{8.5\times10^{28} \times 1.602\times10^{-19} \times 10^{-6}} \approx 7.3\times10^{-5}\ \mathrm{m/s} \approx 0.07\ \mathrm{mm/s}.$$
Electrons drift slower than a snail — yet the *signal* (the field) propagates at near light speed. This is why the serial link works: information travels as the electromagnetic wave, not as the drifting electrons.

### 1.3 Microscopic Ohm's law: current density

$$\vec{J} = \sigma\,\vec{E}$$

- $\vec{J}$ — current density, amperes per square metre ($\mathrm{A/m^2}$). Physical meaning: current per unit cross-sectional area, $\vec{J} = I/A$ for uniform flow.
- $\sigma$ — electrical conductivity, siemens per metre ($\mathrm{S/m}$). Physical meaning: how easily a material conducts; $\sigma = 1/\rho$ where $\rho$ is resistivity. Copper: $\sigma \approx 5.8\times10^{7}\ \mathrm{S/m}$.
- $\vec{E}$ — electric field inside the conductor, volts per metre ($\mathrm{V/m}$). Physical meaning: force per unit charge, $\vec{E} = \vec{F}/q$; it is what pushes the carriers.

This is Ohm's law written for a point inside the material instead of across two terminals. The macroscopic $V = IR$ is the integral of this local law over a wire's length and area.

**Drude model (why $\sigma$ has the value it does):**

$$\sigma = \frac{n\,e^{2}\,\tau}{m_e}$$

- $\tau$ — mean free time between electron–lattice collisions, seconds ($\mathrm{s}$); in copper at room temperature $\tau \approx 2.5\times10^{-14}\ \mathrm{s}$.
- $m_e$ — electron mass, $m_e = 9.109\times10^{-31}\ \mathrm{kg}$.

**How to use it:** $\sigma = (8.5\times10^{28})(1.602\times10^{-19})^{2}(2.5\times10^{-14})/(9.109\times10^{-31}) \approx 5.9\times10^{7}\ \mathrm{S/m}$ — the measured conductivity of copper, derived from first principles. Conductivity is high because copper has many free carriers *and* a long collision time; semiconductors have small $n$, hence small $\sigma$, hence (next section) large $\rho$.

### 1.4 Resistance from resistivity

$$R = \rho\,\frac{L}{A}$$

- $R$ — resistance, ohms ($\Omega$). Physical meaning: opposition to current flow; the ratio $V/I$ for a uniform conductor.
- $\rho$ — resistivity, ohm-metres ($\Omega\cdot\mathrm{m}$). Physical meaning: an intrinsic material property, independent of shape. Copper at 20 °C: $\rho = 1.68\times10^{-8}\ \Omega\cdot\mathrm{m}$.
- $L$ — length of the conductor, metres ($\mathrm{m}$).
- $A$ — cross-sectional area, square metres ($\mathrm{m^2}$).

**How to use it:** 10 cm of 22 AWG copper wire ($A = 5\times10^{-7}\ \mathrm{m^2}$):
$$R = 1.68\times10^{-8} \times \frac{0.1}{5\times10^{-7}} = 3.36\times10^{-3}\ \Omega \approx 3.4\ \mathrm{m\Omega}.$$
Even a short, thin wire has milliohms — but at 0.5 A radar supply spikes the drop is $V = IR = 1.7$ mV, negligible. The *ground* wires and long USB leads matter more: a 1 m USB cable ground of 50 mΩ carries the return of every digital edge; 500 mA of switching return gives 25 mV of ground bounce. This is the origin of the noise-coupling arguments in section 6 and section 10.

**Temperature dependence (why things drift when warm):**

$$\rho(T) = \rho_0\left[1 + \alpha\,(T - T_0)\right]$$

- $\alpha$ — temperature coefficient of resistivity, per kelvin ($\mathrm{K^{-1}}$); copper $\alpha \approx 3.9\times10^{-3}\ \mathrm{K^{-1}}$.
- $T$, $T_0$ — final and reference temperatures, kelvin or Celsius (difference only).

**How to use it:** Copper at 50 °C instead of 20 °C: $R = 3.4\ \mathrm{m\Omega} \times [1 + 3.9\times10^{-3}\times30] = 3.4\times1.117 = 3.8$ mΩ — an 11.7 % increase. Precision shunts and sense resistors need temperature-compensated alloys for this reason; a warm radar rail is measurably more lossy than a cold one.

### 1.5 Macroscopic Ohm's law

$$V = I\,R$$

- $V$ — potential difference (voltage), volts ($\mathrm{V}$). Physical meaning: energy per unit charge between two points, $V = \mathrm{d}W/\mathrm{d}q$.
- $I$ — current, amperes ($\mathrm{A}$).
- $R$ — resistance, ohms ($\Omega$).

**How to use it:** The LD6002 radar draws a nominal 100 mA from its 3.3 V rail through a path with 200 mΩ total resistance (connector + traces + wire): $V_{drop} = 0.1 \times 0.2 = 20$ mV, so the radar actually sees 3.28 V — inside spec, but it is why the AMS1117 is placed physically close and why heavy wires are soldered rather than breadboarded.

**Microscopic vs macroscopic, reconciled:** integrate $\vec{J} = \sigma\vec{E}$ over a wire of length $L$ and area $A$: $I = JA = \sigma E A = \sigma (V/L) A = V/(\rho L/A)$, i.e. $V = I R$ with $R = \rho L/A$. The two descriptions are the same physics at different scales: $V=IR$ is a terminal measurement; $J=\sigma E$ is what each electron experiences locally.

### 1.6 Current continuity and potential

**Continuity equation (charge conservation in differential form):**

$$\nabla \cdot \vec{J} = -\frac{\partial \rho}{\partial t}$$

- $\nabla\cdot\vec{J}$ — divergence of current density ($\mathrm{A/m^3}$): net current flowing out of an infinitesimal volume.
- $\partial\rho/\partial t$ — rate of change of volume charge density ($\mathrm{C/(m^3\cdot s)}$).

In steady state ($\partial\rho/\partial t = 0$) charge does not accumulate: what enters a volume leaves it — the differential form of KCL (section 2.1). At circuit frequencies the quasi-static approximation holds: electromagnetic propagation delays (nanoseconds per metre) are negligible compared with bit periods (microseconds), so a wire is one node, not a transmission line — the foundational assumption of all lumped-circuit analysis in this document.

**Potential difference as line integral of the field:**

$$V_{ab} = -\int_b^a \vec{E}\cdot \mathrm{d}\vec{l}$$

- $V_{ab}$ — potential of point $a$ relative to $b$ ($\mathrm{V}$); the integral runs along the path from $b$ to $a$.

**How to use it:** uniform field $E = 0.0172$ V/m over a 1 m wire (section 1.3): $V = 0.0172$ V — matching the $IR$ drop computed from $R = 17.2$ mΩ at 1 A. The "voltage drop" of Ohm's law *is* the work done per coulomb against the field that the Drude collisions dissipate as lattice vibrations (heat) — the microscopic origin of Joule heating (section 11.1).

---

## 2. Circuit Laws & Network Analysis

### 2.1 Kirchhoff's current law (KCL)

$$\sum_{k=1}^{N} i_k(t) = 0 \quad \text{at every node}$$

- $i_k(t)$ — instantaneous current in the $k$-th branch entering (or leaving, by sign convention) the node, amperes ($\mathrm{A}$).
- $N$ — number of branches meeting at the node (dimensionless).

**Physical meaning:** charge cannot pile up at a point in a lumped circuit (conservation of charge). What flows in must flow out.

**How to use it:** At the AMS1117 output node: current in from the pass transistor = current out to the radar (0.5 A) + current into the output capacitor (transient, initially large during a supply step) + quiescent current to ground (~5 mA for AMS1117). During a radar burst the capacitor term dominates for microseconds: the cap supplies the spike, then the regulator catches up.

### 2.2 Kirchhoff's voltage law (KVL)

$$\sum_{k=1}^{M} v_k(t) = 0 \quad \text{around every closed loop}$$

- $v_k(t)$ — instantaneous voltage drop across the $k$-th element in the loop, volts ($\mathrm{V}$).
- $M$ — number of elements in the loop (dimensionless).

**Physical meaning:** energy is conserved — the electric field is conservative at circuit frequencies (quasi-static regime), so the potential returns to its starting value after one traversal.

**How to use it:** Loop from the 5 V wall charger through the AMS1117 to the radar: $+5\ \mathrm{V} - V_{drop,reg} - 3.3\ \mathrm{V} - I R_{wiring} = 0$. With $I = 0.5$ A, $R_{wiring} = 0.1\ \Omega$: $V_{drop,reg} = 5 - 3.3 - 0.05 = 1.65$ V — the regulator burns exactly that difference (see section 6).

### 2.3 Superposition

For any linear network with several independent sources, the response in any branch equals the sum of the responses caused by each source acting alone (all other voltage sources shorted, all other current sources opened):

$$v = \sum_{j} v^{(j)}$$

- $v$ — total response (voltage or current) at the point of interest ($\mathrm{V}$ or $\mathrm{A}$).
- $v^{(j)}$ — response due to source $j$ alone, same units as $v$.

**Constraint:** valid only for linear elements (R, L, C, linear amplifiers) — not for diodes or saturated transistors.

**How to use it (numeric):** Two batteries, $V_1 = 5$ V with $R_1 = 100\ \Omega$ and $V_2 = 3$ V with $R_2 = 200\ \Omega$, share a load $R_L = 1\ \mathrm{k\Omega}$ to ground, all meeting at one node. Conductances: $G_1 = 10$ mS, $G_2 = 5$ mS, $G_L = 1$ mS. With $V_2$ shorted (only $V_1$ acting): $v^{(1)} = 5\times10/(10+5+1) = 3.125$ V. With $V_1$ shorted (only $V_2$ acting): $v^{(2)} = 3\times5/16 = 0.9375$ V. Total by superposition: $v = 3.125 + 0.9375 = 4.06$ V. Direct nodal solve $v = (50+15)/16 = 4.06$ V ✓ — superposition and node analysis agree, as they must for linear networks.

**How to use it:** To find the voltage at a node fed by both a 3.3 V logic rail and a 5 V sensor rail through a resistor divider: compute the node voltage with the 5 V source replaced by a short (only 3.3 V acting), then with the 3.3 V source shorted (only 5 V acting), and add. If the two rails share a ground path with resistance $R_g$, superposition immediately shows the coupling: the logic rail's current creates a $I R_g$ term that appears as noise on the sensor rail — the formal justification for separate regulator rails in section 6.

### 2.4 Thévenin's theorem

Any linear two-terminal network is equivalent to one voltage source in series with one resistor:

$$V_{Th} = V_{oc}, \qquad R_{Th} = \frac{V_{oc}}{I_{sc}}$$

- $V_{Th}$ — Thévenin equivalent voltage, volts ($\mathrm{V}$): the open-circuit voltage at the terminals.
- $R_{Th}$ — Thévenin equivalent resistance, ohms ($\Omega$): the resistance looking into the terminals with all independent sources deactivated (voltage sources shorted, current sources opened).
- $V_{oc}$ — open-circuit terminal voltage ($\mathrm{V}$).
- $I_{sc}$ — short-circuit terminal current ($\mathrm{A}$).

**How to use it (numeric):** A sensor node: 3.3 V rail through 10 kΩ, output loaded by 100 kΩ input impedance. Open circuit: $V_{oc} = 3.3$ V (no current, no drop across the 10 kΩ). Short circuit: $I_{sc} = 3.3/10^{4} = 330\ \mathrm{\mu A}$. So $R_{Th} = 3.3/(3.3\times10^{-4}) = 10\ \mathrm{k\Omega}$ — as expected, the series resistor. Now with the real 100 kΩ load: $V_{load} = 3.3\times100/(10+100) = 3.0$ V — a 9 % droop, instantly calculable without re-analyzing the whole divider.

### 2.5 Norton's theorem

The same network is also equivalent to one current source in parallel with one resistor:

$$I_N = I_{sc}, \qquad R_N = R_{Th}$$

- $I_N$ — Norton equivalent current, amperes ($\mathrm{A}$): the short-circuit current.
- $R_N$ — Norton resistance ($\Omega$): numerically equal to $R_{Th}$; the two models are source transformations of each other: $V_{Th} = I_N R_N$.

**How to use it (both):** An FTDI TX pin driving a long UART wire: measure (or read from the datasheet) $V_{oc} = 3.3$ V and $I_{sc} = 20$ mA → $R_{Th} = 3.3/0.020 = 165\ \Omega$. Now any load — a 1 kΩ pull-up, a 50 pF cable capacitance, an ESD diode — can be analyzed without revisiting the chip's internals: just the 3.3 V source plus 165 Ω.

### 2.6 Maximum power transfer

$$P_L = \frac{V_{Th}^{2}\,R_L}{(R_{Th} + R_L)^{2}}, \qquad \text{maximum when } R_L = R_{Th}, \qquad P_{L,\max} = \frac{V_{Th}^{2}}{4 R_{Th}}$$

- $P_L$ — power delivered to the load, watts ($\mathrm{W}$).
- $R_L$ — load resistance, ohms ($\Omega$).
- $P_{L,\max}$ — maximum possible load power ($\mathrm{W}$), achieved at matched load.

For complex impedances the condition generalizes to conjugate matching: $Z_L = Z_{Th}^{*}$ (resistances equal, reactances equal and opposite).

**Why 50 Ω antenna systems care:** RF generators, spectrum analyzers, coaxial cables and antennas are all built to a 50 Ω characteristic impedance — a historical compromise between the air-filled coax voltage-handling optimum (~300 Ω) and minimum-attenuation optimum (~77 Ω) [Maximum power transfer theorem](https://en.wikipedia.org/wiki/Maximum_power_transfer_theorem). At match, a 1 V (rms) open-circuit antenna EMF with 50 Ω source impedance delivers

$$P_{L,\max} = \frac{1^{2}}{4\times 50} = 5\ \mathrm{mW} = 7\ \mathrm{dBm}$$

into a 50 Ω load. Mismatch to 75 Ω (a common TV impedance) gives $P = V_{Th}^2 R_L/(R_{Th}+R_L)^2 = 1\times75/(50+75)^2 = 75/15625 = 4.8$ mW — 4 % below the matched 5 mW. The penalty grows sharply with mismatch; a total mismatch ($R_L \to \infty$ or $0$) delivers zero. In *radar* terms this is why the LD2450's 24 GHz front end and the LD6002's antenna port are matched at the factory — reflected power means half the transmit energy never leaves the board, directly reducing detection range. (Our project uses the radars as complete modules; this theorem explains the vendor's internal design choices, not our wiring.)

**Efficiency caveat:** at matched load the *circuit* is only 50 % efficient (half the power is lost in $R_{Th}$). Power-transfer matching is for weak-signal RF, not for power supplies — a battery is deliberately operated with $R_L \gg R_{Th}$.

**Reflected power and return loss (RF extension):**

$$\Gamma = \frac{Z_L - Z_0}{Z_L + Z_0}, \qquad RL = -20\log_{10}|\Gamma|\ \ \mathrm{dB}, \qquad P_{ref} = |\Gamma|^{2} P_{fwd}$$

- $\Gamma$ — reflection coefficient (dimensionless, complex for reactive loads): fraction of the incident voltage wave reflected at the interface.
- $Z_0$ — reference (line) impedance, 50 Ω for standard RF systems ($\Omega$).
- $RL$ — return loss (dB): positive number, higher = better match.
- $P_{fwd}$, $P_{ref}$ — forward and reflected power ($\mathrm{W}$).

**How to use it:** a 75 Ω antenna on a 50 Ω system: $\Gamma = (75-50)/(75+50) = 0.2$ → $RL = -20\log_{10}(0.2) = 14$ dB (decent), $P_{ref} = 0.04$ → only 4 % of power reflected, 96 % delivered — consistent with the 4 % mismatch loss computed above. Total mismatch (open, $\Gamma = 1$): $RL = 0$ dB, all power reflected — the transmitter sees its own wave back, which is why real transmitters carry foldback protection. Radar front ends quote return loss figures like >10 dB to certify that the antenna actually radiates the chirp.

### 2.7 Node analysis intuition

Choose reference node (ground), assign unknown voltages $v_1 \dots v_n$ to the remaining nodes, write one KCL per unknown node with branch currents expressed as $(v_a - v_b)/R$ (or via conductance $G = 1/R$), and solve the linear system:

$$\mathbf{G}\,\mathbf{v} = \mathbf{i}$$

- $\mathbf{G}$ — $n\times n$ conductance matrix, siemens ($\mathrm{S}$).
- $\mathbf{v}$ — vector of unknown node voltages ($\mathrm{V}$).
- $\mathbf{i}$ — vector of currents injected by independent sources ($\mathrm{A}$).

**How to use it:** A two-rail supply with a shared ground resistor $R_g = 50$ mΩ: the digital rail draws $i_d(t)$ (spiky), the analog/radar rail $i_a(t)$. Solving the two-node system yields $v_{analog} = V_{rail} - (i_d + i_a)R_g$ — the digital spikes appear *directly* on the analog rail. This single equation is the mathematical statement of why the radar needs its own regulator and why ground bounce is a first-order effect, not a curiosity: 0.5 A of switching return × 50 mΩ = 25 mV of noise injected into every measurement.

---

## 3. Energy Storage Elements: Capacitors, Inductors, Transients, Resonance

### 3.1 Capacitor physics

A capacitor stores energy in its electric field. For a parallel-plate idealization:

$$C = \frac{\varepsilon_r\,\varepsilon_0\,A}{d}, \qquad Q = C\,V, \qquad E_C = \frac{1}{2}C V^{2}$$

- $C$ — capacitance, farads ($\mathrm{F}$). Physical meaning: charge stored per volt applied; practically used in $\mathrm{\mu F}$, $\mathrm{nF}$, $\mathrm{pF}$.
- $\varepsilon_r$ — relative permittivity (dielectric constant), dimensionless; vacuum ceramic $\approx 1$, FR-4 $\approx 4.3$, X7R ceramic effective $\approx 2000$–$4000$.
- $\varepsilon_0$ — vacuum permittivity, $\varepsilon_0 = 8.854\times10^{-12}\ \mathrm{F/m}$.
- $A$ — plate overlap area, $\mathrm{m^2}$; $d$ — plate separation, $\mathrm{m}$.
- $Q$ — stored charge, $\mathrm{C}$; $V$ — voltage across the plates, $\mathrm{V}$.
- $E_C$ — stored energy, joules ($\mathrm{J}$).

**How to use it:** A 10 µF decoupling capacitor charged to 3.3 V stores $E = \tfrac12 \times 10^{-5} \times 3.3^{2} = 5.4\times10^{-5}\ \mathrm{J} = 54\ \mathrm{\mu J}$ and holds $Q = CV = 33\ \mathrm{\mu C}$. If the regulator stalls for 100 µs while the radar draws 0.5 A, the capacitor alone can supply $\Delta V = I\,\Delta t/C = 0.5\times10^{-4}/10^{-5} = 5$ V — far more than the 3.3 V rail, so it *can* bridge short gaps; this is exactly why bulk capacitance exists (section 6).

Dielectric insight: inserting a dielectric with $\varepsilon_r$ multiplies $C$ by $\varepsilon_r$ because the dielectric polarizes and partially cancels the field, allowing more charge at the same voltage. It also introduces **dielectric absorption** and a voltage coefficient (X7R loses ~50 % of nominal C at rated voltage) — real capacitor behaviour that bench measurements of ripple will confirm.

### 3.2 Inductor physics (Faraday's law)

$$\mathcal{E} = -N\frac{\mathrm{d}\Phi}{\mathrm{d}t}, \qquad L = \frac{N\,\Phi}{I}, \qquad v_L = L\,\frac{\mathrm{d}i}{\mathrm{d}t}, \qquad E_L = \frac{1}{2}L I^{2}$$

- $\mathcal{E}$ — induced electromotive force, volts ($\mathrm{V}$); the minus sign is Lenz's law (the induced emf opposes the change that produced it).
- $N$ — number of turns (dimensionless); $\Phi$ — magnetic flux through one turn, webers ($\mathrm{Wb}$).
- $L$ — inductance, henries ($\mathrm{H}$): flux linkage per ampere.
- $v_L$ — voltage across the inductor ($\mathrm{V}$); $\mathrm{d}i/\mathrm{d}t$ — rate of change of current ($\mathrm{A/s}$).
- $E_L$ — stored magnetic energy, joules ($\mathrm{J}$).

**Physical meaning:** an inductor stores energy in its magnetic field and *resists changes in current* — the voltage across it is proportional not to the current but to how fast the current is changing.

**How to use it:** A 100 µH inductor carrying 0.2 A stores $E = \tfrac12 \times 10^{-4} \times 0.04 = 2\times10^{-6}\ \mathrm{J} = 2\ \mathrm{\mu J}$. If current must rise by 1 A in 10 µs (a MOSFET turn-on), the inductor demands $v = L\,\mathrm{d}i/\mathrm{d}t = 10^{-4}\times 10^{5} = 10$ V across it — far above the 3.3 V rail. This is the flyback/spike mechanism behind every switching converter's ringing and every diode's necessity (section 5, section 6).

### 3.3 RC transient response — derivation

Series RC circuit, uncharged capacitor, step voltage $V$ applied at $t=0$. KVL gives

$$V = iR + \frac{q}{C}, \qquad i = \frac{\mathrm{d}q}{\mathrm{d}t} \;\Longrightarrow\; R\frac{\mathrm{d}q}{\mathrm{d}t} + \frac{q}{C} = V$$

This is a first-order linear ODE. With $q(0)=0$, the solution is $q(t) = CV\left(1 - e^{-t/RC}\right)$, and since $v_C = q/C$:

$$\boxed{v_C(t) = V\left(1 - e^{-t/\tau}\right)}, \qquad \tau = R\,C$$

- $v_C(t)$ — capacitor voltage at time $t$ ($\mathrm{V}$).
- $V$ — applied step voltage ($\mathrm{V}$).
- $\tau$ — time constant, seconds ($\mathrm{s}$); $\tau = RC$ has units of ohm × farad = second.
- $t$ — time since the step, seconds ($\mathrm{s}$).

The corresponding current: $i(t) = (V/R)\,e^{-t/\tau}$ — exponentially decaying from $V/R$ to zero.

**How to use it:** $R = 10\ \mathrm{k\Omega}$, $C = 100\ \mathrm{nF}$ → $\tau = 10^{4}\times10^{-7} = 10^{-3}\ \mathrm{s} = 1\ \mathrm{ms}$. Charging to a 3.3 V step:
- $t = \tau = 1$ ms: $v_C = 3.3(1 - e^{-1}) = 3.3\times0.632 = 2.09$ V (63.2 % — the defining property of $\tau$).
- $t = 3\tau = 3$ ms: $v_C = 3.3(1 - e^{-3}) = 3.3\times0.950 = 3.14$ V (95 %).
- $t = 5\tau = 5$ ms: $v_C = 3.3\times0.993 = 3.28$ V (99.3 % — conventionally "fully charged").

Discharge from $V$ through $R$: $v_C(t) = V e^{-t/\tau}$ — same $\tau$, decaying instead of rising.

**Rule of thumb:** five time constants to settle; one time constant to 63 %; $\tau\ln 2 = 0.693\tau$ to half.

### 3.4 RL transient response

Series RL circuit, step voltage $V$, initially zero current:

$$i(t) = \frac{V}{R}\left(1 - e^{-t/\tau_L}\right), \qquad \tau_L = \frac{L}{R}$$

- $i(t)$ — inductor current at time $t$ ($\mathrm{A}$).
- $V/R$ — final (steady-state) current, set by resistance alone ($\mathrm{A}$).
- $\tau_L$ — RL time constant, seconds ($\mathrm{s}$); $\tau_L = L/R$ (henry/ohm = second).

**How to use it:** $L = 1\ \mathrm{mH}$, $R = 100\ \Omega$ → $\tau_L = 10^{-3}/10^{2} = 10\ \mathrm{\mu s}$. With $V = 3.3$ V the current reaches 63 % of its final $33$ mA in 10 µs and 99 % in 50 µs. Practical meaning for this project: when the ESP32-C3 GPIO drives an inductive load (a relay coil, a long cable modeled as inductance), the current cannot change instantly — the voltage spikes until the current has ramped, which is why flyback diodes are mandatory and why cable inductance slows edge rates (relevant to UART integrity, section 8).

### 3.5 Phasors and complex impedance

For sinusoidal steady state at angular frequency $\omega = 2\pi f$, a voltage $v(t) = V_m\cos(\omega t + \phi)$ is represented by the phasor $\mathbf{V} = V_m\angle\phi$. Element laws become algebraic:

$$Z_R = R, \qquad Z_C = \frac{1}{j\omega C} = -\frac{j}{\omega C}, \qquad Z_L = j\omega L$$

- $Z$ — complex impedance, ohms ($\Omega$); real part = resistance, imaginary part = reactance.
- $j$ — imaginary unit, $j^2 = -1$ (electrical engineering uses $j$ to avoid clashing with current $i$).
- $\omega$ — angular frequency, radians per second ($\mathrm{rad/s}$), $\omega = 2\pi f$ with $f$ in hertz.
- $R$, $C$, $L$ — resistance ($\Omega$), capacitance ($\mathrm{F}$), inductance ($\mathrm{H}$).

Physical meaning: $Z_C$ decreases with frequency (capacitors pass high frequencies, block DC: $\omega\to0 \Rightarrow |Z_C|\to\infty$); $Z_L$ increases with frequency (inductors block high frequencies, pass DC: $\omega\to0 \Rightarrow |Z_L|\to0$).

**How to use it:** At $f = 1$ MHz ($\omega = 6.28\times10^{6}$ rad/s):
- 100 pF capacitor: $|Z_C| = 1/(6.28\times10^{6}\times10^{-10}) = 15.9\ \mathrm{k\Omega}$ — essentially an open circuit to 1 MHz.
- 10 µH inductor: $|Z_L| = 6.28\times10^{6}\times10^{-5} = 62.8\ \Omega$ — a modest impedance.

Series combination $Z = R + j(\omega L - 1/(\omega C))$; the imaginary parts cancel at resonance (next subsection).

**Combination rules (phasor domain):**

$$\text{Series: } Z_{eq} = \sum_k Z_k, \qquad \text{Parallel: } \frac{1}{Z_{eq}} = \sum_k \frac{1}{Z_k}$$

Same rules as resistors, but with complex arithmetic. **How to use it:** $R = 100\ \Omega$ in series with a 1 µF capacitor at 2 kHz: $Z_C = -j/(2\pi\times2000\times10^{-6}) = -j79.6\ \Omega$; $Z_{eq} = 100 - j79.6\ \Omega$; magnitude $|Z| = \sqrt{100^2 + 79.6^2} = 128\ \Omega$; phase $\phi = \arctan(-79.6/100) = -38.5°$ — current *leads* voltage by 38.5° (capacitive circuit). With a 5 V source: current $= 5/128 = 39$ mA, and only the 100 Ω part dissipates real power: $P = I^2R = 0.039^2\times100 = 152$ mW; the capacitor's 79.6 Ω "reactance" dissipates nothing — it shuttles energy in and out of the field each half cycle (section 3.8).

### 3.6 RLC series resonance

Resonance occurs when $X_L = X_C$, i.e. $\omega_0 L = 1/(\omega_0 C)$:

$$\omega_0 = \frac{1}{\sqrt{LC}}, \qquad f_0 = \frac{1}{2\pi\sqrt{LC}}$$

- $\omega_0$ — resonant angular frequency ($\mathrm{rad/s}$).
- $f_0$ — resonant frequency, hertz ($\mathrm{Hz}$).
- $L$, $C$ — the inductance and capacitance forming the tank ($\mathrm{H}$, $\mathrm{F}$).

At resonance the series impedance is purely resistive and minimal ($Z = R$), so current peaks; in a parallel tank the opposite holds (impedance peaks).

**Quality factor:**

$$Q = \frac{\omega_0 L}{R} = \frac{1}{R}\sqrt{\frac{L}{C}}, \qquad BW = \frac{f_0}{Q}$$

- $Q$ — quality factor, dimensionless: stored energy per cycle divided by dissipated energy per cycle; equivalently, resonance sharpness.
- $BW$ — 3 dB bandwidth, hertz: the width of the resonance between the half-power points.

**How to use it (worked LC example):** Tank with $L = 10\ \mathrm{\mu H}$, $C = 100\ \mathrm{pF}$:

$$f_0 = \frac{1}{2\pi\sqrt{10^{-5}\times10^{-10}}} = \frac{1}{2\pi\times3.16\times10^{-8}} \approx 5.03\ \mathrm{MHz}$$

With series resistance $R = 10\ \Omega$:

$$Q = \frac{2\pi\times5.03\times10^{6}\times10^{-5}}{10} = \frac{316}{10} \approx 31.6, \qquad BW = \frac{5.03\ \mathrm{MHz}}{31.6} \approx 159\ \mathrm{kHz}$$

The tank accepts a 159 kHz-wide band centred at 5.03 MHz; energy oscillates between the electric field of the capacitor and the magnetic field of the inductor 5 million times per second, losing only 1/31.6 of it per radian to heat. Doubling $R$ halves $Q$ and doubles $BW$ — loss broadens the resonance. This is the same mathematics behind every radio's channel selector and behind the LC ripple filters in switching supplies (section 6).

**Damping ratio link (used in section 4):**

$$\zeta = \frac{1}{2Q}$$

- $\zeta$ — damping ratio, dimensionless; $\zeta < 1/\sqrt{2} \approx 0.707$ means an underdamped (peaking) response, $\zeta = 0.707$ is maximally flat (Butterworth), $\zeta > 1$ overdamped.

**How to use it:** $Q = 31.6$ → $\zeta = 0.016$ — a very lightly damped, sharply peaking response: at $f_0$ the series RLC current is $Q$ times the off-resonance value. A $Q = 0.707$ filter (Butterworth) has $\zeta = 0.707$ and no peaking at all.

### 3.7 Parallel (tank) resonance

Parallel RLC driven by an ideal current source: admittances add, $Y = 1/R + j\omega C + 1/(j\omega L)$. At $\omega_0 = 1/\sqrt{LC}$ the susceptances cancel ($j\omega_0 C = -1/(j\omega_0 L)$), so $Y = 1/R$ and the tank impedance peaks:

$$Z_{\parallel}(\omega_0) = R, \qquad Q_{\parallel} = R\sqrt{\frac{C}{L}} = \frac{R}{\omega_0 L} = \omega_0 C R, \qquad BW = \frac{f_0}{Q_{\parallel}}$$

- $Q_{\parallel}$ — quality factor of the parallel tank (dimensionless): now *larger* $R$ means *less* damping (an ideal current source sees only $R$), opposite to the series case where larger $R$ meant more loss.
- All other symbols as in section 3.6.

**How to use it:** $L = 10\ \mathrm{\mu H}$, $C = 100$ pF, $R = 100\ \mathrm{k\Omega}$ (a realistic coil shunt resistance): $f_0 = 5.03$ MHz (same as section 3.6 — resonance frequency depends only on $L,C$), $Q_{\parallel} = 10^{5}\sqrt{10^{-10}/10^{-5}} = 10^{5}\times10^{-2.5} = 10^{5}\times3.16\times10^{-3} = 316$, $BW = 5.03\ \mathrm{MHz}/316 = 15.9$ kHz. The tank presents 100 kΩ at resonance and falls off as a band-pass on either side — the same mathematics as section 3.6 viewed through impedance instead of current. Any LC "tank" on a board (crystal load networks, RF matching, buck output) obeys these three formulas.

### 3.8 Energy density in the fields

The energy of section 3.1–3.2 lives in the *fields*, not "in the component":

$$u_E = \frac{1}{2}\varepsilon E^{2}\ \ \mathrm{(J/m^3)}, \qquad u_B = \frac{B^{2}}{2\mu}\ \ \mathrm{(J/m^3)}$$

- $u_E$, $u_B$ — electric and magnetic energy densities ($\mathrm{J/m^3}$).
- $\varepsilon$ — permittivity ($\mathrm{F/m}$); $E$ — electric field ($\mathrm{V/m}$); $B$ — magnetic flux density ($\mathrm{T}$); $\mu$ — permeability ($\mathrm{H/m}$).

**How to use it:** 0.1 µF charged to 3.3 V stores $E = \tfrac12 CV^2 = 5.45\times10^{-7}$ J (section 3.1). If the dielectric is 1 mm thick between 1 cm² plates: $E = V/d = 3300$ V/m, volume $= 10^{-6}\ \mathrm{m^3}$, $u_E = \tfrac12\times8.854\times10^{-12}\times(3300)^{2} = 4.8\times10^{-5}$ J/m³ × $10^{-6}$ m³ = $4.8\times10^{-11}$ J — far below the terminal formula's answer because most of the 0.1 µF comes from the high-$\varepsilon_r$ ceramic, not this air gap. The lesson: terminal formulas ($\tfrac12CV^2$, $\tfrac12LI^2$) are exact bookkeeping for circuit theory; field densities explain *where* the energy physically resides and why dielectric strength (V/m) limits how compact a capacitor can be.

---

## 4. Filters: RC, LC, Active, Bode, and Anti-Aliasing

### 4.1 RC low-pass transfer function and cutoff

Voltage divider formed by $R$ in series and $C$ to ground, output across $C$:

$$H(j\omega) = \frac{V_{out}}{V_{in}} = \frac{1}{1 + j\omega RC}, \qquad |H(f)| = \frac{1}{\sqrt{1 + (f/f_c)^{2}}}, \qquad \boxed{f_c = \frac{1}{2\pi RC}}$$

- $H(j\omega)$ — complex transfer function, dimensionless: the ratio of output to input phasor at each frequency.
- $f_c$ — cutoff (−3 dB) frequency, hertz ($\mathrm{Hz}$): the frequency at which output power is halved ($|H| = 1/\sqrt{2} = 0.707$).
- $R$, $C$ — the resistor ($\Omega$) and capacitor ($\mathrm{F}$) forming the network.
- $f$ — frequency of the input sinusoid ($\mathrm{Hz}$).

**Phase:** $\angle H = -\arctan(f/f_c)$ — a first-order low-pass lags by 45° at $f_c$, approaching −90° far above it.

**How to use it (design example):** Want $f_c = 1$ kHz. Pick $C = 100$ nF (a standard ceramic value):

$$R = \frac{1}{2\pi f_c C} = \frac{1}{2\pi \times 10^{3}\times10^{-7}} = 1.59\ \mathrm{k\Omega} \;\Rightarrow\; \text{use } 1.6\ \mathrm{k\Omega}\ \text{(E24)}$$

Resulting $f_c = 1/(2\pi\times1.6\times10^{3}\times10^{-7}) = 995$ Hz. At 10 kHz the attenuation is $|H| = 1/\sqrt{1+(10)^2} \approx 0.0995 \approx -20$ dB — exactly one decade of frequency buys one decade of attenuation, the signature of a first-order (−20 dB/decade) roll-off.

### 4.2 RC high-pass

Output taken across $R$ instead of $C$:

$$H(j\omega) = \frac{j\omega RC}{1 + j\omega RC}, \qquad f_c = \frac{1}{2\pi RC}$$

Same cutoff formula; the network passes frequencies above $f_c$ and attenuates below, with $+20$ dB/decade rising slope and a +90° → 0° phase lead.

**How to use it:** DC-blocking (AC-coupling) a sensor signal: with $C = 1\ \mathrm{\mu F}$ and $R = 10\ \mathrm{k\Omega}$, $f_c = 1/(2\pi\times10^{4}\times10^{-6}) = 15.9$ Hz — heart-rate band signals (0.5–3 Hz) would be *heavily* attenuated (at 1 Hz, $|H| \approx 0.06$), so an AC-coupling stage like this would destroy the vitals information. It would be correct for removing a 50 Hz mains hum only if the corner were placed above the signal band — a concrete example of why filter design must start from the signal's bandwidth, not from habit.

### 4.3 Why UART lines and radar outputs don't need RC filters — but ADC inputs do

A UART bit at 115200 baud lasts $T_b = 1/115200 = 8.68\ \mathrm{\mu s}$; its harmonics extend to roughly $0.35/t_r$ with typical edge rise times $t_r \approx 50$–$100$ ns → spectral content to ~4–7 MHz (section 12). An RC low-pass with $f_c$ low enough to "clean" the line would round the bits: to keep the 10 %–90 % distortion negligible you need $f_c \gg 1/(2\pi t_r)$, i.e. tens of MHz — which filters nothing useful, because the line's problem (if any) is EMI pickup, not bandwidth (handled by wire length and shielding, section 10). The radar's *digital* UART output is already a clean two-level signal; the noisy part (the RF/IF chain) never leaves the radar module.

An ADC input, by contrast, is a different story: any signal energy above $f_s/2$ **aliases** into the band of interest (section 7). There, an RC low-pass with $f_c$ at or below $f_s/2$ is mandatory. Design example for a 10 kSPS ADC sampling a 0–4 kHz signal: $f_c = 4$ kHz → $R = 1.6$ kΩ, $C = 25$ nF (use 22 nF → $f_c = 4.5$ kHz). The same two-component circuit, opposite justification.

### 4.4 LC filter (second order)

Series $L$, shunt $C$:

$$f_c = \frac{1}{2\pi\sqrt{LC}}, \qquad |H(f)| \approx \frac{1}{\sqrt{\left[1-(f/f_c)^2\right]^2 + (f/(Q f_c))^{2}}}$$

- $f_c$ — corner frequency ($\mathrm{Hz}$).
- $Q$ — quality factor of the LC section; without damping resistance $Q$ is ideally infinite (lossless), real coils have winding $R$.

**Roll-off:** −40 dB/decade (second order) — twice as steep as RC.

**How to use it:** Switching-supply output filter: $L = 10\ \mathrm{\mu H}$, $C = 22\ \mathrm{\mu F}$ → $f_c = 1/(2\pi\sqrt{10^{-5}\times2.2\times10^{-5}}) = 1/(2\pi\times1.48\times10^{-5}) = 10.7$ kHz. A 500 kHz switching ripple is $(500/10.7)^{2} \approx 2180$ times down in amplitude ≈ −67 dB — a textbook reason bucks use LC rather than RC (section 6).

### 4.5 Active filters

An op-amp plus R and C can realize low-pass, high-pass, band-pass and notch responses without bulky inductors, with gain and buffering. The Sallen–Key low-pass (second order):

$$H(s) = \frac{\omega_0^{2}}{s^{2} + 2\zeta\omega_0 s + \omega_0^{2}}, \qquad \omega_0 = \frac{1}{\sqrt{R_1 R_2 C_1 C_2}}$$

- $s$ — complex frequency variable, $s = \sigma + j\omega$ ($\mathrm{rad/s}$); evaluating on the $j\omega$ axis gives the frequency response.
- $\omega_0$ — natural (corner) angular frequency ($\mathrm{rad/s}$).
- $\zeta$ — damping ratio (section 3.6): $\zeta = 1/\sqrt{2}$ for Butterworth (maximally flat), $\zeta < 1/\sqrt{2}$ for Chebyshev (steeper transition, passband ripple), $\zeta > 1/\sqrt{2}$ for Bessel (flattest group delay).

**How to use it:** Second-order Butterworth at $f_0 = 1$ kHz: $\omega_0 = 6283$ rad/s; choose equal $R$ and derive $C$s: $R = 10$ kΩ, $C = 1/(2\pi\times10^{3}\times10^{4}) = 15.9$ nF (use 15 nF), gain 1.6 for Sallen–Key equal-component. Roll-off −40 dB/decade with no passband peaking. Multiple sections cascade to higher order: $n$ sections → −$20n$ dB/decade.

### 4.6 Filter order and roll-off (general)

$$\text{Asymptotic roll-off} = -20\,n\ \mathrm{dB/decade} = -6\,n\ \mathrm{dB/octave}$$

- $n$ — filter order (number of reactive elements / poles), dimensionless.
- dB/decade — attenuation change per 10× frequency change; dB/octave — per 2× frequency change.

**How to use it:** A 4th-order filter attenuates at −80 dB/decade: one decade above $f_c$ it is 10 000× down. To reject a 100 kHz switching spike from a 1 kHz signal band with a 4th-order filter whose $f_c = 2$ kHz: 100/2 = 50× above $f_c$ → 80·log₁₀(50) ≈ −136 dB. Whether that matters depends on the spur's original amplitude — filter math always pairs with a noise budget.

### 4.7 Bode plots

Magnitude in decibels and phase vs frequency (log scale):

$$|H|_{\mathrm{dB}} = 20\log_{10}|H(j\omega)|, \qquad \angle H(\omega) = \arctan\frac{\Im\{H\}}{\Re\{H\}}$$

- $|H|_{\mathrm{dB}}$ — magnitude response in decibels (dimensionless ratio → dB).
- $\Im$, $\Im$ — imaginary and real parts of the complex transfer function.

**How to use it:** $|H| = 0.707$ → $20\log_{10}(0.707) = -3.01$ dB (the cutoff). $|H| = 10$ → +20 dB (10× voltage gain). $|H| = 1/10$ → −20 dB. For the 1 kHz RC above: at 10 kHz, $|H| = 0.0995$ → $20\log_{10}(0.0995) = -20.0$ dB. Bode's gain-phase theorem also says a minimum-phase first-order roll-off of −20 dB/decade is accompanied by −90° total phase lag — phase margin in control loops (and signal group-delay distortion in filters) follows from the same curve.

### 4.7b Group delay

$$\tau_g(\omega) = -\frac{\mathrm{d}\phi}{\mathrm{d}\omega}$$

- $\tau_g$ — group delay, seconds ($\mathrm{s}$): the time delay experienced by a narrowband packet centred at $\omega$.
- $\phi$ — phase of $H(j\omega)$ (rad); $\omega$ — angular frequency (rad/s).

Constant group delay across a band = all frequency components delayed equally = waveform shape preserved (no dispersion). An RC low-pass has $\tau_g = \tau/(1+(f/f_c)^2)$ — delay *falls* with frequency, so a multi-frequency pulse's components arrive at different times and the pulse smears.

**How to use it:** first-order RC at DC ($f \ll f_c$): $\tau_g \approx RC = \tau$. With $f_c = 1$ kHz ($\tau = 159\ \mathrm{\mu s}$), a 100 Hz signal component is delayed 158 µs, a 900 Hz component only 88 µs — a 70 µs differential delay. For the vitals charts (content < 3 Hz, $f_c \gg 3$ Hz) $\tau_g$ is essentially constant and tiny — filters are chosen so the *displayed* waveform's timing is not distorted; a high-$Q$ or sharp-cutoff filter would instead smear transients and could shift apparent heart-beat timing by clinically misleading amounts.

### 4.8 Q, damping, and peaking

$$\zeta = \frac{1}{2Q}, \qquad \text{peak magnitude of 2nd-order LP} \approx Q \ \text{(for } Q > 1/\sqrt{2}\text{ near } \omega_0)$$

- $\zeta$ — damping ratio (dimensionless); $Q$ — quality factor.

**How to use it:** A filter with $Q = 5$ has $\zeta = 0.1$ and a resonant peak of roughly $Q$-related magnitude $1/(2\zeta) = 5$ (+14 dB) at $\omega_0$ — signals near $f_0$ are *amplified*, and the step response rings at frequency $\omega_0\sqrt{1-\zeta^{2}}$ with decay envelope $e^{-\zeta\omega_0 t}$. For vitals charting, ringing is unacceptable (it invents oscillations in the trace), so display smoothing uses moving averages or critically damped filters (section 9), never high-$Q$ sections.

### 4.9 Anti-aliasing requirement tied to Nyquist

The Nyquist–Shannon theorem (section 7) requires $f_s > 2B$ for band-limited signals of bandwidth $B$. Any content above $f_s/2$ folds back:

$$f_{\text{alias}} = |f - k\,f_s| \quad \text{for the integer } k \text{ minimizing the result}$$

Therefore an ADC's analog front end must low-pass filter to $B \le f_s/2$ before sampling. Practical design: set $f_c \approx 0.4\,f_s$ (a little below Nyquist) with enough order that stopband attenuation at the worst-case interferer meets the dynamic-range budget.

**How to use it:** Sampling at $f_s = 100$ Hz a signal that should contain only 0–40 Hz, but with a 60 Hz interference spike present: Nyquist = 50 Hz, so 60 Hz would alias to $|60 - 100| = 40$ Hz — indistinguishable from a real 40 Hz signal component. A 2nd-order RC with $f_c = 40$ Hz attenuates 60 Hz by $\sqrt{1+(60/40)^{2}}^{-2} \approx 1/3.25$ ≈ −10 dB — marginal. Push $f_c$ to 30 Hz and use a 4th order: attenuation $(\sqrt{1+4})^{-4} = 1/25$ ≈ −28 dB. The alias cannot be removed *after* sampling — filtering must happen in the analog domain (or the oversampled digital domain before decimation, section 9).

### 4.10 Filter design worksheet (anti-alias for a hypothetical front end)

Suppose we instrumented a raw LD6002 IF tap (we do not — section 7.6 — but the exercise is the exam question): signal band 0–5 Hz (vitals), sampling $f_s = 100$ Hz.

1. Nyquist = 50 Hz; target stopband: 50 Hz and above, where chirp/IF leakage and mains harmonics live.
2. Choose corner: $f_c = 0.4 f_s = 40$ Hz (transition band 40–50 Hz).
3. Choose order: mains at 50/60 Hz needs ≥ −40 dB → 2nd order (−40 dB/decade at 10× corner doesn't reach; at 60 Hz = 1.5× corner a 2nd order gives only $\left(\sqrt{1+1.5^2}\right)^{-2} = -10.9$ dB) → cascade two RC stages (with a buffer between, or Sallen–Key) → $-2\times10.9 = -22$ dB at 60 Hz; 3 stages → −33 dB.
4. Component values for $f_c = 40$ Hz: $RC = 1/(2\pi\times40) = 3.98$ ms; $R = 100$ kΩ → $C = 39.8$ nF → 39 nF (E24) or 47 nF giving 33.9 Hz.

**Take-away:** filter order is bought with components, active stages and phase delay; the practical art is specifying *how much attenuation at which interfering frequency* before choosing topology — never the reverse.

---

## 5. Diodes & Transistors at a Useful Level

### 5.1 The p-n junction

A p-n junction forms when p-type (hole-rich) and n-type (electron-rich) silicon meet: carriers diffuse across the junction and recombine, leaving a **depletion region** of fixed ionized dopant atoms with no mobile carriers — a built-in electric field opposing further diffusion. Equilibrium is reached when drift balances diffusion.

**Built-in potential:**

$$V_{bi} = \frac{kT}{q}\,\ln\!\left(\frac{N_A N_D}{n_i^{2}}\right)$$

- $V_{bi}$ — built-in (contact) potential, volts ($\mathrm{V}$); typically 0.6–0.9 V for silicon.
- $k$ — Boltzmann constant, $k = 1.381\times10^{-23}\ \mathrm{J/K}$.
- $T$ — absolute temperature, kelvin ($\mathrm{K}$); $q = e = 1.602\times10^{-19}\ \mathrm{C}$.
- $N_A$, $N_D$ — acceptor and donor doping concentrations ($\mathrm{cm^{-3}}$).
- $n_i$ — intrinsic carrier concentration of silicon, $n_i \approx 1.0\times10^{10}\ \mathrm{cm^{-3}}$ at 300 K.

**How to use it:** $N_A = N_D = 10^{17}\ \mathrm{cm^{-3}}$: $V_{bi} = 0.0259\times\ln(10^{34}/10^{20}) = 0.0259\times\ln(10^{14}) = 0.0259\times32.2 = 0.83$ V — the familiar ~0.8 V contact potential. It is *not* measurable as a terminal voltage (it is internal, cancelled by the meter's own junction), but it sets the forward-bias threshold: the external forward voltage must overcome it before significant current flows.

### 5.2 Diode equation (Shockley)

$$I_D = I_s\left(e^{V_D/(n V_T)} - 1\right), \qquad V_T = \frac{kT}{q} \approx 25.85\ \mathrm{mV\ at\ 300\ K}$$

- $I_D$ — diode current, amperes ($\mathrm{A}$).
- $I_s$ — reverse saturation current, amperes ($\mathrm{A}$); typically $10^{-12}$–$10^{-9}$ A for small-signal silicon diodes.
- $V_D$ — voltage across the diode, forward positive ($\mathrm{V}$).
- $n$ — ideality factor, dimensionless, 1–2 (1 for diffusion-dominated, 2 for recombination-dominated).
- $V_T$ — thermal voltage, volts ($\mathrm{V}$): the natural voltage scale of semiconductor junctions at temperature $T$.

**How to use it:** At $V_D = 0.7$ V, $n = 1$, 300 K: $I_D = I_s(e^{0.7/0.02585} - 1) = I_s(e^{27.1}) = I_s\times6\times10^{11}$. With $I_s = 1$ pA → $I_D = 0.6$ mA. A 60 mV increase to 0.76 V multiplies current by $e^{0.06/0.02585} \approx 10$ — **one decade of current per 60 mV** at room temperature. This exponential is why the "0.7 V forward drop" is a useful approximation: over any practical current range the diode voltage moves only tens of millivolts while current changes orders of magnitude. It is also why two diodes in parallel share current badly (a 10 mV mismatch doubles one diode's current) and why rectifiers are heat-sinked: $P = V_D I_D = 0.7\times1 = 0.7$ W per ampere conducted.

### 5.3 Rectification

- **Half-wave:** one diode passes the positive half-cycle; output frequency = input frequency; PIV (peak inverse voltage) ≥ $V_{peak}$.
- **Full-wave bridge:** four diodes; both half-cycles steered to the load; output ripple frequency = 2× line frequency; PIV ≥ $V_{peak}$; two diode drops in the path.

**How to use it:** 5 V AC-adapter secondary (7.1 V peak) full-wave rectified → 100 Hz ripple (from 50 Hz mains), then a 470 µF filter: ripple $V_{pp} \approx I/(2fC) = 0.5/(100\times4.7\times10^{-4}) = 10.6$ V — far too much, so a regulator is needed (section 6). At 1 kHz switching frequency the same capacitor gives $0.5/(2000\times4.7\times10^{-4}) = 0.53$ V. Rectification + smoothing + regulation is the complete linear-supply chain; the AMS1117 in this project performs the last stage.

### 5.4 Zener regulation

A diode biased into reverse breakdown at a designed voltage $V_Z$ holds an approximately constant voltage over a wide current range:

$$V_{out} = V_Z + I_Z\,r_z, \qquad R_s = \frac{V_{in} - V_Z}{I_Z + I_L}$$

- $V_Z$ — Zener breakdown voltage ($\mathrm{V}$); $I_Z$ — current through the Zener ($\mathrm{A}$).
- $r_z$ — dynamic (incremental) Zener resistance ($\Omega$): the slope of the V–I curve in breakdown.
- $R_s$ — series current-limiting resistor ($\Omega$); $I_L$ — load current ($\mathrm{A}$); $V_{in}$ — unregulated input ($\mathrm{V}$).

**How to use it:** 5 V rail → 3.3 V reference with a 3.3 V Zener, $I_Z = 10$ mA, load 1 mA: $R_s = (5 - 3.3)/0.011 = 155\ \Omega$ (use 150 Ω). Power in $R_s = 1.7^{2}/150 = 19$ mW; Zener power $= 3.3\times0.01 = 33$ mW. Zeners are simple but *inefficient* (the series resistor burns $V_{in}-V_Z$ continuously, just like a linear regulator) and noisy (reverse breakdown has shot noise); for the radar rail the AMS1117's active feedback gives better regulation at similar dissipation (section 6).

### 5.5 BJT as switch and amplifier

$$I_C = \beta\,I_B, \qquad V_{CE,sat} \approx 0.1\text{–}0.2\ \mathrm{V}, \qquad g_m = \frac{I_C}{V_T}$$

- $I_C$, $I_B$ — collector and base currents ($\mathrm{A}$).
- $\beta$ — current gain (dimensionless), typically 50–300 for small-signal BJTs.
- $V_{CE,sat}$ — collector-emitter saturation voltage ($\mathrm{V}$): the "on" drop when fully switched.
- $g_m$ — transconductance ($\mathrm{S}$ = A/V): how much collector current changes per volt of base-emitter drive.

**How to use it:** Switch a 100 mA LED load with $\beta = 100$: $I_B = 100\ \mathrm{mA}/100 = 1$ mA base drive; force $\beta_{forced} = 10$ for reliable saturation → $I_B = 10$ mA from a 3.3 V GPIO through $R_B = (3.3 - 0.7)/0.01 = 260\ \Omega$ (use 240 Ω). Dissipation in the saturated switch: $P \approx V_{CE,sat} I_C = 0.15\times0.1 = 15$ mW — cool. In the linear (active) region the same device would burn $V_{CE}I_C$ = e.g. 2 V × 0.1 A = 0.2 W — 13× hotter. Hence: switches spend their lives saturated or cut off, never in the middle, unless amplifying.

### 5.6 MOSFET as switch

$$I_D = 0 \ \ (V_{GS} < V_{th}), \qquad I_D \approx \frac{1}{2}\mu_n C_{ox}\frac{W}{L}(V_{GS}-V_{th})^{2} \ \ (V_{GS} > V_{th},\ \text{saturation})$$

In deep triode (ohmic) region a fully enhanced MOSFET behaves as a resistance $R_{DS(on)}$:

$$V_{DS} = I_D\,R_{DS(on)}, \qquad P_{cond} = I_D^{2}\,R_{DS(on)}$$

- $V_{GS}$, $V_{th}$ — gate-source voltage and threshold voltage ($\mathrm{V}$); typical logic-level $V_{th} = 1$–$2$ V, fully enhanced at $V_{GS} = 4.5$–$10$ V.
- $\mu_n$ — electron mobility ($\mathrm{m^2/V\cdot s}$); $C_{ox}$ — gate oxide capacitance per area ($\mathrm{F/m^2}$); $W/L$ — channel width/length ratio (dimensionless).
- $R_{DS(on)}$ — on-resistance ($\Omega$); modern power MOSFETs: 1–100 mΩ.

**How to use it:** A MOSFET with $R_{DS(on)} = 20$ mΩ switching 2 A: $P_{cond} = 4\times0.02 = 80$ mW, $V_{drop} = 40$ mV. Compare a BJT at $V_{CE,sat} = 0.2$ V: $P = 0.4$ W — five times worse. This is why power stages (buck converters, motor drivers) use MOSFETs, and why CMOS logic (the ESP32's own gates) has essentially zero static conduction: in the off state the channel is an open circuit, in the on state $R_{DS(on)}$ is small but no current flows *through the gate* (MOS gate oxide is an insulator — see next subsection).

### 5.7 Why ESP32 uses CMOS: charge and gate oxide

A CMOS inverter = PMOS pull-up + NMOS pull-down. The gate is a capacitor: oxide separates gate metal from channel. Steady state:

- Input high → NMOS on, PMOS off → output low; **no DC path** from $V_{DD}$ to ground.
- Input low → PMOS on, NMOS off → output high; again no DC path.

**Static power ≈ 0** (only subthreshold + gate-oxide leakage, typically µW–mW for a whole MCU at rest). Power is spent only while *switching*, charging and discharging load capacitances:

$$\boxed{P_{dyn} = \alpha\,C_L\,V_{DD}^{2}\,f}$$

- $P_{dyn}$ — dynamic switching power, watts ($\mathrm{W}$).
- $\alpha$ — activity factor (dimensionless, 0–1): fraction of clock cycles a node actually toggles; typical 0.1–0.5 for clocked logic, 1 for a free-running output.
- $C_L$ — total load capacitance being charged/discharged, farads ($\mathrm{F}$): gate oxide capacitance of the next stage + wiring parasitics; a typical MCU GPIO pin: 5–15 pF.
- $V_{DD}$ — supply voltage, volts ($\mathrm{V}$).
- $f$ — switching frequency, hertz ($\mathrm{Hz}$).

**How to use it (worked, realistic pin):** One GPIO driving $C_L = 10$ pF at $f = 100$ MHz, $V_{DD} = 3.3$ V, $\alpha = 1$:

$$P = 1 \times 10\times10^{-12} \times (3.3)^{2} \times 100\times10^{6} = 10^{-11}\times10.89\times10^{8} = 10.9\ \mathrm{mW}$$

Energy per full cycle (charge + discharge) $= C_L V^2 = 10.9$ pJ. Halving the supply to 1.65 V cuts this to 2.7 mW — the $V^2$ term is why dynamic voltage scaling saves power. At $\alpha = 0.1$ (more realistic for a data bus) the same pin averages 1.1 mW. ESP32-C3's WiFi radio, not its GPIOs, dominates active power (hundreds of mW), but the *principle* — power ∝ capacitance × voltage² × frequency — is the same everywhere in the chip, and it is why the firmware's choice to keep the CPU in light sleep between radar frames reduces both heat and supply noise.

### 5.8 Logic levels and pull-ups

CMOS input thresholds (ESP32-class, 3.3 V supply, per [ESP32-WROOM datasheet](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf)):

$$V_{IH} \ge 0.75\,V_{DD} \ (=2.48\ \mathrm{V}), \qquad V_{IL} \le 0.25\,V_{DD} \ (=0.83\ \mathrm{V}), \qquad V_{OH} \ge 0.8\,V_{DD}, \qquad V_{OL} \le 0.1\,V_{DD}$$

- $V_{IH}$/$V_{IL}$ — minimum high / maximum low input voltage ($\mathrm{V}$): anything above $V_{IH}$ is a logic 1, below $V_{IL}$ a logic 0; the gap between $V_{IL}$ and $V_{IH}$ is the **noise margin** (here ~1.65 V).
- $V_{OH}$/$V_{OL}$ — guaranteed output high/low levels ($\mathrm{V}$).

**Open-drain and pull-ups:** some buses (I²C, one-wire, interrupt lines) let devices only *pull low*; an external resistor returns the line high:

$$R_{P(\min)} = \frac{V_{CC} - V_{OL(\max)}}{I_{OL}}, \qquad t_r \approx 0.8473\,R_P C_b$$

- $R_P$ — pull-up resistance ($\Omega$); $V_{OL(\max)}$ — max low output voltage ($\mathrm{V}$); $I_{OL}$ — sink current the device must absorb at $V_{OL}$ ($\mathrm{A}$).
- $t_r$ — bus rise time from $V_{IL}$ to $V_{IH}$ ($\mathrm{s}$); $C_b$ — bus capacitance ($\mathrm{F}$).

**How to use it:** $V_{CC} = 3.3$ V, $V_{OL} = 0.4$ V, $I_{OL} = 3$ mA → $R_{P(\min)} = (3.3-0.4)/0.003 = 967\ \Omega$. Upper bound from rise time: I²C fast-mode requires $t_r < 300$ ns with $C_b = 100$ pF → $R_P < 300\ \mathrm{ns}/(0.8473\times100\ \mathrm{pF}) = 3.5\ \mathrm{k\Omega}$. Standard value 4.7 kΩ sits between the two bounds at 100 pF (giving $t_r = 0.8473\times4700\times10^{-10} = 398$ ns — fine for standard-mode 100 kHz, marginal for 400 kHz). Too small a pull-up wastes current ($3.3/1000 = 3.3$ mA per line, continuously); too large makes edges slow and the bus vulnerable to capacitive load. This trade-off (DC current vs RC speed) is the same one that limits any open-collector bus, and the reason I²C is short-range while UART (push-pull drivers, no pull-ups needed) runs happily on the FTDI leads in this project.

**Internal vs external pull-ups on ESP32-C3:** the C3's GPIOs offer weak internal pull-ups of $R_{PU} \approx 45\ \mathrm{k\Omega}$ ([ESP32 datasheet](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf)). **How to use it:** a 45 kΩ pull-up against 100 pF of line capacitance gives $\tau = 45\times10^{3}\times10^{-10} = 4.5\ \mathrm{\mu s}$ rise — comparable to a full UART bit period at 115200 (8.68 µs) and far too slow for any fast bus; the internal pull-up is fine for a slow button or BOOT-strapping level (section 8.6's GPIO9), never for a data bus. This is the quantitative content of the folk rule *"internal pull-ups are for strapping, external resistors are for buses."*

**Logic-level translation between 5 V and 3.3 V worlds:** if a 5 V peripheral's $V_{OH} = 5$ V drives a 3.3 V input rated $V_{IH,max} = V_{DD}+0.3 = 3.6$ V, the input's ESD diodes clamp and draw current $I = (5 - 3.6)/R_{series}$; with $R_{series} = 1\ \mathrm{k\Omega}$: 1.4 mA — tolerable but wasteful and noisy; proper fix is a level shifter or divider $R_1/R_2$ with $V_{out} = V_{in}R_2/(R_1+R_2)$: choose $R_1 = 2\ \mathrm{k\Omega}$, $R_2 = 3.3\ \mathrm{k\Omega}$ → 5 V maps to 3.13 V, safe for the 3.3 V input. The bench rule that avoids all of this: keep every UART in this project at 3.3 V logic (FTDI's VCCIO and the C3 are both 3.3 V) — voltage domains are a system-level choice made once, not a per-connection gamble.

---

## 6. Power Electronics for This Project

### 6.1 Linear regulator principle: pass element as a variable resistor

A linear regulator (LDO = low-dropout regulator) is a **controlled variable resistor** in series with the load. An error amplifier compares the output against a bandgap reference and drives the pass transistor's gate/base so that:

$$V_{out} = V_{ref}\left(1 + \frac{R_1}{R_2}\right) \quad \text{(adjustable version)}, \qquad V_{out} = V_{ref} \quad \text{(fixed version)}$$

- $V_{out}$ — regulated output voltage ($\mathrm{V}$); $V_{ref}$ — internal reference ($\mathrm{V}$), typically 1.25 V for 1117-class parts.
- $R_1$, $R_2$ — feedback divider resistors ($\Omega$).

Whatever voltage the pass element must drop, it dissipates as heat. There is no switching, no inductor, no ripple — just thermodynamics.

**Dropout voltage:** the minimum input–output difference at which regulation is maintained:

$$V_{dropout} = V_{in} - V_{out}\big|_{\min}, \qquad \text{AMS1117: } V_{dropout} \approx 1.2\ \mathrm{V\ at\ } 1\ \mathrm{A}$$

([UMW AMS1117 datasheet](https://www.umw-ic.com/static/pdf/97f48ff83d3c89a0ab54538a9382e2eb.pdf): "typical voltage dropout is only 1.2 V at 1A", $V_{dropout} = V_{BE} + V_{SAT}$ — the NPN+PNP pass stack's own junction drops.)

**How to use it:** 3.3 V output needs $V_{in} \ge 3.3 + 1.2 = 4.5$ V at full 1 A load. A 5 V USB/wall supply gives 1.7 V of headroom — adequate. A 3.7 V lithium cell cannot feed a 3.3 V AMS1117 at high current (3.7 − 3.3 = 0.4 V < 1.2 V dropout) — it would fall out of regulation as the battery sags. Choosing a regulator = checking dropout against the worst-case input.

### 6.2 Efficiency of a linear regulator

$$\boxed{\eta_{linear} = \frac{V_{out}}{V_{in}}} \qquad (\text{ignoring quiescent current } I_q)$$

- $\eta$ — efficiency (dimensionless, often %): output power divided by input power.
- $V_{in}$, $V_{out}$ — input and output voltages ($\mathrm{V}$).

Because $P_{out} = V_{out} I$ and $P_{in} = V_{in} I$ (same current flows through the pass element), the ratio is just the voltage ratio. Current cancels — efficiency of a linear regulator depends *only* on the voltage drop, not the load.

**How to use it:** 5 V → 3.3 V: $\eta = 3.3/5 = 66\%$ — 34 % of the input power is destroyed as heat regardless of load current. 12 V → 3.3 V: $\eta = 27.5\%$ — mostly a heater. This is the fundamental limitation that makes bucks attractive for large drops (section 6.6).

### 6.3 Power dissipated in a linear regulator

$$\boxed{P_{diss} = (V_{in} - V_{out})\,I_{out} + V_{in}\,I_q}$$

- $P_{diss}$ — power converted to heat in the regulator ($\mathrm{W}$).
- $I_{out}$ — load current ($\mathrm{A}$); $I_q$ — quiescent current drawn by the control circuitry ($\mathrm{A}$), ~5–10 mA for AMS1117 (usually negligible next to the load term).

**How to use it (the exam-style calculation):** AMS1117-3.3, $V_{in} = 5$ V, $I_{out} = 500$ mA:

$$P_{diss} = (5 - 3.3)\times0.5 = 1.7 \times 0.5 = 0.85\ \mathrm{W}$$

At 1 A: $P = 1.7$ W. Temperature rise with SOT-223 thermal resistance $\theta_{JA} \approx 75$ °C/W (with modest copper pour):

$$\Delta T = P_{diss}\,\theta_{JA} = 0.85 \times 75 \approx 64\ ^\circ\mathrm{C}$$

In a 25 °C room the junction sits near 89 °C — uncomfortably hot, close to the 125 °C thermal-shutdown limit at higher currents or ambient. **This is why heatsinking/copper area and rail choice matter**: the same chip at 100 mA dissipates 0.17 W → ΔT 13 °C → mild. Efficiency, dissipation, and thermal resistance must be checked together: $T_J = T_A + (V_{in}-V_{out})I\,\theta_{JA} < T_{J,\max}$.

### 6.4 Why the radar got its own ≥1 A AMS1117 rail

Three engineering reasons, all traceable to the equations above:

1. **Current budget.** The LD6002 module can draw bursts approaching 0.5–1 A during RF transmission cycles. A typical ESP32 devkit's onboard 3.3 V regulator is often rated 500 mA *total* for WiFi + MCU + peripherals; adding the radar risks exceeding it → brownout (section 6.7) or thermal shutdown of the devkit regulator — with the symptom of mysterious resets.
2. **Noise coupling into measurements.** Radar signal processing is a millivolt-scale problem (the vital signs are extracted from tiny phase changes in the reflected chirp). Any shared supply impedance $R_{shared}$ converts the digital return currents into voltage noise directly on the radar's supply: $V_{noise} = I_{spikes} R_{shared}$. With $I_{spikes} = 200$ mA and $R_{shared} = 100$ mΩ (breadboard + long wires), 20 mV of supply ripple sits on a rail whose noise budget for the internal ADC reference is far tighter. A dedicated AMS1117 with its own capacitor bank and short wiring isolates the radar's ground current path from the rest of the system.
3. **Headroom.** The dedicated rail (wall charger 5 V → AMS1117 → 3.3 V) delivers $I_{out}$ up to 1 A with $V_{in}-V_{out} = 1.7$ V > dropout, at $\eta = 66\%$ and $P_{diss} \le 1.7$ W — hot but manageable with copper pour, versus a shared rail that would be both current-starved and noise-coupled. The bench rule recorded in AGENTS.md — *"Radar on its own AMS1117 rail with ≥1 A; never power the radar from a devkit 3V3"* — is this calculation in one sentence.

### 6.5 Decoupling capacitors: bulk + 0.1 µF ceramic

Every IC's supply pin needs local charge storage. The canonical combination:

- **Bulk capacitor** (10–100 µF, electrolytic or tantalum/ceramic): reservoir for millisecond-scale and high-current demands; low-frequency impedance.
- **Local ceramic** (0.1 µF = 100 nF, sometimes + 1 µF): fast charge for nanosecond-scale digital switching edges; placed *directly at the power pin*.

**Why placed at the power pin — the inductance argument:** a PCB trace has inductance ~1 nH/mm. The impedance of the path from capacitor to pin:

$$Z_{path} = 2\pi f L_{path}$$

- $Z_{path}$ — inductive impedance of the connecting trace/via ($\Omega$).
- $L_{path}$ — path inductance ($\mathrm{H}$); $f$ — frequency of the current transient ($\mathrm{Hz}$).

**How to use it:** 10 mm of trace ≈ 10 nH. A digital load demanding a 100 mA edge in 10 ns corresponds to frequency content around $f \approx 0.35/t_r = 35$ MHz. Path impedance at 35 MHz: $Z = 2\pi\times3.5\times10^{7}\times10^{-8} = 2.2\ \Omega$. Voltage droop at the pin: $V = I Z = 0.1\times2.2 = 220$ mV — a 6.7 % collapse of a 3.3 V rail from *one* pin edge if the capacitor is 10 mm away. Move the cap to 1 mm (1 nH): $Z = 0.22\ \Omega$, droop 22 mV. Placement, not value, dominates high-frequency performance — which is the exam answer to *"why is 0.1 µF placed near the power pin?"*

**Capacitor impedance vs frequency (real capacitor with ESR and ESL):**

$$Z_C(f) = \mathrm{ESR} + j\left(2\pi f L_{ESL} - \frac{1}{2\pi f C}\right), \qquad f_{SRF} = \frac{1}{2\pi\sqrt{L_{ESL} C}}$$

- ESR — equivalent series resistance ($\Omega$) — dielectric and electrode losses.
- ESL — equivalent series inductance ($\mathrm{H}$) — package/lead inductance (~0.5–2 nH for 0402/0603 ceramics, 5–15 nH for electrolytics).
- $f_{SRF}$ — self-resonant frequency ($\mathrm{Hz}$): below it the part is capacitive ($|Z|$ falls with $f$); above it, inductive ($|Z|$ rises with $f$) — the capacitor stops working as a capacitor.

**How to use it:** 0.1 µF 0603 with $L_{ESL} = 1$ nH: $f_{SRF} = 1/(2\pi\sqrt{10^{-9}\times10^{-7}}) = 1/(2\pi\times10^{-8}) = 15.9$ MHz. At 1 MHz: $|Z_C| = 1/(2\pi\times10^{6}\times10^{-7}) = 1/0.628 = 1.59\ \Omega$; at 10 MHz: 0.159 Ω — until ESL takes over at 15.9 MHz, after which impedance rises (at 100 MHz: $2\pi\times10^{8}\times10^{-9} = 0.63\ \Omega$). A 10 µF bulk cap with $L_{ESL} = 5$ nH has $f_{SRF} = 1/(2\pi\sqrt{5\times10^{-9}\times10^{-5}}) = 1/(2\pi\times7.07\times10^{-7}) = 225$ kHz — great below 200 kHz, useless at 10 MHz. **Complementary pairs work because their usable bands are complementary**: bulk handles 1 kHz–200 kHz, 0.1 µF handles 200 kHz–15 MHz; above that only pin-package capacitance and planes remain. Ferrite beads bridge the upper decades (impedance ≈ 600 Ω @ 100 MHz typical).

**Rule of thumb recap:** ≥10 µF bulk per power entry + 0.1 µF ceramic per IC power pin (plus 1 µF for fast digital cores), all with short, wide, via-stitched paths — exactly the topology on the radar rail and the C3 board.

**AMS1117 output-capacitor stability (why the datasheet says 10–22 µF tantalum):** the regulator's feedback loop uses the output capacitor as part of its compensation; the loop's phase margin depends on the capacitor's impedance *at the loop crossover* (tens of kHz for AMS1117). Tantalum has moderate, temperature-stable ESR (~0.1–1 Ω) that provides a zero in the loop transfer function; a zero-ESR ceramic can make the loop underdamped and oscillate. ([EVVO/UMW AMS1117 datasheets](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6440/AMS1117-3.3.pdf): "requires an output capacitor for device stability… 22 µF tantalum covers all cases"; minimum 10 µF.) **How to use it:** on the radar rail, fit the specified 10–22 µF tantalum (or a ceramic with a small series resistance) at the regulator output, plus the ceramics at the *load* — regulator stability and load decoupling are two different jobs for two different capacitor banks.

**Placement rule, quantified:** target loop inductance for a decoupling capacitor is minimized by same-side placement and short vias; TI's layout guidance puts the cap within ~500 mil (12.7 mm) of the power pin and shows ~18 % loop-inductance reduction for 300 mil closer placement ([TI DRA7xx layout notes](https://www.ti.com/document-viewer/DRA782/datasheet/step-4-frequency-analysis-swps040-po0001)). Combined with the 10 mm-vs-1 mm droop example above: **every millimetre between the ceramic and the pin is nanohenries you pay for at every edge.**

### 6.6 LDO vs buck converter

**Buck (step-down switching regulator):** a switch chops $V_{in}$ into pulses, an LC filter smooths them:

$$D = \frac{V_{out}}{V_{in}} \ \text{(ideal, continuous conduction)}, \qquad \eta_{buck} \approx 85\text{–}95\%$$

- $D$ — duty cycle (dimensionless, 0–1): fraction of each switching period the high-side switch is on.

Output ripple:

$$\Delta V_{out} \approx \frac{\Delta I_L}{8 f_s C_{out}} + \Delta I_L\cdot \mathrm{ESR}, \qquad \Delta I_L = \frac{V_{out}(1-D)}{L f_s}$$

- $\Delta I_L$ — inductor ripple current, peak-to-peak ($\mathrm{A}$).
- $f_s$ — switching frequency ($\mathrm{Hz}$), typically 0.5–2 MHz for modern bucks.
- $C_{out}$ — output capacitance ($\mathrm{F}$); ESR — its equivalent series resistance ($\Omega$).

**How to use it:** 5 V → 3.3 V at 500 mA, $f_s = 500$ kHz, $L = 10\ \mathrm{\mu H}$, $C_{out} = 22\ \mathrm{\mu F}$, ESR = 5 mΩ:
- $D = 3.3/5 = 0.66$
- $\Delta I_L = 3.3\times(1-0.66)/(10^{-5}\times5\times10^{5}) = 1.122/5 = 0.22$ A
- Capacitive ripple: $0.22/(8\times5\times10^{5}\times2.2\times10^{-5}) = 0.22/88 = 2.5$ mV
- ESR ripple: $0.22\times0.005 = 1.1$ mV → total ≈ 3.6 mV

At 90 % efficiency the same 5 V→3.3 V, 500 mA conversion dissipates $P = V_{out}I(1/\eta - 1) = 1.65\times(1.111-1) = 0.18$ W — **5× less heat than the linear regulator's 0.85 W**. That is the trade:

| | Linear (AMS1117) | Buck |
|---|---|---|
| Efficiency | $V_{out}/V_{in}$ = 66 % | 85–95 % |
| Heat at 500 mA, 5→3.3 V | 0.85 W | 0.18 W |
| Output noise | essentially none (no switching) | mV-level ripple at $f_s$ and harmonics |
| Complexity/cost | 1 cap + 1 cap | inductor + diode/ sync FET + compensation |
| EMI | none | radiated/conducted switching noise |

**Why this project uses AMS1117 for the radar anyway:** the radar's own supply rejection and internal ADC tolerate a quiet linear rail far better than a chirping buck; the 0.85 W is acceptable with copper pour; and simplicity wins on a bench rig. bucks would be chosen if the input were 12 V or the current several amps.

### 6.7 Power integrity, brownout, inrush

**Brownout:** MCUs reset when $V_{DD}$ sags below a threshold. ESP32-class brownout detectors trip around 2.4–2.7 V (configurable). Symptom: resets that correlate with WiFi TX or radar bursts — the supply droops under a step load because regulator loop bandwidth (tens of kHz for AMS1117) cannot react to a 100 ns edge; only the decoupling caps hold the rail up (section 6.5). Diagnosis: scope the rail at the IC pin (not the regulator output!) during the burst.

**Inrush:** charging an empty bulk capacitor at power-on looks like a short:

$$I_{inrush} = \frac{V_{in}}{R_{path}}, \qquad E_{charge} = \frac{1}{2}C V^{2}$$

**How to use it:** 100 µF discharged, connected to 5 V through 0.2 Ω of connector/wire resistance: initial current $= 5/0.2 = 25$ A (limited only by path resistance and supply foldback) decaying with $\tau = RC = 0.2\times100\ \mathrm{\mu s} = 20\ \mathrm{\mu s}$. Total energy dumped: $\tfrac12\times10^{-4}\times25 = 1.25$ mJ — small, but 25 A through a USB connector's contact resistance can weld or oxidize contacts over many cycles, and it can trip the host port's current limit. Soft-start circuits, NTC thermistors, or staggered rail startup exist precisely for this.

**Power-distribution integrity chain (summary):** wall/USB source → bulk cap at entry → regulator with input/output caps → distributed plane → 0.1 µF at each pin → die/pin capacitance. Impedance of the PDN must stay below a target $Z_{target} = \Delta V_{allowed}/I_{transient}$ across the frequency range of interest. **How to use it:** allowing 100 mV droop for a 1 A transient → $Z_{target} = 0.1\ \Omega$ from DC to ~100 MHz; a single 0.1 µF at 15 MHz has 0.1 Ω only near its SRF, so multiple values in parallel (10 µF + 1 µF + 0.1 µF + planes) flatten the impedance curve — the "impedance vs frequency" view of decoupling.

**Mid-frequency impedance valley (the classic decoupling pitfall):** between the bulk cap's SRF (~100 kHz–1 MHz) and the 0.1 µF's SRF (~15 MHz), *both* capacitors may already be inductive or too small to hold the target — the PDN impedance peaks there. **How to use it:** 10 µF at 1 MHz: $|Z_C| = 1/(2\pi\times10^{6}\times10^{-5}) = 16\ \mathrm{m\Omega}$ ✓; but at 5 MHz with $L_{ESL} = 5$ nH: $|Z_L| = 2\pi\times5\times10^{6}\times5\times10^{-9} = 157\ \mathrm{m\Omega}$ ✗ — the bulk cap is now a 157 mΩ *inductor*. The 0.1 µF at 5 MHz: $|Z_C| = 32\ \mathrm{m\Omega}$ ✓ saves the day. Add a 1 µF (SRF ~5 MHz for 2 nH ESL) and the valley fills. This is why vendor reference designs list *three* values per rail — it is impedance-curve engineering (section 6.8's PSRR view is the regulator-side half of the same problem).

### 6.8 Power-supply rejection ratio (PSRR) and why ripple matters to the radar

$$\mathrm{PSRR} = 20\log_{10}\frac{\Delta V_{in}(f)}{\Delta V_{out}(f)}\ \ \mathrm{dB}$$

- PSRR — power-supply rejection ratio at frequency $f$ (dB): how much of the input ripple is attenuated before reaching the output.
- $\Delta V_{in}(f)$, $\Delta V_{out}(f)$ — input and output ripple amplitudes at frequency $f$ ($\mathrm{V}$).

Key property: PSRR *falls with frequency* — the error amplifier's loop gain (which does the rejecting) rolls off, and beyond the loop bandwidth the output capacitor alone filters (section 6.5). A typical LDO: 60–80 dB at 100 Hz, ~40 dB at 10 kHz, ~10 dB at 1 MHz, ≈0 dB beyond its loop crossover (tens of kHz for AMS1117).

**How to use it:** a buck upstream with 50 mV of ripple at 500 kHz feeding an LDO with PSRR ≈ 5 dB at 500 kHz: output ripple $= 50\ \mathrm{mV}/10^{5/20} = 50/1.78 = 28$ mV — the LDO barely helps at switching frequency! Only input/output capacitors (section 6.5) attenuate the 500 kHz component. This is exactly why the radar's rail choice matters: if its supply carried a buck's ripple, the internal ADC reference would see millivolts of 500 kHz noise that no LDO loop can remove — hence a quiet linear chain from a wall charger (section 6.4), and why bench power supplies are specified by ripple, not just by volts and amps.

### 6.9 System power budget (the whole bench)

$$P_{total} = \sum_i V_i I_i, \qquad I_{5V} = \sum_{\text{on 5 V}} I_i, \qquad \eta_{chain} = \frac{P_{useful}}{P_{drawn\ from\ wall}}$$

**How to use it (this project's bench):** wall charger 5 V:
- LD6002 radar via its AMS1117: up to 0.5–1 A bursts → budget 1 A (the "≥1 A rail" rule, section 6.4);
- ESP32-C3 node (USB CDC): active ~80–250 mA depending on WiFi (our firmware keeps WiFi off by default → ~80 mA);
- FTDI FT232RL + indicator LEDs: ~50 mA;
- Total worst case ≈ 1.33 A at 5 V = 6.7 W drawn; useful power delivered to electronics ≈ 3.3 V × (0.5 A + 0.08 A) ≈ 1.9 W plus FTDI's own 5 V draw — chain efficiency from wall to silicon ≈ 30–40 % because linear regulators burn the differences (section 6.2). A "5 V 2 A" wall wart covers it with margin; a 500 mA one would brown out during a radar burst — the arithmetic behind the hardware shopping list.

---

## 7. ADC Theory

### 7.1 Sampling theorem (Nyquist–Shannon) and a derivation sketch

**Theorem:** a continuous signal $x(t)$ band-limited to bandwidth $B$ hertz can be reconstructed exactly from samples taken at rate

$$\boxed{f_s > 2B}$$

- $f_s$ — sampling frequency ($\mathrm{Hz}$); $B$ — highest frequency component in the signal ($\mathrm{Hz}$); $2B$ — the **Nyquist rate**.

**Derivation sketch:** sampling multiplies by an impulse train $s(t) = \sum_n \delta(t - nT_s)$, $T_s = 1/f_s$. Multiplication in time = convolution in frequency: the sampled spectrum $\hat{X}_s(f) = \frac{1}{T_s}\sum_k X(f - kf_s)$ — the original spectrum $X(f)$ (nonzero only for $|f| \le B$) repeated at every multiple of $f_s$. If $f_s > 2B$, the replicas do **not overlap**: a low-pass filter at $B$ recovers $X(f)$ intact, hence $x(t)$ exactly. If $f_s \le 2B$, adjacent replicas collide — **aliasing** — and the overlapping tails add irreversibly; no digital processing can separate them afterward.

**Exact reconstruction (sinc interpolation):**

$$x(t) = \sum_{n=-\infty}^{\infty} x(nT_s)\,\operatorname{sinc}\!\left(\frac{t - nT_s}{T_s}\right), \qquad \operatorname{sinc}(u) = \frac{\sin(\pi u)}{\pi u}$$

- $x(nT_s)$ — sample values ($\mathrm{V}$, or whatever the signal's unit is); $T_s$ — sample period ($\mathrm{s}$).
- $\operatorname{sinc}$ — normalized sinc: each sample contributes a sinc-shaped interpolation kernel centred at its time stamp; the sum reconstructs the band-limited waveform exactly between samples.

**How to use it (intuition):** sample a 1 kHz sine at $f_s = 8$ kHz: 8 samples per cycle; the sinc sum of those 8 numbers per period reproduces the sine perfectly — including the value *between* samples, which was never measured. Every DAC (audio, radar chirp generators) and every chart renderer that "connects the dots with a smooth curve" is implicitly running a truncated version of this sum. The truncation (finite window) is exactly why real renderers show slight ripple — the same phenomenon as filter sidelobes (section 9.4).

**Aliasing demo with numbers:** $f_s = 100$ Hz. A 70 Hz input appears at $|70 - 100| = 30$ Hz in the output — a *different* signal than what was applied. A 90 Hz input → 10 Hz. A 130 Hz input → 30 Hz (same alias as 70 Hz: frequencies $f$ and $kf_s \pm f$ are indistinguishable). The mapping $f \mapsto |f - kf_s|$ is many-to-one: information above $f_s/2$ is folded, not lost quietly but *misrepresented as valid low-frequency content*.

**Aliasing table (worked, $f_s = 1$ kHz):**

| Input $f$ | Aliased $f_{out} = |f - k f_s|$ | Comment |
|---|---|---|
| 200 Hz | 200 Hz | below Nyquist (500 Hz) — correct |
| 490 Hz | 490 Hz | just under Nyquist — correct |
| 510 Hz | 490 Hz | folds down — **indistinguishable from 490 Hz** |
| 800 Hz | 200 Hz | folds onto the 200 Hz tone |
| 1200 Hz | 200 Hz | second Nyquist zone maps to same 200 Hz |
| 1990 Hz | 10 Hz | near-$f_s$ tone masquerades as DC-adjacent 10 Hz |

Any of the last four rows produces a 200 Hz (or 10 Hz) output *no digital filter can attribute to its true source* — the corruption is already in the samples. Anti-alias filtering (section 4.9) must reject rows 2–5 before the ADC.

**Effective noise bandwidth of an RC filter:** white noise of density $N_0$ ($\mathrm{W/Hz}$) passed through an RC low-pass has total output power $N_0 \times B_{ENBW}$ with

$$B_{ENBW} = \int_0^{\infty} |H(f)|^{2}\,\mathrm{d}f = \frac{1}{4RC} = \frac{\pi f_c}{2} \approx 1.57\,f_c$$

- $B_{ENBW}$ — equivalent (power) bandwidth ($\mathrm{Hz}$): the brick-wall bandwidth passing the same noise power.

**How to use it:** RC with $f_c = 1$ kHz: $B_{ENBW} = 1.57$ kHz — 57 % *more* noise than the naive "$f_c$" suggests. This matters when quoting SNR: a "1 kHz filter" admits 1.57 kHz of white noise. (The signal's own bandwidth may still be 1 kHz; the discrepancy is the filter's slowly decaying skirt: $|H|^2 = 1/(1+(f/f_c)^2)$ integrates to $f_c\pi/2$.) Practical example from this project: the radar's internal chirp/IF processing happens at MHz rates *inside* the module; the vital-signs frames it emits over UART are already decimated products of that internal ADC (section 7.6). Our 102.6 frames/s stream carries only <3 Hz information (section 9), so its Nyquist rate of 51.3 Hz is amply satisfied.

### 7.2 Quantization and the SNR formula

An $N$-bit ADC maps a full-scale range $V_{FS}$ onto $2^{N}$ levels with step size (LSB):

$$\Delta = \frac{V_{FS}}{2^{N}}$$

- $\Delta$ — quantization step / LSB size ($\mathrm{V}$); $N$ — resolution in bits; $V_{FS}$ — full-scale voltage range ($\mathrm{V}$).

Quantization error is bounded by $\pm\Delta/2$ and, for busy signals, well modeled as uniform on $[-\Delta/2, +\Delta/2]$ with rms value:

$$e_{q,\mathrm{rms}} = \frac{\Delta}{\sqrt{12}}$$

The rms of a full-scale sine is $V_{FS}/(2\sqrt2)$. Their ratio in dB:

$$\mathrm{SNR}_{ideal} = 10\log_{10}\frac{(V_{FS}/2\sqrt{2})^{2}}{\Delta^{2}/12} = 10\log_{10}\left(\frac{3}{2}\,2^{2N}\right)$$

$$\boxed{\mathrm{SNR} = 6.02\,N + 1.76\ \mathrm{dB}}$$

- $\mathrm{SNR}$ — signal-to-noise ratio for a full-scale sine input, decibels (dB).
- $6.02 = 20\log_{10}2$: each extra bit doubles the levels and adds 6.02 dB.
- $1.76 = 10\log_{10}(3/2)$: the sine-to-uniform-noise factor.

([Analog Devices MT-001](https://www.analog.com/media/en/training-seminars/tutorials/MT-001.pdf) and [MT-229](https://www.analog.com/media/en/training-seminars/tutorials/MT-229.pdf) give the full derivation.)

**How to use it (worked 12-bit):** $\mathrm{SNR} = 6.02\times12 + 1.76 = 72.24 + 1.76 = \mathbf{74.0\ dB}$. With $V_{FS} = 3.3$ V: $\Delta = 3.3/4096 = 806\ \mathrm{\mu V}$; quantization noise $= 806/\sqrt{12} = 233\ \mathrm{\mu V_{rms}}$; full-scale sine rms $= 3.3/(2\sqrt2) = 1.167$ V; ratio $= 1.167/2.33\times10^{-4} = 5008$ → $20\log_{10}(5008) = 74.0$ dB ✓. 16-bit: $6.02\times16+1.76 = 98.1$ dB — 40 dB (100×) better, purely from finer steps.

### 7.3 ENOB: effective number of bits

Real ADCs have thermal noise, distortion, reference noise and jitter beyond quantization. Measure SINAD (signal-to-noise-and-distortion, dB) and convert:

$$\boxed{\mathrm{ENOB} = \frac{\mathrm{SINAD} - 1.76}{6.02}}$$

- ENOB — effective number of bits (bits): the resolution an ideal ADC would need to match the real device's SINAD.
- SINAD — measured signal-to-noise-and-distortion ratio (dB).

**How to use it:** A "12-bit" ADC measuring 68 dB SINAD has $\mathrm{ENOB} = (68-1.76)/6.02 = 11.0$ bits — one full bit of the datasheet resolution is noise floor. A delta-sigma marketed as 24-bit with 100 dB SINAD: ENOB = (100−1.76)/6.02 = 16.3 bits — the "24 bits" are oversampled bit-stream resolution, not 24 clean bits. Always quote ENOB at a stated sample rate and input frequency ([ADI MT-003](https://www.analog.com/media/en/training-seminars/tutorials/MT-003.pdf)).

### 7.3b Oversampling: trading rate for resolution

Oversampling by factor $M$ (sampling at $M f_s$ and low-pass + decimating by $M$) spreads the *same* quantization noise power over $M\times$ more bandwidth, so the in-band noise drops by $\sqrt{M}$ in rms:

$$\mathrm{SNR}_{\text{oversampled}} = 6.02N + 1.76 + 10\log_{10}M\ \ \mathrm{dB}$$

- $M$ — oversampling ratio (dimensionless): $f_{sample}/(2B)$ relative to the minimum Nyquist rate.

**How to use it:** sample a 1 kHz-bandwidth signal at 65.536 kHz instead of 2 kHz: $M = 32.8 \approx 32$ → gain $10\log_{10}32 = 15$ dB ≈ 2.5 extra bits. Combined with a 12-bit ADC: 74 + 15 = 89 dB ≈ 14.5 effective bits. With *noise-shaped* delta-sigma modulators (first-order shaping pushes noise to high frequencies before decimation) the gain is $10\log_{10}M \times (2L+1)/... $ for order $L$ — much steeper, which is how 24-bit ΔΣ parts achieve ~20 ENOB. This is also the mathematical basis of *averaging* in section 9.4: averaging $N$ samples = decimating an $N\times$ oversampled stream.

### 7.4 Sample-and-hold and aperture jitter

A sample-and-hold (track/hold) captures the input at an instant and freezes it while the converter decides the bits. The capture is not instantaneous: the **aperture uncertainty** $t_j$ (rms jitter of the sampling instant) produces an amplitude error proportional to the signal's slope:

$$v_{err} = \left|\frac{dv}{dt}\right|_{\max} t_j, \qquad \left|\frac{dv}{dt}\right|_{\max} = 2\pi f_{in} V_{peak}$$

- $v_{err}$ — rms voltage error from jitter ($\mathrm{V}$); $t_j$ — rms aperture jitter ($\mathrm{s}$).
- $f_{in}$ — input frequency ($\mathrm{Hz}$); $V_{peak}$ — input amplitude ($\mathrm{V}$).

**How to use it:** 10 MHz sine at 1 V peak into a converter with $t_j = 10$ ps: slope $= 2\pi\times10^{7}\times1 = 6.28\times10^{7}$ V/s → $v_{err} = 6.28\times10^{7}\times10^{-11} = 0.63$ mV rms. Compare a 12-bit 3.3 V ADC's LSB = 0.81 mV (section 7.2): **jitter alone consumes most of an LSB at 10 MHz** — even a perfect 12-bit quantizer would be ruined by a 10 ps clock. Jitter-induced SNR: $\mathrm{SNR}_j = -20\log_{10}(2\pi f_{in} t_j)$ = $-20\log_{10}(6.28\times10^{7}\times10^{-11}) = -20\log_{10}(6.28\times10^{-4}) = 64$ dB. This is why high-speed ADCs demand low-jitter oscillators, and why the LD6002's internal MHz-rate sampling clock is the radar vendor's problem, not ours — we only ever see the post-processed frames.

Acquisition time: after hold, the S/H switch closes and the hold capacitor must charge to within ½ LSB of the input through the switch resistance: $\tau = R_{sw}C_{SH}$, needing ~9–10 τ for 12 bits — this bounds the ADC's maximum sample rate independently of conversion time.

### 7.5 SAR vs delta-sigma ADC

**SAR (successive-approximation register):** one sample-and-hold, then a binary search using an internal DAC and comparator: $N$ clock cycles for $N$ bits. One conversion per sample; input bandwidth can exceed $f_s/2$ (so the *analog* input still needs anti-aliasing); power scales with sample rate; moderate resolution (8–18 bit) at kSPS–MSPS. ([ADI: selecting the right ADC](https://www.analog.com/en/resources/technical-articles/selecting-the-right-adc-for-your-application.html), [TI SAR & Delta-Sigma basics](https://www.ti.com/content/dam/videos/external-videos/en-us/8/3816841626001/6273976070001.mp4/subassets/sar-delta-signma-adcs-understanding-basic-operation-presentation.pdf))

**Delta-sigma (ΔΣ):** oversamples at $K f_s$ (K = 64–256), noise-shapes quantization noise out of band, then decimates digitally to a lower output rate with high resolution. The averaging gives high linearity and built-in anti-aliasing relaxation (the digital decimation filter does the band-limiting *after* sampling — but only because the modulator's own front end still limits bandwidth). Ideal for low-bandwidth precision (weight scales, audio, sensor DC).

**How to choose (for this project's context):** neither is used by us directly — but if we added an analog front-end (e.g. reading a raw ECG or the radar's IF), a 12-bit 100 kSPS SAR with a 4th-order 40 kHz anti-alias would be the natural choice for a few-kHz signal; a 24-bit ΔΣ at 1 kSPS would be chosen for microvolt-level DC measurements. The radar modules integrate their own ADCs (next subsection).

### 7.6 Why the radar's internal ADC is never seen by us

The LD6002 is an FMCW vital-signs radar: it transmits a chirp, mixes the reflection with the transmitted signal to produce an IF (intermediate frequency) signal, and digitizes that IF at MHz rates with an internal ADC — typically SAR-class — then runs FFTs, phase extraction and heart/breath separation **on-chip**. The output presented to the world is not samples: it is *decoded frames* (TinyFrame packets at 115200 baud, section 8) containing heart rate in bpm, breath rate in rpm, distance in cm.

Consequences for our system:
- **No anti-aliasing design is needed on our side** — the analog band-limiting happened inside the radar before its ADC; the UART stream is already a decimated, validated product.
- **No ADC noise budget on our side** — quantization, jitter and SINAD of the radar's converter are vendor parameters affecting the *quality of the bpm number*, not anything we can calibrate in software.
- **Our "sampling" problem is purely the frame stream** — 102.6 frames/s of already-filtered values, treated as a discrete time series in section 9. The MHz IF, the chirp bandwidth, the FFT bin spacing: all invisible. This is a deliberate architectural boundary — one of the reasons the project uses complete radar modules instead of raw mmWave front ends.

### 7.7 Worked ADC chain budget (the calculation behind any ADC selection)

Composite converter performance, every term in dB:

$$\mathrm{SNR}_{total}^{-1} = \mathrm{SNR}_{quant}^{-1} + \mathrm{SNR}_{thermal}^{-1} + \mathrm{SNR}_{jitter}^{-1} + \mathrm{SNR}_{dist}^{-1} \ \Rightarrow \ \text{dB values subtract: } \mathrm{SNR}_{dB} = -10\log_{10}\!\sum_i 10^{-\mathrm{SNR}_{i,dB}/10}$$

Equivalently the strongest single impairment dominates: total is within 3 dB of the *worst* term.

**How to use it (design a 12-bit 100 kSPS acquisition):** 
- quantization (12 bit): 74.0 dB (section 7.2),
- thermal noise of a 1 kΩ source at room temp in 50 kHz ENBW: $V_n = \sqrt{4kTRB} = \sqrt{4\times1.38\times10^{-23}\times300\times10^{3}\times5\times10^{4}} = 2.9\ \mathrm{\mu V_{rms}}$; full-scale 3.3 V sine rms 1.17 V → 111 dB (negligible),
- jitter 10 ps at $f_{in} = 50$ kHz: $\mathrm{SNR}_j = -20\log_{10}(2\pi\times5\times10^{4}\times10^{-11}) = -20\log_{10}(3.14\times10^{-6}) = 110$ dB (negligible),
- THD of the driver: −80 dB.

Combined: $\approx -10\log_{10}(10^{-7.4} + 10^{-11.1} + 10^{-11} + 10^{-8}) \approx 73.9$ dB → **quantization-limited**, ENOB 11.98. Conclusion: at 12 bits and audio-band inputs, the ADC's own LSB size is the wall; to go further buy more bits, not a better oscillator. Reverse the example to 16 bits at 1 MHz input with 20 ps jitter: $\mathrm{SNR}_j = -20\log_{10}(2\pi\times10^{6}\times2\times10^{-11}) = -20\log_{10}(1.26\times10^{-4}) = 78$ dB < 98.1 dB quantization → now **jitter-limited**, and a cleaner clock buys real bits. That crossover — which term dominates — is the entire art of converter budgeting.

---

## 8. Digital Serial & Timing

### 8.1 Bits per second vs baud

$$\text{bit rate} = \text{baud} \times \log_2 M$$

- bit rate — information bits transmitted per second ($\mathrm{bit/s}$ or bps).
- baud — symbols transmitted per second (baud, sym/s).
- $M$ — number of distinct symbols per symbol period (dimensionless).

**How to use it:** UART is binary (two levels, $M = 2$): bit rate = baud exactly — 115200 baud = 115200 bit/s. QPSK ($M = 4$) at 115200 baud carries $115200\times2 = 230400$ bit/s. Confusing the two is a classic exam trap; on a UART line they coincide, which is why the terms are used interchangeably in the project's logs.

### 8.2 UART frame format and timing

One asynchronous frame (8N1 = 8 data bits, no parity, 1 stop bit):

1. **Idle:** line high (mark).
2. **Start bit:** one bit period low (space) — the falling edge that synchronizes the receiver.
3. **Data bits:** 8 bits, **LSB first**.
4. **Parity bit (optional):** even/odd — single-bit error detection; our link uses **none** (checksums in the packet layer do that job).
5. **Stop bit(s):** one (or two) bit periods high — returns line to idle and gives the receiver a guaranteed edge for the next start.

Bit period:

$$T_b = \frac{1}{\text{baud}}$$

**How to use it:** 115200 baud → $T_b = 1/115200 = 8.68\ \mathrm{\mu s}$. An 8N1 frame = 10 bit periods = $86.8\ \mathrm{\mu s}$ per byte → raw capacity $= 115200/10 = 11\,520$ bytes/s. The measured LD6002 stream is 1702 B/s (102.6 frames/s × ~17 bytes) → utilization $= 1702/11520 = 14.8\%$ of the link — 6.8× headroom. **Why 115200 was chosen:** it is the slowest standard rate that carries the stream with large margin for bursts (10 valid frames per message group arrive back-to-back: 10 frames × 17 B × 10 bits = 1700 bits = 14.8 ms of line time, against a frame group period of ~97 ms — no overrun risk), it is universally supported by USB-serial bridges and by the radar's fixed firmware, and it keeps edge rates slow enough (≈10 MHz spectral content) to run on short soldered wires without transmission-line effects.

Timing diagram (ASCII): line stays at logic 1; a 0 starts each byte; 8 sampled bits; back to 1:

```
idle  |<start>| D0 D1 D2 D3 D4 D5 D6 D7 |<stop> idle
 1  ____|_____|__|__|__|__|__|__|__|__|__|‾‾‾‾‾‾‾‾
      0      b0 b1 ... b7                 1
      |<------------ 10 × Tb ------------>|
```

**When is a UART wire a transmission line?** Rule: if the one-way propagation delay $\tau_p$ exceeds ~⅓ of the signal rise time $t_r$, reflections matter and termination is needed ([lumped vs distributed criterion](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html)). Propagation on PCB/wire ≈ 5–7 ns/m.

**How to use it:** FTDI/CH34x UART edges: $t_r \approx 50$ ns → lumped if $\tau_p < 17$ ns → wire length < ~3 m. Our wires: 5–20 cm → $\tau_p < 1.4$ ns ≪ 17 ns — **strictly lumped**, no termination, no reflections worth naming. Had the link been a 20 m RS-485 run at the same edge rate, $\tau_p \approx 140$ ns > 17 ns → terminate with the 120 Ω characteristic impedance or watch ringing corrupt bits. Same signal, different geometry, different physics — the reason the project's "short and soldered" wires (section 10.3) are an EMC *and* a signal-integrity decision.

### 8.3 16× oversampling receiver

The receiver runs a clock at 16× the nominal baud rate:

$$f_{os} = 16 \times \text{baud} \quad (115200 \times 16 = 1.8432\ \mathrm{MHz})$$

On the start-bit falling edge it counts 8 ticks (half a bit) to land at the **center** of the start bit, verifies it is still low (rejects noise glitches), then counts 16 ticks per bit — always sampling at bit centers, where the eye is widest. Many UARTs vote 2-of-3 around the center sample for extra noise immunity ([Infineon UART component](https://www.infineon.com/assets/row/public/documents/cross-divisions/396/infineon-component-uart-v2.50-software-module-datasheets-en.pdf); [TI UART overview](https://www.ti.com/content/dam/videos/external-videos/zh-tw/9/3816841626001/6313217959112.mp4/subassets/uart_protocol_overview_and_error_sources_0.pdf)).

**How to use it (why 16× and not 2×):** start-edge detection uncertainty is one oversampling tick $= T_b/16 = 6.25\%$ of a bit. Sampling at the center leaves ±50 % margin; combined with baud mismatch (next subsection) the budget must fit inside ±(50 % − 6.25 %). At 8× oversampling the edge uncertainty doubles to 12.5 % — halving the timing margin — which is why 16× is the standard choice, and why ST's USART offers 8× only for high baud rates where the absolute tick is still fine.

### 8.4 Bit error rate vs SNR (Q-function)

For coherent BPSK over an additive white Gaussian noise channel:

$$\boxed{\mathrm{BER_{BPSK}} = Q\left(\sqrt{\frac{2E_b}{N_0}}\right)}, \qquad Q(x) = \frac{1}{\sqrt{2\pi}}\int_x^{\infty} e^{-t^{2}/2}\,\mathrm{d}t$$

- BER — bit error rate (dimensionless): fraction of bits received wrong.
- $E_b$ — energy per bit ($\mathrm{J}$); $N_0$ — noise power spectral density ($\mathrm{W/Hz}$); $E_b/N_0$ — the normalized SNR per bit (dimensionless, usually dB).
- $Q(x)$ — Gaussian tail probability: the chance a standard normal exceeds $x$.

([Wikipedia: bit error rate](https://en.wikipedia.org/wiki/Bit_error_rate); [Baylor ELC4350 handout](https://web.ecs.baylor.edu/faculty/dong/elc4350/DigitalModulation_Handout.pdf))

**How to use it:** $E_b/N_0 = 10.5$ dB → linear 11.22 → $\sqrt{2\times11.22} = 4.74$ → $Q(4.74) \approx 10^{-6}$: one error per million bits. At 115200 bit/s that is an error every 8.7 seconds if it were an RF link. **UART is not BPSK over AWGN** — it is baseband NRZ over a short wire with huge voltage margins — but the Q-function result explains two project realities: (a) why a wired UART with clean grounds runs at effectively zero BER for months (SNR ≈ 40 dB+ → $Q$ underflows to negligible), and (b) why any real-world bit errors we *do* see must come from something other than thermal noise: ground bounce, EMI bursts, baud mismatch or buffer overruns (section 10, deterministic vs stochastic).

**Working the Q-function (table):**

| $E_b/N_0$ (dB) | $\sqrt{2E_b/N_0}$ | BER $= Q(\cdot)$ |
|---|---|---|
| 0 | 0 | $5\times10^{-1}$ |
| 6 | 3.46 | $2.7\times10^{-4}$ |
| 9.6 | 4.28 | $9.6\times10^{-6}$ |
| 10.5 | 4.74 | $1.1\times10^{-6}$ |
| 13 | 5.68 | $6.6\times10^{-9}$ |

Approximation for hand calculation: $Q(x) \approx e^{-x^{2}/2}/(x\sqrt{2\pi})$ for $x \gtrsim 3$. **How to use it:** a link needing BER $< 10^{-5}$ must operate above ~9.6 dB $E_b/N_0$; add 6 dB of margin for fading/interference → design for ~16 dB. For the project's TTL UART: measured SNR of a 3.3 V swing against ~1 mV of noise is ≈ 70 dB → BER astronomically below any countable rate — confirming that observed errors would indicate *structural* faults (section 10.7), not Gaussian noise.

### 8.5 Clock accuracy: ppm, crystal tolerance, baud mismatch

Both ends derive baud from their own clocks; relative error accumulates across the frame:

$$\varepsilon_{frame} \approx N_{bits} \times \left|\frac{f_{TX} - f_{RX}}{f_{nom}}\right| \quad \text{(must stay} < 0.5\ \text{bit)}$$

- $\varepsilon_{frame}$ — sampling-point drift at the last bit, in bit-periods (dimensionless).
- $N_{bits}$ — bits from start edge to the last sampled bit (9.5 for 8N1).

**How to use it:** 8N1 → $N = 9.5$; tolerance $\varepsilon < 0.5/9.5 = 5.3\%$ — split between the two ends, roughly ±2.6 % each in the worst case. Common cheap crystals are ±50–100 ppm = ±0.005–0.01 %, i.e. **500× inside budget**: $115200\times100\times10^{-6} = 11.5$ baud error, negligible. A *wrong* baud setting (e.g. 9600 vs 115200) is a 12× error → every frame garbles; a marginal mismatch of 3–4 % (e.g. one end at 115200, other at 110500 from a wrong clock divider) produces intermittent, position-dependent corruption — the last data bits fail first, stop bit reads as garbage → "framing error". **Why baud mismatch garbles:** the receiver's sample points walk out of the bit centers by $\varepsilon_{frame}$ bits; once drift exceeds half a bit it samples the *neighboring* bit's level.

### 8.6 USB CDC vs FTDI bridge

Two ways the byte stream reaches the PC:

- **FTDI FT232RL (COM11, the LD6002 link):** a dedicated USB–UART chip. The radar's UART TX/RX connect to the FTDI; the FTDI's own crystal drives baud generation; Windows loads a driver and exposes a COM port. Robust, isolates the radar from USB protocol details.
- **USB CDC on the ESP32-C3 (COM9):** the C3 implements USB Full-Speed device firmware-side; *the MCU's own clock* generates baud for the USB packets; no external bridge chip. VID 0x303A identifies it (used by the app's auto source detection).

**DTR/RTS auto-reset gotcha:** classic ESP32 boards wire the bridge's DTR and RTS to EN (chip enable / reset) and the boot-strapping pin (GPIO0 on ESP32, **GPIO9 on ESP32-C3**), so `esptool` can enter the download bootloader by toggling modem-control lines ([Espressif: boot mode selection](https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html): "esptool resets ESP32 automatically by asserting DTR and RTS… connected to GPIO9 and EN pins"; "ESP32 will enter the serial bootloader when GPIO0 [C3: GPIO9] is held low on reset"). Consequence observed on this bench: **opening COM9 asserts DTR/RTS and resets the C3** — counters restart, the node re-enumerates, and a naive app sees a stream gap. The project treats this as normal behavior (the reconnect/backoff logic in `main_window.py` absorbs it) rather than a bug. It does *not* affect COM11: the FTDI-to-LD6002 path has no such wiring — the radar's UART is a dumb link with no boot pins.

**Flow control absence:** the link runs without RTS/CTS or XON/XOFF. Justified by arithmetic: capacity 11 520 B/s vs demand 1702 B/s (14.8 %); a host-side reader stall would need to exceed the OS/USB buffer depth before bytes are lost — USB CDC buffers and pyserial's internal queue absorb seconds of Python-GIL stalls. The byte counter and checksum statistics in the diagnostics panel are the *software* substitute for hardware flow control: any loss shows up immediately as a counter mismatch (section 10).

### 8.7 Framing error probability and parity

With per-bit BER $p$ and an $N$-bit frame (start + data + parity + stop):

$$P_{\text{frame error}} = 1 - (1-p)^{N} \approx N p \ \ \text{for small } p$$

- $P_{\text{frame error}}$ — probability at least one bit in the frame is wrong (dimensionless); $N$ — bits per frame (10 for 8N1); $p$ — bit error rate.

Parity adds one bit and detects all *odd* bit-error counts within a frame; the probability of an undetected (even-count) error is

$$P_{\text{undetected}} = \sum_{k\ \text{even},\,k\ge2} \binom{N}{k} p^{k}(1-p)^{N-k} \approx \binom{N}{2}p^{2}$$

**How to use it:** at $p = 10^{-6}$, 8N1: $P_{frame} \approx 10\times10^{-6} = 10^{-5}$ — one bad frame per 100 000 frames ≈ every 16 minutes at 102.6 fps. With parity, undetected $\approx \binom{11}{2}p^{2} = 55\times10^{-12}$ — effectively zero. **Why this project skips parity:** the packet layer already carries header and payload XOR checksums (stronger than parity — they detect multi-bit errors and most burst errors), so UART parity would be redundant bits on an already-protected link; the observed 0/1550 checksum failures (section 10.6) is the end-to-end evidence that the layered scheme works. Layered defense: parity protects *bits*, checksums protect *packets*, counters protect *streams*.

---

## 9. Signal Processing Essentials for the App

### 9.1 Sampling of the vitals time series

The app receives $f_s = 102.6$ frames/s of heart, breath and distance values. Nyquist check:

$$f_s = 102.6\ \mathrm{Hz} \;\Rightarrow\; f_{Nyquist} = \frac{f_s}{2} = 51.3\ \mathrm{Hz}$$

Physiological bands: heart 40–180 bpm $= 0.67$–$3$ Hz; breath 4–40 rpm $= 0.067$–$0.67$ Hz. Margin: $51.3/3 = 17\times$ above the highest physiological frequency — **massive oversampling**. The frame stream is safe against aliasing in its own right; the only aliasing risk is introduced later by the app's own decimation for display (next subsection).

### 9.2 Rolling windows

A rolling (sliding) window of the last $W$ seconds keeps statistics local and bounded:

$$\bar{x}_{k} = \frac{1}{N}\sum_{i=0}^{N-1} x_{k-i}, \qquad N = \lceil W f_s \rceil$$

- $\bar{x}_k$ — windowed mean at frame $k$; $x_{k-i}$ — sample $i$ frames ago; $N$ — window length in samples; $W$ — window duration ($\mathrm{s}$).

**How to use it:** $W = 60$ s (the `RollingSeries` horizon in `model.py`): $N = 60\times102.6 = 6156$ frames ≈ 6156 × 17 B ≈ 105 kB of history per channel — trivial memory, and every KPI (mean/min/max) is a single pass over a numpy slice with cached arrays. The window sets the *time resolution of the statistics*: a 60 s mean of heart rate cannot respond faster than ~60 s, which matches the physiological smoothing we want (heart rate variability is meaningful over 10 s+), while the raw chart still plots every frame.

**Mean-variance trade of a finite window:** averaging $N$ samples of white noise with variance $\sigma^2$ reduces the *estimate's* variance to $\sigma^2/N$ — the standard error:

$$\sigma_{\bar{x}} = \frac{\sigma}{\sqrt{N}}$$

- $\sigma_{\bar{x}}$ — standard deviation of the windowed mean (same unit as $x$).

**How to use it:** raw per-frame heart-rate readings with $\sigma = 3$ bpm (radar jitter): a single frame has ±3 bpm; the 60 s mean of 6156 frames has $\sigma_{\bar{x}} = 3/\sqrt{6156} = 0.04$ bpm — statistically trivial, but *biased* if the underlying rate is trending (the mean lags the trend by ~$W/2$). Windows are therefore chosen for the **trend timescale** of interest: KPI cards use long windows (stable readout), charts show raw data (full dynamics), and staleness rules (3 s in `model.py`) decide when *any* of it is too old to display — noise reduction never justifies showing stale numbers.

### 9.3 Downsampling/decimation and anti-aliasing when charting

Plotting 102.6 points/s × 60 s = 6156 points into a ~1000-pixel-wide chart wastes CPU and produces visual moiré. Decimating by integer $M$ requires low-pass filtering to $f_s/2M$ first (section 4.9):

$$\text{choose } M \text{ s.t. } f_{out} = \frac{f_s}{M}, \qquad f_{c,\text{AA}} \le \frac{f_{out}}{2}$$

**How to use it:** display target 10 Hz: $M = 10$ (102.6 → 10.26 Hz), anti-alias cutoff ≤ 5.13 Hz. With $R = 10$ kΩ: $C = 1/(2\pi\times10^{4}\times5) = 3.18\ \mathrm{\mu F}$ → use 3.3 µF (standard) giving $f_c = 4.8$ Hz. For a *chart* the practical alternative is no filter at all but honest decimation of a signal whose content is already < 3 Hz (section 9.1): at 10 Hz output, Nyquist is 5 Hz > 3 Hz maximum content — aliasing is negligible without a filter. The rule to remember: **decimate only after confirming the signal's real bandwidth is below the new Nyquist**, or filter first.

### 9.4 Moving average vs Kalman filter

**Moving average (MA):**

$$y_k = \frac{1}{N}\sum_{i=0}^{N-1} x_{k-i}$$

- $y_k$ — smoothed output at frame $k$; $N$ — window length (samples).

Properties: for white input noise with variance $\sigma^2$, output variance $= \sigma^2/N$ (noise reduced by $\sqrt{N}$); group delay $= (N-1)/(2f_s)$ seconds; frequency response $|\mathrm{sinc}|$-shaped with sidelobes (some frequencies leak through). **How to use it:** $N = 8$ at 102.6 Hz: noise ÷ $\sqrt8 = 2.83$, delay $= 7/(2\times102.6) = 34$ ms, first null at $f_s/N = 12.8$ Hz. Cheap, predictable, no model — but the delay is fixed and it does not estimate *velocity*, only smooths *position*.

**Moving-average frequency response (why the nulls matter):**

$$H_{MA}(f) = \frac{1}{N}\left|\frac{\sin(\pi N f/f_s)}{\sin(\pi f/f_s)}\right| \quad (\text{Dirichlet kernel}), \qquad f_{\text{null},k} = \frac{k f_s}{N},\ k=1,2,\dots$$

**How to use it:** $N = 8$, $f_s = 102.6$ Hz: nulls at 12.8, 25.7, 38.5, 51.3 Hz… — the MA is a comb that *annihilates* periodic interference at exactly those frequencies but only attenuates (not removes) everything between. If the radar supply ripple appeared as a 12.8 Hz modulation of the heart-rate series, an 8-frame moving average would suppress it to zero — a lucky coincidence of parameters, not a design guarantee. First sidelobe: −13.3 dB (the classic rectangular-window sidelobe level) — poor out-of-band rejection compared to a Hamming-windowed FIR or a Kalman. Lesson: moving average is a *boxcar window*; know its transfer function before trusting it to remove a specific interferer.

**Exponential moving average (EMA) — the recursive cousin:**

$$y_k = (1-\alpha)\,y_{k-1} + \alpha\,x_k, \qquad \tau_{EMA} \approx \frac{1-\alpha}{\alpha}\,T_s, \qquad \alpha = \frac{T_s}{T_s + \tau_{target}}$$

- $\alpha$ — smoothing factor (dimensionless, 0–1); $T_s$ — sample period ($\mathrm{s}$); $\tau_{target}$ — desired time constant ($\mathrm{s}$).

**How to use it:** want a 1 s time constant at $T_s = 1/102.6 = 9.75$ ms: $\alpha = 0.00975/(1+0.00975) = 0.00966 \approx 1/104$ — average of ~104 samples' worth of memory, equivalent to MA with $N \approx (2-\alpha)/\alpha \approx 206$. Equivalent noise bandwidth: $B_{EMA} = \alpha f_s/(2(2-\alpha)) = 0.00966\times102.6/3.98 = 0.25$ Hz — a sub-hertz smoother suitable for a heart-rate trend line. The EMA is a special case of the 1-D Kalman with fixed gain $K = \alpha$ and implicit $q/r$ ratio; the Kalman's only advantage is *adapting* $K$ when $q$ or $r$ change (section 9.4).

**1-D Kalman filter — derivation of the gain.** Model: constant state plus process noise $w_k \sim \mathcal{N}(0, q)$, measurement $z_k = x_k + v_k$ with $v_k \sim \mathcal{N}(0, r)$.

*Predict:*

$$\hat{x}_k^- = \hat{x}_{k-1}, \qquad P_k^- = P_{k-1} + q$$

- $\hat{x}_k^-$ — a priori (predicted) state estimate ($\mathrm{cm}$, or whatever unit).
- $P_k^-$ — a priori estimate error variance (unit²): how uncertain the prediction is.
- $\hat{x}_{k-1}$ — previous posterior estimate; $q$ — process-noise variance (unit² per step): how much the true state may wander between steps.

*Update (the gain derivation):* form the estimate as a blend of prediction and measurement,

$$\hat{x}_k = \hat{x}_k^- + K\,(z_k - \hat{x}_k^-)$$

The posterior error is $x_k - \hat{x}_k = (1-K)(x_k - \hat{x}_k^-) - K v_k$; with uncorrelated prediction error (variance $P^-$) and measurement noise (variance $r$):

$$P = \mathbb{E}[(x-\hat{x})^2] = (1-K)^2 P^- + K^2 r$$

Minimize: $\mathrm{d}P/\mathrm{d}K = -2(1-K)P^- + 2Kr = 0 \;\Rightarrow\; K(P^- + r) = P^-$:

$$\boxed{K = \frac{P^-}{P^- + r}}, \qquad \hat{x}_k = \hat{x}_k^- + K(z_k - \hat{x}_k^-), \qquad P_k = (1-K)\,P_k^-$$

- $K$ — Kalman gain (dimensionless, 0–1): the optimal weight given to the *new measurement*; $1-K$ is the weight on the prediction.
- $z_k$ — measurement at step $k$ (unit); $r$ — measurement-noise variance (unit²).

Sanity of the result: $K \to 1$ when $r \ll P^-$ (trust the measurement completely — e.g. first sample with huge prior uncertainty); $K \to 0$ when $r \gg P^-$ (ignore the noisy measurement and keep predicting). Substituting $K$ back: $P = P^- r/(P^- + r)$ — the harmonic combination of the two uncertainties, always smaller than either: **every measurement, however noisy, shrinks uncertainty**.

This blend form has an equivalent interpretation: with two independent estimates $\hat{x}_1$ (variance $\sigma_1^2$) and $\hat{x}_2$ (variance $\sigma_2^2$), the minimum-variance weighted average weights each by the *other's* variance: $\hat{x} = (\sigma_2^2 \hat{x}_1 + \sigma_1^2 \hat{x}_2)/(\sigma_1^2+\sigma_2^2)$ — the Kalman gain is exactly that weighting with $\sigma_1^2 = P^-$, $\sigma_2^2 = r$ ([JMU CS354 notes](https://w3.cs.jmu.edu/spragunr/CS354_F22/lectures/kalman_filter/kalman.pdf); the matrix form minimizes $\mathrm{tr}(\mathbf{P})$ — [Welch & Bishop TR95-041](https://www.cs.utexas.edu/~pstone/Courses/395Tfall05/readings/Welch+Bishop-TR-95.pdf)).

**Steady-state gain:** iterating $P_{k} = (P_k^- )r/(P_k^- + r)$ with $P_k^- = P_{k-1} + q$ converges to the fixed point of $P = ((P+q)r)/(P+q+r)$, i.e. the positive root of

$$P^2 + qP - qr = 0 \;\Rightarrow\; P_\infty = \frac{-q + \sqrt{q^2 + 4qr}}{2}$$

**How to use it:** $q = 0.1$ cm², $r = 1.0$ cm² → $P_\infty = (-0.1 + \sqrt{0.01+0.4})/2 = (-0.1+0.640)/2 = 0.27$ cm², $K_\infty = (0.27+0.1)/(0.27+0.1+1.0) = 0.37/1.37 = 0.27$. The filter has converged to "trust the prediction 73 %, the measurement 27 %" every step — a fixed low-pass smoother whose bandwidth is set by the ratio $q/r$. Changing sensor quality ($r$) or target dynamics ($q$) re-tunes the filter automatically; a moving-average filter would need manual $N$ changes to do the same ([kalmanfilter.net](https://kalmanfilter.net/kalman1d_pn.html)).

**Numeric worked example (LD6002-style range, cm):** prior after prediction $\hat{x}^- = 25.0$ cm, $P^- = 4.0$ cm²; sensor noise $r = 1.0$ cm²; fresh reading $z = 26.5$ cm.

$$K = \frac{4.0}{4.0+1.0} = 0.80, \qquad \hat{x} = 25.0 + 0.80(26.5 - 25.0) = 26.2\ \mathrm{cm}, \qquad P = (1-0.80)\times4.0 = 0.80\ \mathrm{cm^2}$$

Uncertainty dropped 4.0 → 0.80 cm² in one step. Next step with $q = 0.1$: $P^- = 0.9$; reading $z = 26.0$: $K = 0.9/1.9 = 0.474$; $\hat{x} = 26.2 + 0.474(26.0-26.2) = 26.11$ cm; $P = 0.526\times0.9 = 0.47$ cm². The gain shrinks as certainty grows — the filter naturally trades responsiveness for smoothness.

### 9.5 Why `fusion.py` uses a 4-state CV Kalman $(x, y, v_x, v_y)$

The LD2450 reports *positions*; to coast through missed detections and to fuse the LD6002's *range*, velocity must be part of the state. Constant-velocity (CV) model with state $\mathbf{x} = [x,\ y,\ v_x,\ v_y]^{\mathsf{T}}$:

$$\mathbf{x}_k = \mathbf{F}\,\mathbf{x}_{k-1} + \mathbf{w}_k, \qquad \mathbf{F} = \begin{bmatrix} 1 & 0 & \Delta t & 0 \\ 0 & 1 & 0 & \Delta t \\ 0 & 0 & 1 & 0 \\ 0 & 0 & 0 & 1 \end{bmatrix}, \qquad \mathbf{z}_k = \mathbf{H}\mathbf{x}_k + \mathbf{v}_k$$

- $\mathbf{x}_k$ — state vector ($\mathrm{m}$, $\mathrm{m/s}$): position and velocity in the radar's x–y frame.
- $\mathbf{F}$ — state transition matrix (dimensionless): $x_k = x_{k-1} + v_{k-1}\Delta t$ — plain kinematics.
- $\Delta t$ — time between radar frames ($\mathrm{s}$): LD2450 at ~11 fps → $\Delta t \approx 0.091$ s.
- $\mathbf{w}_k$ — process noise vector ($\mathrm{m}$, $\mathrm{m/s}$): model error (a person accelerates; CV is only approximate).
- $\mathbf{H}$ — measurement matrix: identity for direct x/y fixes; for the LD6002 range-only update $z = \sqrt{x^2+y^2}$, $\mathbf{H} = [\,x/r,\ y/r,\ 0,\ 0\,]$ is the linearization of a nonlinear observation (an EKF-style update), gated by range band, ±60° bearing and Mahalanobis $\chi^2$ test (per `fusion.py`).

Matrix Kalman equations (the 1-D versions of section 9.4, now 4×4):

$$\hat{\mathbf{x}}^-_k = \mathbf{F}\hat{\mathbf{x}}_{k-1}, \quad \mathbf{P}^-_k = \mathbf{F}\mathbf{P}_{k-1}\mathbf{F}^{\mathsf{T}} + \mathbf{Q}, \quad \mathbf{K}_k = \mathbf{P}^-_k\mathbf{H}^{\mathsf{T}}(\mathbf{H}\mathbf{P}^-_k\mathbf{H}^{\mathsf{T}} + \mathbf{R})^{-1}, \quad \hat{\mathbf{x}}_k = \hat{\mathbf{x}}^-_k + \mathbf{K}_k(\mathbf{z}_k - \mathbf{H}\hat{\mathbf{x}}^-_k)$$

- $\mathbf{P}$ — 4×4 state error covariance (m², m²/s², …): uncertainty of each state and their correlations.
- $\mathbf{Q}$ — process noise covariance (from assumed acceleration jitter $\sigma_a$).
- $\mathbf{R}$ — measurement noise covariance (LD2450 position accuracy, e.g. $(0.05\ \mathrm{m})^2$).

**Noise tuning intuition:**
- Increase $\sigma_a$ in $\mathbf{Q}$ → the model admits more wandering → $\mathbf{K}$ grows → track follows measurements tightly, reacts fast, but jitters. Use when targets maneuver (walking person turning).
- Increase $\mathbf{R}$ (or trust the radar less) → $\mathbf{K}$ shrinks → smooth, stable tracks that coast confidently, but lag real motion and forgive a stuck sensor. Use for slow, steady targets.
- Ratio $\mathbf{Q}/\mathbf{R}$ sets the effective bandwidth: high ratio ≈ low-pass wide (responsive); low ratio ≈ narrow (smooth). A useful starting point for walking humans with LD2450-class noise: $\sigma_a \approx 1$–$2\ \mathrm{m/s^2}$, $\sigma_{meas} \approx 0.05$–$0.10$ m.

**Coasting logic:** when a frame misses the target, skip the measurement update but still run the prediction — $\hat{\mathbf{x}}^-$ advances along $\mathbf{F}$ using the velocity estimate, so the track continues to the expected position with growing $\mathbf{P}$ (via $\mathbf{Q}$). After a bounded coast time ($\mathrm{COAST\_FLAG\_S}$ in fusion provenance, and the 0.5 s track staleness in `TrackingModel`), the track is flagged stale/deleted — $\mathbf{P}$ growth makes the Kalman gain for a reappearing target large, so re-acquisition snaps quickly.

### 9.6 Alpha-beta filter: the simpler cousin

Fixed-gain version of the CV Kalman (gains precomputed, not adapted per step):

$$\hat{x}^- = \hat{x} + \hat{v}\,\Delta t, \qquad \hat{x} = \hat{x}^- + \alpha\,(z - \hat{x}^-), \qquad \hat{v} = \hat{v}^- + \frac{\beta}{\Delta t}(z - \hat{x}^-)$$

- $\alpha$ — position gain (dimensionless, 0–1); $\beta$ — velocity gain (dimensionless).
- $\hat{v}$ — velocity estimate ($\mathrm{m/s}$); $z$ — measurement ($\mathrm{m}$).

([Wikipedia: alpha-beta filter](https://en.wikipedia.org/wiki/Alpha_beta_filter) — "gains are manually selected and static… a Kalman filter's gain is computed recursively at each time step".)

**How to use it:** $\alpha = 0.6$, $\beta = 0.15$, $\Delta t = 0.091$ s: a 0.1 m prediction residual corrects position by 6 cm and adds $0.15/0.091 \times 0.1 = 0.16$ m/s to velocity. Trade-offs: no covariance bookkeeping (half the arithmetic of the matrix Kalman), but fixed gains cannot adapt when noise conditions change; with stationary $\mathbf{Q}$, $\mathbf{R}$ the Kalman gains *converge* to constants equal to the alpha-beta gains — so alpha-beta is exactly a Kalman filter with pre-converged gains. The project uses the full 4-state Kalman in fusion because $\mathbf{R}$ genuinely differs between the LD2450 (position fixes) and the LD6002 (range-only) measurements, and because the $\chi^2$ gating needs $\mathbf{P}$.

### 9.7 Greedy nearest-neighbor tracking vs Hungarian (cost gate 0.6 m)

After prediction, detections must be associated to tracks. **Greedy nearest neighbor:** repeatedly take the globally closest (track, detection) pair and commit it, subject to a gate:

$$\text{cost}(i,j) = \|\hat{\mathbf{x}}_i^- - \mathbf{z}_j\|_2, \qquad \text{accept iff } \text{cost} < G \ (= 0.6\ \mathrm{m})$$

- cost — Euclidean distance between predicted track position and detection ($\mathrm{m}$).
- $G$ — association gate ($\mathrm{m}$): beyond it, no match — detection becomes a tentative track, track enters coast.

**Why greedy suffices here:** with ≤ 3 simultaneous targets (LD2450 hardware limit) and a 0.6 m gate that physically separates people, greedy is $O(n^2)$ and optimal in practice — conflicts (two tracks claiming one detection) are rare, and the tie-break keeps IDs stable. **Hungarian (global assignment)** solves $\min \sum c_{ij}\sigma_{ij}$ exactly in $O(n^3)$; it wins only when targets cross paths and costs are ambiguous. Cost function can also be Mahalanobis distance $\sqrt{\mathbf{v}^{\mathsf{T}}\mathbf{S}^{-1}\mathbf{v}}$ (with $\mathbf{S} = \mathbf{H}\mathbf{P}\mathbf{H}^{\mathsf{T}} + \mathbf{R}$) to scale the gate by uncertainty — wide gate when uncertain, tight when confident; the project's fixed 0.6 m Euclidean gate is the deliberately simple choice for a ≤ 3-target indoor scene.

**Numeric gate check:** predicted track at $(1.20, 0.80)$ m, detection at $(1.35, 0.85)$ m: cost $= \sqrt{0.15^2 + 0.05^2} = 0.158$ m < 0.6 m → associated. A second detection at $(2.10, 1.40)$ m: cost $= \sqrt{0.90^2+0.60^2} = 1.08$ m > 0.6 m → rejected from this track; if no other track claims it, it seeds a new tentative track — the M-of-N confirmation logic then requires N frames before displaying it, suppressing single-frame ghosts.

### 9.8 Mahalanobis gating (the statistically principled version)

The Euclidean gate has a fixed radius regardless of how uncertain the prediction is. The Mahalanobis distance scales the residual by the innovation covariance $\mathbf{S} = \mathbf{H}\mathbf{P}^-\mathbf{H}^{\mathsf{T}} + \mathbf{R}$:

$$d_M^{2} = (\mathbf{z} - \mathbf{H}\hat{\mathbf{x}}^-)^{\mathsf{T}}\,\mathbf{S}^{-1}\,(\mathbf{z} - \mathbf{H}\hat{\mathbf{x}}^-)$$

- $d_M^2$ — squared Mahalanobis distance (dimensionless): residual measured in units of its own standard deviation.
- $\mathbf{S}$ — innovation covariance (unit²): total uncertainty of the predicted measurement (state uncertainty projected into measurement space, plus sensor noise).

Acceptance rule: $d_M^2 \le \chi^2_{p, dof}$, the chi-square quantile for probability $p$ and degrees of freedom = measurement dimension (2 for x/y fixes, 1 for range-only).

**How to use it:** 2-D measurement, 95 % gate → $\chi^2_{0.95, 2} = 5.99$. A residual of $(0.15, 0.05)$ m with $S = \mathrm{diag}(0.10^2, 0.10^2)$ m² (prediction uncertain by 10 cm): $d_M^2 = (0.15/0.1)^2 + (0.05/0.1)^2 = 2.25 + 0.25 = 2.50 < 5.99$ → accept. The *same* 0.158 m residual when the prediction is tight ($S = \mathrm{diag}(0.02^2, 0.02^2)$): $d_M^2 = (0.15/0.02)^2 + (0.05/0.02)^2 = 56 + 6 = 62 \gg 5.99$ → reject. The gate *breathes* with uncertainty — wide while coasting, tight after a fresh fix — which a fixed 0.6 m Euclidean circle cannot do. The project's fusion code uses the fixed gate for simplicity at ≤ 3 targets; the Mahalanobis form is the upgrade path if target density or sensor noise varies widely (it is also the same $\chi^2$ machinery used for the LD6002 range gate, where the innovation is scalar).

---

## 10. Noise & Interference Engineering

### 10.1 Thermal (Johnson–Nyquist) noise — the floor everything sits on

Random thermal motion of charge carriers produces a noise voltage across any resistance, in any bandwidth:

$$\boxed{V_{n,\mathrm{rms}} = \sqrt{4 k T R B}}, \qquad P_{n} = k T B$$

- $V_{n,\mathrm{rms}}$ — rms noise voltage ($\mathrm{V}$); white (flat) spectrum from DC to GHz.
- $k$ — Boltzmann constant, $1.381\times10^{-23}\ \mathrm{J/K}$.
- $T$ — absolute temperature ($\mathrm{K}$); room temperature 300 K.
- $R$ — resistance generating the noise ($\Omega$).
- $B$ — measurement bandwidth ($\mathrm{Hz}$).
- $P_n$ — available noise power ($\mathrm{W}$): independent of $R$ (matched-load theorem).

([Stanford EE252 notes](https://web.stanford.edu/class/ee252/handouts/antenna_noise.pdf): $\langle V^2\rangle = 4kTRB$; matched power $= kTB$.)

**How to use it:** $R = 50\ \Omega$, $B = 1$ MHz, $T = 300$ K:

$$V_n = \sqrt{4\times1.381\times10^{-23}\times300\times50\times10^{6}} = \sqrt{8.29\times10^{-13}\ \mathrm{V^2}} = 9.1\times10^{-7}\ \mathrm{V} = 0.91\ \mathrm{\mu V_{rms}}$$

Noise power: $P_n = kTB = 1.381\times10^{-23}\times300\times10^{6} = 4.14\times10^{-15}$ W $= -114$ dBm — the familiar "−174 dBm/Hz" thermal floor scaled to 1 MHz. This is the irreducible noise of any 50 Ω system; every radar sensitivity figure is quoted above it.

### 10.2 Ground loops

A ground loop exists when a signal references ground at two points that are connected by another conductive path, forming a loop. Currents from unrelated sources (mains leakage, motor returns) flow in the loop; its area $A$ picks up changing magnetic flux:

$$V_{noise} = -\frac{\mathrm{d}\Phi}{\mathrm{d}t} = -A\frac{\mathrm{d}B}{\mathrm{d}t}$$

- $V_{noise}$ — induced loop noise voltage ($\mathrm{V}$); $\Phi$ — magnetic flux through the loop ($\mathrm{Wb}$); $A$ — loop area ($\mathrm{m^2}$); $B$ — ambient flux density ($\mathrm{T}$).

**How to use it:** a 0.05 m² loop (e.g. signal wire + earthed cable shield + bench) in a 50 Hz field changing by 10 µT over the loop: $V \approx 0.05\times2\pi\times50\times10^{-5} = 157\ \mathrm{\mu V}$ — small, but a 1 m loop near a switching supply at 100 kHz with 1 mT ripple gives $0.05\times2\pi\times10^{5}\times10^{-3} = 31$ V of induced EMF in the worst case (shielded by cancellation only if the field is uniform). Countermeasures used in this project: single-point grounds (radar rail returns to its own regulator, not through the MCU), short soldered wiring (small $A$), no long shielded pigtails (a shield grounded at both ends *is* a loop — ground at one end ([discussion](https://forums.raspberrypi.com/viewtopic.php?t=310091))).

### 10.3 EMI/EMC basics and why UART wires are short and soldered

- **Emission:** every current loop is a loop antenna; radiated power grows with loop area and $\mathrm{d}I/\mathrm{d}t$ ([Microchip EMI/EMC/ESD note](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/00002587A.pdf): "EMI radiated energy is a function of the current loop area, the single most important factor").
- **Susceptibility:** the same loop law works in reverse — external fields induce voltages in *our* loops.
- **Immunity (our case):** the LD6002 UART (TTL levels, 3.3 V, no RS-232 drivers) has noise margin $V_{IH} - V_{IL} \approx 1.65$ V (section 5.8). An interference spike must exceed ~1.65 V *at the receiver pin* to flip a bit — hard for a 10 cm soldered wire next to a wall charger, easy for a 3 m unshielded lead running parallel to a motor cable.

Project practice follows directly: wires are **short and soldered** (few cm → tiny loop area, no breadboard contact resistance), the radar sits on its own supply (its ground currents cannot share the MCU's return impedance), and the serial path is point-to-point with no long connectors. Shielding (foil/braid) would be added only if EMI were measured — not needed at bench scale.

**Shielding effectiveness (when it would be needed):**

$$SE = 20\log_{10}\frac{E_0}{E_1}\ \ \mathrm{dB}, \qquad A = 8.686\,\frac{t}{\delta}\ \ \mathrm{dB}, \qquad \delta = \sqrt{\frac{\rho}{\pi f \mu}}$$

- $SE$ — shielding effectiveness (dB): ratio of field strength without shield ($E_0$) to with shield ($E_1$), both in V/m.
- $A$ — absorption (skin-effect) loss (dB); $t$ — shield thickness (m); $\delta$ — skin depth (m): the depth at which fields fall to $1/e$.
- $\rho$ — resistivity ($\Omega\cdot$m); $f$ — frequency (Hz); $\mu$ — permeability ($\mathrm{H/m}$; $\mu_0 = 4\pi\times10^{-7}$ for non-magnetic metals).

Real enclosures are limited not by absorption but by *reflection loss* at the metal boundary and by *aperture leakage* (seams, connectors, cables) — a shielded cable with a long inductive pigtail ground can leak worse than a short unshielded wire.

**How to use it:** copper at 100 MHz: $\delta = \sqrt{1.68\times10^{-8}/(\pi\times10^{8}\times4\pi\times10^{-7})} = \sqrt{1.68\times10^{-8}/397} = 6.5\ \mathrm{\mu m}$. A 0.1 mm (100 µm) foil is ~15 skin depths: $A = 8.686\times15 = 130$ dB of absorption — material is never the problem; seams and cable entries are. This is why the project's EMI story is about **loop area and wiring** (section 10.3), not about buying shielded enclosures: at 115200 baud over soldered centimetre-scale wires, the coupling mechanisms that matter are conductive (shared ground, section 10.2) and near-field inductive — both killed by geometry, not by foil.

### 10.4 ESD (electrostatic discharge)

Human-body model: a person charges to $V_{ESD}$ and discharges through ~150 pF and ~1.5 kΩ:

$$I_{peak} \approx \frac{V_{ESD}}{R_{HBM}}, \qquad E = \frac{1}{2}C_{HBM}V_{ESD}^{2}$$

**How to use it:** $V = 2$ kV: $I_{peak} = 2000/1500 = 1.3$ A for ~150 ns; energy $= \tfrac12\times150\times10^{-12}\times4\times10^{6} = 0.3$ mJ. Small energy, lethal current density for sub-micron gate oxides (section 5.7) — a 3 kV zap can punch through a GPIO's ESD diodes or latch up CMOS. The FTDI's metal USB shell, the C3's on-die ESD structures, and careful handling (grounding oneself before touching the bench) are the practical defenses; TVS diodes on exposed lines would be added if the enclosure had user-accessible connectors.

### 10.5 Crosstalk

Adjacent conductors couple through mutual capacitance and inductance:

$$V_{crosstalk} \approx C_m R\frac{\mathrm{d}V_{aggressor}}{\mathrm{d}t} + M\frac{\mathrm{d}I_{aggressor}}{\mathrm{d}t}$$

- $C_m$ — mutual capacitance ($\mathrm{F}$); $M$ — mutual inductance ($\mathrm{H}$); aggressor is the interfering line.

**How to use it:** 5 pF coupling over a 1 kΩ victim termination, aggressor swinging 3.3 V in 10 ns: $V = 5\times10^{-12}\times10^{3}\times(3.3/10^{-8}) = 1.65$ mV — harmless on UART. But coupling into a high-impedance ADC node (1 MΩ) gives 0.33 V — catastrophic. Hence: digital and analog sections physically separated on the board, radar rail decoupled from MCU rail, and the app's serial lines kept away from the radar's supply wires in the bench harness.

### 10.6 Effect of noise on serial frames: why 0 bad checksums over 1550 frames matters

The protocol layer (TinyFrame: header XOR + payload XOR checksums) turns analog noise into a *countable* statistic. Observed on the live COM11 run: **1550 frames, 0 bad checksums**. Statistical meaning via the rule of three (95 % confidence upper bound when zero events are seen in $n$ trials):

$$\mathrm{FER}_{95\%} < \frac{3}{n} = \frac{3}{1550} = 1.9\times10^{-3}\ \text{per frame}$$

- FER — frame error rate (dimensionless); $n$ — number of frames observed.

Per-bit interpretation: each frame carries header + ~17 payload bytes + checksums ≈ 200 bits → $n_{bits} \approx 1550\times200 = 3.1\times10^{5}$ bits with zero errors:

$$\mathrm{BER}_{95\%} < \frac{3}{3.1\times10^{5}} \approx 10^{-5}$$

Consistent with section 8.4: a wired UART with good grounds sits orders of magnitude below this bound. The number matters because it converts "it worked on my desk" into a quantitative reliability claim: at the observed rate, expect fewer than one corrupted frame in ~500 frames (≈ 5 s of stream) even at the 95 % bound — and in practice zero.

### 10.7 Deterministic vs stochastic errors

- **Stochastic (random) errors:** thermal noise, EMI bursts, crosstalk glitches. They hit random frames; frequency scales with SNR; they are what checksums and the Kalman filter are designed for. The 0/1550 statistic bounds them.
- **Deterministic (systematic) errors:** baud mismatch (section 8.5) — every frame fails the same way at the same bit position; wrong endian/parse (protocol bugs) — 100 % of frames wrong; buffer overrun — errors appear exactly when the reader stalls; zero-filtering bugs in `model.py` — distance "drops" to 0 exactly when the sensor reports flag = 0 (a *correct* behavior modeled as a bug in old captures). Deterministic errors do **not** average out: adding samples or smoothing cannot fix them, which is why protocol verification used byte counters and checksum tallies (section 12) — a systematic parse error shows as a 100 % mismatch immediately, while a stochastic noise problem shows as a slowly rising error count with SNR.

**Discrimination procedure (used on this bench):** vary one thing at a time — (1) if the error count *halves when baud is corrected*, it was deterministic timing; (2) if errors correlate with a fan/motor/charger being switched on, it is EMI (stochastic but environment-locked); (3) if errors appear only when the GUI is redraw-heavy, it is host-side overrun (software, not the wire); (4) if the count is flat at zero across hours and fixtures, the link is bounded by the section 10.6 statistic. This triage — change input, observe error-count response — is the experimental method applied to serial links, and it is far cheaper than scoping every frame.

**Burst errors vs random errors (why checksum *design* differs):** XOR checksums detect all *odd* weight errors and any single-byte burst up to the checksum width, but a carefully constructed even-weight error pattern can pass. Random (memoryless) bit errors at $p = 10^{-6}$ hit one bit at a time — XOR catches essentially all of them. Bursty interference (a 50 µs EMI transient = ~6 bit-times at 115200) flips a *cluster*; the probability the cluster length exceeds the checksum's guaranteed burst-detection length depends on polynomial choice — TinyFrame's XOR of header and payload separately bounds corruption *within* a field but does not guarantee detection of multi-byte burst patterns spanning both. **How to use it:** with 0 observed failures in 1550 frames the design is empirically fine for this bench; if a noisy environment ever shows errors, the upgrade is CRC-8/CRC-16 (guaranteed detection of bursts up to 8/16 bits) — a deterministic improvement over adding more XOR passes, chosen from the *type* of errors the discrimination procedure (above) reveals.

### 10.8 Common-mode vs differential noise budget

Single-ended TTL UART (our link) has no common-mode rejection: any voltage appearing on the ground reference subtracts directly from the signal margin:

$$V_{margin,\ eff} = V_{OH} - V_{IH}\ \text{or}\ V_{IL} - V_{OL}\ \text{minus}\ V_{ground,\ noise}$$

**How to use it:** ESP32-class static worst case: $V_{OH} \ge 0.8\times3.3 = 2.64$ V against $V_{IH} = 0.75\times3.3 = 2.48$ V → guaranteed high-side margin $= 0.16$ V; typical CMOS drives rail-to-rail ($V_{OH}\approx3.3$ V) giving ~0.8 V real margin. Ground noise of 0.3 V (a switching supply sharing the return) eats most of the worst-case margin and can flip bits — this is the quantitative reason grounds are kept short, separate and low-impedance (section 10.2, section 6.4). Differential standards (RS-422/485, USB) instead reject ground noise by measuring $V_+ - V_-$; at our distances and data rates the simple single-ended link with clean wiring is sufficient — and the checksum proves it (section 10.6).

---

## 11. Thermal & Reliability

### 11.1 Joule heating

Every resistive element dissipates:

$$P = I^{2}R = \frac{V^{2}}{R} = VI$$

- $P$ — power converted to heat ($\mathrm{W}$); $I$ — current ($\mathrm{A}$); $R$ — resistance ($\Omega$); $V$ — voltage across it ($\mathrm{V}$).

**How to use it:** AMS1117 at 0.5 A from 5 V to 3.3 V (section 6.3): $P = 1.7\times0.5 = 0.85$ W. Radar supply wiring with 0.1 Ω total at 0.5 A: $P = 0.25\times0.1 = 25$ mW (negligible). ESP32-C3 WiFi TX at 250 mA from 3.3 V with 80 % regulator efficiency: power from supply $= 0.825/0.8 \approx 1.0$ W, of which 0.2 W is regulator heat — the chip gets warm exactly when transmitting, correlating with the observed thermal behavior of the bench.

### 11.2 Component derating

Operate parts below their absolute maximum ratings:

- Capacitors: ceramic DC-bias derating (X7R at rated voltage can lose 50 % of nominal C), voltage derating to 50–80 % of rating.
- Resistors: power derating to 50–70 % of rated power (a 0603 0.1 W resistor at 0.1 W runs hot and drifts).
- Regulators: keep $T_J < T_{J,\max} - 20$ °C margin; AMS1117 thermal shutdown at ~125 °C, so design $P_{diss}\theta_{JA} < 100$ °C rise (section 6.3).

**How to use it:** a 10 µF 16 V X7R capacitor on a 5 V rail: effective C at 5 V bias ≈ 60–70 % of nominal — decoupling calculations (section 6.5) should use the biased value, not the datasheet's zero-bias number. A 0.5 W resistor in a 0.85 W spot: replace with two in series/parallel or a 1 W part — derating is why the bench rig uses generous copper and why the radar rail's regulator is the SOT-223 (large tab), not a SOT-23.

### 11.3 Why the radar runs warm

An FMCW radar module continuously runs a PA/LNA, a chirp synthesizer, an ADC and a DSP core: total electrical input of order 0.3–1 W in a package of a few cm². With $\theta_{JA}$ of a small module (50–100 °C/W) that is a 15–100 °C rise above ambient — warm to the touch, expected. Warmth is also *informative*: the module self-heats toward thermal equilibrium within minutes, after which its oscillator and bias points stabilize (early frames may show slight drift). Excessive heat (too hot to touch, >60 °C surface) would indicate over-current on the rail — check the AMS1117 dissipation and the actual current draw first (section 6.3).

### 11.4 MTBF intuition and acceleration

For a constant failure rate $\lambda$ (the useful-life region of the bathtub curve):

$$\mathrm{MTBF} = \frac{1}{\lambda}, \qquad \lambda_{\mathrm{system}} = \sum_{i} \lambda_i \ \text{(series components)}$$

- MTBF — mean time between failures ($\mathrm{h}$); $\lambda$ — failure rate ($\mathrm{h^{-1}}$); 1 FIT $= 10^{-9}\ \mathrm{h^{-1}}$.

Temperature acceleration follows the Arrhenius law:

$$AF = \exp\left[\frac{E_a}{k}\left(\frac{1}{T_{use}} - \frac{1}{T_{test}}\right)\right]$$

- AF — acceleration factor (dimensionless): how much faster failures occur at test vs use temperature.
- $E_a$ — activation energy ($\mathrm{eV}$), device-dependent (≈0.3–1.0 eV); $k = 8.617\times10^{-5}\ \mathrm{eV/K}$ ([NIST Arrhenius](https://www.itl.nist.gov/div898/handbook/apr/section1/apr151.htm); [JEDEC definition](https://www.jedec.org/standards-documents/dictionary/terms/arrhenius-equation-reliability)).

**How to use it:** electrolytic-style $E_a = 0.7$ eV, use at 50 °C (323 K), qualify at 125 °C (398 K):

$$AF = \exp\left[\frac{0.7}{8.617\times10^{-5}}\left(\frac{1}{323} - \frac{1}{398}\right)\right] = \exp[8123 \times 5.83\times10^{-4}] = e^{4.74} \approx 114$$

1000 h on test ≈ 114 000 h (13 years) at 50 °C — the formal version of the famous "10 °C rule" (lifetime halves per 10 °C rise, which is exactly what the exponential above approximates locally). A system of 200 parts at 100 FIT each: $\lambda_{sys} = 2\times10^{-5}\ \mathrm{h^{-1}}$ → MTBF $= 5\times10^{4}$ h ≈ 5.7 years — modest, which is why hobby-grade bench systems favor replaceable modules (a failed LD6002 is a swap, not a repair).

**Exponential reliability over a mission:**

$$R(t) = e^{-t/\mathrm{MTBF}}, \qquad P(\text{at least one failure in } t) = 1 - e^{-t/\mathrm{MTBF}}$$

- $R(t)$ — reliability: probability the system survives untouched for time $t$ (dimensionless).

**How to use it:** MTBF $5\times10^{4}$ h, running 8 h/day × 365 days = 2920 h/year: $R(\text{1 year}) = e^{-2920/50000} = 0.944$ → 5.6 % chance of *some* component failing in a year of lab use. For a system that must run a 24 h experiment: $R(24\ \mathrm{h}) = e^{-24/50000} \approx 0.9995$ — a 1-in-2000 chance, acceptable. MTBF does not predict *when* a given unit dies; it characterizes the population's failure rate — the classic misreading to avoid on exams.

### 11.5 Thermal resistance network

Junction temperature composes as a chain of thermal resistances (the thermal analog of a resistor divider):

$$T_J = T_A + P_{diss}\left(\theta_{JA}\right), \qquad \theta_{JA} = \theta_{JC} + \theta_{CS} + \theta_{SA}$$

- $T_J$, $T_A$ — junction and ambient temperatures (°C).
- $\theta_{JA}$ — junction-to-ambient thermal resistance (°C/W); $\theta_{JC}$ — junction-to-case; $\theta_{CS}$ — case-to-heatsink; $\theta_{SA}$ — heatsink-to-ambient.

**How to use it:** AMS1117 SOT-223 with $\theta_{JC} \approx 15$ °C/W and a modest copper pour giving $\theta_{SA} \approx 60$ °C/W → $\theta_{JA} \approx 75$ °C/W (as used in section 6.3). At $P = 0.85$ W: $T_J = 25 + 64 = 89$ °C. Adding a clip-on heatsink dropping $\theta_{SA}$ to 20 °C/W: $\theta_{JA} \approx 35$ → $T_J = 25 + 30 = 55$ °C — a 34 °C reduction from one component. The design rule: **dissipation × thermal resistance must keep $T_J$ below the rated maximum minus margin**; when it does not, the fix is more copper, a bigger package, less current — or a buck (section 6.6).

---

## 12. Measurement Practice

### 12.1 Oscilloscope bandwidth vs rise time

$$\boxed{t_r \approx \frac{0.35}{BW}} \qquad \text{(Gaussian-response scopes, } BW < 1\ \mathrm{GHz}\text{)}$$

- $t_r$ — 10 %–90 % rise time ($\mathrm{s}$); $BW$ — oscilloscope analog bandwidth ($\mathrm{Hz}$), the −3 dB point.
- Constant 0.35 for Gaussian roll-off; 0.40–0.45 for flat-response scopes >1 GHz ([Tektronix probe primer](https://www.tek.com/en/documents/whitepaper/abcs-probes-primer); [Fluke](https://www.fluke.com/en-in/learn/blog/oscilloscopes/what-is-the-relationship-between-oscilloscope-bandwidth-and-waveform-rise-time)).

Measurement-error rule: the scope's own rise time must be a fraction of the signal's. Total measured rise time:

$$t_{r,meas} = \sqrt{t_{r,signal}^{2} + t_{r,scope}^{2}} \quad \Rightarrow \quad t_{r,scope} \le \frac{t_{r,signal}}{5} \ \text{for} \ \approx 2\% \ \text{error}$$

- Rule: $BW_{scope} \ge 5 \times 0.35/t_{r,signal} \approx 1.75/t_{r,signal}$, or commonly stated $BW \ge 5\times f_{max}$ of the signal of interest.

**How to use it:** UART edge with $t_r = 10$ ns needs $t_{r,scope} \le 2$ ns → $BW \ge 0.35/2\ \mathrm{ns} = 175$ MHz. A 100 MHz scope ($t_r = 3.5$ ns) would measure a 10 ns edge as $\sqrt{10^2 + 3.5^2} = 10.6$ ns — 6 % error, acceptable for UART debugging, not for 1 GHz SERDES. Conversely, any cheap ≥50 MHz scope easily handles 115200-baud edges (8.68 µs bit periods) — bandwidth is never the constraint on this link; *channel count and decode support* are.

**Sample rate vs. analog bandwidth (the second spec that matters):** a scope must sample at least the Nyquist rate of its own analog bandwidth, and practically ~4× to reconstruct shapes:

$$f_{s,\ min} \ge 4\,BW_{analog} \ \text{(rule of thumb; } 2\times \text{ is theoretical Nyquist, } 4\!-\!5\times \text{ gives accurate display)}$$

([Keysight: "Limiting scope bandwidth to 1/4 the sample rate reduces frequency components above the Nyquist frequency"](https://res.cloudinary.com/iwh/image/upload/q_auto,g_center/assets/1/7/Keiysight_HD3_manual.pdf).)

**How to use it:** a 100 MHz scope sampling at 100 MSa/s sits exactly at Nyquist for its own bandwidth — mathematically adequate but display-aliased; 500 MSa/s (5×) renders edges faithfully. The instrument's own ADC obeys section 7.1 like any other: the *scope* must anti-alias (its analog front end is the anti-alias filter) or its screen lies. Second rule: for clean edges, $f_s \ge 0.4/t_r$ — a 3.5 ns edge ($BW=100$ MHz) needs $f_s \ge 114$ MSa/s.

**Record length and capture time:**

$$T_{capture} = \frac{N_{record}}{f_s}$$

- $T_{capture}$ — total time on screen at full resolution ($\mathrm{s}$); $N_{record}$ — memory depth (samples).

**How to use it:** 10 Mpt memory at 1 GSa/s → 10 ms — enough for ~1150 UART bit periods (≈ 115 bytes at 115200), i.e. a single frame's worth of deep zoom; at 1 MSa/s (zoomed out) → 10 s — hours of the LD6002 stream compressed. Choosing scope settings for serial work = trading $T_{capture}$ against $f_s$ through this one equation — the practical reason protocol verification (section 12.3) defaults to logic analyzers (huge time base at 1 sample/tick) or to byte counters (infinite time base, zero cost).

### 12.2 Logic analyzer vs scope for UART

| | Oscilloscope | Logic analyzer |
|---|---|---|
| Input | analog voltage vs time (2–4 ch) | digital high/low (8–32+ ch) |
| Best at | edge shape, ringing, overshoot, noise, supply droop, eye quality | protocol decode, timing, long captures, event ordering |
| Blind spot | few channels, short memory at high rate | cannot show *why* a level is marginal (analog margin) |
| UART use | measure $V_{OL}$, edge rate, ground bounce during frames | decode TX/RX bytes, verify baud, count framing errors |

([Rohde & Schwarz on serial debug](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html): "The oscilloscope especially shines when a protocol error is detected… an analog channel can show you if there is an analog issue at or around" the failing edge; logic analyzers "turn raw transitions into time-stamped events".) The project's UART problems (if any) would be diagnosed with a scope; the *protocol* (packet layout, checksums, field meaning) is diagnosed with a decoder or byte counters.

### 12.3 Why byte counters and checksum validation were used instead of scopes

The verification question for this project was never "what does the edge look like?" but "**is the stream correct, complete and reproducible over hours?**" A scope answers the first question for one frame at a time; it cannot accumulate statistics over 1550 frames. The chosen instruments:

1. **Byte counter** — bytes received vs bytes expected from the frame structure ($102.6\ \mathrm{frames/s} \times 17\ \mathrm{B} \approx 1744$ B/s expected, 1702 B/s observed, difference explained by frame-content variation). A shortfall = lost bytes (overrun, EMI); a surplus = line noise parsed as garbage. One number, continuous, catches *any* loss mechanism.
2. **Checksum validation** — TinyFrame header/payload XORs flag *corrupted* bytes (not just missing ones). 0 failures in 1550 frames bounds the BER (section 10.6). A scope would need to trigger on the rare bad frame and reconstruct the bit error by eye; the checksum counts them automatically.
3. **Protocol decoder semantics** — heart/breath/distance values cross-checked against known physiology (71 bpm, 11–21 rpm, 28.7 cm) and against the zero-invariant ($d = 0 \iff$ flag = 0), which no instrument but a parser can verify.

This is the general lesson: **choose the instrument that measures the quantity you actually care about.** Protocol correctness is a *statistical, long-duration, data-layer* property — byte counters and checksums measure it directly; an oscilloscope measures a *physical-layer, single-instance* property that, on a short soldered 115200 link, was never in doubt. The scope would be reached for only if those counters had shown errors — and then to distinguish deterministic causes (baud, grounding) from stochastic ones (EMI, section 10.7).

### 12.4 Probe technique and common measurement errors

Even a correctly specified scope measures wrong if the probe is misused:

1. **Ground-lead inductance:** the standard 10–15 cm ground clip lead forms an inductance $L_g \approx 10$ nH/cm → 150 nH at 15 cm. Resonating with the probe's 10 pF tip capacitance: $f = 1/(2\pi\sqrt{L C}) = 1/(2\pi\sqrt{1.5\times10^{-7}\times10^{-11}}) \approx 41$ MHz — so a "100 MHz" scope with a long ground lead *rings at ~40 MHz* on any fast edge, inventing overshoot that is not in the circuit. Fix: ground spring at the measurement point (mm-scale loop), which is the only way to trust edge measurements.
2. **Capacitive loading:** 10 pF tip + 100 pF cable on a node with 1 kΩ source impedance adds a pole at $f = 1/(2\pi\times10^{3}\times1.1\times10^{-10}) = 1.4$ MHz — the probe itself low-passes the signal it is measuring. On high-impedance analog nodes (radar IF, op-amp outputs) this changes the circuit; use ×10 probes (10 MΩ/10 pF → 1 pF effective) and re-check.
3. **Bandwidth double-counting:** system rise time $t_{r,sys} = \sqrt{t_{r,DUT}^2 + t_{r,scope}^2 + t_{r,probe}^2}$ — scope *and* probe *and* DUT edges combine in quadrature (section 12.1); a 100 MHz scope with a 100 MHz probe on a 3.5 ns DUT edge measures $\sqrt{3.5^2+3.5^2+3.5^2} = 6.1$ ns — 74 % error. The instrument chain, not just the box, must beat the 5× rule.

**How to use it (UART at 115200):** bit period 8.68 µs; even a 20× error in edge-time measurement (3.5 ns vs 70 ns) is irrelevant to *bit* timing — but overshoot from a bad ground lead could exceed the ±0.5 V input range of the FTDI's receiver and cause the very framing errors being investigated. So: for protocol work, byte counters; for "why does this link glitch", a ground-spring probe on the receiver pin — each instrument matched to its question (section 12.3).

---

## Appendix — Exam-style quick problems (worked)

1. **Compute AMS1117 dissipation at X mA:** $P = (V_{in}-V_{out})I$. 5→3.3 V at 100 mA: $1.7\times0.1 = 0.17$ W (ΔT ≈ 13 °C @ 75 °C/W). At 500 mA: 0.85 W (ΔT ≈ 64 °C). At 1 A: 1.7 W (ΔT ≈ 128 °C — over the limit without a heatsink/copper).
2. **Explain aliasing with a numeric example:** sample a 70 Hz sine at 100 Hz → it appears at $|70-100| = 30$ Hz; a genuine 30 Hz signal produces the identical samples — indistinguishable. Fix: filter to <50 Hz before sampling, or sample faster than 140 Hz.
3. **Derive the Kalman gain:** blend $\hat{x} = \hat{x}^- + K(z-\hat{x}^-)$; error variance $P = (1-K)^2P^- + K^2 r$; set $\mathrm{d}P/\mathrm{d}K = 0$ → $K = P^-/(P^-+r)$; then $P = (1-K)P^-$.
4. **Why is 0.1 µF placed near the power pin?** Trace inductance (~1 nH/mm) makes $Z = 2\pi f L$ dominate at the MHz frequencies of digital edges; 10 mm of trace = 10 nH = 2.2 Ω at 35 MHz → 220 mV droop for a 100 mA edge, vs 22 mV at 1 mm. Placement beats value; ceramics have the lowest ESL; bulk caps cover the low frequencies the local cap cannot.
5. **Quantization SNR of a 12-bit ADC:** $6.02\times12+1.76 = 74.0$ dB (full-scale sine); ENOB of a real 12-bit at 68 dB SINAD: $(68-1.76)/6.02 = 11.0$ bits.
6. **UART tolerance:** 8N1 needs relative baud error < 0.5/9.5 ≈ 5.3 %; ±20 ppm crystal → 0.002 % — irrelevant; a wrong divider (3 % off) is marginal and fails last bits first.
7. **LC resonance:** $L=10\ \mathrm{\mu H}$, $C=100\ \mathrm{pF}$ → $f_0 = 5.03$ MHz; $R=10\ \Omega$ → $Q = 31.6$, $BW = 159$ kHz.
8. **Thermal noise in 1 MHz, 50 Ω, 300 K:** $V_n = 0.91\ \mathrm{\mu V_{rms}}$, $P_n = -114$ dBm.
9. **Scope for a 10 ns edge:** $BW \ge 0.35/(10\ \mathrm{ns}/5) = 175$ MHz.
10. **CMOS pin power:** 10 pF, 100 MHz, 3.3 V → $P = CV^2f = 10.9$ mW (α = 1); halve $V_{DD}$ → quarter the power.
11. **Drift velocity:** 1 A in 1 mm² copper ($n = 8.5\times10^{28}\ \mathrm{m^{-3}}$): $v_d = I/(nqA) = 7.3\times10^{-5}$ m/s — signals travel as fields, not as drifting electrons.
12. **Thévenin of a loaded divider:** 5 V through 10 kΩ, open-circuit output: $V_{Th} = 5$ V, $R_{Th} = 10$ kΩ; a 100 kΩ load then sees $5\times100/110 = 4.55$ V.
13. **RC time constant:** 10 kΩ × 100 nF = 1 ms; 63 % at 1 ms, 95 % at 3 ms, 99.3 % at 5 ms.
14. **Anti-alias corner:** 100 Hz sampling, want attenuation by 50 Hz: 2nd-order RC at $f_c = 30$ Hz → $R = 100$ kΩ, $C = 53$ nF (use 47 nF → 33.9 Hz); 60 Hz interference down ~28 dB.
15. **Kalman steady state:** $q = 0.1$, $r = 1$ cm² → $P_\infty = 0.27$ cm², $K_\infty = 0.27$ — the converged gain, independent of initialization.

---

## Formula index (every equation in this part, by name)

**section 1 Physics:** charge quantization; drift velocity; current density (microscopic Ohm); Drude conductivity; resistance–resistivity; temperature dependence of resistivity; macroscopic Ohm; continuity equation; potential as field line integral.
**section 2 Networks:** KCL; KVL; superposition; Thévenin ($V_{Th}, R_{Th}$); Norton ($I_N, R_N$); maximum power transfer; reflection coefficient / return loss; node analysis ($\mathbf{Gv}=\mathbf{i}$).
**section 3 Energy storage:** parallel-plate capacitance; $Q=CV$; capacitor energy $\tfrac12CV^2$; Faraday emf; inductance $L=N\Phi/I$; $v=L\,\mathrm{d}i/\mathrm{d}t$; inductor energy $\tfrac12LI^2$; RC charging exponential; RC time constant; RL exponential; RL time constant; impedance of R/C/L; series/parallel impedance combination; series resonance $\omega_0=1/\sqrt{LC}$; $f_0=1/(2\pi\sqrt{LC})$; quality factor $Q=\omega_0L/R$; bandwidth $BW=f_0/Q$; damping ratio $\zeta=1/(2Q)$; parallel-tank resonance and $Q$; field energy densities.
**section 4 Filters:** RC low-pass transfer function; cutoff $f_c=1/(2\pi RC)$; RC high-pass transfer function; LC corner $1/(2\pi\sqrt{LC})$; Sallen–Key $\omega_0$; roll-off $-20n$ dB/decade; Bode magnitude $20\log_{10}|H|$; group delay; $Q$–damping–peaking; alias folding $|f-kf_s|$; anti-alias design relation; filter worksheet.
**section 5 Semiconductors:** built-in potential $V_{bi}$; Shockley diode equation; thermal voltage $V_T=kT/q$; Zener regulation / series resistor; BJT $I_C=\beta I_B$; transconductance $g_m=I_C/V_T$; MOSFET triode/saturation; MOSFET conduction loss; CMOS dynamic power $\alpha C V^2 f$; logic-level thresholds; pull-up minimum $R_P$; pull-up rise time $t_r=0.8473 R_P C_b$.
**section 6 Power:** LDO feedback $V_{out}$; dropout $V_{dropout}=V_{BE}+V_{SAT}$; linear efficiency $V_{out}/V_{in}$; linear dissipation $(V_{in}-V_{out})I$; junction temperature $T_J = T_A + P\theta_{JA}$; decoupling path impedance $2\pi f L$; capacitor impedance with ESR/ESL; self-resonant frequency $1/(2\pi\sqrt{L_{ESL}C})$; PDN target impedance; buck duty cycle $D=V_{out}/V_{in}$; inductor ripple $\Delta I_L$; output ripple $\Delta I_L/(8fC)+\Delta I_L\cdot ESR$; buck efficiency; inrush $I=V/R$; charge energy $\tfrac12CV^2$; PSRR; system power budget.
**section 7 ADC:** Nyquist criterion $f_s>2B$; sinc reconstruction; alias mapping; LSB step $\Delta=V_{FS}/2^N$; quantization rms $\Delta/\sqrt{12}$; $\mathrm{SNR}=6.02N+1.76$ dB; ENOB; oversampling gain $10\log_{10}M$; aperture error $(\mathrm{d}v/\mathrm{d}t)t_j$; jitter SNR $-20\log_{10}(2\pi f t_j)$; acquisition $\tau=R_{sw}C_{SH}$; composite SNR budget; effective noise bandwidth $\pi f_c/2$.
**section 8 Serial:** bit rate vs baud; bit period $T_b=1/\text{baud}$; frame capacity; 16× oversampling; BER $Q(\sqrt{2E_b/N_0})$; Q-function; baud drift $N_{bits}\varepsilon<0.5$; ppm tolerance; frame-error probability $1-(1-p)^N$; parity undetected-error probability; lumped-vs-distributed $\tau_p$ vs $t_r/3$.
**section 9 Signal processing:** Nyquist of the frame stream; windowed mean; standard error $\sigma/\sqrt{N}$; decimation anti-alias $f_c\le f_s/2M$; moving average; MA Dirichlet kernel and nulls; EMA recursion and time constant; 1-D Kalman predict; Kalman gain $P^-/(P^-+r)$; Kalman state/covariance update; steady-state $P_\infty$; 4-state CV transition matrix $\mathbf{F}$; matrix predict/update; process/measurement noise tuning; coasting; alpha-beta update; nearest-neighbor cost and gate; Mahalanobis distance and $\chi^2$ gate.
**section 10 Noise:** Johnson–Nyquist $V_n=\sqrt{4kTRB}$; available noise power $kTB$; induced loop EMF $\mathrm{d}\Phi/\mathrm{d}t$; shielding effectiveness $20\log_{10}(E_0/E_1)$; skin depth $\delta=\sqrt{\rho/\pi f\mu}$; absorption loss $8.686\,t/\delta$; ESD peak current $V/R$; crosstalk coupling; rule-of-three FER bound $3/n$; BER bound from zero errors; discrimination procedure; frame/parity error probabilities; common-mode margin.
**section 11 Thermal:** Joule heating $I^2R$; derating; Arrhenius acceleration factor; MTBF $=1/\lambda$; series failure rates; exponential reliability $e^{-t/\mathrm{MTBF}}$; thermal resistance network $\theta_{JA}=\theta_{JC}+\theta_{CS}+\theta_{SA}$.
**section 12 Measurement:** rise time–bandwidth $t_r=0.35/BW$; rise-time error quadrature; 5× scope rule; sample rate $\ge 4BW$; record length $T=N/f_s$; ground-lead resonance; probe loading pole.

---

## Epilogue — the signal chain end to end

One pass through the whole system, with the governing equation at each stage:

1. **Physics (section 1):** electrons drift at mm/s under $\vec{J}=\sigma\vec{E}$; copper's $\rho=1.68\times10^{-8}\ \Omega\cdot$m makes harness losses milliohms — wires are nearly ideal *conductors* but imperfect *grounds* (shared $IR$ drops couple noise).
2. **Regulation (section 6):** 5 V wall → AMS1117 → 3.3 V at $\eta = V_{out}/V_{in} = 66\%$, $P_{diss} = (V_{in}-V_{out})I$ — 0.85 W at 500 mA, the heat you feel; own ≥1 A rail isolates the radar's burst currents from the MCU (section 6.4).
3. **Decoupling (section 6.5):** bulk + 0.1 µF ceramics at pins hold the rail during nanosecond edges, because $Z=2\pi fL_{path}$ makes distant capacitance useless above a few MHz.
4. **Radar front end (vendor's domain, section 7.6):** FMCW chirp → mix → MHz IF → on-chip ADC ($\Delta = V_{FS}/2^N$, $\mathrm{SNR}=6.02N+1.76$ dB) → FFT/phase extraction → heart/breath/distance values. None of this analog chain leaves the module.
5. **Serialization (section 8):** values framed into TinyFrame packets, shifted out at 115200 baud ($T_b = 8.68\ \mathrm{\mu s}$), 8N1, no parity (checksums instead), 16× oversampled at the receiver; capacity 11 520 B/s vs demand 1702 B/s = 14.8 % utilization; clock error tolerance ±2.6 % per end vs ±0.002 % crystal reality.
6. **Link integrity (section 10):** Johnson noise at µV level, EMI at mV level, margins at hundred-mV level — the stack that yields 0 bad checksums in 1550 frames ($\mathrm{FER}_{95\%} < 1.9\times10^{-3}$).
7. **Host acquisition (section 7–section 8):** FTDI (COM11) or USB CDC (COM9, VID 0x303A) delivers bytes; opening COM9 toggles DTR/RTS → EN/GPIO9 → C3 reset (esptool auto-boot wiring) — a documented, deterministic quirk, absorbed by the app's reconnect logic.
8. **Discrete-time processing (section 9):** 102.6 frames/s ≫ 2×3 Hz Nyquist for heart; rolling 60 s windows ($\sigma_{\bar x}=\sigma/\sqrt N$) for KPIs; decimation with anti-aliasing for charts; 1-D Kalman ($K = P^-/(P^-+r)$) for smoothing, 4-state CV Kalman ($\mathbf{F}$, $\mathbf{Q}$, $\mathbf{R}$) in `fusion.py` for tracks; greedy 0.6 m-gated association for ≤ 3 targets.
9. **Validation (section 12):** byte counters + checksums over hours, not scope shots of single frames — the instrument matched to the statistical, data-layer question being asked.

Each arrow above is a formula in this document; each design choice is one of its worked examples.

---

---

*Sources consulted (beyond project-internal docs): [ADI MT-001 quantization SNR](https://www.analog.com/media/en/training-seminars/tutorials/MT-001.pdf) · [ADI MT-229](https://www.analog.com/media/en/training-seminars/tutorials/MT-229.pdf) · [ADI MT-003 ENOB](https://www.analog.com/media/en/training-seminars/tutorials/MT-003.pdf) · [ADI MT-007 aperture](https://www.analog.com/media/en/training-seminars/tutorials/MT-007.pdf) · [TI AN-236 sampling theorem](https://www.ti.com/lit/pdf/snaa079) · [TI Precision Labs UART](https://www.ti.com/content/dam/videos/external-videos/zh-tw/9/3816841626001/6313217959112.mp4/subassets/uart_protocol_overview_and_error_sources_0.pdf) · [Infineon UART component](https://www.infineon.com/assets/row/public/documents/cross-divisions/396/infineon-component-uart-v2.50-software-module-datasheets-en.pdf) · [allaboutcircuits: UART baud accuracy](https://www.allaboutcircuits.com/technical-articles/the-uart-baud-rate-clock-how-accurate-does-it-need-to-be) · [Espressif boot mode selection (ESP32-C3)](https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html) · [UMW AMS1117 datasheet](https://www.umw-ic.com/static/pdf/97f48ff83d3c89a0ab54538a9382e2eb.pdf) · [ADI LDO fundamentals](https://www.analog.com/en/lp/001/fundamentals-of-ldo-design-and-applications.html) · [TI SLVA477 buck power stage](https://www.ti.com/lit/an/slva477c/slva477c.pdf) · [ADI buck tutorial](https://www.analog.com/en/resources/technical-articles/dc-to-dc-buck-converter-tutorial.html) · [TI decoupling capacitors](https://www.ti.com/content/dam/videos/external-videos/de-de/9/3816841626001/6313253251112.mp4/subassets/notes-decoupling_capacitors.pdf) · [Microchip power/decoupling](https://ww1.microchip.com/downloads/en/DeviceDoc/power.pdf) · [Murata ESR/ESL frequency characteristics](https://article.murata.com/en-global/article/impedance-esr-frequency-characteristics-in-capacitors) · [MIT 6.012 CMOS power](https://ocw.mit.edu/courses/6-012-microelectronic-devices-and-circuits-fall-2009/9181057dd1fc814055e9f56f32d91cfa_MIT6_012F09_lec16_scaling.pdf) · [Harris & Harris CMOS VLSI power](https://pages.hmc.edu/harris/cmosvlsi/4e/lect/lect7.pdf) · [TI SCAA035 CMOS power](https://www.ti.com/lit/an/scaa035b/scaa035b.pdf) · [TI SLVA689 I²C pull-ups](https://www.ti.com/lit/pdf/slva689) · [ESP32-WROOM logic levels](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf) · [kalmanfilter.net 1-D Kalman](https://kalmanfilter.net/kalman1d_pn.html) · [UIUC Kalman derivation](https://courses.physics.illinois.edu/ece420/sp2022/7_UnderstandingKalmanFilter.pdf) · [Wikipedia alpha-beta filter](https://en.wikipedia.org/wiki/Alpha_beta_filter) · [Wikipedia bit error rate](https://en.wikipedia.org/wiki/Bit_error_rate) · [Baylor BPSK BER](https://web.ecs.baylor.edu/faculty/dong/elc4350/DigitalModulation_Handout.pdf) · [Stanford EE252 thermal noise](https://web.stanford.edu/class/ee252/handouts/antenna_noise.pdf) · [Wikipedia maximum power transfer](https://en.wikipedia.org/wiki/Maximum_power_transfer_theorem) · [Toronto ECE Thévenin/Norton](https://www.eecg.toronto.edu/~johns/ece331/topicSummaries/thevNort.pdf) · [UT Austin Drude/Ohm](https://web2.ph.utexas.edu/~vadim/Classes/2017f/Ohm.pdf) · [Stanford transient response](https://web.stanford.edu/class/archive/engr/engr40m.1178/slides/transient.pdf) · [Penn Physics 364 RC transients](https://www.hep.upenn.edu/Classes/Phys364_fall15/handouts/transients.pdf) · [UC Davis RLC resonance/Q](https://122.physics.ucdavis.edu/sites/default/files/files/Electronics/resonance_qfactr.pdf) · [MIT 6.071 filters](https://ocw.mit.edu/courses/6-071j-introduction-to-electronics-signals-and-measurement-spring-2006/21e9fbf2dd2229133864f1baac0b6335_12_filters.pdf) · [ADI analog filters chapter 8](https://www.analog.com/media/en/training-seminars/design-handbooks/basic-linear-design/chapter8.pdf) · [TI SLVA630 buck ripple](https://www.ti.com/lit/an/slva630a/slva630a.pdf) · [ADI SAR vs ΔΣ](https://www.analog.com/en/resources/technical-articles/precision-sar-sigma-delta-converters.html) · [TI SAR & delta-sigma basics](https://www.ti.com/content/dam/videos/external-videos/en-us/8/3816841626001/6273976070001.mp4/subassets/sar-delta-signma-adcs-understanding-basic-operation-presentation.pdf) · [Tektronix probe primer BW/rise-time](https://www.tek.com/en/documents/whitepaper/abcs-probes-primer) · [Fluke BW–rise-time](https://www.fluke.com/en-in/learn/blog/oscilloscopes/what-is-the-relationship-between-oscilloscope-bandwidth-and-waveform-rise-time) · [R&S serial debug with scope](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html) · [TI SLLA268 ground noise](https://www.ti.com/lit/an/slla268/slla268.pdf) · [Microchip EMI/EMC/ESD app note](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/00002587A.pdf) · [NIST Arrhenius](https://www.itl.nist.gov/div898/handbook/apr/section1/apr151.htm) · [CDE reliability/MTBF](https://www.cde.com/resources/technical-papers/reliability.pdf) · [Drude/Ohm lecture (UT Austin)](https://web2.ph.utexas.edu/~vadim/Classes/2017f/Ohm.pdf) · [MIT OCW3.225 conductivity](https://ocw.mit.edu/courses/3-225-electronic-and-mechanical-properties-of-materials-fall-2007/386e36fc0277bd2f6cb8e49e14d0882d_lecture_1.pdf).*




