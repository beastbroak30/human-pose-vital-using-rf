# Hardware reference — RuView bench

Every component in the RuView Vitals bench, what it is, how it is wired, what was
measured and what to watch out for. Facts marked **verified** were measured on this
bench; the rest comes from the vendor documentation linked at the bottom.

Last updated: 2026-10-24.

---

## 1. Bill of materials

| # | Part | Role | Interface | Where |
|---|------|------|-----------|-------|
| 1 | **Hi-Link HLK-LD6002** (60 GHz) | Vital signs: heart rate, breath rate, distance | UART 115200 8N1, 3.3 V TTL | COM11 via FTDI |
| 2 | **Hi-Link HLK-LD2450** (24 GHz) | Presence / tracking: up to 3 targets, x/y/speed | UART 256000 8N1, 5 V supply | COM9 via ESP32-C3 |
| 3 | **ESP32-C3 SuperMini** | RuView node: parses LD2450, emits RuView packets over USB CDC | USB 2.0 FS (CDC) | COM9 (`303a:1001`) |
| 4 | **FTDI FT232RL** USB-UART adapter | Host link for the LD6002 | USB 2.0 FS | COM11 (`0403:6001`) |
| 5 | **AMS1117-3.3 regulator module** | Dedicated, quiet rail for the LD6002 | 5 V in → 3.3 V out | Radar power |
| 6 | **5 V wall charger** | Source for the AMS1117 rail | USB-A / barrel | Bench |
| 7 | **USB-C data cable** | C3 → PC (must be a *data* cable) | USB | COM9 |
| 8 | **USB-A→mini-USB cable** | FTDI → PC | USB | COM11 |
| 9 | Host PC (Windows 11) | Runs RuView Vitals, flashes the C3 | — | Wi-Fi `192.168.1.39` |

Nothing else is on the bench: no external antenna, no level shifters, no
oscilloscope. All radar wires are **soldered** (no breadboard) after the first
week of intermittent-link debugging.

---

## 2. Hi-Link HLK-LD6002 — 60 GHz vitals radar

**Verified on this bench**

- UART **115200 8N1**, no flow control. The `1382400` figure in older vendor
  notes is wrong for this unit: reading a 115200 stream at 1382400 produces a
  pure `0x00` flood (fixture `com11_capture.bin`: 32 098 zero bytes, 0 frames).
- Stream: ~**1.7 kB/s**, ~**102 frames/s**, 10 valid frames per message group.
- Live measurement: heart **71 bpm**, breath **11–21 rpm**, distance **28.7 cm**,
  status `Measuring`, **0 bad checksums / 0 dropped bytes** over 1550 frames.
- Frame format: TinyFrame, `SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE |
  HCK (~XOR of first 7 bytes) | payload[LEN] | PCK (~XOR of payload)`.
  Header big-endian, **payload scalars little-endian**.
- Invariant across every capture: `distance == 0 ⟺ flag == 0`, i.e. zero means
  "not measuring". The app filters these so charts show gaps, not false drops.

**Physical**

- Supply **3.3 V**, on its **own AMS1117 rail with ≥1 A** available. Never power
  it from a devkit `3V3` pin — the current spikes brown the rail out and the
  UART dies mid-frame.
- P19 is soldered directly to GND (module ground/enable).
- Nominal range **0.4–1.5 m**; the live 28.7 cm reading is below spec — treat
  anything under ~40 cm as "too close", not as a distance error.
- One person only. Breath needs **30–60 s of stillness** and reads 0 before it
  locks; heart locks within a few seconds.

**Wiring**

| LD6002 | FTDI FT232RL |
|--------|--------------|
| 5V (module input, fed by AMS1117 output 3.3 V rail per board variant) | — |
| 3V3 | 3V3 |
| GND | GND |
| TX | RX |
| RX | TX |

> Note: the LD6002 breakout is fed from the dedicated AMS1117 **3.3 V** output;
> the AMS1117 input comes from the 5 V wall charger. The FTDI `3V3` pin is only
> the reference for the UART, not the radar supply.

---

## 3. Hi-Link HLK-LD2450 — 24 GHz tracking radar

**Verified on this bench**

- UART **256000 8N1**; measured **~11 fps** (datasheet says ~10 fps).
- Frame `AA FF 03 00` + **24-byte payload** (3 targets × 8 B) + `55 CC`
  = **30 bytes**.
- Per target: `x` i16, `y` i16, `speed` i16, `resolution` u16, all little-endian.
- **Sign is bit 15 sign/magnitude, not two's complement**:
  - `x`, `speed`: bit15 = 1 → `raw − 0x8000` (positive); bit15 = 0 → `−raw`.
  - `y`: always `raw − 0x8000`.
  - an all-zero slot means "no target".
- Coordinate frame: **origin at the antenna**, `x` lateral (−5.5 m … +5.5 m,
  positive = right of the sensor), `y` forward (**0 … 8 m**), speed in cm/s
  (positive = approaching).
- The `68 01` field (360 mm) is the fixed distance-gate resolution; ignore it.
- Live: target at (226, 329) mm, nearest 39.9 cm, fused `mmwave_distance`
  38.8 cm, 1 target, presence + motion flags.

**Physical**

- Supply **5 V**, >200 mA average. Powered from the C3 SuperMini **VBUS 5 V**
  pad, common ground with the C3.
- Do not run it from 3.3 V: it boots but the RF section misbehaves.
- Install upright, antenna facing the room, no metal within ~10 cm of the
  radome.

**Wiring to the ESP32-C3**

| LD2450 | ESP32-C3 SuperMini | Note |
|--------|--------------------|------|
| 5V | 5V (VBUS) | radar draws >200 mA |
| GND | GND | common ground, mandatory |
| TX | GPIO1 (UART1 RX) | 3.3 V TTL, no divider needed |
| RX | GPIO0 (UART1 TX) | only used for vendor config mode |

GPIO2/8/9 are **strapping pins** and are deliberately left free; GPIO8 is the
onboard blue LED.

---

## 4. ESP32-C3 SuperMini — RuView node

**Verified**

- `USB\VID_303A&PID_1001`, MAC `38:44:BE:46:6D:28`, 4 MB XMC flash, chip rev
  v0.4, USB-Serial/JTAG (native USB, no bridge chip).
- Runs `firmware/c3_ld2450_node` (ESP-IDF 5.5.5): UART1 → parser task → frame
  queue → publisher task → USB CDC. Emits **only upstream RuView packets**:
  `0xC5110002` vitals (32 B, 1 Hz), `0xC5110003` features (48 B, every radar
  frame ≈ 11 Hz), `0xC5110004` fused (48 B, 1 Hz).
- Live 8 s probe: **0 resync, 0 bad frames, 0 dropped, 0 USB drops**, ~112 B/s.
- USB CDC baud rate is irrelevant; the host can open it at any rate.
- Opening the port asserts DTR/RTS and **resets the C3** — counters restart.
- Onboard LED: single blue LED on **GPIO8, active low** (there is no RGB LED on
  this board revision). Codes: 3 boot flashes, 400 ms blink = no radar data,
  40 ms per 2 s = idle, double-blink = 1 target, triple-blink = 2–3 targets,
  100 ms blink = error.

**Power / flashing**

- Powered and flashed over the same USB-C port; no external supply needed.
- Flash from **Windows esptool** (`C:\Python314\python.exe -m esptool`,
  v5.4.0). WSL cannot see COM9 without `usbipd attach`, and `usbipd` is flaky
  (`vhci_hcd` disconnects, URB −104) — flashing works, streaming does not.
- Flash offsets (4 MB, single-app table): `0x0` bootloader, `0x8000` partition
  table, `0x10000` app. A full `erase_flash` wipes the `csi_cfg` NVS namespace,
  so always re-apply the provisioning flags afterwards.
- Use a **data** USB-C cable. Charge-only cables enumerate nothing.

---

## 5. FTDI FT232RL — LD6002 host link

**Verified**

- `FTDIBUS\VID_0403+PID_6001+A50285BIA` → **COM11**.
- 3.3 V TTL levels selected (the LD6002 is not 5 V tolerant on UART).
- 115200 8N1, no flow control.
- Do **not** open COM11 while the LD6002 is streaming from another process; the
  second open steals bytes and looks like a checksum storm.
- A stale **COM10** entry in the registry belongs to an absent
  FTDI-passthrough C3 (MAC `8C:FD:49:54:F8:50`). Ignore it; always check
  VID/PID before opening a port.

**Wiring**

| FT232RL | LD6002 |
|---------|--------|
| TXD | RX |
| RXD | TX |
| GND | GND |
| 3V3 | 3V3 (reference only) |

---

## 6. Power distribution

```
5 V wall charger ──► AMS1117-3.3 module ──► LD6002 (3V3, GND)
                                     └────► FTDI 3V3 reference

PC USB-C ──► ESP32-C3 SuperMini ──► VBUS 5 V ──► LD2450 (5V, GND)
                                  └─ GPIO1/GPIO0 ◄──► LD2450 TX/RX
```

Rules that were learned the hard way:

1. The LD6002 gets its **own** regulator. Sharing the C3's 3V3 rail caused
   brown-out resets and truncated frames.
2. The LD2450 runs from **5 V**; the C3's 3V3 LDO cannot supply its peaks.
3. Both radars need a solid common ground with their UART partner. Soldered
   joints, not dupont wires.
4. Never hot-plug the radar UART while the host is streaming: the parser will
   resync, but the first frames after re-plug are garbage by definition.

---

## 7. Host environment

- Windows 11, Wi-Fi IPv4 **192.168.1.39** (SSID `beastbroak30`).
- Python 3.14.7 (`C:\Python314`), `uv` 0.12.16
  (`C:\ProgramData\chocolatey\bin\uv.exe`).
- App runtime: `uv run python -m ruview_vitals` from `D:\Ruview_v1\app`.
- ESP-IDF 5.5.5 in WSL Ubuntu-24.04 (`~/esp/esp-idf`) for firmware builds;
  Windows esptool for flashing.
- Windows Firewall blocks inbound UDP 5005 on the *Public* profile — only
  relevant when the node's optional Wi-Fi/UDP output is enabled.

---

## 8. Port map (as of 2026-10-24)

| Port | Device | VID:PID | Typical use |
|------|--------|---------|-------------|
| COM9 | ESP32-C3 SuperMini (RuView node) | `303A:1001` | LD2450 tracking page |
| COM11 | FTDI FT232RL (LD6002) | `0403:6001` | Vitals page |
| COM10 | stale registry entry, device absent | — | ignore |

`Source = Auto` in the app picks the RuView path when the port VID is `0x303A`
and the LD6002 path otherwise.

---

## 9. References

- HLK-LD2450 operation manual (framing, sign-magnitude coordinates, coordinate
  range): <https://d.hlktech.net/download/HLK-LD2450/1/HLK-LD2450%20operation%20manual.doc..pdf>
- HLK-LD2450 user guide, English (wiring, 256000 8N1, 10 fps):
  <https://seengreat.com/upload/file/2026/223/LD2450%20User%20Guide%20en.pdf>
- Hi-Link Q&A — origin at the antenna, x ±5.5 m, y 0–8 m:
  <https://ask.hlktech.com/question/147012.html>
- ESP32-C3 datasheet (strapping pins, GPIO map):
  <https://www.espressif.com/sites/default/files/documentation/esp32-c3_datasheet_en.pdf>
- ESP-IDF UART driver docs:
  <https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32c3/api-reference/peripherals/uart.html>
- FT232RL datasheet:
  <https://ftdichip.com/wp-content/uploads/2020/08/DS_FT232R.pdf>
- AMS1117 datasheet:
  <https://www.advanced-monolithic.com/pdf/ds1117.pdf>
