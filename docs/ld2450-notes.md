# HLK-LD2450 (24 GHz) + RuView node — verified notes

Last verified: 2026-10-24 on real hardware. Everything below was measured, not inferred;
the sensor-side framing was re-checked against the Hi-Link V1.03 protocol doc and an
independent open-source parser before coding.

## 1. Bench

| Item | Value |
|---|---|
| MCU | ESP32-C3 SuperMini (black), `USB\VID_303A&PID_1001`, MAC `38:44:BE:46:6D:28` |
| Port | **COM9** (USB-Serial/JTAG), 4 MB XMC flash, rev v0.4 |
| Radar UART | **256000 8N1**, no flow control |
| Wiring | radar TX→GPIO1, radar RX→GPIO0, radar 5 V→VBUS 5 V, GND common |
| LED | onboard **blue, GPIO8, active-low** (no RGB on this board) |
| Host | Windows 11, Wi-Fi 192.168.1.39, target UDP `:5005` |

The LD2450 draws >200 mA bursts: power it from VBUS 5 V, never the 3V3 rail.

## 2. Sensor framing (verified)

```
AA FF 03 00 | 24-byte payload (3 × 8 B) | 55 CC      -> whole frame = 30 B
```

Per target record (all little-endian):

| Bytes | Field | Decode |
|---|---|---|
| 0-1 | x | `raw & 0x7FFF` mm; `raw & 0x8000` → **negative** |
| 2-3 | y | raw − 0x8000, mm |
| 4-5 | speed | `raw & 0x7FFF` cm/s; `raw & 0x8000` → **negative** |
| 6-7 | resolution | mm |

**Sign is a flag, not two's complement.** hi-link/arduino libs agree; a plain
`signed int16` decode gives wrong coordinates for negative x.

An all-zero slot means "no target". A frame with all three slots zero is a valid
"nobody" frame and must still be published (presence goes false).

Worked example: `AA FF 03 00 | 0E 03 B1 86 10 00 40 01 | 00×16 | 55 CC`
→ x = −782 mm, y = 1713 mm, speed = −16 cm/s, resolution = 320 mm.

Measured rate: **~11 fps** (10.8–11.3 fps over 4.3 s), 30 B/frame → ~330 B/s.

## 3. Node firmware — `firmware/c3_ld2450_node`

ESP-IDF 5.5.5, target `esp32c3`, FreeRTOS tick 1000 Hz, console on UART0 so the
USB CDC carries **only** RuView packets (plus `#`-prefixed text replies).

Architecture: UART event queue (ring 4096, queue 32) → `ld_uart` task (parser) →
frame queue (16) → `rv_pub` task (encode + USB/UDP) → `rv_cmd` task (text
channel). Publisher never blocks on UART; UART task never touches USB.

### Packet types (upstream RuView, no custom magic)

| Magic | Size | Struct | Payload |
|---|---|---|---|
| `0xC5110002` | 32 B | `<IBBHIbB2xffII` | presence/occupancy vitals |
| `0xC5110003` | 48 B | `<IBBHq8f` | ADR-069 feature vector |
| `0xC5110004` | 48 B | `<IBBHIbBBBffIfffBBHI` | fused vitals + mmWave fields |

Mapping:

* vitals/fused `flags`: bit0 presence, bit1 fall (always 0), bit2 motion
  (|speed| ≥ 5 cm/s), bit3 mmWave present (fused only).
* `n_persons` = active target count; `motion_energy` = mean |speed| cm/s;
  `presence_score` = n/3.
* fused `mmwave_distance` = nearest target's Euclidean distance, cm;
  `mmwave_targets` = n; `mmwave_confidence`/`fusion_confidence` = 100 if n > 0.
* fused `mmwave_type` = **2 (LD2410)** — upstream `mmwave_type_t` has no LD2450
  member; 2 is the 24 GHz Hi-Link presence/distance type. Documented deviation.
* features `f0..f5` = x1,y1,x2,y2,x3,y3 in mm; `f6` = n; `f7` = mean |speed| cm/s.
  LD2450 has no per-target speed beyond the frame value, so only the mean is sent.
* Heart/breath fields are always 0 (this sensor cannot measure them). Do not
  render them as 0 bpm; the app must show "n/a" for a tracking-only source.

Cadence: features on every frame (~11 Hz); vitals + fused every
`CONFIG_RV_VITALS_PERIOD_MS` (1000 ms) → ~112 B/s.

### LED codes (single blue, active-low)

| State | Pattern |
|---|---|
| boot | 3 × 140 ms flash + 700 ms gap |
| no data | 400 ms on / 400 ms off |
| idle (0 targets) | 40 ms blink every 2 s |
| tracking 1 | double-blink 50/150/50, then 750 ms gap |
| tracking 2-3 | triple-blink 50/120/50/120/50, then 530 ms gap |
| error (UART overflow etc.) | 100 ms on/off for 5 s |

### USB command channel

Newline-terminated ASCII; every reply starts with `# `:

```
stats
cfg show
cfg set ssid <v> | cfg set pass <v> | cfg set ip <v>
cfg set port <n> | cfg set node <n>
cfg wifi on|off
cfg save | cfg reset | reboot
```

Config lives in NVS namespace `csi_cfg`; defaults: node 1, IP 192.168.1.39:5005,
Wi-Fi **off**, no SSID/password. `cfg wifi on` needs `cfg save` + reboot.

### Build / flash

```powershell
# build (WSL)
wsl -d Ubuntu-24.04 bash -lc "source ~/esp/esp-idf/export.sh && cd /mnt/d/Ruview_v1/firmware/c3_ld2450_node && idf.py build"

# flash from WINDOWS (WSL cannot see COM9 without usbipd)
cd D:\Ruview_v1\firmware\c3_ld2450_node
C:\Python314\python.exe -m esptool --chip esp32c3 --port COM9 -b 460800 ^
  --before default-reset --after hard-reset write-flash --flash-mode dio ^
  --flash-freq 80m --flash-size 4MB ^
  0x0 build\bootloader\bootloader.bin ^
  0x8000 build\partition_table\partition-table.bin ^
  0x10000 build\c3_ld2450_node.bin
```

Gotchas:

* `sdkconfig.defaults` is only read when `sdkconfig` does not exist; changing
  flash size later requires editing `sdkconfig` (or deleting it) — otherwise
  esptool keeps flashing a 2 MB header on a 4 MB part.
* Opening COM9 with DTR/RTS asserted resets the C3; counters restart.
* USB CDC baud is irrelevant (it is not a UART). The radar UART is 256000.

### Verified live run (2026-10-24)

8 s probe: features 11 fps, vitals+fused 1 Hz, **0 resync, 0 bad frames,
0 dropped, 0 USB drops**; target at (226, 329) mm → nearest 39.9 cm;
fused `mmwave_distance` 38.8 cm (sampling offset), `n=1`, flags presence+motion.

## 4. Host-side decoder

`app/src/ruview_vitals/ruview_proto.py` (stdlib only): `RuViewParser.feed()`
returns `VitalsPacket` / `FusedPacket` / `FeaturePacket`; magic-driven resync;
bounded buffer. Fixture: `D:\Ruview_v1\fixtures\ruview_ld2450_6s.bin` (3792 B).
Tests: `app/tests/test_ruview_proto.py` (24 cases, includes live-capture asserts).

Ad-hoc probe: `python tools/ld2450/rv_stream_probe.py --port COM9 --seconds 8`.
