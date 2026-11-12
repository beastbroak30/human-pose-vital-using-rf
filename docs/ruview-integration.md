# RuView Integration Design — LD6002 + LD2450 + 3× ESP32-S3 CSI into upstream RuView

**Date:** 2026-10-27
**Status:** design doc; no firmware, app or upstream code changed in this session. **2026-11-12: section 5's clone/submodule plan is superseded — the patched tree ships in-repo at `vendor/ruview-src/` (see `docs/agent-guide.md` section 1).**
**Upstream source of truth:** local shallow clone of `github.com/ruvnet/RuView` @ `main`, commit `3686bc7` ("Merge pull request #2369 … e2e-release-20261026") at `<repo>\vendor\ruview-src`. This is the exact commit the [v0.8.16-esp32 release](https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32) was built from (release notes state source revision `3686bc770f77eb6161d5379861dcd09d7d9a1e4b`). **2026-10-27 research:** re-verified live via the GitHub API — `3686bc7` is still `main` HEAD and `v0.8.16-esp32` is still the newest firmware release; nothing newer exists to pull. See `docs/ruview-mmwave-research.md` for the full evidence.
**Local facts:** `AGENTS.md` (workspace memory), `docs/ld2450-research.md` section 7 (packet-semantics mismatch), `docs/ld2450-notes.md`, `docs/ld6002-notes.md`, `firmware/c3_ld2450_node/main/*`, `app/src/ruview_vitals/ruview_proto.py`.

All `file:line` references are to the clone at `3686bc7` unless prefixed `<repo>`.

---

## 0. Executive verdict

**The upstream sensing-server can already ingest 2 of our 3 packet types.**

| Packet | Upstream server today |
|---|---|
| `0xC5110002` vitals (32 B) | **Fully routed** — per-node state, room fusion, WS `sensing_update` + `edge_vitals` (`v2/crates/wifi-densepose-sensing-server/src/main.rs:12471-12737`) |
| `0xC5110004` fused vitals (48 B) | **Routed, broadcast-only** — WS `edge_fused_vitals` JSON, but *not stored* in `AppStateInner`/`NodeState`, so REST `/api/v1/status` and `/api/v1/nodes` never see it (`main.rs:12770-12807`) |
| `0xC5110003` features (48 B) | **Silently dropped** — no parser anywhere in the UDP loop; the datagram falls through every handler and the loop just continues (`main.rs:13250-13251`). The hardware crate classifies it as a sibling (`v2/crates/wifi-densepose-hardware/src/esp32_parser.rs:52,70`) but nothing routes it |

The byte **layouts** of our firmware packets match upstream exactly (verified field-by-field in section 3). What does not match is packet **semantics** (section 3.4): our `motion_energy` carries mean |speed| in cm/s where upstream expects a ~0..1 phase-variance metric, and our `0xC5110003` carries millimetre coordinates where upstream expects a normalized ADR-069 feature vector at 1 Hz. Because the server drops `0003` outright, nothing is corrupted *today* — but the vitals `motion_energy` mismatch is live and does distort server-side feature fusion.

**Bottom line:** no structural rewrite is needed. The integration is: (1) fix two semantic fields in *our* firmware, (2) add one small parser + route upstream for `0003` (or stop sending it), (3) persist fused-vitals state upstream so mmWave distance/targets reach REST, (4) optionally add a real LD2450 tracking packet under a new magic. Everything else is configuration, provisioning and a small LD6002 USB bridge.

---

## 1. Target architecture

```
                        ┌──────────────────────────────────────────────────────┐
                        │            Windows PC  (<repo>)                │
                        │                                                      │
   3× ESP32-S3          │   ┌────────────────────────────┐   ┌──────────────┐  │
   CSI nodes            │   │  RuView sensing-server     │   │ RuView       │  │
 (Wi-Fi STA, CSI)       │   │  (Rust/Axum, v2 crate)     │   │ Vitals app   │  │
┌──────────────┐        │   │                            │   │ (PySide6)    │  │
│ S3 #1 id=1   │UDP 5005│   │  UDP :5005  ← all nodes    │   │              │  │
│ slot 0       │───────►│──►│  REST :3000  /api/v1/*     │◄─WS─ /ws/sensing │  │
└──────────────┘        │   │  WS   :3001  /ws/sensing   │ 3001  + REST     │  │
┌──────────────┐        │   │  --udp-allow 192.168.1.0/24│  :3000           │  │
│ S3 #2 id=2   │───────►│──►│                            │   └──────────────┘  │
└──────────────┘        │   │  state: node_states[],     │                     │
┌──────────────┐        │   │  edge_vitals, edge_fused,  │                     │
│ S3 #3 id=3   │───────►│──►│  pose tracker, room fuse   │                     │
└──────────────┘        │   └────────────▲───────────────┘                     │
                        │                │ UDP 5005 (LAN)                      │
                        │                │                                     │
                        │   ┌────────────┴───────────────┐   USB (FTDI)       │
                        │   │ C3 LD2450 middleman node   │   ┌─────────────┐  │
                        │   │ (firmware/c3_ld2450_node)  │   │ LD6002      │  │
                        │   │ 24 GHz tracking, NO CSI    │   │ 60 GHz      │  │
                        │   │ Wi-Fi STA → UDP 5005       │   │ vitals      │  │
                        │   │ emits 0xC5110002/0003/0004 │   └──────┬──────┘  │
                        │   └────────────────────────────┘          │ COM11   │
                        │                                           ▼         │
                        │   ┌──────────────────────────────────────────────┐  │
                        │   │ ld6002_bridge.py  (USB → UDP 5005)           │  │
                        │   │ serial 115200 → FrameParser (protocol.py)    │  │
                        │   │ → 0xC5110002 vitals + 0xC5110004 fused       │  │
                        │   │   with REAL heart/breath from the LD6002     │  │
                        │   └──────────────────────────────────────────────┘  │
                        └──────────────────────────────────────────────────────┘
```

Design notes:

- **The C3 LD2450 node is a peer sensor, not a CSI node.** ESP32-C3 has no CSI API (upstream firmware is S3/C6-only; `firmware/esp32-csi-node/README.md` targets S3 + C6). It joins as a plain Wi-Fi STA emitting RuView packets — exactly what `rv_wifi.c` already implements (UDP to `192.168.1.39:5005`, currently disabled by default).
- **2026-10-27 research:** upstream's npm device layer (ADR-373, `ruview_mmwave_read`) supports **MR60BHA2 (115200) and LD2410 (256000) only** — our LD2450/LD6002 are not readable by it. The UDP packet path in this doc is the correct integration route; do not attempt the npm tool first.
- **The LD6002 has no radio and no firmware we control** — it is a UART sensor behind the FTDI on COM11. A small host bridge (`ld6002_bridge.py`, Phase 2) reuses `app/src/ruview_vitals/protocol.py`'s verified `FrameParser` and emits `0xC5110002`/`0xC5110004` with *real* heart/breath — the one thing no other node can measure.
- **One UDP port, many packet types.** Upstream multiplexes CSI frames and sibling packets on port 5005 by magic (`esp32_parser.rs:43-77` documents this explicitly: "A CSI-only consumer will therefore see these interleaved with CSI frames. They are *not* corruption").
- **The app switches transport, not architecture.** `RuViewServerWorker` (Phase 4) consumes WS `:3001/ws/sensing` + REST `:3000/api/v1/*` and feeds the existing `TrackingModel`/view pages; the serial workers stay for direct-serial mode.

---

## 2. Packet contracts (upstream definition, byte-by-byte)

All multi-byte fields **little-endian**. Sources: `firmware/esp32-csi-node/main/edge_processing.h` (packed structs + `_Static_assert` sizes) and the server parsers in `v2/crates/wifi-densepose-sensing-server/src/main.rs`.

### 2.1 `0xC5110001` — ADR-018 raw CSI frame (variable length)

Source: `v2/crates/wifi-densepose-hardware/src/esp32_parser.rs:6-22` (doc), `:41` (magic), `:80` (`HEADER_SIZE=20`), `:88` (`MAX_IQ_PAIRS=1024`).

| Off | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| 0 | 4 | u32 LE | magic `0xC5110001` | |
| 4 | 1 | u8 | node_id | |
| 5 | 1 | u8 | n_antennas | 1..4 (`:147`) |
| 6 | 2 | u16 LE | n_subcarriers | ≤ 1024/n_antennas (`:160-166`) |
| 8 | 4 | u32 LE | freq MHz | e.g. 2437 |
| 12 | 4 | u32 LE | sequence | |
| 16 | 1 | i8 | rssi_dbm | |
| 17 | 1 | i8 | noise_floor_dbm | |
| 18 | 1 | u8 | ppdu_type | ADR-110: 0=HT/legacy, 1=HE-SU, 2=HE-MU, 3=HE-TB (`:19`) |
| 19 | 1 | u8 | flags | ADR-110: bit0 bw40, bit2 STBC, bit3 LDPC, bit4 15.4-sync (`:20`) |
| 20 | N*2 | i8,i8 | I/Q pairs | n_antennas × n_subcarriers pairs |

Real S3 frames: 64–306 subcarriers, 1 antenna (`esp32_parser.rs:594-607` test).

### 2.2 `0xC5110002` — ADR-039 edge vitals (32 B)

Sources: `edge_processing.h:212-227` (struct, `_Static_assert(sizeof==32)` at `:227`); server parser `main.rs:3404-3438`; person-count sanitizer `main.rs:3394-3401` (`EDGE_MAX_PERSONS=4`, count forced 0 when presence flag clear).

| Off | Size | Type | Field | Upstream semantics |
|---:|---:|---|---|---|
| 0 | 4 | u32 LE | magic `0xC5110002` | |
| 4 | 1 | u8 | node_id | |
| 5 | 1 | u8 | flags | bit0 presence, bit1 fall, bit2 motion (`:215`) |
| 6 | 2 | u16 LE | breathing_rate | BPM × 100 (`:216`) |
| 8 | 4 | u32 LE | heartrate | BPM × 10000 (`:217`) |
| 12 | 1 | i8 | rssi | plausibility gate: ≤ −10 dBm (`main.rs:1043-1049`); 0/−1/−2 treated as firmware sentinel and excluded from RSSI history (`main.rs:12504-12515`) |
| 13 | 1 | u8 | n_persons | 0..4, must be 0 when presence clear (`main.rs:3396-3401`) |
| 14 | 2 | — | reserved | |
| 16 | 4 | f32 LE | motion_energy | **phase-variance motion metric, ~0..1** (`:221`) |
| 20 | 4 | f32 LE | presence_score | 0..1 (`:222`); server clamps `min(1.0)` at `main.rs:12637` |
| 24 | 4 | u32 LE | timestamp_ms | ms since boot (`:223`) |
| 28 | 4 | — | reserved2 | |

Server-side consumption (`main.rs:12471-12737`): per-node `NodeState.edge_vitals`, fall rising-edge telemetry, RSSI history, `features.variance = motion_energy` (`:12596`), room person count, `sensing_update` + gated `edge_vitals` WS messages (`:8635-8684`). Numeric breathing/heart are published **only** when explicit calibration is fresh AND exactly one occupant (`main.rs:8643-8653`, ADR-355 zero-vitals startup requirement per the v0.8.16 release notes).

### 2.3 `0xC5110003` — ADR-069 feature vector (48 B)

Sources: `edge_processing.h:229-241` (`_Static_assert(sizeof==48)` at `:241`); semantics `docs/adr/ADR-069-cognitum-seed-csi-pipeline.md:139-167` ("8-dimensional **normalized** feature vector", "**Transmission rate: 1 Hz** … keeps UDP bandwidth under 50 bytes/s per node").

| Off | Size | Type | Field | Upstream semantics |
|---:|---:|---|---|---|
| 0 | 4 | u32 LE | magic `0xC5110003` | |
| 4 | 1 | u8 | node_id | |
| 5 | 1 | u8 | reserved | |
| 6 | 2 | u16 LE | seq | |
| 8 | 8 | i64 LE | timestamp_us | µs since boot |
| 16 | 32 | 8× f32 LE | features[8] | **normalized 0..1** vector. Authoritative dimension table ([docs/user-guide.md](https://github.com/ruvnet/RuView/blob/main/docs/user-guide.md), "Feature vector dimensions"; ADR-069 `:139-167`, normalization note `:296`): dim0 `presence_score/10`, dim1 `motion_energy/10`, dim2 `breathing_bpm/30`, dim3 `heartrate_bpm/120`, dim4 phase variance (Welford top-K), dim5 `persons/4`, dim6 fall flag 0/1, dim7 `(rssi+100)/100` |

**Server handling: NONE.** No `parse_edge_feature` exists; the magic is only named in `esp32_parser.rs:52,70` and the UDP loop drops such datagrams silently (section 0). ADR-069's consumer was the *Python* Seed bridge (`scripts/seed_csi_bridge.py`, PR #350 — `FEATURE_PKT_FMT = "<IBBHq8f"`, UDP→HTTPS into the Cognitum Seed RVF store), not the Rust server.

### 2.4 `0xC5110004` — ADR-063 fused vitals (48 B)

Sources: `edge_processing.h:243-270` (`_Static_assert(sizeof==48)` at `:270`); server parser `main.rs:3565-3612`; magic-collision history issue #928 (`main.rs:3524-3531`, WASM moved to `0xC5110007`).

| Off | Size | Type | Field | Upstream semantics |
|---:|---:|---|---|---|
| 0–27 | 28 | — | *identical to vitals layout* | flags bit3 = mmwave_present (`:250`) |
| 14 | 1 | u8 | mmwave_type | `mmwave_type_t`: 1=MR60BHA2, 2=LD2410 (`firmware/esp32-csi-node/main/mmwave_sensor.h:23-24`); **no LD2450 member** |
| 15 | 1 | u8 | fusion_confidence | 0..100 |
| 16 | 4 | f32 LE | motion_energy | as vitals |
| 20 | 4 | f32 LE | presence_score | as vitals |
| 24 | 4 | u32 LE | timestamp_ms | |
| 28 | 4 | f32 LE | mmwave_hr_bpm | raw mmWave HR (`:261`) |
| 32 | 4 | f32 LE | mmwave_br_bpm | raw mmWave BR (`:262`) |
| 36 | 4 | f32 LE | mmwave_distance | nearest target, **cm** (`:263`) |
| 40 | 1 | u8 | mmwave_targets | target count (`:264`) |
| 41 | 1 | u8 | mmwave_confidence | 0..100 (`:265`) |
| 42 | 2 | — | reserved3 | |
| 44 | 4 | — | reserved4 | |

Server-side: presence accepts flags bit0 **or** bit3 (`(flags & 0x09) != 0`, `main.rs:3579`); broadcast as `edge_fused_vitals` WS JSON with the full mmWave sub-object (`main.rs:12784-12805`). **Not stored in state** — see section 4.2.

### 2.5 `0xC5110006` — ADR-081 feature state (60 B) — context only

Source: `firmware/esp32-csi-node/main/rv_feature_state.h:46-73` (`_Static_assert(sizeof==60)`). This is the *default upstream payload* going forward (ADR-081 Layer 5: "Two streams only: feature_state (default) and debug_csi_frame"). Layout: magic, node_id, mode, seq u16, ts_us u64, then 9× f32 (motion/presence/resp+conf/heart+conf/anomaly/env_shift/coherence), quality_flags u16, reserved u16, crc32 u32 (IEEE over bytes 0..56). **Also not parsed by the server today** (same silent drop). Relevant to us only as the long-term upstream direction; our nodes do not emit it.

### 2.6 `0xC5110005` / `0xC5110007` — not used by us

`0005` = ADR-039 compressed CSI (Tier 1 delta compression); `0007` = ADR-040 WASM output (reassigned from 0004 per issue #928, `main.rs:3485-3522`). Listed for completeness; `esp32_parser.rs:56,60`.

---

## 3. Mismatch table: upstream vs our firmware vs our Python decoder

Sources: upstream `edge_processing.h` (section 2); our firmware `<repo>\firmware\c3_ld2450_node\main\rv_packet.c` / `rv_packet.h`; our app `<repo>\app\src\ruview_vitals\ruview_proto.py`.

### 3.1 `0xC5110002` vitals — layout

| Off | Upstream (`edge_processing.h:212-225`) | Our `rv_build_vitals` (`rv_packet.c:70-88`) | Our Python (`ruview_proto.py:80,188-212`) | Verdict |
|---:|---|---|---|---|
| 0 | magic u32 | `put_u32(out+0, RV_MAGIC_VITALS)` | `<I` | ✅ match |
| 4 | node_id u8 | `out[4] = node_id` | `B` | ✅ |
| 5 | flags u8 | `out[5] = s->flags` | `B` | ✅ |
| 6 | breathing u16 (BPM×100) | `put_u16(out+6, 0)` | `H`, `/100.0` | ✅ layout |
| 8 | heart u32 (BPM×10000) | `put_u32(out+8, 0)` | `I`, `/10000.0` | ✅ layout |
| 12 | rssi i8 | `out[12] = 0` | `b` | ✅ layout; ⚠️ value 0 is "implausible" upstream (`main.rs:1043`) — harmless (treated as sentinel) but send a real value or −100 |
| 13 | n_persons u8 | `out[13] = s->n_targets` | `B` | ✅ layout; semantics OK (targets ≈ persons, 0..3 ≤ 4, presence-gated by our flags) |
| 14 | reserved[2] | zeroed by memset | `2x` | ✅ |
| 16 | motion_energy f32 | `put_f32(out+16, s->mean_abs_speed)` — **mean |speed| in cm/s** | `f` | ✅ layout, ❌ **semantics** (section 3.4) |
| 20 | presence_score f32 | `put_f32(out+20, n_targets/3.0)` | `f` | ✅ layout, ✅ semantics (0..1) |
| 24 | timestamp_ms u32 | `put_u32(out+24, f->ts_ms)` | `I` | ✅ |
| 28 | reserved2 u32 | `put_u32(out+28, 0)` | `I` | ✅ |

### 3.2 `0xC5110003` features — layout

| Off | Upstream (`edge_processing.h:232-239`) | Our `rv_build_features` (`rv_packet.c:120-140`) | Our Python (`ruview_proto.py:81-82,254-257`) | Verdict |
|---:|---|---|---|---|
| 0 | magic u32 | ✅ | ✅ | ✅ |
| 4 | node_id u8 | ✅ | ✅ | ✅ |
| 5 | reserved u8 | `out[5] = 0` | `_reserved` | ✅ |
| 6 | seq u16 | `put_u16(out+6, seq)` | `H` | ✅ |
| 8 | timestamp_us i64 | `put_u64(out+8, timestamp_us)` | `q` | ✅ |
| 16 | features[8] f32 **normalized ADR-069 vector** | `x1,y1,x2,y2,x3,y3` in **mm**, `features[6]`=target count, `features[7]`=mean |speed| cm/s | same custom layout | ✅ layout, ❌ **semantics** — coordinates are NOT a normalized feature vector; values like `2750.0` and `50.0` are impossible as 0..1 features |

Cadence: upstream 1 Hz (ADR-069 `:167`); ours ~11 Hz (every LD2450 frame). Bandwidth impact trivial (48 B × 11 Hz), but it is 11× the documented cadence.

### 3.3 `0xC5110004` fused — layout

| Off | Upstream (`edge_processing.h:246-268`) | Our `rv_build_fused` (`rv_packet.c:90-118`) | Our Python (`ruview_proto.py:83,215-251`) | Verdict |
|---:|---|---|---|---|
| 0–27 | vitals-identical prefix | ✅ same as section 3.1 | ✅ | ✅ |
| 14 | mmwave_type u8 | `RV_MMWAVE_TYPE_LD2410` = 2 (`rv_packet.h:42`) | `B` | ⚠️ documented deviation — upstream enum has no LD2450 member (`mmwave_sensor.h:23-26`); 2 = LD2410 is the closest "24 GHz presence+distance" type. Server passes the byte through verbatim (`main.rs:3581`), so nothing breaks |
| 15 | fusion_confidence u8 | `present ? 100 : 0` | `B` | ✅ |
| 28 | mmwave_hr_bpm f32 | `0.0f` | `f` | ✅ — LD2450 cannot measure HR; upstream test itself uses real values but 0 is structurally fine |
| 32 | mmwave_br_bpm f32 | `0.0f` | `f` | ✅ |
| 36 | mmwave_distance f32 cm | `s->nearest_cm` | `f` | ✅ — correct unit (cm), matches ADR-063 |
| 40 | mmwave_targets u8 | `s->n_targets` | `B` | ✅ |
| 41 | mmwave_confidence u8 | `present ? 100 : 0` | `B` | ✅ (could carry real signal quality later) |
| 42–47 | reserved3 u16 + reserved4 u32 | zeroed | `H I` | ✅ |

### 3.4 Semantic mismatches that matter (and the required **our-firmware** changes)

| # | Field | We send | Upstream expects | Live consequence | Required change (OUR firmware) |
|---|---|---|---|---|---|
| S1 | vitals `motion_energy` (off 16) | mean \|speed\| in **cm/s** (e.g. 50.0) | phase-variance motion metric **~0..1** | Server feeds it straight into `features.variance` / `motion_band_power` / `spectral_power` (`main.rs:12596-12601`) and `fuse_multi_node_features` — a 50.0 variance poisons room-level feature fusion and any variance-based classification | Map to 0..1, e.g. `motion_energy = min(mean_abs_speed / 100.0, 1.0)` (100 cm/s ≈ fast walk saturates) or a smoothed motion indicator |
| S2 | features `features[0..7]` (off 16) | mm coordinates + count + cm/s | normalized 0..1 ADR-069 vector, 1 Hz | **No live consequence** — server drops `0003` (section 0). Latent trap if upstream ever routes it | Either (a) stop emitting `0003` and move coordinates to a new tracking packet (section 4.4), or (b) emit a true ADR-069 vector at 1 Hz and keep coordinates local-only. Do **not** leave the overload in place |
| S3 | vitals `rssi` (off 12) | 0 | plausible ≤ −10 dBm | Treated as sentinel; RSSI history keeps previous value (`main.rs:12504-12515`). Cosmetic | Send a real RSSI (we have Wi-Fi STA — `rv_wifi.c` can read it) or a fixed −100 |
| S4 | fused `mmwave_type` (off 14) | 2 (LD2410) | enum without LD2450 | Passthrough only; JSON shows `"type": 2` | Upstream: add `MMWAVE_TYPE_LD2450 = 3` to `mmwave_sensor.h:23-26`; then we switch to 3. Until then 2 is the documented deviation (`docs/ld2450-research.md` section 7.3) |
| S5 | vitals/fused `breathing`/`heart` | 0 | real BPM×100 / ×10000 | Server publishes numeric vitals only under the calibration + single-occupant gate (`main.rs:8643-8653`); zeros → `vital_candidates` fields `None` (`main.rs:12640-12648`) → WS `edge_vitals` carries `null` vitals with an `abstention_reason`. Correct behaviour, not a bug | None. LD2450 cannot measure these; the LD6002 bridge (Phase 2) is what supplies real values |

**What must change in our firmware (summary, diff-level — NOT applied in this session):**

1. `rv_packet.c:83` — `put_f32(out + 16, s->mean_abs_speed);` → `put_f32(out + 16, s->mean_abs_speed > 100.0f ? 1.0f : s->mean_abs_speed / 100.0f);` (S1). Same for the fused copy at `rv_packet.c:106`.
2. `rv_build_features` (`rv_packet.c:120-140`) — remove the coordinate overload (S2). Recommended: stop calling it from the publisher until a proper tracking packet exists (section 4.4), or emit an ADR-069-compliant vector.
3. `rv_packet.c:80` / `:102` — RSSI: read `esp_wifi_sta_get_ap_info()` RSSI in `rv_wifi.c` and pass it through, or write `−100` (S3).
4. After upstream merges `MMWAVE_TYPE_LD2450 = 3`: `rv_packet.h:42` → `#define RV_MMWAVE_TYPE_LD2450 3u` and `rv_packet.c:104` uses it (S4).

Everything else in our firmware is already protocol-correct. Notably the **endianness, offsets, sizes and scales are all right** — `docs/ld2450-research.md` section 7's "upstream server will misread it" applies to `0003` semantics and `motion_energy` magnitude only, not to framing.

### 3.5 Our Python decoder vs upstream

`ruview_proto.py` struct formats (`:80-83`) are byte-identical to upstream layouts for all three packets (verified against section 2 tables; the module's own docstring `:14-15` cites `edge_processing.h`). Its `FeaturePacket` docstring `:21-23` honestly documents the *custom* coordinate semantics — the decoder is internally consistent; it just decodes a packet whose payload is not what upstream means. If we adopt section 3.4-S2 option (a), `FeaturePacket.targets/nearest_mm` move to the new tracking packet decoder and `0003` decoding becomes the ADR-069 vector.

---

## 4. Structural changes needed in upstream RuView

The user's worry — "may need structural changes" — resolves to **five small, local changes**, none of which touch the CSI pipeline, the pose model or the workspace layout.

### 4.1 Route `0xC5110003` (or formally decide not to)

- **Where:** `v2/crates/wifi-densepose-sensing-server/src/main.rs` — add `fn parse_edge_feature(buf: &[u8]) -> Option<EdgeFeaturePacket>` next to `parse_esp32_vitals` (`:3404`), following the identical guard style (`len < 48`, magic check, `struct.pack`-style field reads per section 2.3). Route it in `udp_receiver_task` **before** the vitals check (~`:12471`), mirroring the fused-vitals block at `:12770-12807`: store `ns.edge_features` on `NodeState`, broadcast `{"type":"edge_feature", ...}`.
- **Effort:** ~60 lines + a test module cloned from `issue_928_magic_collision_tests` (`:3614`).
- **Alternative (cheaper, our-side):** stop emitting `0003` (section 3.4-S2a) and skip this change entirely. Recommended first step; add the parser only if we adopt ADR-069 features.

### 4.2 Persist fused-vitals state (mmWave distance/targets into REST)

- **Where:** `main.rs:12776-12807` — the fused block currently only `s.tx.send(json)`s. Add `s.latest_fused_vitals: Option<EdgeFusedVitalsPacket>` on `AppStateInner` (struct near `:498`) and `ns.edge_fused` on `NodeState`, then surface in the `/api/v1/status` handler and `GET /api/v1/nodes` (`:10748`) as `mmwave: {distance_cm, targets, confidence, type}`.
- **Why it matters for us:** the tracking page's "nearest distance / presence / motion" tiles and the fusion provenance logic need REST/WS access to per-node mmWave state without scraping the WS firehose.
- **Effort:** ~40 lines. Zero risk to existing paths (additive fields).

### 4.3 Feed mmWave range into the tracker (`ruview-track` / `tracker_bridge`)

- **Where:** `main.rs:12717` (`tracker_bridge::tracker_update`) is where pose persons get Kalman-tracked. A range-only mmWave observation cannot create a pose track, but it can gate/confirm one. The clean seam is `v2/crates/ruview-fusion/src/observation.rs:72` (`PresenceObservation`) — add an `mmwave_range: Option<f64>` observation source, consumed by `FusionEngine::fuse` (`engine.rs:77`). `ruview-track/src/manager.rs` stays untouched.
- **Minimal version:** skip this entirely in phase 1–3; our app already does its own LD2450+LD6002 fusion locally (`app/src/ruview_vitals/fusion.py`). Revisit only when we want *server-side* fusion.

### 4.4 A real LD2450 tracking packet (new magic, new ADR)

`0xC5110003` must not carry coordinates (section 3.4-S2). The upstream-clean way to get 3-target x/y/speed to the server:

- **Propose `0xC5110008` "edge tracking packet"**: magic u32, node_id u8, target_count u8, seq u16, ts_ms u32, then 3 × {x_mm i16, y_mm i16, speed_cms i16, res_mm u16} = 4 + 1 + 1 + 2 + 4 + 24 = 32 B. Sign semantics per `docs/ld2450-research.md` section 6.3 (sign-magnitude x/speed, offset y, geometric validity gate).
- **Where upstream:** name it in `esp32_parser.rs:67-77` (`ruview_sibling_packet_name`), parser in `wifi-densepose-hardware` (new `edge_tracking.rs`), route in `main.rs` UDP loop, feed `ruview-track/src/manager.rs` as target observations. Requires an ADR (the repo's convention — every packet magic has one).
- **Effort:** a half-day upstream PR + our firmware publisher change. Phase 5 (optional).

### 4.5 Diagnose the silent drop

- **Where:** `main.rs:13250-13251` — the UDP loop's `Ok` arm ends after the ESP32-frame block with **no else**: any unrecognized datagram (our `0003` today, `0006` always) vanishes without a log line or counter, even though `UDP_INGRESS` counters exist (`:12244-12250`). Add an `else { UDP_INGRESS.unrecognized.fetch_add(1,…); debug!(...) }`.
- **Why:** during integration this is the difference between "server ignored my packet" being a 2-minute diagnosis vs a 2-hour one.

### 4.6 `mmwave_type_t` enum member

- **Where:** `firmware/esp32-csi-node/main/mmwave_sensor.h:23-26` — add `MMWAVE_TYPE_LD2450 = 3`. Server-side no change needed (byte passthrough, `main.rs:3581`; JSON field already generic).
- **2026-10-27 research:** re-verified at `3686bc7` — the enum is still `NONE=0, MR60BHA2=1, LD2410=2, MOCK=99`; no LD2450 member. Related upstream change shipped in v0.8.16: PR #2368 narrowed the MR60BHA2 probe so LD6002B/LD6004 work-mode/low-power frames can no longer establish an MR60BHA2 identity (closes #2136). Note: an LD6002 hung off *upstream S3 firmware* would likely still be claimed as MR60BHA2 via its `0x0A15` heart-rate frame (benign — same Hi-Link frame layout decodes heart/breath identically) — document if that path is ever used; our host-side LD6002 bridge bypasses the probe entirely.
- **2026-10-27 research (adjacent, not our packets):** ADR-408 (exclude absent LD2410 targets from distance means) is *proposed* only; PR #2223 was closed unmerged, so the fix is not in the sensing-server. The same absent-vs-zero hygiene already lives in our model (zero-distance filtering).

### 4.7 New upstream seam: radar ground-truth labels (2026-10-27 research)

PR #2143 (merged 2026-10-05) added `RadarLabels` to `ruview-groundtruth`: it reads radar summary windows (JSON lines with `timestamp_ms`, `presence`, `target_count`, `distance_cm`, `targets[{x_m,y_m}]`) as **reference labels** with evidence grades — "the radar stays a reference; nothing here feeds an estimator" (ADR-303). Our LD2450 bridge (Phase 2 tooling) can emit these JSON lines so calibration and CSI inference can be validated against the radar with the repo's own agreement tooling. No packet changes; a host-side output option only.

**Mergeability:** all five changes are additive, single-file or two-file, follow existing in-file patterns (sibling-packet classification, `issue_928` test style, `UDP_INGRESS` counters), and none modify existing behaviour — small PRs, easy rebase. The upstream project moves fast (release the day before this doc); pin to a tag and rebase the fork periodically (section 5).

---

## 5. Submodule strategy

Options considered:

| Option | Mechanism | Pros | Cons |
|---|---|---|---|
| (a) submodule upstream + patch overlay crate | submodule `ruvnet/RuView`, our changes as a separate crate that wraps/patches | no fork maintenance | **cannot work for our changes** — section 4 needs edits *inside* `sensing-server/src/main.rs` and `esp32_parser.rs`; a wrapper crate cannot inject a UDP-loop branch. The `v2/patches/` dir (`ruvector-crv`) is for vendored *dependency* crates, not workspace members |
| (b) **fork → submodule the fork** ✅ | `github.com/beastbroak30/RuView` fork, submodule at `<repo>\vendor\ruview`, pinned to a release tag | we can commit the section 4 changes on a branch; upstream PRs cut from the same fork; pin = reproducible builds; matches the repo's existing submodule-heavy style (`.gitmodules` has 10 entries) | fork drift; must rebase periodically |
| (c) vendored copy | plain directory copy | zero git machinery | 100+ MB duplicate, no upstream tracking, merge hell |

**Recommendation: (b).** Exact commands (run from `<repo>`; **no commit/push in this session** — these are for the user):

```powershell
# 1. Fork once via the web UI or gh (user-approved step):
gh repo fork ruvnet/RuView --clone=false        # creates beastbroak30/RuView

# 2. Add the submodule pinned to the release commit we validated:
git submodule add https://github.com/beastbroak30/RuView vendor/ruview
git submodule set-branch --branch main vendor/ruview   # or a release branch
Push-Location vendor\ruview
git checkout 3686bc7        # = tag v0.8.16-esp32 source revision
Pop-Location
git add .gitmodules vendor\ruview

# 3. Integration branch for the section 4 changes (later, after Phase 0):
#    in vendor\ruview: git checkout -b ruview-vitals-integration
```

> **SUPERSEDED 2026-11-12:** section 5's submodule plan is historical. The final
> design vendors the pre-patched tree directly at `vendor/ruview-src/`
> (committed in the repo, ~42 MB; `setup.ps1` marker-checks it — no clone, no
> submodules, no patch). See `docs/agent-guide.md` section 1.

**Cargo workspace implications:** the submodule contains its own self-contained workspace at `vendor\ruview\v2` (members list in `v2/Cargo.toml:1-100+`). We do **not** add it to any workspace of ours and ours does not join theirs — the integration boundary is UDP/WS/REST, not cargo path-deps. Build inside `vendor\ruview\v2` directly. Note: `v2/Cargo.toml` members include submodule-backed crates (`crates/ruv-neural`, `crates/worldgraph`, `crates/ruview-swarm`, `crates/ruforecast`, `vendor/security/*`), so a first build needs `git submodule update --init --recursive` **inside** the fork — expect a multi-GB checkout and a long first compile (the workspace is ~70 crates; `cargo build --release -p wifi-densepose-sensing-server` builds only that crate's dep graph but workspace resolution still reads every member manifest).

---

## 6. Build & run on THIS machine (no Docker)

Docker is not installed; the upstream user guide's Docker path is out. Native cargo is verified present (Rust 1.98.1).

```powershell
# One-time (inside the submodule):
Push-Location <repo>\vendor\ruview\v2
git submodule update --init --recursive      # workspace members live in submodules
cargo build --release -p wifi-densepose-sensing-server
# Binary: <repo>\vendor\ruview\v2\target\release\sensing-server.exe
#   ([[bin]] name = "sensing-server", v2/crates/wifi-densepose-sensing-server/Cargo.toml:18-20)
```

- **Toolchain:** `v2/rust-toolchain.toml` pins `channel = "1.89"` (comment: ruvector-core needs ≥1.89). Installed 1.98.1 is newer; if `rustup` is present it will fetch 1.89 automatically, else override with `cargo +1.98 build …` after checking it compiles — 1.98 > 1.89 so the pin is a floor, not a ceiling.
- **Run (PowerShell), matching the upstream user guide's ESP32-S3 recipe** ([docs/user-guide.md](https://github.com/ruvnet/RuView/blob/main/docs/user-guide.md), "ESP32-S3 (Full CSI)"):

```powershell
$env:RUVIEW_API_TOKEN = "local-dev-token"     # required for /api/v1/* bearer auth (main.rs:14964-14992)
$env:RUST_LOG = "info"
<repo>\vendor\ruview\v2\target\release\sensing-server.exe `
  --source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 `
  --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24
```

  - `--udp-bind` defaults to `127.0.0.1` (ADR-296, `main.rs:132-137`); a routable bind **requires** `--udp-allow` (or `--udp-insecure-lan`) or the server refuses to start (`main.rs:14897-14905`). Loopback sources are always admitted (`main.rs:141-142`) — which is exactly what `mmwave_probe.py` uses, so **ingestion testing needs no firewall rule at all**.
  - `--source esp32` binds UDP and never runs the simulator (`plan_source`, `main.rs:5460-5465`). `auto` also works (binds UDP, simulates until the first real frame, `:5441-5451`).
- **Firewall rule for LAN nodes (admin — USER ACTION, not run in this session):**

```powershell
# PowerShell as Administrator:
New-NetFirewallRule -DisplayName "RuView CSI UDP 5005" -Direction Inbound `
  -Protocol UDP -LocalPort 5005 -Action Allow -Profile Private
```

- **Verify ingestion:**
  1. `curl http://127.0.0.1:3000/api/v1/status` (with `-Authorization: Bearer local-dev-token` once auth is on) → `source` should become `"esp32"`.
  2. `python tools\ruview\mmwave_probe.py --host 127.0.0.1 --port 5005 --rate 10` → server log shows `ESP32 vitals from 127.0.0.1:…: node=7 br=… hr=…` (`main.rs:12473`) and `Edge fused vitals … mmwave_targets=1` (`:12777`).
  3. WS check: `curl` cannot speak WS; use the app (Phase 4) or a 10-line python `websockets` client on `ws://127.0.0.1:3001/ws/sensing` (`main.rs:15066`) — expect `sensing_update`, `edge_vitals`, `edge_fused_vitals` messages.
  4. Negative check: the `0003` datagrams from the probe produce **no** log line (section 0) — that silence is itself the confirmation of section 4.1/section 4.5.

---

## 7. ESP32-S3 ×3 plan

**Hardware assumption:** 3× ESP32-S3 **16 MB** boards (per the user's plan; matches our S3 16 MB flash-offset notes in `AGENTS.md` section 6).

**Firmware source — use the release bundle, not a source build:**

- [v0.8.16-esp32](https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32) (2026-10-26, commit `3686bc7` — the same revision as our clone): bundles `esp32-csi-node-firmware-4mb.tar.gz` (S3 headless) / `8mb` (display) / `c6-4mb`. **The 4 MB layout runs fine on a 16 MB part** (it simply uses the first 4 MB; `partitions_16mb.csv` exists only to unlock dual 4 MB OTA slots + 8 MB FAT, which we don't need for 3 fixed nodes).
- Previous stable with the same NVS/TDM feature set: [v0.2.0-esp32](https://github.com/ruvnet/RuView/releases/tag/v0.2.0-esp32) (MAC filter, TDM, channel hopping, NVS config). v0.8.16 is a year newer with hardware-validated transport (release notes: "zero steady-state send failures, parser failures, watchdogs, panics, or reboots"); prefer it.
- Verify archives against the release `SHA256SUMS.txt` (README `firmware/esp32-csi-node/README.md:159-167`).

**Flash (four-offset install preserves NVS; README `:176-186`) — USER-APPROVED STEP:**

```powershell
python -m esptool --chip esp32s3 --port COM7 --baud 460800 `
  write_flash --flash_mode dio --flash_size 16MB `
  0x0     bootloader.bin `
  0x8000  partition-table.bin `
  0xf000  ota_data_initial.bin `
  0x20000 esp32-csi-node.bin
```

(Offsets match our own S3 notes: 0x0 / 0x8000 / 0xf000 / 0x20000.)

**Provisioning (`firmware/esp32-csi-node/provision.py`) — per node; also USER-APPROVED (writes NVS over serial):**

| Node | COM | node_id | tdm_slot | Notes |
|---|---|---|---|---|
| S3 #1 | COM7 | 1 | 0 | |
| S3 #2 | COM8 | 2 | 1 | |
| S3 #3 | COM9* | 3 | 2 | *COM9 is currently the C3 LD2450 node — re-check enumeration (`303a:1001` = C3) before opening; S3 boards enumerate differently |

```powershell
python provision.py --port COM7 --ssid "<ssid>" --password "<pass>" `
  --target-ip 192.168.1.39 --target-port 5005 `
  --node-id 1 --tdm-slot 0 --tdm-total 3
# repeat with --node-id 2 --tdm-slot 1 and --node-id 3 --tdm-slot 2
```

- `provision.py` is **additive-by-default** (issue #391/#574, docstring `:20-45`): it merges CLI flags with per-board state keyed by MAC — but our own hard-won rule still applies (`AGENTS.md` section 6): flashing erases the `csi_cfg` NVS namespace on *full* flash installs, so always pass the **full flag set** on the first provision of each board.
- **TDM/multistatic notes (ADR-029/031):** each node transmits NDP frames in its 4 ms slot while the others listen → N×(N−1) = 6 bistatic links for 3 nodes, 50 ms cycle ≈ 20 Hz ([TDM docs](https://deepwiki.com/ruvnet/RuView/3.3-multistatic-mesh-and-tdm-protocol); `tdm.rs` constants: 4 ms slot, 1 ms guard, 30 ms processing). Crystal drift ±10 ppm is within the 1 ms guard — no cross-node phase alignment needed at the schedule layer. Feature-level fusion (not signal-level) is the upstream-correct multi-node model (ADR-012). Channel hopping (`--hop-channels`, dwell 50 ms default) mitigates multipath fading.
- **2026-10-27 research (ADR-029 update, 2026-10-04):** multistatic fusion combines **phase** across nodes only when every frame declares a shared phase reference; independent ESP32 nodes and the amplitude-only server bridge fuse **amplitude only** and report the reason (`phase_fusion` in `/health/ready`, issue #1752). Expect `phase_fusion: amplitude-only` with our 3 stock S3 nodes — correct behaviour, not a defect. Literature agrees: per-sample random phase offsets on COTS devices make raw cross-node phase fusion meaningless without dedicated sync hardware ([arXiv:2204.03535](https://arxiv.org/abs/2204.03535), [arXiv:2408.16377](https://arxiv.org/abs/2408.16377); see `docs/ruview-mmwave-research.md` section 4).
- **Per-node verification checklist:**
  1. Serial boot log: Wi-Fi STA connected, node_id/tdm_slot echoed from NVS.
  2. Server log: `node {id} online (CSI)` (`main.rs:12937-12938`).
  3. `GET /api/v1/nodes` (`main.rs:10748`): 3 entries, each fresh (< 5 s staleness, `:11194`), with fps and RSSI.
  4. WS `sensing_update`: `nodes[]` length 3, `room_inference` aggregating all three (ADR-297 freshness-weighted vote, `main.rs:12589-12592`).
  5. TDM sanity: with `--tdm-total 3`, each node's CSI fps ≈ cycle rate share; a node stuck at 0 fps while others stream indicates a slot/hop misprovision.

---

## 8. Phased implementation plan

Each phase is one agent session. 🔒 = needs explicit user approval (permission gate).

| Phase | Scope | Acceptance criteria |
|---|---|---|
| **0. Fork + build + probe** | Fork to `beastbroak30/RuView` 🔒(fork/clone only — no flash), submodule at `vendor\ruview` pinned `3686bc7`, `cargo build --release -p wifi-densepose-sensing-server`, run loopback with `RUVIEW_API_TOKEN`, run `tools\ruview\mmwave_probe.py` | `sensing-server.exe` exists; `/health` 200; log shows `ESP32 vitals from … node=7` and `Edge fused vitals …`; `0003` silence confirmed |
| **1. C3 node → server over Wi-Fi** | Enable Wi-Fi/UDP on `c3_ld2450_node` (cfg commands + NVS, `rv_wifi.c` already targets 192.168.1.39:5005) 🔒(reflash/`cfg` over serial); apply our-firmware fixes section 3.4 (S1 motion_energy, S3 RSSI; stop or fix `0003`) 🔒(reflash); firewall rule section 6 🔒(admin) | Node appears in `/api/v1/nodes`; WS `edge_fused_vitals` shows real `distance_cm`/`targets` while walking; vitals `motion_energy` ≤ 1.0 in WS JSON |
| **2. LD6002 USB bridge** | `tools\ruview\ld6002_bridge.py`: COM11 115200 → `FrameParser` (reuse `app/src/ruview_vitals/protocol.py`) → emit `0xC5110002` (real heart/breath ×100/×10000) + `0xC5110004` (mmwave fields = LD6002 distance/status) at ~10 Hz. No firmware, no admin | WS `edge_vitals` carries non-null `breathing_rate_bpm`/`heartrate_bpm` after the LD6002 locks (30–60 s stillness for breath); server log shows node=8 vitals at ~10 Hz. **2026-10-27 research:** realistic accuracy envelope is ±5 bpm-class HR (independent FMCW measurements at 1 m, [Sensors 24(8):2448](https://www.mdpi.com/1424-8220/24/8/2448)) — do not hold the bridge to the vendor's undefined "90 %" claim; label values device-reported, not validated |
| **3. Three S3 CSI nodes** | section 7: download v0.8.16 bundle, flash ×3 🔒, provision ×3 🔒, firewall already open from Phase 1 | `/api/v1/nodes` lists 3 fresh CSI nodes; `room_inference` fuses them; TDM slots verified per checklist |
| **4. App consumes RuView** | `RuViewServerWorker` in `app/src/ruview_vitals/serial_worker.py` (WS `:3001/ws/sensing` + REST `:3000/api/v1/*`, reconnect/backoff like the serial workers); Source kind gains `RuView Server`; view pages unchanged | Screenshot from live server data (vitals + tracking pages); Disconnect kills the WS cleanly (generation-token pattern already in place) |
| **5. (optional) Upstream PRs** | section 4.1–section 4.6 as small PRs from the fork; LD2450 tracking packet ADR + `0xC5110008` (section 4.4) | PRs merged or open with CI green; our firmware switches to `MMWAVE_TYPE_LD2450=3` |

**Dependency order:** 0 → 1 → 2 (2 is independent of 1, can run parallel) → 3 → 4 → 5.

---

## 9. Sources

**Local clone (`<repo>\vendor\ruview-src` @ `3686bc7`):**
- `v2/crates/wifi-densepose-hardware/src/esp32_parser.rs` — magics `:41-60`, sibling classification `:67-77`, NonCsiPacket `:107-112`, ADR-018 layout `:6-22`, S3 306-sc test `:594-607`
- `v2/crates/wifi-densepose-sensing-server/src/main.rs` — CLI `:100-230`, `plan_source` `:5397-5503`, RSSI plausibility `:1043-1049`, person sanitizer `:3394-3401`, `parse_esp32_vitals` `:3404-3438`, `parse_wasm_output` `:3487-3522`, `parse_edge_fused_vitals` `:3565-3612`, vitals routing `:12471-12737`, fused routing `:12770-12807`, WASM `:12809-12829`, CSI frame `:12831+`, loop end/silent drop `:13250-13251`, allowlist drop `:12251-12273`, `edge_vitals_message_for_publication` `:8635-8684`, `/api/v1/nodes` `:10748`, WS route `:15066`, token auth `:14964-14992`
- `firmware/esp32-csi-node/main/edge_processing.h` — vitals `:212-227`, features `:229-241`, fused `:243-270`
- `firmware/esp32-csi-node/main/mmwave_sensor.h:23-26`; `rv_feature_state.h:46-73`
- `firmware/esp32-csi-node/provision.py` `:20-45,66-90`; `README.md:144-186` (bundles, flash offsets); `partitions_16mb.csv`
- `docs/adr/ADR-039`, `ADR-063`, `ADR-069:139-167,296,312`, `ADR-081`, `ADR-296`
- `v2/Cargo.toml` (workspace members), `v2/rust-toolchain.toml` (pin 1.89), `v2/crates/wifi-densepose-sensing-server/Cargo.toml:18-20` (bin name), `.gitmodules`

**Web (accessed 2026-10-27):**
- https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32 — release = commit `3686bc7`, bundles, ADR-355 note
- https://github.com/ruvnet/RuView/releases/tag/v0.2.0-esp32 — TDM/MAC-filter/NVS firmware, provision examples
- https://github.com/ruvnet/RuView/blob/main/docs/user-guide.md — `--source esp32 --udp-port 5005 --http-port 3000 --ws-port 3001 --udp-bind 0.0.0.0 --udp-allow <cidr>`, `RUVIEW_API_TOKEN` requirement
- https://deepwiki.com/ruvnet/RuView/3.3-multistatic-mesh-and-tdm-protocol — TDM cycle, N×(N−1) links, drift
- https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/network/esp_wifi.html — CSI API (S3 support)
- https://github.com/ruvnet/RuView/blob/main/docs/adr/ADR-059-live-esp32-csi-pipeline.md — live pipeline reference (UDP 5005 → WS → browser)
- **2026-10-27 research:** `docs/ruview-mmwave-research.md` (this workspace) — live GitHub API verification that `3686bc7` is still `main` HEAD; PR #2368/#2369 mmWave identification fix; PR #2143 radar ground-truth seam; ADR-029 phase-reference update; ADR-373 device-layer scope; sensor reality tables (LD2450/LD6002) and the 2023–2026 fusion-literature survey with 14 cited papers.

**Local workspace:** `<repo>\AGENTS.md`; `docs/ld2450-research.md` (section 6.3 decode rule, section 7 packet-semantics analysis, section 9 source table with all LD2450 vendor/community URLs); `docs/ld2450-notes.md`; `docs/ld6002-notes.md`; `firmware/c3_ld2450_node/main/rv_packet.{c,h}`; `app/src/ruview_vitals/ruview_proto.py`.
