# RuView Workspace — Agent Memory

Last updated: 2026-11-12. This file is loaded automatically by every agent. Treat it as the single source of truth; append corrections rather than starting a second notes file.

---

## -1. 2026-11-12 — open-source packaging DONE

- **FINAL DESIGN: the pre-patched RuView server tree ships IN the repo** at `vendor/ruview-src/` (~42 MB committed): v2 cargo workspace (all members + `Cargo.lock` + `v2/vendor/security` patched crates + `worldgraph` crate content), `vendor/rufield` (the only path dep outside v2), `ui/` (observatory + mmWave HUD incl. `ui/services/mmwave-distance.js`), `docker/wifi-densepose-v1.rvf` model, **patched S3 firmware sources** (`MMWAVE_TYPE_LD2450=3`, `led_gpio` NVS key). Clone → build → run with ZERO clone/patch/submodule steps; `setup.ps1` only marker-checks. Earlier fork-branch + patch-reverse-verify approach was ABANDONED — `git apply` broke on fresh clones because global `core.autocrlf=true` checks CRLF trees while patch contexts are LF (and `checkout -f` no-ops on content-equal files; would need `checkout-index -f -a`). Fork `beastbroak30/RuView` branch `ruview-vitals` @ `4e2fc311` still mirrors the changes upstream-side. Un-pruned local clone kept at `vendor/ruview-src.orig/` (ignored, 1.8 GB incl. target).
- Patch gotcha (historical): regenerate patches with `cmd /c "git diff > file"` — PowerShell `>` writes UTF-16, `git apply` rejects it ("No valid patches in input"). `docs/ruview/upstream-fused-mmwave-and-live-ws.patch` (16 files vs upstream `3686bc7`) is provenance only — never apply by hand.
- Portability verified: fresh clone → `uv sync` → **145 tests OK in 26.5 s** (QT offscreen). Pushed: `c106370` (MIT LICENSE, dino_bot.js removed, concepts docs), `74e4ed6`+`b68958a` (agent tooling), `ab26efe` (LF fix), vendored-tree commits (incl. **`v2/data/session-secret` removed before push** — upstream runtime token, never commit it).
- Agent tooling: `tools/verify_clone.ps1 [-Server]` = fresh-clone → setup → tests; `tools/refresh_fork.ps1` DELETED (edit `vendor/ruview-src/` directly, rebuild, commit). `docs/agent-guide.md` = golden commands + gotchas.
- **Pending: flip repo visibility to public** once the background `verify_clone.ps1 -Server` passes (clone → setup markers → cargo build → tests).
- Old agentic-memory MCP files live at `D:\Ruview_v1\.agentic-tools-mcp\memories\` (JSON, pre-2026-10-27, superseded); MCP indexes nothing for this workingDirectory — read files directly (`-LiteralPath`, names contain `-`/`+`).

---

## 0. Standing rules (apply to every agent, every task)

1. **Web search BEFORE and AFTER anything.** Before starting any task, bug hunt, hardware probe, protocol guess or library decision: run a web search and read the current authoritative docs/vendor pages. After finishing (or after the fix works): search again to confirm the cause/fix matches current public knowledge and to catch newer firmware/doc revisions. Cite the URLs you used. Never rely on memory alone for protocol, pinout, baud, or API facts.
2. **Permission gate.** Authoring code/docs, running tests and research are allowed. **Flashing firmware, `idf.py` / `arduino-cli` runs, `usbipd` operations, installing system-wide packages, and any purchase require explicit user approval for that step.**
3. **Windows is the workspace.** All files, docs, server and Python work live in `D:\Ruview_v1`. ESP-IDF build/flash runs **only** inside WSL.
4. No git commits/pushes unless asked. No secrets in files. Prices in INR (₹).
5. **Shell style — chunk by chunk, always show output.** Never stack many steps into one giant PowerShell one-liner (Start-Process + redirects + sleeps + log greps in a single line). It is slow, hides failures and returns nothing useful. Run one small command per call, let its stdout appear, then act on what you saw. Long-lived work (server, feeders) goes in a background process **with a PID written to a file**, then query it in a separate small call. Do not add `2>&1 | Out-String`, `Select-Object -Last N` chaining or long `Start-Sleep` unless the step truly needs it.
6. **Never use `2>&1`.** Absolutely no `2>&1`, `2>$null`, `| Out-String`, or stderr-merging pipes in any command, ever. Run the command plainly: `cargo build --release -p wifi-densepose-sensing-server`, `uv run python -m unittest discover -s tests`. If output is noisy, read the log file in a separate small call. This is a hard rule — do not violate it even to "capture errors".
7. **Banned: multi-statement launch one-liners.** Never write `$exe="..."; $env:X="..."; $p = Start-Process ... -RedirectStandardOutput ...; $p.Id | Set-Content ...; "pid=$($p.Id)"` or anything like it. One cmdlet per call, one visible result per call. Launch a long-lived process with a single `Start-Process` invocation (redirects are fine inside that one call), then discover its PID with a separate `Get-Process` call, then inspect its log with a third call. Never assign variables, set env vars, start a process, write a PID file and echo a status in the same command.

---

## 1. Two projects live here

**A. RuView (WiFi-DensePose upstream)** — `github.com/ruvnet/RuView`. Planning/staging only; the codebase is not cloned yet, it goes into `v2/` of the clone (Rust pipeline; REST 3000, WS 3001, UDP 5005). Docker is **not** installed → use `cargo build --release` / `cargo test --workspace`. Server needs `RUVIEW_API_TOKEN` (Docker exits 64 without it) and `--udp-bind 0.0.0.0 --udp-allow <subnet>` to hear real ESP32 nodes.

**B. RuView Vitals** — working Python desktop app in `D:\Ruview_v1\app\`. **This is the current focus.** Reads HLK-LD6002 vitals radar over serial, live charts + KPIs, auto-detect, diagnostics.

---

## 2. RuView Vitals — verified status

**Live hardware test passed (2026-10-24, COM11 @ 115200):** 1702 B/s, 102.6 frames/s, 1550 frames, **0 bad checksums, 0 dropped bytes**; heart 71 bpm, breath 11–21 rpm, distance 28.7 cm, status `Measuring`. Nothing about the sensor is theoretical any more.

**Stack:** Python 3.14.7 (`C:\Python314`), uv 0.12.16 (`C:\ProgramData\chocolatey\bin\uv.exe`), **PySide6-Essentials 6.12.0** (NOT full `pyside6` — that pulls 125 MB WebEngine + 38 MB Addons for nothing), pyqtgraph 0.14.0, pyserial 3.5, numpy 2.5.4, PyInstaller 6.22.3 (dev group).

**Commands (run from `D:\Ruview_v1\app`):**
```
uv run python -m ruview_vitals                                # interactive GUI
uv run python -m unittest discover -s tests                    # 132 tests
uv run python -m ruview_vitals --replay <file.bin> --speed 8 --screenshot out.png
uv run python -m ruview_vitals --port COM11 --baud 115200 --screenshot live.png
uv run pyinstaller --noconfirm --clean ruview_vitals.spec      # -> dist/RuViewVitals.exe
```
Set `$env:QT_QPA_PLATFORM="offscreen"` for headless screenshots. A live tracking shot waits for 5 s of data; the capture always defers 300 ms so pyqtgraph repaints before `grab()` (otherwise the PNG shows an empty chart next to populated KPIs).

**Fast, deterministic screenshots:** `--capture-at <stream-seconds>` delays *arming* the readiness poll until that point in the replay (so the shot lands on a chosen moment, e.g. LD6002 `Measuring`), and `--capture-timeout` (default 20 s) bounds the wait. `--view {ld6002,ld2450,fusion}` picks the page; `--ruview-replay` feeds the LD2450 side for fusion. Measured: ~4–5 s per fixture at `--speed 4–8` (was 257 s when readiness demanded breath, which a still capture never has).

**Artifacts:** `app/screenshot_live.png` + `app/screenshot_demo.png` (LD6002), `app/screenshot_tracking.png` (RuView/LD2450 fixture), `app/screenshot_fusion.png` (both fixtures, FUSED track), `app/screenshot_tracking_live.png` (C3 + LD2450 on COM9), `dist/RuViewVitals.exe` (53.8 MB, onefile, windowed, custom icon `app/assets/ruview.ico`).

**Two sources, one app:** LD6002 vitals (COM11, 115200) and RuView node packets from the C3 + LD2450 (COM9, USB CDC). `Source = Auto` picks RuView when the port VID is `0x303A`; the tracking page shows targets / nearest distance / presence / motion plus a top-down x–y map instead of heart/breath.

**Three exclusive views (View menu, Ctrl+1/2/3, sticky via QSettings):** `LD6002` vitals, `LD2450` tracking, `Fusion`. Each source kind keeps its own worker/registry so switching views never tears down a stream; Disconnect sets `_user_stopped` + bumps the source generation, which kills queued batches, retries and late `finished`/`error` signals (the old "Disconnect reconnects itself" bug).

**Known exe caveat (user deprioritised 2026-10-24):** the frozen exe replays fixtures correctly and renders fine, but `--port COM11` inside the exe reported `port COM11 not found` (port enumeration in the bundle) and one launch left a stale process. Treat **`uv run python -m ruview_vitals` as the supported runtime**; fix the freeze only if the user asks. Likely suspects: `serial.tools.list_ports_windows` hidden import / `select_port()` timing vs first `_refresh_ports()`.

**App test count:** 132 (29 protocol + 24 RuView packet decoder + 8 tracking/replay + 20 identity/target-gate + 16 fusion + 27 UI smoke + 8 efficiency).

---

## 3. LD6002 protocol ground truth (verified on hardware — do not re-derive)

- **Baud 115200 8N1**, no flow control. The 1382400 figure in old vendor docs was the entire multi-day debugging saga: reading a 115200 stream at 1382400 oversamples 12× and produces a pure `0x00` flood (fixture `com11_capture.bin`, 32 098 zero bytes, 0 frames).
- Frame (TinyFrame): `SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK (~XOR of first 7 bytes) | payload[LEN] | PCK (~XOR of payload)`.
- **Header big-endian, every payload scalar little-endian** (floats included, distance too).
- Types: `0x0A38` u8 status (0 empty / 1 person / 2 measuring); `0x0A18` u16 LE state; `0x0F09` u16 LE quality; `0x0A16` u32 flag + f32 LE cm; `0x0A15` f32 LE bpm; `0x0A14` f32 LE rpm; `0x0A17` 2×f32 LE; `0x0A04` **LEN 20** = u32 + 2×f32 + **i32 (negative, seen −1 and −3)** + u32; `0x0A13` **LEN 12** = 3×f32 LE; `0x0100` variable ASCII text (12/13/14/23/24 B, e.g. `heart rate = 87.000000 `).
- `0x0A18`/`0x0F09` are **little-endian**: `01 00` = 1. The old `ld6002_view.py` reads them BE and reports 256 — it is wrong.
- **Zero means "not measuring".** Verified invariant across all captures: `distance == 0 ⟺ flag == 0`. The model now filters these out, so charts show gaps instead of false drops.
- Practical behaviour: heart locks quickly, **breath needs 30–60 s of stillness** and reads 0 before that; one person only; nominal 0.4–1.5 m (live run reported 28.7 cm — below spec, treat sub-40 cm as too close).
- Measured on real captures: heart 78–127 bpm, breath 1–22 rpm, distance 40–92 cm, ~102 frames/s, ~1.7 kB/s, 10 valid frames per message group.

---

## 4. App architecture (`D:\Ruview_v1\app`)

```
src/ruview_vitals/
  protocol.py       frozen: Frame, FrameParser (streaming, resync, bounded buffer,
                    unrolled header XOR + _xor_bytes lane fold), decode_* per type
  serial_worker.py  QThread sources: SerialWorker (owns port), ReplayWorker, BaudProbeThread,
                    RuViewWorker, FrameBatch, RuViewBatch, WorkerStats; parsing off the GUI thread
  detect.py         list_ports() with FTDI/CP210x/CH340/USB tagging; probe_baud(115200 → 1382400)
  model.py          RollingSeries (60 s, cached arrays, NaN gaps), StatusModel, zero-filtering,
                    staleness (3 s); valid_target() gate (0.05 < r <= 6 m, 0 <= y <= 6 m,
                    |x| <= 6 m, (0,0) = empty), IdentityTracker (greedy NN, 0.6 m gate,
                    0.5 s coast) and TrackingModel (tracks/rejected/fps()/age(), TRACK_STALE_S=0.5)
  ruview_proto.py   frozen: stdlib parser for magics 0xC5110002/0003/0004 (bounded buffer),
                    VitalsPacket/FusedPacket/FeaturePacket, looks_like_ruview()
  replay.py         detect_stream_format() (LD6002 vs RuView) + ReplayWorker/RuViewReplayWorker
  fusion.py         4-state CV Kalman (x, y, vx, vy) on LD2450 detections + LD6002
                    range-only update (h = sqrt(x^2+y^2)) gated by range band, +/-60 deg
                    bearing and Mahalanobis chi^2; M-of-N confirm, coast, 1 s delete
  ui/theme.py       dark Fusion palette + QSS, per-state colours, offscreen font bootstrap
  ui/widgets.py     KpiTile, StatePill, ChartPanel (relative time axis, fixed or auto y-range,
                    downsampling, clip-to-view), RadarView (fan-aspect plot 0..range / +/-60 deg,
                    FOV shading + spec arc, ID labels anchored to the 332 px target console,
                    trails keyed by track_id, per-age dimming)
  ui/main_window.py connection bar / Source kind (Auto/LD6002/RuView) / per-kind worker
                    registries + generation tokens / view modes (LD6002, LD2450, Fusion) /
                    diagnostics / LinkState machine, backoff, QSettings
  app.py            CLI: --port --baud --replay --ruview-port --ruview-replay --view
                    --speed --screenshot --capture-at --capture-timeout --range
tests/              test_protocol.py (29), test_ruview_proto.py (24), test_tracking.py (8),
                    test_identity.py (20), test_fusion.py (16), test_ui_smoke.py (27),
                    test_efficiency.py (8)
ruview_vitals.spec  PyInstaller onefile spec
```
Link states: `DISCONNECTED → SCANNING → CONNECTING → PROBING_BAUD → STREAMING → DEGRADED → RECONNECTING` (plus `REPLAY`). Charts: heart 40–180 bpm, breath 0–40 rpm, distance **0–150 cm** (was 0–300, wasted 85 % of the plot), tracking nearest starts at 0–200 cm and grows in 50 cm steps (`auto_y`); x axis is seconds relative to the newest sample (short captures auto-narrow instead of hugging the right edge). Distance KPI in cm, single decimal.

Fusion provenance (what the vitals link is): `NO VITALS` (nothing yet), `UNASSIGNED` (vitals but no live link: no tracks, 2+ plausible, or LD6002 not measuring), `RANGE-ONLY` (linked, but the track is coasting so only the range update is current), `FUSED` (linked with an LD2450 fix inside `COAST_FLAG_S`). Tracks expire in `snapshot()` too, so a stopped radar stream cannot leave phantom targets on screen.

Parser throughput: 376 k frames/s whole-file, 488 k at 4 KiB chunks (1.3–1.6× after optimisation); ~4000× the real stream, so never the bottleneck. 1-byte feeds are call-overhead bound, not parser bound.

---

## 5. Hardware bench

- **FTDI FT232RL** → **COM11** (`FTDIBUS\VID_0403+PID_6001+A50285BIA`). Radar on its **own AMS1117 rail with ≥1 A** (wall charger → IN); never power the radar from a devkit 3V3. P19 soldered direct to GND; all wires soldered.
- **ESP32-C3 on COM9** (`303a:1001`, MAC `38:44:BE:46:6D:28`, 4 MB XMC, rev v0.4): now runs the **RuView node firmware** `firmware/c3_ld2450_node` (flashed + verified 2026-10-24, see `docs/ld2450-notes.md`). The old `c3_uart_bridge` passthrough is gone. Flash it from **Windows esptool** — WSL cannot see COM9 without `usbipd attach`. Opening COM9 asserts DTR/RTS and **resets the C3** (counters restart).
- **Stale COM10** registry entry belongs to the absent FTDI-passthrough C3 (MAC `8C:FD:49:54:F8:50`); ignore it, enumerate and check VID/PID before opening. Do not touch COM11 while the LD6002 streams.
- `usbipd`/WSL USB is flaky (`vhci_hcd` disconnects, URB `-104`); uploads squeak through, streaming reads die → read on Windows.
- Vendor `RadarGui.exe` crashes (wxWidgets unhandled exception) even with charts 4/5/6 disabled → abandoned; use our app.
- Captures: `D:\Ruview_v1\fixtures\com11_*.bin` (115200 / person / still / breath / dbg / capture-zero) + capture helper `comcapture.ps1`. Keep them: they are the parser fixtures.

---

## 6. Firmware / toolchain

- **Arduino (WSL):** `~/bin/arduino-cli` v1.5.1, core `esp32:esp32 3.3.11`, FQBN `esp32:esp32:esp32c3:CDCOnBoot=cdc`; sketches mirrored `D:\Ruview_v1\firmware\c3_ld6002_arduino\<Name>\<Name>.ino` → `~/Arduino/<Name>/`.
- **ESP-IDF (WSL):** Ubuntu-24.04, `~/esp/esp-idf` v5.5.5, Python 3.12. Flash offsets for S3 16 MB: 0x0 bootloader, 0x8000 partition table, 0xf000 ota_data, 0x20000 app. Flashing erases the whole `csi_cfg` NVS namespace → always pass the FULL provisioning flag set (Issue #391).
- `docs/ld6002-notes.md` has the verified protocol section at the bottom. **`docs/ld2450-notes.md` now exists** and holds the verified LD2450 framing, node-firmware packet map, LED codes, command channel, build/flash commands and live numbers. `docs/board-options.md` is **still missing**.

---

## 7. LD2450 (24 GHz) — firmware + app integration DONE

Status 2026-10-27: node firmware flashed and verified; app decoder, tracking model, tracking UI page, `--replay` autodetect, fusion and the rebuilt exe are all done and verified (132 tests green). Deep protocol/HMI research is written up in **`docs/ld2450-research.md`** (official v1.03 units + User Guide 2026, sign-magnitude encoding, validity gates, community decoders, upstream packet mismatch).

**Sensor (Hi-Link HLK-LD2450, 24 GHz FMCW tracking: ≤3 targets, x/y/speed, ~8 m):**
- Frame `AA FF 03 00` | **24-byte payload** (3 × 8 B) | `55 CC` → **30 B total**. x, y, speed, resolution per target, all LE.
- **Sign = bit 15 sign/magnitude flag, NOT two's complement**: x/speed `bit15=1 → raw−0x8000`, `bit15=0 → −raw`; y = `raw−0x8000`; all-zero slot = no target.
- UART **256000 8N1**, measured **~11 fps**. Config mode `FD FC FB FA … 04 03 02 01` (vendor tool only; not used by our firmware).
- Vendor tool: `D:\Ruview_v1\tools\ld2450\tool\` (`HLK-LD2450_TOOL.exe`, English 2024_0109).

**Node firmware — `firmware/c3_ld2450_node` (ESP-IDF 5.5.5, `esp32c3`):**
- Emits **only upstream RuView packets** (user directive: no project-specific structure): `0xC5110002` vitals 32 B, `0xC5110003` ADR-069 features 48 B (x1,y1..x3,y3 mm, n, mean |speed|), `0xC5110004` fused vitals 48 B (`mmwave_distance` cm, `mmwave_targets`, confidences). Heart/breath fields are 0 — this sensor cannot measure them.
- `mmwave_type` = **2 (LD2410)** because upstream `mmwave_type_t` has no LD2450 member; documented deviation, not a bug.
- Output: USB CDC always (packets + `#`-prefixed text commands), optional UDP to 192.168.1.39:5005 (Wi-Fi off by default; `cfg` commands + NVS `csi_cfg`).
- LED (single blue GPIO8, active-low): boot 3 flashes / no-data 400 ms blink / idle 40 ms per 2 s / 1 target double-blink / 2-3 targets triple-blink / error 100 ms.
- Async by design: UART event queue → parser task → frame queue → publisher task; 0 resync, 0 dropped, 0 USB drops over 8 s live.

**App integration (done 2026-10-24, hardened 2026-10-27):** `ruview_proto.py` (stdlib parser + `VitalsPacket`/`FusedPacket`/`FeaturePacket`), `RuViewWorker`/`RuViewBatch` in `serial_worker.py`, `TrackingModel` in `model.py`, `replay.py` format autodetect + `RuViewReplayWorker`, Source kind combo (Auto/LD6002/RuView; Auto = VID `0x303A`), tracking page (targets / nearest / presence / motion, nearest chart starts at 0–200 cm and auto-grows, `RadarView` fan-aspect radar 0..range / ±60° with 332 px target console, 2/4/6/8 m range and trails), live COM9 + fixture screenshots. Fixture `D:\Ruview_v1\fixtures\ruview_ld2450_6s.bin` (`ruview_ld2450_24s.bin` = 4 loops of it, needed to keep the LD2450 side alive while the LD6002 fixture reaches its `Measuring` window at ~10–23 s); probe `tools/ld2450/rv_stream_probe.py`.

**2026-10-27 hardening (user-visible behaviour):** the tracking page stays **non-Kalman** — `IdentityTracker` does greedy nearest-neighbour id association (0.6 m gate, 0.5 s coast, 6-track cap) purely so dots keep stable ids; the CV Kalman remains **fusion-only**. `valid_target()` drops physically impossible detections (`0.05 < r <= 6 m`, `0 <= y <= 6 m`, `|x| <= 6 m`, `(0,0)` = empty slot), which removes the negative-y phantom and the ±31986 mm junk from a mid-frame LD2450 `y_raw < 0x8000`. Tracks/tiles go stale at **0.5 s** (vitals stay 3 s), so a blackout dims the map and shows `no target` instead of leaving frozen numbers. Fusion provenance is recomputed in `snapshot()` (`NO VITALS` / `UNASSIGNED` / `RANGE-ONLY` / `FUSED`) and tracks expire there too, so a stopped radar cannot leave phantom targets or a stale `FUSED` badge.

**Live COM9 sanity (2026-10-27):** 16 438 B / 20.1 s capture → 350 packets (300 feature @ **14.9 fps** + 25 vitals + 25 fused), **0 partial frames**, 1205 mm → (0.11, 0.25) m single target. Re-capture: `uv run python D:\Ruview_v1\tools\capture\capture_com9.py`.

**Remaining (optional):** enable Wi-Fi/UDP to 192.168.1.39:5005 (needs Windows Firewall admin rule) and the frozen-exe `--port` caveat above. Do not touch COM11 while the LD6002 streams; enumerate and check `303a:1001` before opening COM9. Web search before AND after any protocol/API decision (rule 0.1).

**2026-10-27 upstream integration (verified live):** patched the RuView clone (`docs/ruview/upstream-fused-mmwave-and-live-ws.patch`) so the sensing server **persists** ADR-063 fused vitals in `NodeState.edge_fused` and exposes them in `/api/v1/nodes` as a `mmwave` block (`sensor` name, hr/br, distance_cm, targets, confidence, fusion_confidence). Added `MMWAVE_TYPE_LD2450=3` / `MMWAVE_TYPE_LD6002=4` to `mmwave_sensor.h` and `mmwave_type_name()` server-side. Live REST proof: node 1 (C3+LD2450, USB, **reflashed 2026-10-27** with `mmwave_type=3`) `mmwave.sensor=ld2450, distance_cm≈34, targets=1`; node 9 (LD6002 bridge) `mmwave.sensor=ld6002, hr=111, distance≈115 cm, targets=1, fusion_confidence=100`. Observability UI at `http://127.0.0.1:3000/ui/observatory.html` now auto-connects to the same-origin WS (`buildSensingWsUrl`, 3000→3001), pre-fills the editable URL, and folds `edge_fused_vitals` into the HUD (`docs/observatory_live.png`). `docs/ruview-runbook.md` has the copy-paste commands (C3 Wi-Fi via `cfg set ...`, S3 flash + `provision.py`, server bind/firewall). C3 Wi-Fi is built in (`rv_wifi.c`, NVS keys `ssid/password/target_ip/target_port/node_id/wifi_en`, `wifi=0` today) — enabling it needs no reflash, only the console commands; reflash only for the `mmwave_type=3` label.

**2026-10-29 — QUANTEX 1.0 (Medi-Caps University, Indore): 2nd position.** The Faculty of Science's Physics Mini Project Exhibition, theme "Campus to Capability: Indigenous Physics for Atmanirbhar Bharat" (announced on the university LinkedIn ~13 Oct 2026). This bench (LD6002 60 GHz vitals + LD2450 24 GHz tracking + custom RuView fusion server/app, ~₹2k indigenous hardware) took **2nd place**. Reference the win when writing docs/pitches; `README.md` portability + hardware sections were built for exactly this kind of demo.

---

## 8. Environment facts worth remembering

- `uv` at `C:\ProgramData\chocolatey\bin\uv.exe` works from PowerShell (it prints progress to stderr, which PowerShell surfaces as `NativeCommandError` noise — harmless; pipe through `2>&1 | Out-String`).
- `python` may not be on PATH; `C:\Python314\python.exe` exists. Node is installed but not on PATH.
- Full `PySide6` = 250 MB, `PySide6-Essentials` = 78 MB and covers QtWidgets + pyqtgraph.
- Offscreen Qt on Windows starts with an **empty font database** (all glyphs become tofu) → the app registers `segoeui.ttf` / `consola.ttf` itself.
- GUI-subsystem exes don't block PowerShell `&`; use `Start-Process -Wait -PassThru` with redirection.
- `Win32_SerialPort` sometimes omits real ports; trust pyserial `list_ports()`.
- Private repo `D:\Ruview_v1` → https://github.com/beastbroak30/human-pose-vital-using-rf (branch `main`). `gh` is authed as `beastbroak30`; there is no global git identity, commits use the GitHub noreply address and real timestamps (user declined backdating). `.gitignore` keeps `.venv/`, `build/`, `dist/`, ESP-IDF build trees and vendor blobs out.
- `assertIn(float("nan"), xs)` always fails — NaN != NaN.
- opencode agents: `D:\Ruview_v1\.opencode\agents\ruview-ui.md` (`mode: all`, model `opencode/glm-5.3-flash-free`). Its frontmatter uses `permission:`; the older global agents' `tools:` key is silently ignored by opencode (routed into `options`).

---

## 9. The `ruview-ui` agent — usage and when to trigger it

**File:** `D:\Ruview_v1\.opencode\agents\ruview-ui.md` · **model:** `opencode/glm-5.3-flash-free` · **mode:** `all` (can be a primary agent *and* a subagent) · **step budget:** 80.

**How to invoke it (three ways, all equivalent):**
1. **TUI picker** — select `ruview-ui` as the active agent, then just talk (it already carries the LD6002 ground truth, file map and build commands).
2. **Mention** — type `@ruview-ui <task>` in a message.
3. **Delegate from another agent** — `task` tool with `subagent_type: "ruview-ui"`, or from a shell: `opencode run --agent ruview-ui "<self-contained task>"`.

**Trigger it when** the work is Python/UI in `D:\Ruview_v1` and is *implementation*, not investigation:
- building or changing the RuView Vitals app (widgets, charts, theme, CLI, packaging);
- writing/extending `protocol.py`, `serial_worker.py`, `detect.py`, `model.py`, `replay.py`, tests;
- producing a fixture-replay screenshot, a PyInstaller build, or a protocol decoder spike;
- a bounded refactor with a clear acceptance test.

**Do NOT trigger it when:**
- the task is **firmware / hardware** (flashing, ESP-IDF, wiring, `usbipd`) — use `embedded` / `hardware`, and remember the permission gate;
- the protocol or API is **not yet verified** — research first (`websearch` + `docs/`), otherwise it will confidently implement the wrong thing;
- the job is **open-ended debugging with unknown state** — the parent agent diagnoses, then hands over a scoped fix;
- it would take **more than ~60 steps** — split it into phases (parser → model → UI → packaging). It has hit the 80-step ceiling mid-task twice; a "max steps reached" report means *the last edits were not verified*, so the parent must re-run `compileall`, `unittest` and the screenshot.

**How to brief it (it starts fresh every time):** self-contained prompt with the exact paths, what is frozen, the change wanted, and the commands + acceptance numbers. It cannot see this conversation. Good pattern used so far:
`read these files → change X → run these 3 commands → paste real output (no paraphrasing)`.

**Verify its output yourself.** It has produced real bugs (port auto-select chose a Bluetooth COM port) and once reported a step-limit stop — always re-run the tests and look at the screenshot before telling the user it is done.

**Peers:** `explore`/`scout` (fast recon), `general`/`research` (web research), `review-hw` (read-only firmware review), `embedded`/`hardware` (firmware, PCB, RF).
