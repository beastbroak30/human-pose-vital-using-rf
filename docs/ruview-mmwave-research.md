# RuView × mmWave — Deep Research Report (web + papers)

**Date:** 2026-10-27 · **Status:** research only; no code or firmware changed.
**Inputs:** live GitHub API checks, the local clone at `3686bc7` (= current `main` HEAD, verified), vendor PDFs, arXiv/IEEE/ACM/MDPI/Nature records, and the verified bench facts in `AGENTS.md`, `docs/ld2450-notes.md`, `docs/ld6002-notes.md`, `docs/ld2450-research.md`.
**Companion doc:** `docs/ruview-integration.md` (baseline design). section 6 below lists the corrections applied to it.

All URLs accessed 2026-10-27. Claims are labelled: **V** = verified on our hardware, **P** = primary source (vendor doc / paper), **C** = community/forum (labelled, not authoritative), **U** = unverified.

---

## 1. Executive summary — what is real, what is marketing, what we can build

1. **RuView upstream is current and healthy.** Our clone (`3686bc7`, 2026-10-26) *is* the latest `main` commit — verified live via the GitHub API today; the newest firmware release `v0.8.16-esp32` (2026-10-26, prerelease) was built from exactly that commit. Nothing newer exists to pull. The release shipped one mmWave-relevant fix: the MR60BHA2 probe no longer claims identity from ambiguous `0x0A`-family frames ([PR #2368](https://github.com/ruvnet/RuView/pull/2368), [release](https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32)).
2. **The integration doc's upstream analysis still holds at `3686bc7`** — re-verified line-by-line: `parse_esp32_vitals` at `main.rs:3404`, `parse_edge_fused_vitals` at `:3565`, no `0xC5110003` parser, no `0xC5110008`, no LD2450 enum member, fused vitals still broadcast-only. No structural rewrite needed; the five small changes in section 4 of the design doc remain the right list.
3. **Sensor reality vs marketing:** the LD2450 is a *motion-centric tracker* — vendor documents never state position accuracy (a reseller manual says 0.15 m distance / 2°–20° angle), and community evidence says static targets are its weak spot. The LD6002's "90 % accuracy" is a marketing number with no tolerance or reference defined; independent FMCW-vitals papers report heart-rate MAE ≈ 5 bpm at 1 m with ±30° orientation — that is the realistic band, not ±1–2 bpm.
4. **Heart rate from the LD2450: no.** Physics allows 24 GHz FMCW vitals (heartbeat chest displacement 0.1–0.5 mm vs 12.5 mm wavelength), and papers demonstrate it on general-purpose radars — but the LD2450 product firmware computes and outputs only tracked x/y/speed. Protocol v1.03 has no vitals message. Our architecture (LD6002 = vitals, LD2450 = geometry) is the correct division of labour and matches upstream ADR-063's own fusion table.
5. **Fusion architecture that the literature and upstream both support: late/feature-level fusion with track-level association.** Raw cross-modal signal fusion is not meaningful on COTS hardware (random per-sample phase offsets, no TX/RX time sync — [arXiv:2204.03535](https://arxiv.org/abs/2204.03535)); upstream's own ADR-012 says the same for multi-node CSI. Kalman/EKF track-level fusion of radar geometry with range-gated vitals is the replicated pattern ([PowerSense, arXiv:2511.22144](https://arxiv.org/abs/2511.22144); [radar+camera vitals, IEEE TMC 2024](https://www.computer.org/csdl/journal/tm/2024/05/10160149/1Od9ag7N6co)).
6. **What we can build with 3 CSI nodes + 1 tracking radar + 1 vitals radar:** room-scale presence/motion (CSI, through-wall), ≤3-target geometry in one ±60° cone (LD2450), and single-person vitals at 0.4–1.5 m (LD6002). Multi-person *vitals* is out of reach (LD6002 is single-person; CSI vitals are ±5–10 bpm noise). Honest labelling per RuView's own evidence ladder (MEASURED vs CLAIMED) is mandatory — upstream now enforces this culturally (every PR states its evidence grade).

---

## 2. RuView current state (as of 2026-10-27)

| Item | State | Date | Link |
|---|---|---|---|
| `main` HEAD | `3686bc7` "Merge PR #2369 … e2e-release-20261026" — **identical to our clone** | 2026-10-26 | [commit](https://github.com/ruvnet/RuView/commit/3686bc770f77eb6161d5379861dcd09d7d9a1e4b) |
| Latest firmware release | `v0.8.16-esp32` (prerelease): mmWave identification fix + audited deps; startup-tolerance #2355 **withdrawn**, ADR-355 zero-vitals startup requirement unchanged | 2026-10-26 | [release](https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32) |
| mmWave fix merged | PR #2368: MR60BHA2 auto-detect narrowed to heart-rate/distance/presence frame IDs; LD6002B/LD6004 work-mode/low-power frames can no longer establish MR60BHA2 identity (closes #2136) | 2026-10-26 | [PR](https://github.com/ruvnet/RuView/pull/2368) |
| LD2410 absent-target distance (ADR-408) | PR #2223 **closed unmerged**; ADR-408 remains *proposed*; fix not in sensing-server | 2026-10-11 | [PR](https://github.com/ruvnet/RuView/pull/2223) |
| Radar ground-truth seam **(new)** | PR #2143 merged: `ruview-groundtruth` `RadarLabels` reads radar summary windows (JSON lines: `timestamp_ms`, `presence`, `target_count`, `distance_cm`, `targets[{x_m,y_m}]`) as reference labels with evidence grades | 2026-10-05 | [PR](https://github.com/ruvnet/RuView/pull/2143) |
| ESP32-C5 dual-band CSI node | PR #2161 open (ADR-383): 5 GHz CSI, 245-bin HE-SU frames, ~27–31 fps MEASURED on hardware; also fixes C5 mmWave-probe flash-bus lockup | 2026-10-05, open | [PR](https://github.com/ruvnet/RuView/pull/2161) |
| New packet magics | **None.** `0xC5110001`–`0007` only; `0xC5110008` unused (grep over `v2/crates`, verified) | — | clone |
| `mmwave_type_t` | Still `NONE=0, MR60BHA2=1, LD2410=2, MOCK=99` — **no LD2450 member** (`mmwave_sensor.h:22-26`) | — | clone |
| npm device layer (ADR-373) | `ruview_mmwave_read` supports **MR60BHA2 (115200) and LD2410 (256000) only** — our LD2450/LD6002 are not readable by it | 2026-09-30 | [ADR-373](https://github.com/ruvnet/RuView/blob/main/docs/adr/ADR-373-host-device-access.md) |
| Tracking crate | `ruview-track` exists (manager/topology/feature; depends on `ruview-ontology`); ADR-307 persistent identity: reuses `SurvivorTracker`/`KalmanState` from `wifi-densepose-mat`, privacy-preserving pseudonymous tracks | ADR 2026-08-11 | clone |
| Multistatic phase fusion | ADR-029 updated 2026-10-04: phase combined across nodes **only when every frame declares a shared phase reference**; independent nodes fuse amplitude only and report the reason (`phase_fusion` in `/health/ready`, issue #1752) | 2026-10-04 | clone |

**Implication for us:** pin the fork to `3686bc7` / `v0.8.16-esp32` exactly as planned; the upstream analysis in `ruview-integration.md` needs no structural revision — only the additions in section 6 below.

---

## 3. Sensor reality tables

### 3.1 HLK-LD2450 (24 GHz FMCW tracking)

| Parameter | Vendor claim | Verified / independent | Implication for us |
|---|---|---|---|
| Frequency / bandwidth | 24–24.25 GHz ISM, FMCW, 250 MHz sweep ([manual V1.00](https://d.hlktech.net/download/HLK-LD2450/1/HLK-LD2450%201t2r%20motion%20target%20detection%20and%20tracking%20module%20manual%20%20v1.0.pdf)) | P | 250 MHz ⇒ theoretical range resolution c/2B ≈ 0.6 m; the per-target `resolution` field (320–360 mm gates we see) is a *range gate*, consistent with this |
| Targets | up to 3 | P; our bench saw 1 (V) | 3-slot protocol; slot ≠ identity (already handled by `IdentityTracker`) |
| Range | 6 m max | P; one reseller (JMT) claims 8 m (C) | Keep 6 m as the validity gate (our `valid_target()` already does); 8 m = beyond spec |
| FOV | ±60° azimuth, ±35° pitch, wall mount 1.5–2 m ([2026 User Guide](https://seengreat.com/upload/file/2026/223/LD2450%20User%20Guide%20en.pdf)) | P | Shade FOV in UI; detections outside ±60° are untrustworthy |
| Refresh | 10 Hz | P; **11 fps measured** (V) | Matches our 14.9 fps packet cadence on COM9 |
| Distance accuracy | **not stated** in Hi-Link docs; JMT reseller manual: 0.15 m (C) | U (vendor-silent) | Treat ±15 cm as a working assumption for fusion gates, not a spec |
| Angle accuracy | JMT reseller: 2°–20° (C) | U | At 3 m, 20° ≈ 1.1 m lateral error — do not over-trust x/y for fine pose |
| Static targets | Vendor: "motion target tracking" | ESPHome issues #10804/#10624 report stale/ghost slots and sticking values (C); HA forum: "good for moving targets, sucks for static" (C); ESPHome dev gates stale coords on `td > 0` ([ld2450.cpp](https://github.com/esphome/esphome/blob/dev/esphome/components/ld2450/ld2450.cpp)) | Our 0.5 s track-stale + geometric `valid_target()` gate is the right mitigation; a *still* person may drop out of tracks — presence must not be inferred from track count alone |
| Vitals (HR/BR) | **not supported** — protocol v1.03 has no vitals message | P | LD2450 cannot supply heart/breath. Physics permits 24 GHz vitals (see section 3.3) but the product does not implement it |
| Multipath ghosts | not discussed by vendor | IEEE TSP 72 (2024) GLRT ghost-target detection ([IEEE 10488858](https://ieeexplore.ieee.org/document/10488858)) — indirect paths corrupt angle estimates (P) | Expect occasional ghost tracks behind reflectors; M-of-N confirmation (already in `FusionEngine`) is the standard defence |
| Power | 5 V, >200 mA, 120 mA avg | P; VBUS-powered on bench (V) | Keep the never-from-3V3 rule |

### 3.2 HLK-LD6002 (60 GHz vitals)

| Parameter | Vendor claim | Verified / independent | Implication for us |
|---|---|---|---|
| Chip / band | ADT6101P, 57–64 GHz, 2T2R ([spec](https://hlktech.net/index.php?id=1180)) | P | 60 GHz ⇒ λ ≈ 5 mm; heartbeat displacement (0.1–0.5 mm) is λ/50–λ/10 — phase-sensitive, needs stillness |
| Vitals range | 0.4–1.5 m (chest) | P; our 28.7 cm live reading was **below spec** (V) | Enforce ≥0.4 m placement; sub-40 cm readings are out-of-spec artefacts |
| Accuracy | "90 %" both, breath 9–48 bpm, heart 60–150 bpm, refresh 50 ms | P for the ranges; the "90 %" has **no tolerance, no reference, no confidence definition** — marketing grade | Report vendor number as CLAIMED; our own acceptance test should be "plausible band + stable over 60 s", not "accurate" |
| Independent vitals reality | — | FMCW vitals at 1 m, ±30° orientation: HR MAE ≈ 5.5 bpm, RMSE ≈ 6.8 bpm ([Sensors 24(8):2448](https://www.mdpi.com/1424-8220/24/8/2448)); cross-subject generalization still open ([ICDMW 2025](https://store.computer.org/csdl/proceedings-article/icdmw/2025/813200c770/2eP1CjMagTu)) | Realistic expectation: ±5 bpm-class HR on a good day, seated subject, still room |
| Persons | 1 max | P; V | One vitals stream per LD6002; multi-person vitals needs more units or CSI (noisy) |
| Settle | ~1 min | P; breath locks 30–60 s (V) | UI must show "settling" rather than 0 rpm (already handled) |
| Power | VDD_RF ≤ 600 mA peak | P; ≥1 A rail rule (V) | Keep the dedicated rail |
| Baud | protocol doc: 1382400; **our unit: 115200** | V (measured); doc-revision conflict documented in `ld6002-notes.md` | Keep 115200 default with 1382400 fallback in any bridge |
| Occlusion / environment | "not affected by temperature, humidity, sound, dust, light" | P (silence on occlusion) | 60 GHz is strongly body-attenuated: a second person crossing the path can drop vitals — treat vitals dropouts during motion as expected, not faults |
| Upstream firmware probe | LD6002B/LD6004 share the `0x0A`-family layout with MR60BHA2; #2368 rejects ambiguous IDs but heart-rate/distance/presence IDs still claim MR60BHA2 | P ([PR #2368](https://github.com/ruvnet/RuView/pull/2368)) | Our host-side bridge bypasses this entirely; but if an LD6002 is ever hung off upstream S3 firmware it will likely be *misidentified as MR60BHA2* — benign for vitals decoding (same layout), worth a doc note |

### 3.3 Physics check: can 24 GHz radar do vitals at all?

Yes in principle, no on this product. Chest displacement: breathing 1–12 mm, heartbeat 0.1–0.5 mm ([TI vitals lab guide](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/1023/vitalSigns_5F00_lab_5F00_user_5F00_guide_5F00_v1.2UPDATE.pdf)). At 24 GHz (λ = 12.5 mm) the heartbeat signal is λ/125–λ/25 of phase — detectable with good SNR processing, and demonstrated in the literature on general-purpose 24 GHz FMCW platforms ([EEMD vitals, Sensors 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9460203); [MRVS, Sci Rep 2025](https://www.nature.com/articles/s41598-025-09112-w)). But the LD2450's on-module firmware performs *tracking*, not phase-vitals extraction, and exposes no vitals message. **Verdict: our two-radar division (LD6002 vitals + LD2450 geometry) is not a compromise — it is the only correct arrangement with these SKUs.**

---

## 4. Fusion literature (2023–2026) — what to copy, what to avoid

| # | Paper / source | Takeaway (2–3 lines) | Copy / avoid |
|---|---|---|---|
| 1 | [Vital Sign Monitoring in Dynamic Environment via mmWave Radar and Camera Fusion — IEEE TMC 23(5), 2024](https://www.computer.org/csdl/journal/tm/2024/05/10160149/1Od9ag7N6co) | Camera localizes the subject; radar extracts vitals *only inside the tracked subject's gate*. Robust when people move around because vitals extraction is track-gated. | **Copy:** gate vitals on a track. **Avoid:** the camera dependency (we have no camera; the LD2450 track is our gate). |
| 2 | [From Single-Point to Multi-Point Reflection Modeling (Robust-Vital) — IEEE TMC 23(12), 2024](https://www.computer.org/csdl/journal/tm/2024/12/10648761/1ZIPSPTEP1C) | Single-point reflection models break (SNR fluctuation); frequency-diversity aggregation across bins restores vitals SNR; 12-participant study. | **Copy:** aggregate over multiple range bins/subcarriers before vitals estimation; don't trust one bin. |
| 3 | [Advanced mmWave Radar System for Real-Time Multiple-Human Tracking and Fall Detection — arXiv:2403.05634](https://arxiv.org/abs/2403.05634) | 3× TI IWR1843: tracking precision 98.9/96.5/94.0 % for 1/2/3 targets; radar-to-radar interference explicitly evaluated; fall detection 98.2 %. | **Copy:** M-of-N confirmation and per-target precision expectations. **Avoid:** co-located multiple FMCW radars without interference planning (we have exactly one LD2450 — keep it that way). |
| 4 | [Cross-Scene HAR Based on Radar and Wi-Fi Multimodal Fusion — Electronics 14(8):1518, 2025](https://www.mdpi.com/2079-9292/14/8/1518) | Feature-level fusion of radar micro-Doppler + CSI beats either alone across scenes; radar resolves fast dynamics, CSI covers NLoS; domain shift is the failure mode. | **Copy:** late/feature-level fusion. **Avoid:** early (raw-signal) fusion across modalities. |
| 5 | [Radar vs Wi-Fi CSI HAR comparison — IEEE T-Radar vol.1, 2023 (NSF PAR)](https://par.nsf.gov/servlets/purl/10574359) | Radar outperforms Wi-Fi CSI by 32.7 % on 7-class HAR with identical ML backends. | **Copy:** treat radar as the primary motion/geometry modality, CSI as coverage/through-wall complement — matches ADR-063's table. |
| 6 | [PowerSense: Bistatic Passive Tracking via CSI Power — arXiv:2511.22144](https://arxiv.org/abs/2511.22144) | EKF fusing delay + AoA + Doppler gives calibration-free real-time device-free tracking; the EKF is what makes noisy per-frame measurements into a trajectory. | **Copy:** EKF/Kalman at track level (our `FusionEngine` CV Kalman is exactly this pattern). |
| 7 | [ESPARGOS: Phase-Coherent WiFi CSI Datasets — arXiv:2408.16377](https://arxiv.org/abs/2408.16377) | Phase-coherent multi-antenna CSI needs dedicated synchronized hardware; ToA multilateration is impossible without TX/RX time sync. | **Copy:** don't attempt cross-node phase fusion on commodity ESP32s — upstream ADR-029 now enforces the same rule. |
| 8 | [Practical Issues and Challenges in CSI-based ISAC — arXiv:2204.03535](https://arxiv.org/abs/2204.03535) | Ten practical blockers; per-sample random phase offset (CFO/SFO/PDD) makes raw phase comparisons across COTS devices meaningless without calibration. | **Avoid:** any design that compares raw phases across our nodes or across modalities. |
| 9 | [OpenCSI: Self-Calibration Layer for Heterogeneous Mesh WSN — arXiv:2607.26665](https://arxiv.org/abs/2607.26665) | Calibration is *the* cross-deployment blocker for ESP32 CSI meshes; warmup-normalized amplitude features transfer without retraining. | **Copy:** empty-room calibration + normalized amplitude features (upstream's ADR-355 bootstrap already does this). |
| 10 | [Respiration and Heart Rate Monitoring in Smart Homes: Angular-Free FMCW — Sensors 24(8):2448, 2024](https://www.mdpi.com/1424-8220/24/8/2448) | Vitals at 1 m survive ±30° subject orientation; HR MAE ≈ 5.5 bpm. Realistic independent numbers vs vendor "90 %". | **Copy:** use these as our realistic accuracy envelope for the LD6002 acceptance test. |
| 11 | [GMM-WKNN + Kalman device-free CSI tracking — Sci Rep 15:17586, 2025](https://www.nature.com/articles/s41598-025-02876-1) | CSI-only tracking is fingerprint-based and coarse; Kalman refinement is mandatory for usable trajectories. | **Copy:** never render raw CSI-derived positions without a tracker; our pipeline already tracks. |
| 12 | [Revisiting Vital Signs Inference Across Subjects with COTS mmWave — ICDMW 2025, pp. 2770-2779](https://store.computer.org/csdl/proceedings-article/icdmw/2025/813200c770/2eP1CjMagTu) | Cross-subject generalization is the open problem even for 77 GHz COTS radar vitals. | **Copy:** label vitals as device-reported, subject-specific; per-subject calibration before trusting trends. |
| 13 | [mmWave Radar-based Personalized Multi-object Vital Signs — ACM TOMM, 2026](https://dl.acm.org/doi/10.1145/3787219) | Multi-object personalized vitals needs cross-modal identity association (radar point cloud ↔ camera) — the association step is the hard part. | **Copy:** our LD6002↔LD2450 range-gated association (already in `fusion.py`) is the right minimal version. **Avoid:** multi-person vitals claims. |
| 14 | [Detection of Ghost Targets for Automotive Radar in the Presence of Multipath — IEEE TSP 72, 2024](https://ieeexplore.ieee.org/document/10488858) | Indirect (multipath) paths create ghost targets with corrupted angles; GLRT hypothesis testing detects them. | **Copy:** M-of-N + geometric gates; treat single-frame ghosts as noise. |

**Upstream's own fusion stance (ADR-063, proposed 2026-03-15)** matches the literature: mmWave primary for vitals (±1–2 bpm claimed — treat as CLAIMED per section 3.2), CSI cross-validates; mmWave target IDs disambiguate CSI subcarrier clusters; mmWave range+velocity as Kalman re-ID features; mmWave vitals as ground truth for CSI vitals training. Its "clinical-grade accuracy" phrasing is marketing — the repo's own evidence ladder (ADR-282) would grade it CLAIMED.

---

## 5. Integration recipe (concrete)

### 5.1 Coordinate frames

- **Sensor frames:** LD2450 — x lateral (sign-magnitude mm), y forward (offset mm), origin at module face, +y = away from antenna. LD6002 — range-only (cm), no bearing. CSI nodes — no native frame; features are per-link amplitudes.
- **Room frame:** define once per deployment: origin at a chosen room corner, +x/+y in the floor plane, +z up. Every sensor gets an extrinsic (2D position + yaw for the LD2450; position only for the LD6002).
- **Transform:** `p_room = R(θ) · p_sensor + t`. Estimate (θ, t) by 2D Kabsch/Umeyama on ≥4 non-collinear calibration points.

**Calibration procedure (LD2450, ~15 min):**
1. Mount the radar at 1.5–2 m, antenna normal to the wall, per the 2026 User Guide.
2. Place a target (person walking into stillness is fine; a moving target is *better* for this sensor) at 4–5 known room positions spanning ≥2 m × ≥2 m, ≥1 m from the radar, inside ±45° to stay away from the FOV edge.
3. Record ≥10 s of frames per point; take the median x/y per point (median rejects ghosts).
4. Solve the 2D rigid transform by least squares (Kabsch on the median points).
5. **Acceptance:** held-out point re-projection residual < 10 cm (≈ the reseller accuracy figure); residual > 20 cm ⇒ remount/mis-survey, not a code bug.
6. Apply the transform *after* `valid_target()` gating, never inside the decoder (rule already in `ld2450-research.md` section 6.3).

### 5.2 Time synchronization

- **Upstream model (ADR-012, accepted):** each node stamps with its own monotonic clock (ms-since-boot for vitals/fused, µs for features); **no NTP between nodes**; the aggregator fuses *features*, not raw phases, so drift is harmless. ADR-029 (updated 2026-10-04) adds: phase fusion only with a declared shared phase reference — independent nodes fuse amplitude only.
- **What this means for mmWave:** the LD2450/LD6002 streams have no common clock with CSI nodes. Use **server arrival time as the fusion clock** for track-level fusion (tracks tolerate 10–100 ms jitter at 11 fps); keep node uptime stamps as diagnostics only. Our local `fusion.py` already does exactly this (arrival-time association, 0.5 s coast).
- **If sub-ms alignment is ever needed** (it is not, for track-level fusion): NTP on the LAN gives ~ms class; the literature shows sub-ms needs GPIO/NTP hybrids ([COMNR 2026](https://d2j16w31g89z0j.cloudfront.net/site/2026s/abs/0141-COMNR.pdf)) or dedicated radios (ESPARGOS). Out of scope.

### 5.3 node_id / slot map (recommendation)

| node_id | Device | Transport | Notes |
|---|---|---|---|
| 1–3 | S3 CSI nodes | UDP 5005, TDM slots 0–2 | CSI only |
| 4 | C3 + LD2450 | UDP 5005 (Wi-Fi STA) | No TDM slot (doesn't transmit NDP); its STA traffic shares the channel — keep the CSI mesh on a clean channel, hopping per ADR-029 |
| 7 | loopback probe (`mmwave_probe.py`) | UDP loopback | Reserved for ingestion tests |
| 8 | LD6002 USB bridge | UDP loopback/LAN | Host-side Python, `FrameParser` reuse |

### 5.4 What data enters which crate (and what must never mix)

| Data | Packet | Consumed by | Rule |
|---|---|---|---|
| LD2450 presence/count/nearest | `0xC5110002` + `0xC5110004` | sensing-server vitals/fused routing | `motion_energy` must be 0..1 (fix S1); never feed cm/s into feature fusion |
| LD2450 per-target x/y/speed | proposed `0xC5110008` | `esp32_parser` sibling → `ruview-track` observations | New ADR required; never overload `0xC5110003` |
| LD6002 heart/breath/range | `0xC5110002` + `0xC5110004` (bridge) | sensing-server; numeric vitals published only under ADR-355 gate (calibration fresh + single occupant) | Label device-reported, not validated |
| Radar summary windows | JSON lines (no packet) | `ruview-groundtruth` `RadarLabels` (PR #2143) | Ground-truth/reference only — "the radar stays a reference; nothing here feeds an estimator" (ADR-303) |
| CSI features | `0xC5110001` / `0006` | CSI pipeline, `fuse_multi_node_features` | **mmWave-derived numbers must never enter this path** — that is the S1/S2 failure mode |

### 5.5 TDM / multistatic constraints

- TDM applies to CSI nodes only (4 ms slot, 1 ms guard, 50 ms cycle ≈ 20 Hz, N×(N−1) links). The C3/LD2450 node is a plain STA peer — no slot, but its traffic occupies airtime; ADR-029 channel hopping mitigates.
- Cross-node CSI phase fusion is **off** for independent nodes (ADR-029 2026-10-04 update) — expect `phase_fusion: amplitude-only` in `/health/ready` with our 3 stock nodes. This is correct behaviour, not a defect.

---

## 6. Gap analysis vs `docs/ruview-integration.md`

Corrections applied to that doc (marked "2026-10-27 research:"); nothing structural changed.

1. **section 7 TDM note — incomplete (now corrected).** "Feature-level fusion is the upstream-correct multi-node model (ADR-012)" is still true, but ADR-029's 2026-10-04 update adds the phase-reference rule: phase fusion only when every frame declares a shared phase reference; independent nodes fuse amplitude only and report it in `/health/ready` (issue #1752). Our 3 stock S3 nodes will run amplitude-only fusion.
2. **section 0/section 4.6 — confirmed, plus one new fact.** `mmwave_type_t` still lacks LD2450 and `0xC5110008` is still unused (re-verified at `3686bc7`). New: v0.8.16's #2368 narrowed the MR60BHA2 probe; an LD6002 hung off *upstream firmware* would likely still be claimed as MR60BHA2 via its `0x0A15` heart frame (benign — same layout — but should be documented). Our host-side bridge is unaffected.
3. **section 5/section 7 — confirmed current.** `3686bc7` is still `main` HEAD and `v0.8.16-esp32` is still the newest firmware release (GitHub API, 2026-10-27). ADR-355 zero-vitals startup requirement confirmed unchanged (#2355 withdrawn).
4. **section 0 — one clarification.** ADR-408 (LD2410 absent-target distance means) exists as a *proposed* ADR; PR #2223 was closed unmerged, so the fix is not in the sensing-server. Not our packets, but the same absent-vs-zero hygiene already lives in our model (zero-distance filtering).
5. **New seam the doc didn't mention (added).** `ruview-groundtruth` `RadarLabels` (PR #2143, merged 2026-10-05) accepts radar summary windows as ground-truth reference labels — our LD2450 bridge can emit these JSON lines to validate calibration and CSI inference against the radar.
6. **New constraint the doc didn't mention (added).** ADR-373's `ruview_mmwave_read` supports MR60BHA2 + LD2410 only — our LD2450/LD6002 cannot be read by the npm device layer. The UDP packet path (our plan) is the correct route; no change needed, but worth stating so nobody tries the npm tool first.
7. **section 3.2/section 8 Phase 2 — accuracy expectation corrected.** The doc's Phase 2 acceptance ("non-null vitals after settle") stands; add the realistic accuracy envelope (±5 bpm-class HR, per Sensors 24(8):2448) so the LD6002 bridge is not held to the vendor's undefined "90 %".

---

## 7. Recommended next actions (max 6)

| # | Action | Acceptance test | Approval |
|---|---|---|---|
| 1 | Phase 0 as planned: fork → submodule at `vendor\ruview` pinned `3686bc7` → `cargo build --release -p wifi-densepose-sensing-server` → loopback probe | `/health` 200; log shows `ESP32 vitals … node=7` + `Edge fused vitals …`; `0003` silence confirmed | Fork/clone only — no flash |
| 2 | Phase 1 firmware fixes (S1 `motion_energy` → 0..1, S3 RSSI = −100 or real, stop emitting `0003`) | WS `edge_vitals` shows `motion_energy ≤ 1.0`; node appears in `/api/v1/nodes` | 🔒 reflash (user) |
| 3 | Phase 2 LD6002 bridge (`tools/ruview/ld6002_bridge.py`, COM11 115200 → `FrameParser` → `0002`+`0004`) | WS `edge_vitals` non-null `breathing_rate_bpm`/`heartrate_bpm` after 30–60 s settle; HR plausible band ±10 bpm vs a pulse oximeter for 3/5 minutes | none |
| 4 | LD2450 mount calibration per section 5.1 (4–5 points, Kabsch 2D) | Held-out re-projection residual < 10 cm; transform stored in bridge config | none |
| 5 | Emit radar summary windows (JSON lines) from the LD2450 bridge for `ruview-groundtruth` `RadarLabels` | `RadarLabels` parses our window file; presence/count/range series align with CSI inference within the tool's agreement report | none |
| 6 | Phase 5 upstream PRs: route-or-drop `0003`, `MMWAVE_TYPE_LD2450 = 3`, `0xC5110008` tracking ADR, silent-drop counter | PRs open with CI green; firmware switches to type 3 after merge | 🔒 maintainer engagement |

---

## 8. Source list (all accessed 2026-10-27)

**Upstream / live:** [commit 3686bc7](https://github.com/ruvnet/RuView/commit/3686bc770f77eb6161d5379861dcd09d7d9a1e4b) · [release v0.8.16-esp32](https://github.com/ruvnet/RuView/releases/tag/v0.8.16-esp32) · [PR #2368](https://github.com/ruvnet/RuView/pull/2368) · [PR #2369](https://github.com/ruvnet/RuView/pull/2369) · [PR #2223](https://github.com/ruvnet/RuView/pull/2223) · [PR #2143](https://github.com/ruvnet/RuView/pull/2143) · [PR #2161](https://github.com/ruvnet/RuView/pull/2161) · [issue #2136](https://github.com/ruvnet/RuView/issues/2136) · clone ADRs 012, 029, 063, 307, 373, 392, 400, 408.

**Vendor:** [LD2450 manual V1.00](https://d.hlktech.net/download/HLK-LD2450/1/HLK-LD2450%201t2r%20motion%20target%20detection%20and%20tracking%20module%20manual%20%20v1.0.pdf) · [LD2450 protocol v1.03](https://make.net.za/wp-content/datasheets/HLK%20LD2450%20Serial%20Communication%20Protocol%20v1.03.pdf) · [LD2450 User Guide 2026](https://seengreat.com/upload/file/2026/223/LD2450%20User%20Guide%20en.pdf) · [JMT LD2450 reseller manual](https://manuals.plus/asin/B0CGNMCTRC) · [LD6002 spec](https://hlktech.net/index.php?id=1180) · [LD6002 user manual](https://d.hlktech.net/download/HLK-LD6002/1/HLK-LD6002%20Respiratoryheart%20rate%20detection%20radar%20module%20%20specifications%20V1.0.pdf) · [TI vitals lab guide](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/1023/vitalSigns_5F00_lab_5F00_user_5F00_guide_5F00_v1.2UPDATE.pdf) · [TI slyt836](https://www.ti.com/lit/pdf/slyt836).

**Papers:** [arXiv:2403.05634](https://arxiv.org/abs/2403.05634) · [arXiv:2511.22144](https://arxiv.org/abs/2511.22144) · [arXiv:2408.16377](https://arxiv.org/abs/2408.16377) · [arXiv:2204.03535](https://arxiv.org/abs/2204.03535) · [arXiv:2607.26665](https://arxiv.org/abs/2607.26665) · [arXiv:2510.08160](https://arxiv.org/abs/2510.08160) · [IEEE TMC 10160149](https://www.computer.org/csdl/journal/tm/2024/05/10160149/1Od9ag7N6co) · [IEEE TMC 10648761](https://www.computer.org/csdl/journal/tm/2024/12/10648761/1ZIPSPTEP1C) · [IEEE TSP ghost targets](https://ieeexplore.ieee.org/document/10488858) · [Electronics 14(8):1518](https://www.mdpi.com/2079-9292/14/8/1518) · [Sensors 24(8):2448](https://www.mdpi.com/1424-8220/24/8/2448) · [Sci Rep MRVS](https://www.nature.com/articles/s41598-025-09112-w) · [Sci Rep GMM-WKNN](https://www.nature.com/articles/s41598-025-02876-1) · [ICDMW 2025 COTS vitals](https://store.computer.org/csdl/proceedings-article/icdmw/2025/813200c770/2eP1CjMagTu) · [ACM TOMM 3787219](https://dl.acm.org/doi/10.1145/3787219) · [NSF PAR radar-vs-WiFi HAR](https://par.nsf.gov/servlets/purl/10574359) · [NIST 802.11bf counting](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=957538) · [COMNR 2026 sync](https://d2j16w31g89z0j.cloudfront.net/site/2026s/abs/0141-COMNR.pdf).

**Community (labelled C):** [ESPHome LD2450 docs](https://docs.esphome.io/components/sensor/ld2450/) · [ESPHome ld2450.cpp](https://github.com/esphome/esphome/blob/dev/esphome/components/ld2450/ld2450.cpp) · [TillFleisch external component](https://github.com/TillFleisch/ESPHome-HLK-LD2450) · [HA forum static-target thread](https://community.home-assistant.io/t/having-issues-with-hlk-ld2450-only-see-moving-targets-no-presence/1004773) · [Rust ld2450 crate](https://docs.rs/ld2450/latest/ld2450/).
