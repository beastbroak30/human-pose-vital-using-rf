# HLK-LD2450 Research — 2026 Update

**Status:** research note only. No firmware or app code changed.
**Date:** 2026-10-27
**Scope:** HLK-LD2450 24 GHz tracking radar, official protocol, independent implementations, our decoder, multi-target UI practice, node serial load, and the adjacent RuView packet contract.

All URLs below were accessed on **2026-10-27** unless stated otherwise.

---

## TL;DR

- The official wire format is still the 30-byte, 256000 8N1 frame: `AA FF 03 00` + 3 x 8-byte targets + `55 CC`.
- Official units are **x/y in mm** and **speed in cm/s**. The premise that x/y are centimetres is wrong. Our firmware stores `x_mm`, `y_mm`, `speed_cms`; there is no 10x unit bug.
- X and speed are **sign-magnitude**, not two's complement: bit 15 set means positive; bit 15 clear means negative.
- Y is **offset**: `y_mm = y_raw - 0x8000`. The v1.03 table's "signed" label is inconsistent with its own examples; the 2026 User Guide explicitly says Y is always positive and uses `Y - 0x8000`.
- Our decoder is correct for normal forward targets, but not robust: `y_raw < 0x8000` becomes `-31986`, the activity test only rejects an all-zero slot, and only 30-byte frames are parsed.
- The largest system-level problem is adjacent to the decoder: our `0xC5110003` ("features") and `0xC5110002` ("vitals") payloads do **not** match upstream RuView semantics. The local app works because both ends use the same custom layout; an upstream server will misread it.
- Recommended priority: fix the docs/sign wording, add firmware validity gates and tests, then resolve the upstream packet contract. Single-target 14/22-byte frames, sensor-health metrics, and UI track identity follow.

---

## 1. Current official specification

### 1.1 Physical and RF

| Item | Value | Source |
|---|---|---|
| Sensor | HLK-LD2450, 24 GHz FMCW tracking radar | [protocol v1.03](https://make.net.za/wp-content/datasheets/HLK%20LD2450%20Serial%20Communication%20Protocol%20v1.03.pdf), [2026 User Guide Rev1.1](https://seengreat.com/upload/file/2026/223/LD2450%20User%20Guide%20en.pdf) |
| Targets | Up to 3 simultaneous | protocol v1.03 |
| Detection range | 6 m maximum | protocol v1.03 and 2026 guide |
| Field of view | ±60° azimuth, ±35° pitch | 2026 guide |
| Recommended mount | Wall, 1.5–2 m height | 2026 guide |
| Supply | 5 V, more than 200 mA | protocol v1.03 / vendor guide |
| UART | 256000 baud, 8N1 | protocol v1.03 |
| Frame rate | 10 fps nominal; ~11 fps measured on our unit | protocol v1.03 / live bench |

The current 2026 User Guide still references protocol **V1.03**. No newer protocol revision was found as of 2026-10-27.

### 1.2 Frame layout

```
AA FF 03 00 | target 1 (8 B) | target 2 (8 B) | target 3 (8 B) | 55 CC
```

- Total: **30 bytes**.
- Header byte 2 is `0x03` in the official frame. The Flipper implementation treats it as a target count and supports 1, 2, or 3, producing 14, 22, or 30-byte frames. That shorter-frame behaviour is **not documented in protocol v1.03** and must be captured on our unit before relying on it.
- The official frame always contains three 8-byte slots. An unused slot is encoded as all zero bytes.

### 1.3 Target field decode

Each target record is 8 bytes, all little-endian:

| Offset | Field | Wire type | Unit | Decode | Notes |
|---:|---|---|---|---|---|
| 0..1 | X | uint16 | mm | bit 15 set: `raw - 0x8000`; clear: `-raw` | Sign-magnitude, not two's complement |
| 2..3 | Y | uint16 | mm | `raw - 0x8000` | Valid forward range is 0..6000 mm |
| 4..5 | Speed | uint16 | cm/s | bit 15 set: `raw - 0x8000`; clear: `-raw` | Sign-magnitude; sign meaning is only partly specified |
| 6..7 | Resolution | uint16 | mm | `raw` | Distance-gate size, not target size; vendor says it can be ignored |

The all-zero slot (`x_raw == y_raw == v_raw == 0`) means "no target".

### 1.4 Official examples

| Field | Raw | Decoded | Interpretation |
|---|---:|---:|---|
| X, target 1 | `0x0110` = 272 | `-272 mm` | Bit 15 clear means negative |
| X, target 2 | `0x8ABE` = 35518 | `+2750 mm` | Bit 15 set means positive |
| Y, target 1 | `0x8352` = 33618 | `850 mm` | `33618 - 32768` |
| Speed, positive | `0x8011` = 32785 | `+17 cm/s` | Bit 15 set means positive |
| Speed, negative | `0x0011` = 17 | `-17 cm/s` | Bit 15 clear means negative |
| Resolution | `0x0168` = 360 | `360 mm` | Gate size |
| Resolution | `0x0140` = 320 | `320 mm` | Gate size |

**Y conflict:** Protocol v1.03 describes the 16-bit fields as signed, but its own Y example only works with `Y - 0x8000`; interpreting Y as a signed int16 gives `-31918`, not `850`. The 2026 User Guide resolves the ambiguity by stating that Y is always positive and giving `Y - 0x8000`. For forward targets, the offset decode is the correct one. For `y_raw < 0x8000`, the target is behind the sensor or the record is invalid; do not publish `-31986` as a real position.

### 1.5 Single-target mode and shorter frames

The protocol includes mode commands:

- `0x0080` — single-target mode
- `0x0090` — multi-target mode
- `0x0091` — query current mode

The official v1.03 data-frame section still shows 30 bytes. The Flipper implementation nevertheless parses 14-byte (one target) and 22-byte (two targets) frames, using header byte 2 as the target count. Treat that as an implementation observation, not as an official v1.03 guarantee. Capture the sensor's actual output in single-target mode before adding a parser path.

### 1.6 Coordinate and speed conventions

- The official document defines X and Y as signed values in mm; it does **not** define a display angle.
- ESPHome computes `atan2(-x, y)` and therefore reports positive angles to the **left**.
- Our app and the magicx78 implementation use `atan2(x, y)`, i.e. positive angles to the **right**.
- Both are display conventions, not protocol properties. The important thing is to label the chosen convention and to account for the mounting yaw.
- The speed field has a sign, but the protocol does not clearly define the sign's axis. ESPHome maps positive speed to "moving away". If a velocity vector is drawn, derive direction from position history or the tracker state; do not assume the sign alone gives a full 2D vector.

---

## 2. Independent implementation comparison

| Implementation | X | Y | Speed | Frame lengths | Angle / validity | Notes |
|---|---|---|---|---|---|---|
| **Our `ld2450.c`** | Sign-magnitude, correct | `raw - 0x8000` | Sign-magnitude, correct | 30 B only, exact `03` header | No angle; active only tests all-zero | `y_raw < 0x8000` underflows to `-31986`; origin slot is active |
| **ESPHome dev, 2026.10.0** | Generic sign-magnitude | Generic sign-magnitude | Sign-magnitude, value x10 to mm/s | 30 B | `atan2(-x, y)` = positive left; all-zero block absent | Generic Y decode turns `0x030E` into `-782`; harmless for normal forward targets, wrong behind the sensor |
| **Rust crate `ld2450` 1.0.0** | Generic sign-magnitude | Generic sign-magnitude | Sign-magnitude | 30 B | All-zero block absent | Published 2026-03-03; same Y edge case |
| **Flipper `fz-ld2450-radar`** | Sign-magnitude | `raw & 0x7FFF` | Sign-magnitude | 14 / 22 / 30 B | Header count 1–3; y mask | Y mask is equivalent to `raw - 0x8000` only when bit 15 is set; below that it produces small positive values |
| **`csRon/HLK-LD2450`** | Inverted sign logic | Inverted sign logic | Inverted sign logic | 30 B | N/A | `0x0110` becomes `+272` instead of `-272`; `0x8ABE` becomes `-2750` instead of `+2750` |
| **`RBEGamer/HLK-LD2450`** | Signed wraparound | Signed wraparound | Signed wraparound | 30 B | `resolution != 0` used as validity; `distance = resolution` | Issue #5 claims two's complement, which contradicts the official examples; the resolution-as-distance shortcut is wrong |
| **`magicx78/esphome-ld2450-uart-rmm`** | Sign-magnitude | Offset/mask | Sign-magnitude | 30 B only | `atan2(x, y)` = positive right; active if `x || y` | Sends configuration commands; active test still accepts `(0, 0x8000, 0)` |

### What this comparison establishes

1. **No implementation-independent consensus on angle sign.** The protocol does not define one; the UI must state its convention.
2. **The unit bug does not exist in our code.** X/Y are mm and speed is cm/s on the wire; our fields use those names and the app converts to metres/centimetres for display.
3. **Validity handling is the common weak point.** All-zero-only checks, `x || y` checks, and `resolution != 0` checks are all approximations. A geometric range gate is safer.
4. **Shorter frames are real in at least one implementation but not official in v1.03.** Do not add them based on a repository alone.
5. **Popular code can be wrong.** The csRon sign inversion and the RBEGamer issue #5 two's-complement claim are concrete examples. Follow the official examples and test vectors, not repository popularity.

---

## 3. Units check

| Quantity | Wire | Firmware field | App field | Display | Verdict |
|---|---|---|---|---|---|
| X, Y | mm | `x_mm`, `y_mm` | `features[0..5]` treated as mm | m | Correct; no 10x bug |
| Speed | cm/s | `speed_cms` | `mean_speed_cms` | Not currently shown per target | Correct unit; per-target speed is not forwarded |
| Distance | Computed from mm | `nearest_mm` | `distance_cm = nearest_mm / 10` | cm | Correct |
| Resolution | mm | `res_mm` | Not forwarded | Not shown | Decoded but discarded; documented as a gate size |

The user-facing impression that values are "10x wrong" can come from reading the wire as centimetres. It is not a code scaling bug. The only unit-like trap is the resolution field: it is a distance gate in mm, not a target distance or target size.

---

## 4. Multi-target UI best practices

### 4.1 What the current UI does well

- Polar plot with the sensor at the origin, metre rings, and bearing spokes.
- `+x right` / `+y forward` labels.
- Three target colours, trails, and dimming when stale.
- A fixed target console so numbers do not jump around while dots move.
- Selectable 2/4/6/8 m range.
- Fusion page already has a constant-velocity Kalman tracker with stable track IDs, 3-of-5 confirmation, 0.2 s coast flag, and 1.0 s delete.

Relevant code: `widgets.py:297-366` (RadarView), `widgets.py:411-424` (origin), `widgets.py:447-473` (target table), `fusion.py:70-95` (tracker constants), `main_window.py:1615-1624` (tracking page uses raw slots), `main_window.py:1639-1643` (fusion page uses tracker).

### 4.2 Gaps and recommended practice

1. **Do not present slot numbers as identities.** `P1`–`P3` are sensor slots, not persistent people. A target can move between slots or be replaced. Use stable track IDs from `FusionEngine` on the LD2450 page too, or label the table explicitly as "slot".
2. **Reuse the existing tracker.** `FusionEngine` already provides track IDs, velocity, covariance, confirmation, coasting, and deletion. Drawing raw slots on the tracking page throws that away. Feed the same detections into the tracker and render its `TrackState` list.
3. **Add a velocity vector.** `TrackState` exposes `vx`/`vy`; draw a short arrow or line from each confirmed track. This is more informative than a colour change and matches ARPA-style tracking displays.
4. **Show the sensor field of view.** Shade outside ±60° azimuth and optionally show the 6 m arc. The current spokes mark ±30°/±60° but do not indicate that detections outside the FOV are not trustworthy.
5. **Default to 6 m, not 8 m.** The official maximum is 6 m. Keep 8 m as an explicitly labelled "wide / beyond spec" option rather than the default.
6. **Distinguish no target, no data, and stale data.** A frame with zero targets is not the same as no frames at all. Show "no target" versus "no data" and a last-frame age. The current 3 s `STALE_AFTER_S` is appropriate for vitals but too slow for an 11 fps tracker; use a separate ~0.5 s tracking threshold.
7. **Show frame rate and age.** `seq` and timestamps are available. A small "11 fps / 34 ms" readout makes sensor blackouts obvious.
8. **Do not rely on colour alone.** Use a label, shape, or outline in addition to `TARGET_COLORS`; WCAG non-text contrast guidance recommends at least 3:1 against adjacent colours. See [WCAG non-text contrast](https://w3c.github.io/wcag/understanding/non-text-contrast.html).
9. **Label the bearing convention.** The table header currently contains a mis-encoded glyph (`widgets.py:451` shows `? (�)`). Replace it with an explicit `Bearing (°)` and state "positive right" or "positive left" next to it.
10. **Make mounting yaw explicit.** If the sensor is rotated, either rotate the display or expose a yaw offset. Do not silently flip X or the angle sign.
11. **Do not show per-target speed until it is forwarded.** The current feature packet carries only mean speed; the table has x, y, range, and angle, not per-target speed or resolution. Add those columns only after the packet contract carries them.
12. **Use track age and state.** A confirmed track that has not had a detection for 0.2–0.5 s should be drawn as coasting/dimmed; one missing frame should not erase it, and one ghost frame should not create it.

---

## 5. Node load and serial throughput

### 5.1 Can the C3 node keep up at 11 fps?

Yes, under normal host conditions. The measured live run was 8 s with zero resyncs, zero dropped frames, and zero USB drops. The arithmetic also has margin:

| Resource | Value | Consequence |
|---|---|---|
| UART wire rate | 256000 8N1 | 30 B frame every ~90 ms at 11 fps; average ~330 B/s |
| UART ring | 4096 B | ~12 s at average rate, but only ~160 ms at full 256k burst; the RX task must keep up |
| UART event queue | 32 events | Ample for normal event granularity |
| Frame queue | 16 frames | ~1.45 s at 11 fps |
| USB TX timeout | 20 ms per packet | Feature-only frame: 20 ms worst case; vitals second: 3 packets = 60 ms, still below the 90 ms frame period |
| USB TX buffer | 4 KB | ~6–7 s of mixed traffic at 11 fps; a host stall longer than that can drop packets |

The publisher sends the 48-byte feature packet every frame, and the 32-byte vitals plus 48-byte fused packets once per second (`CONFIG_RV_VITALS_PERIOD_MS=1000`). That is why the 4 KB buffer lasts seconds rather than one frame.

### 5.2 What can still go wrong

- **Host stall > ~6–7 s:** USB-Serial-JTAG writes time out; `s_usb_drops` increments.
- **Publisher stall > ~1.45 s:** the 16-entry frame queue fills; `s_frames_dropped` increments.
- **UART ring overflow:** a burst larger than 4 KB before the RX task drains it; `s_rx_overflow` is set and the error LED runs for 5 s.
- **Sensor-side blackout:** the LD2450 stops emitting or emits stale slots. This is not a C3 load problem, but it looks like one in the UI.
- **Wi-Fi/UDP enabled:** UDP adds a second consumer and possible blocking; keep the USB path independent and measure both.
- **Counter granularity:** `s_usb_drops` counts short writes, not necessarily whole frames. Report it as "USB short writes", not "frames lost".

### 5.3 Recommended health metrics

Expose and log:

- frames received (`s_frames_rx`)
- frame queue drops (`s_frames_dropped`)
- USB short writes (`s_usb_drops`)
- parser resyncs and bad footers (`frames_bad`, `resyncs`)
- UART overflow flag
- last-frame age
- frames per second (from `seq` or timestamps)
- active target count after validity gates

A 24-hour soak with a still target and with a moving target is the only way to distinguish "no targets" from "sensor died". The current 8 s run is a smoke test, not a soak.

---

## 6. Verdict on our decoder

### 6.1 Correct

- Header detection and footer validation for 30-byte frames.
- X sign-magnitude decode.
- Speed sign-magnitude decode.
- Y offset decode for valid forward targets (`y_raw >= 0x8000`).
- Frame resynchronisation on bad footer or buffer overflow.
- Units in the firmware and app are self-consistent (mm/cm/s, converted for display).

### 6.2 Defects and risks

| Severity | Issue | Evidence | Consequence |
|---|---|---|---|
| P0 | `y_raw < 0x8000` produces `-31986` | `ld2450.c:27` | A behind-sensor or malformed record becomes a large negative Y, passes `active`, and can create a phantom target or poison the tracker |
| P0 | `active` only rejects an all-zero slot | `ld2450.c:30` | `(0, 0x8000, 0)` is active at the origin; `(0, 0, v != 0)` is active with zero position; `(0, 0xFFFF, 0)` is active at 32767 mm |
| P0 | No geometric range gate | `ld2450.c:19-31` | X/Y can exceed the 6 m spec; `sqrt(x^2 + y^2)` is not checked |
| P1 | Only 30-byte frames | `ld2450.c:83-103` | A 14/22-byte single-target frame is consumed as a partial 30-byte frame, causing a bad footer and a lost frame |
| P1 | Resolution is decoded but discarded | `ld2450.c:29` | No diagnostics for gate size; not a position bug |
| P1 | No stale/fps/age reporting | firmware/app boundary | Sensor blackout looks like "no targets"; 3 s UI stale threshold is too slow for tracking |
| P2 | No angle output | `ld2450.c` | UI derives bearing; convention must be labelled |
| P2 | Origin slot accepted | `ld2450.c:30` | Zero-range phantom at the sensor |
| Integration P0 | `0xC5110003`/`0xC5110002` payloads do not match upstream | see section 7 | Upstream server misreads coordinates as normalized features and mean speed as motion energy |

### 6.3 Recommended decode rule

```c
x_mm = sign_magnitude(x_raw);
y_mm = (int32_t)y_raw - 0x8000;
speed_cms = sign_magnitude(v_raw);

valid = (y_raw >= 0x8000) &&
        (y_mm >= 0) && (y_mm <= 6000) &&
        (abs(x_mm) <= 6000) &&
        (x_mm * x_mm + y_mm * y_mm <= 6000 * 6000) &&
        !(x_raw == 0 && y_raw == 0 && v_raw == 0);

active = valid;
```

Notes:

- Do not use `resolution` as a validity test. Official semantics are a distance gate; zero or unusual values are not proof of "no target".
- Reject the origin (`range == 0`). A real target at zero range is not meaningful.
- Keep the all-zero test for the explicit "empty slot" case.
- If the sensor is mounted at an angle, apply the mounting transform after validation, not inside the decoder.
- If 14/22-byte frames are captured, decode the same 8-byte records from the shorter payload; do not invent a different field layout.

### 6.4 Test vectors

| Raw X | Raw Y | Raw speed | Expected |
|---:|---:|---:|---|
| `0x0110` | `0x8352` | `0x8011` | `(-272, 850, +17)`, active |
| `0x8ABE` | `0x8352` | `0x0011` | `(+2750, 850, -17)`, active |
| `0x0000` | `0x030E` | `0x0000` | Invalid Y; inactive |
| `0x0000` | `0xFFFF` | `0x0000` | Y > 6000; inactive |
| `0x0000` | `0x8000` | `0x0000` | Range 0; inactive |
| `0x0000` | `0x0000` | `0x0000` | Empty slot; inactive |
| `0xFFFF` | `0x8000` | `0x0000` | X magnitude 32767; inactive |
| `0x0000` | `0x8000` | `0x0001` | Zero position with speed; inactive |

Add an end-to-end frame test with a valid 30-byte frame and a synthetic 14-byte frame. The 14-byte test should either decode one target or increment an "unsupported frame" counter; it must not desynchronise the parser.

---

## 7. Adjacent issue: RuView packet semantics

This is separate from the LD2450 wire decoder, but it is a real integration defect.

### 7.1 `0xC5110003` — feature packet

Upstream `edge_feature_pkt_t` is a 48-byte packet whose payload is an **ADR-069 8-dimensional normalized feature vector**. The upstream header and ADR describe those floats as normalized values, not coordinates.

Our `rv_build_features()` writes:

- `features[0..5]` = x/y in **millimetres** for three targets
- `features[6]` = target count (0..3)
- `features[7]` = mean absolute speed in **cm/s**
- at ~11 Hz, whereas ADR-069 describes a 1 Hz feature cadence

The local app's `FeaturePacket` reads the same custom layout, so the local UI works. An upstream RuView server will interpret the same bytes as normalized ADR-069 features and produce nonsense. This violates the project rule that the node emits only upstream-compatible packets.

Relevant upstream sources:

- [edge_processing.h](https://raw.githubusercontent.com/ruvnet/RuView/main/firmware/esp32-csi-node/main/edge_processing.h)
- [rv_feature_state.h](https://raw.githubusercontent.com/ruvnet/RuView/main/firmware/esp32-csi-node/main/rv_feature_state.h)
- [ADR-039](https://raw.githubusercontent.com/ruvnet/RuView/main/docs/adr/ADR-039-esp32-edge-intelligence.md)
- [ADR-069](https://raw.githubusercontent.com/ruvnet/RuView/main/docs/adr/ADR-069-cognitum-seed-csi-pipeline.md)

### 7.2 `0xC5110002` — vitals packet

Upstream expects `motion_energy` (phase-variance-derived motion) and `presence_score` in the 32-byte vitals payload. We write mean `|speed|` into the motion-energy field and `n_targets / 3` into presence. The heart and breath fields are correctly zero because the LD2450 cannot measure them, but the motion/presence semantics are not upstream.

### 7.3 `0xC5110004` — fused packet

The first 32 bytes inherit the same vitals mismatch. The mmWave extension matches ADR-063: distance in cm, target count, confidence. `mmwave_type = 2` (LD2410) is a documented enum deviation because upstream has no LD2450 member.

### 7.4 Recommendation

- Do **not** overload `0xC5110003` with coordinates. Either implement true ADR-069 normalized features, or move spatial tracking to a local-only transport / a separately documented packet.
- If the upstream server only needs presence/vitals, send the fused distance and count, and leave coordinates local.
- If coordinates must go upstream, propose an ADR for an LD2450 tracking packet; do not silently reuse the feature vector.
- Keep the local app working during the transition; the app parser and the firmware encoder must change together.
- Add a packet-contract test with golden bytes and an upstream-side decode test.

This is a separate ticket from the LD2450 decoder. Fixing the local `y_mm` gate does not fix the upstream mismatch.

---

## 8. Ranked changes

### P0 — correctness and safety

1. **Fix the docs first.** `docs/ld2450-notes.md:30-32` says bit 15 set means negative, which contradicts its own example at line 41 and the official examples. Rewrite the sign-magnitude rule, add the mm/cm/s units, the Y offset rule, the resolution-as-gate meaning, and the 14/22-byte caveat.
2. **Add firmware validity gates.** Reject `y_raw < 0x8000`, `y_mm > 6000`, `|x_mm| > 6000`, range > 6000 mm, and range == 0. Keep the all-zero empty-slot test. Do not use resolution as validity.
3. **Add decoder tests.** Use the vectors in section 6.4, including the `0x030E` and `(0, 0x8000, 0)` cases. These are the regressions that currently pass silently.
4. **Resolve the upstream packet contract.** Treat this as P0 for system integration, not as a decoder change. The node currently claims upstream compatibility it does not have.

### P1 — robustness and observability

5. **Handle or explicitly reject 14/22-byte frames.** Capture the sensor in single-target mode first. If the capture confirms 14/22-byte frames, accept header counts 1/2/3 and decode 8-byte records; if not, count unsupported frames and warn instead of desynchronising.
6. **Add health metrics and a soak test.** Expose fps, last-frame age, frame-queue drops, USB short writes, parser resyncs, bad footers, and UART overflow. Run 24 h with still and moving targets.
7. **Reuse `FusionEngine` on the LD2450 page.** Stable IDs, 3-of-5 confirmation, 0.2 s coast, 1.0 s delete, and velocity are already implemented. Raw slots lose all of that.
8. **Add a tracking-specific stale threshold.** 3 s is fine for vitals, not for an 11 fps tracker; use ~0.5 s and show "no data" separately from "no target".
9. **Improve the target console.** Add track ID, range, bearing, x/y, state (confirmed/coasting), and age. Add per-target speed only after the packet carries it.
10. **Add FOV shading and a 6 m default.** Keep 8 m as an explicitly "beyond spec" option.

### P2 — polish and conventions

11. **Label and configure the bearing convention.** State positive-right or positive-left; add an optional mounting-yaw offset; do not silently flip signs.
12. **Fix the bearing header glyph.** `widgets.py:451` contains a mis-encoded character; use `Bearing (°)` and verify the file is UTF-8.
13. **Document the resolution field.** If it is forwarded later, label it "gate" and do not present it as accuracy or target size.
14. **Consider single-target mode support.** Only after capturing the actual frame format. The command exists, but the data-frame layout is not in v1.03.

---

## 9. Sources and dates

| Source | Date / version | Used for |
|---|---|---|
| [HLK-LD2450 Serial Communication Protocol v1.03](https://make.net.za/wp-content/datasheets/HLK%20LD2450%20Serial%20Communication%20Protocol%20v1.03.pdf) | Revision 2023-10-17; PDF 2024-04-12 | Frame layout, fields, examples, 256000 8N1, 10 fps, 6 m, commands |
| [Chinese protocol V1.03](http://h.hlktech.com/download/HLK-LD2450-24G/1/LD2450%20%E4%B8%B2%E5%8F%A3%E9%80%9A%E4%BF%A1%E5%8D%8F%E8%AE%AE%20V1.03.pdf) | v1.03 | Cross-check of the English protocol |
| [LD2450 User Guide Rev1.1](https://seengreat.com/upload/file/2026/223/LD2450%20User%20Guide%20en.pdf) | Version 2026-09-20; PDF 2026-10-15 | Y always positive, mount height, ±60°/±35°, 6 m, current 2026 guidance |
| [Hi-Link operation manual](https://d.hlktech.net/download/HLK-LD2450/1/HLK-LD2450%20operation%20manual.doc..pdf) | Undated vendor guide | Corroboration of range, supply, mounting |
| [Manuals+ LD2450 guide](https://manuals.plus/m/374d7b6608cbce20e803b3aa4f405637826960c1ed42a858dedfaa97a3253478_optim.pdf) | Undated | Corroboration; not treated as primary |
| [ESPHome LD2450 docs](https://esphome.io/components/sensor/ld2450.html) | 2026.10.0 | Units, speed ×10, positive-left angle, 30-byte frame |
| [ESPHome LD2450 source](https://github.com/esphome/esphome/blob/dev/esphome/components/ld2450/ld2450.cpp) | dev, accessed 2026-10-27 | Generic signed decode, `atan2(-x, y)` |
| [ESPHome #13212](https://github.com/esphome/esphome/issues/13212) | Opened 2026-01-14 | Community report of "longer frames" after sensor firmware 2.14 |
| [ESPHome #14135](https://github.com/esphome/esphome/pull/14135) | Merged 2026-02-20 | Parser resync/buffer explanation; not evidence of a new 30-byte layout |
| [ESPHome #13956](https://github.com/esphome/esphome/issues/13956) | 2025-05-16 | Boot/config dump overflowing a small RX buffer |
| [ESPHome #10804](https://github.com/esphome/esphome/issues/10804) | 2025-09-19 | Stale/ghost target slots |
| [ESPHome #10624](https://github.com/esphome/esphome/issues/10624) | 2025-09-06 | Values sticking; sensor-side behaviour |
| [Flipper `fz-ld2450-radar`](https://github.com/thelok1s/fz-ld2450-radar) | README, accessed 2026-10-27 | 14/22/30-byte frames, header count, y mask |
| [Rust crate `ld2450`](https://crates.io/crates/ld2450) | 1.0.0, published 2026-03-03 | Independent decode comparison |
| [Rust docs](https://docs.rs/ld2450/latest/ld2450/) | 1.0.0 | API and decode details |
| [csRon/HLK-LD2450](https://github.com/csRon/HLK-LD2450) | Accessed 2026-10-27 | Counter-example: inverted sign logic |
| [RBEGamer/HLK-LD2450](https://github.com/RBEGamer/HLK-LD2450) | Accessed 2026-10-27 | Signed-wrap implementation; resolution misuse |
| [RBEGamer issue #5](https://github.com/RBEGamer/HLK-LD2450/issues/5) | Accessed 2026-10-27 | Counter-example: incorrect two's-complement claim |
| [magicx78/esphome-ld2450-uart-rmm](https://github.com/magicx78/esphome-ld2450-uart-rmm) | Accessed 2026-10-27 | Positive-right angle, `x || y` active test |
| [RuView `edge_processing.h`](https://raw.githubusercontent.com/ruvnet/RuView/main/firmware/esp32-csi-node/main/edge_processing.h) | `main`, accessed 2026-10-27 | Upstream packet structs and magics |
| [RuView `rv_feature_state.h`](https://raw.githubusercontent.com/ruvnet/RuView/main/firmware/esp32-csi-node/main/rv_feature_state.h) | `main`, accessed 2026-10-27 | Feature-vector semantics |
| [ADR-039](https://raw.githubusercontent.com/ruvnet/RuView/main/docs/adr/ADR-039-esp32-edge-intelligence.md) | `main`, accessed 2026-10-27 | Vitals packet expectations |
| [ADR-069](https://raw.githubusercontent.com/ruvnet/RuView/main/docs/adr/ADR-069-cognitum-seed-csi-pipeline.md) | `main`, accessed 2026-10-27 | Normalized 8-dim feature vector and cadence |
| [WCAG non-text contrast](https://w3c.github.io/wcag/understanding/non-text-contrast.html) | Accessed 2026-10-27 | 3:1 contrast, do not rely on colour alone |
| [ARPA overview](https://en.wikipedia.org/wiki/Automatic_radar_plotting_aid) | Accessed 2026-10-27 | Track IDs, history, vectors, coasting display practice |
| [ESP-IDF USB-Serial-JTAG](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/usb_serial_jtag.html) | Accessed 2026-10-27 | USB TX timeout and host-stall behaviour |
| [ESP-IDF UART](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/peripherals/uart.html) | Accessed 2026-10-27 | Ring buffer and event queue behaviour |

### Source disagreements, stated explicitly

1. **Y semantics:** v1.03's field table calls the 16-bit fields signed, while its examples require the `-0x8000` offset; the 2026 User Guide says Y is always positive. Resolution used here: offset decode for valid forward targets, reject `y_raw < 0x8000`.
2. **Frame length:** v1.03 shows 30 bytes; Flipper implements 14/22/30; ESPHome issue #13212 reports "longer frames" while PR #14135 attributes failures to resync/buffer. Resolution used here: 30 bytes is the only officially documented layout; shorter frames need a capture.
3. **Angle sign:** ESPHome reports positive-left; our app and magicx78 report positive-right; the protocol does not define an angle. Resolution used here: a display convention, label it and make mounting yaw explicit.
4. **Validity:** all-zero-only, `x || y`, and `resolution != 0` all appear in the wild; the official document only defines the all-zero empty slot. Resolution used here: geometric range gate plus the all-zero test.
5. **Resolution meaning:** some implementations use it as distance or validity; the vendor describes it as a distance gate. Resolution used here: ignore for position and validity; treat as diagnostics.
6. **Range:** official maximum is 6 m; our UI defaults to 8 m. Resolution used here: 6 m default, 8 m optional and labelled.

---

## 10. Open questions and limitations

- **Vendor angle sign is not publicly defined.** Positive-right is our choice, consistent with the existing app; it is not an official fact.
- **14/22-byte frame layout is not in v1.03.** Flipper is the only implementation evidence found. Capture the actual sensor output before coding.
- **Single-target mode output is not documented in v1.03.** The command exists (`0x0080`), but the resulting frame length is an implementation detail.
- **Sensor firmware 2.14 behaviour is not fully explained.** Community reports and the merged parser fix disagree on whether the frame changed or the parser merely lost sync.
- **No hardware capture was taken for this note.** The 14-byte and behind-sensor cases are derived from documented examples and code, not from a fresh oscilloscope/logic-analyser run.
- **Upstream code was checked on `main` on 2026-10-27.** It can change; re-check the headers before changing the packet layout.
- **MathWorks and some W3C pages returned 403 during this pass.** The UI guidance here relies on the accessible WCAG mirror and ARPA practice, not on a quoted MathWorks page.
- **The 8-second live run is a smoke test.** A 24-hour soak is still needed to call the node production-stable.

---

## 11. Bottom line

For normal forward targets, the existing decoder gets the hard parts right: it recognises the 30-byte frame, decodes X and speed as sign-magnitude, and decodes Y with the correct offset. It is not safe at the edges: a behind-sensor Y underflows, the origin slot looks active, and a shorter frame can desynchronise the parser. Fix those gates and tests before adding features.

The UI already has a good radar foundation, and the fusion page already has the tracker semantics the tracking page needs. The main UX work is to stop treating sensor slots as identities, show track state and age, and make the field of view and bearing convention explicit.

The largest integration risk is not the LD2450 decoder at all: it is that the node's `0xC5110003` and `0xC5110002` payloads do not match upstream RuView semantics. That needs its own contract decision and tests.
