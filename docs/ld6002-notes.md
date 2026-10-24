# HLK-LD6002 — 60 GHz Vitals Radar Notes
_Sources: Hi-Link spec sheet V1.1, communication protocol V1.3, user manual + ruvnet/RuView docs_

## Spec sheet
- Chip: ADT6101P, 58–62 GHz FMCW, 2T2R PCB antenna, Cortex-M3, 1 MB flash
- Output: heart + breath rates + phases, refresh 50 ms, settle time ~1 min
- **Limits: 0.4–1.5 m chest range, max 1 person** (vitals ≠ position — pair with LD2450)
- Accuracy: 90% both, breath 9–48 bpm, heart 60–150 bpm
- Beam: ±60° H and V; mount facing chest height (side or tilted install ok)

## Power — the #1 gotcha
- 3.1–3.5 V (typ 3.3 V), **≤600 mA peak, supply must provide ≥1 A, ripple ≤50 mV**
- ❌ NEVER power from the ESP32 devkit 3V3 pin. Use a real ≥1 A buck rail + decoupling at the module.

## Serial interface
- UART0, 3.3 V logic, **default baud 1382400** (protocol doc) — note: one Hi-Link doc revision says 115200;
  some modules ship at 115200 → make baud a config with fallback
- Frame format = TinyFrame (TF):
  - Header SOF/ID/LEN/TYPE big-endian; DATA payload **little-endian** (castable as float)
  - Checksums (HEAD_CKS / DATA_CKS): XOR all field bytes, then invert (~XOR)
- Message types (all upstream-reported, one-way):
  - `0x0A13` phase (total phase, breath phase — 2× float)
  - `0x0A14` breath rate (float bpm)
  - `0x0A15` heart rate (float bpm)
  - `0x0A16` target distance (uint32 flag + float range)
  - `0x0A17` tracked position (x, y, z floats)
  - Other: `0x0F09` presence, `0x0A04` person position, `0xFFFF` fw status query/return, `0x3000` OTA
- Boot config: **P19 (Boot1, pin 3) low at power-on** → runs from internal flash (idle run mode)

## Wiring (ESP32 classic)
| LD6002 | ESP32 |
|---|---|
| 3V3 (pin 1) | external ≥1 A 3.3 V rail |
| GND (pin 2) | GND (common) |
| P19 (pin 3) | GND (Boot1 low) |
| TX2 (pin 4) | n/c |
| AIO1 (pin 5) | n/c |
| SCL0 (pin 6) | n/c |
| TX0 (pin 7) | ESP32 GPIO16 (RX2) |
| RX0 (pin 8) | ESP32 GPIO17 (TX2, only for config) |

- Default classic ESP32 pin pair 16/17 is safe on WROOM boards (GPIO16/17 block WROVER / PSRAM only).
- Higher UART baud options up to 5 Mbps exist if needed; 1382400 works: 80 MHz APB ÷ 1382400 ≈ 57.9.

## Firmware strategy (planned, not written)
- Bit rate is no issue for any ESP32 (classic/C3/S3) — parser is a tiny C state machine.
- ⚠️ Real trap = UART RX FIFO is only 128 B → at 1382400 baud it fills in ~9 ms.
  Use interrupt/event-driven drain (UART driver events → ring buffer) — NOT delay-loop polling.
  TinyFrame framing is self-syncing (SOF+TYPE+checksums) so mid-stream attach is safe.
- Output target: forward parsed `{heart_bpm, breath_bpm, range}` frames over UDP/HTTP
  toward RuView sink, or bridge into RuView's mmWave pathway (their kit uses MR60BHA2 —
  check which protocol RuView's mmwave ingest expects before writing the bridge).

## Validation sequence
1. HLK GUI tool over a **Linux/FTDI-class USB-UART adapter** (⚠️ CP210x adapters fail at 1382400 — silent fail, looks like "no radar")
2. Sit ~60 cm facing antenna; after ~1 min settle expect ~12–20 bpm breath, ~60–100 bpm heart
3. Then test ESP32 parsing loop reading the same stream
4. Eventually wire into RuView fusion + verify frames upstream

## Extras
- Supports OTA (Type 0x3000) — content: objectives/paths unknown, defer
- Reserves IO/comm interfaces for secondary development; GUI tool from Hi-Link for desktop check

## ✅ VERIFIED ON HARDWARE (2026-10-22, unit in D:\Ruview_v1)
Measured with FTDI FT232RL → Windows COM11, module on own AMS1117 rail, P19→GND.

- **Baud is 115200 8N1 — NOT 1382400.** Every earlier "radar is silent" result was this.
  Signature of listening at 1382400 on a 115200 stream: a flood of `0x00` bytes
  (12× oversampling turns each low bit into a run of framing-error zeros).
- Frame layout confirmed: `01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK(~XOR hdr) | payload | PCK(~XOR payload)`
- **All payload floats are LITTLE-endian**, including distance.
- Observed types and payloads (10 Hz message set):
  | TYPE | LEN | Payload |
  |---|---|---|
  | `0x0A38` | 1 | status: 0=empty, 1=person, 2=measuring |
  | `0x0A18` | 2 | state (`01 00` = person) |
  | `0x0F09` | 2 | quality/validity (`01 00`) |
  | `0x0A16` | 8 | `u32 flag` + **f32 LE distance (cm)** — e.g. 51.7, 57.4, 63.1, 68.9, 80.4 |
  | `0x0A15` | 4 | **f32 LE heart rate [bpm]** — measured 78…127 |
  | `0x0A14` | 4 | **f32 LE breath rate [rpm]** — measured 1…22 |
  | `0x0A17` | 8 | 2 × f32 LE phase pair |
  | `0x0A04` | 20 | u32 + 2 × f32 LE phase pair + u32 |
  | `0x0A13` | 12 | phase block |
  | `0x0100` | var | **ASCII module text** ("heart rate = 87.000000 ", "invalid = N") |
- Empty-room behavior: all payloads zero with status 0 — looks "dead" in a hex dump.
- Settle: breath rate locks slowest (needs steady seated posture; 30–60 s).
- **Vendor RadarGui.exe (wxWidgets) crashes with an unhandled exception on this unit**
  even after disabling TopView/SideView/FallDetection charts (it expects point-cloud/range
  data this vitals-only module never sends). Use our own decoder instead:
  `tools/ld6002/monitor/ld6002_view.py COM11 115200`
- Working sketches now at 115200: `LD6002_FTDI`, `LD6002_LIB`, `LD6002_LOOP`;
  IDF bridge `main.c` `RADAR_BAUD = 115200`. config.ini baud was corrected to 115200.
