# RuView Setup — Project Handoff
_Created: 2026-10-18 · Source session: research chat started in C:\Windows\System32_

## Mission
Set up **RuView (WiFi-DensePose)** — `github.com/ruvnet/RuView` — a WiFi-sensing system that
turns WiFi CSI + mmWave radar into human pose estimation, vital signs, and presence/position
tracking. Runs 100% on edge hardware, no cloud. Rust primary pipeline, ESP32 CSI nodes.

## Current state
- **Mode: PLANNING / RESEARCH ONLY** — user said "no execution until I specifically say".
  (Exception granted: creating this handoff folder + stock-checking via Chrome DevTools MCP.)
- **No commands have been executed as part of the build yet.**

## Environment (verified on this machine)
| Tool | Status |
|---|---|
| Node.js | v24.21.0 ✅ |
| Rust | 1.98.1 ✅ |
| Python | 3.14.7 ✅ |
| Docker | ❌ not installed |
| ESP-IDF | ✅ v5.5.5 in **WSL Ubuntu-24.04** (`~/esp/esp-idf`) |

Working dir was `C:\System32` — project has moved to **D:\Ruview_v1** (this folder).

## Hardware inventory (owned)
| Item | Role in system |
|---|---|
| 3× ESP32-S3 dev boards (16 MB flash) | CSI sensing mesh nodes (esp32-csi-node firmware) |
| 1× ESP32 (classic) | **Spare** (superseded 2026-10-18: mmWave nodes now ESP32-C3 per user decision) |
| 1× Hi-Link HLK-LD6002 (60 GHz, UART) | Heart rate + breathing sensor → mounts on ESP32-C3 #2 |

## Shopping list (pending purchase)
| Item | Store | Price | Status |
|---|---|---|---|
| HLK-LD2450 (24 GHz tracking radar) | Quartz | ₹622 (excl. GST) | ✅ IN STOCK (verified 2026-10-18, 47 units, SKU MOD-QC5950) |
| 2× ESP32-C3 SuperMini HW-466AB (user decision: one board per mmWave sensor) | Quartz | ₹235/each (excl. GST) | ✅ IN STOCK (verified 2026-10-18, 478 units, SKU DVB-QC3883) |
| LD2450 1.25 mm 4-pin cable | Quartz | ~₹20–40 | ⚠️ NOT confirmed included — verify before checkout |
| MP1584/mini-360 buck module (≥1 A @ 3.3 V for LD6002) | Quartz | ~₹30–60 | Stock-check pending |
| FT232RL USB-TTL adapter (3.3/5 V selectable — set **3.3 V** for LD6002) | Quartz | ₹104 (excl. GST) | ✅ IN STOCK (verified 2026-10-18, 723 units, SKU MOD-QC0340). Robu alternates: ₹319 generic / ₹649 Waveshare genuine. Note: Quartz listing has counterfeit-chip risk per reviews — read ld6002-notes.md section  Validation (CP210x fails silently @ 1382400) |

**Order total: ₹622 + 2×₹235 = ₹1,092 excl. GST ≈ ₹1,289 incl. GST** (single Quartz order clears ₹500 free-shipping bar). User buys from Robu/Quartz only; Robu's C3 listings were all OOS on 2026-10-18.

## Setup plan (phases)
1. **Phase 0 — Tooling:** `npx @ruvnet/ruview doctor` then `npx @ruvnet/ruview` onboarding
2. **Phase 1 — Server:** clone repo → `cd v2` → `cargo build --release` → `cargo test --workspace`
   (Rust pipeline ~810× faster than legacy Python; no Docker path exists on this machine)
3. **Phase 2 — Verify simulated:** REST `:3000/health`, `/api/v1/sensing/latest`, vital-signs, pose; WS `:3001/ws/sensing`
4. **Phase 3 — CSI mesh (3× S3):**
   - Install ESP-IDF v5.4 (**Windows**: build via Python subprocess, NOT MSYS2/Git Bash — MSYSTEM env must be stripped)
   - Build `firmware/esp32-csi-node/` (16 MB flash → standard template config)
   - esptool flash offsets: 0x0 bootloader, 0x8000 part-table, 0xf000 ota_data, 0x20000 app
   - `provision.py --port COMx --ssid ... --target-ip <sink> --node-id 1..3` + TDM mesh slots
   - ⚠️ Issue #391: flashing erases ENTIRE `csi_cfg` NVS namespace → pass the FULL flag set every time
   - ⚠️ `provision.py --help` needs `PYTHONUTF8=1` on Windows (non-ASCII help text)
5. **Phase 4 — Vitals node:** ESP32-C3 #2 + LD6002 (user decision 2026-10-18, supersedes "ESP32 classic") → `docs\ld6002-notes.md`
   - C3 note: console over native USB-Serial/JTAG frees UART0/UART1; LD6002 TX0 → U0RXD @ 1382400 baud (80 MHz APB ÷ 1382400 ≈ 57.9, OK on C3)
   - LD6002 power: external ≥1 A 3.3 V buck rail (never the devkit 3V3 pin); P19/Boot1 → GND
6. **Phase 5 — Position node:** ESP32-C3 #1 + LD2450 (UART @ 256000; ESPHome official `ld2450` component → `ruview mmwave --source esphome` path; ESPHome builds via `pip install esphome` since **no Docker exists on this machine**)
7. **Phase 6 — Fusion:** RuView consumes CSI + mmWave streams (ADR chain supports ~48-byte fused vitals)

## Key facts about RuView (researched)
- Docs: `docs/user-guide.md`, `docs/build-guide.md`; ADRs in `docs/adr/` (ADR-012 hardware, ADR-110 C6, ADR-060 channel/MAC, ADR-151 room pipeline, ADR-182 harness hardening)
- Ports: REST 3000, WebSocket 3001, UDP CSI sink 5005
- Docker image needs `RUVIEW_API_TOKEN` or it exits code 64
- UDP sink binds 127.0.0.1 by default → `--udp-bind 0.0.0.0 --udp-allow <node-subnet>` needed for real ESP32 nodes
- npm toolkit `@ruvnet/ruview` (zero-dep): doctor, devices, esp32 --watch, mmwave --source esphome, mcp start, claim-check, verify
- RuView also ships a Claude Code plugin + Codex prompt mirror + MCP server

## Open questions
1. ~~2 extra boards: Option A vs Option B~~ **RESOLVED 2026-10-18:** 2× ESP32-C3 SuperMini @ ₹235 chosen (one per mmWave sensor — LD2450 + LD6002), not satellites.
2. ~~Satellite vs load-bearing role~~ **RESOLVED:** both C3s are dedicated mmWave sensor nodes; CSI mesh stays 3× S3.
3. Which ESP32-S3 devkit model exactly (want: devkit archetype w/ USB-UART bridge; affects flashing).
4. **Pre-purchase gate:** verify RuView `mmwave --source esphome` ingest accepts LD2450 output format (their kit uses MR60BHA2) before approving the Quartz order.

## Working agreements
- No flashing / no builds / no purchases until user explicitly approves each step.
- Stock checks & doc research via Chrome DevTools MCP are permitted.
- All prices in INR (₹).
