# RVIEW — Concepts Compact Guide

*A concise companion to the full reference (95 pp). One-line definitions, the formulas that matter, each with one worked number. Everything else (derivations, history, field tables) lives in the full document.*

---

## 1. The system in one page

**What:** two mmWave radars → a desktop console that shows vital signs (heart, breath, distance) and tracks up to 3 people in x–y, fusing both.

```
LD6002 (60 GHz, vitals) ─ FTDI ─ COM11 ─┐
LD2450 (24 GHz, tracking) → ESP32-C3 ─ COM9 ─┴→ Python/PySide6 app → fusion → [optional] Rust server
```

| Item | Fact |
|---|---|
| LD6002 | 60 GHz FMCW, chip ADT6101P, UART **115200 8N1**, needs **own ≥1 A 3.3 V AMS1117 rail** (600 mA spikes, ≤50 mV ripple), 0.4–1.5 m, 1 person, breath needs 30–60 s stillness |
| LD2450 | 24.0–24.25 GHz FMCW, sweep 250 MHz, UART **256000 8N1** @ ~11 fps, 5 V (VBUS), ≤3 targets, 6 m, FOV ±60° |
| ESP32-C3 | native USB CDC (COM9); **opening the port resets it** (DTR/RTS); flash from Windows esptool, build in WSL |
| App | PySide6-Essentials + pyqtgraph + pyserial; 60 s rolling charts; three exclusive views (vitals / tracking / fusion); LinkState machine with per-kind generation tokens |
| Fusion | 4-state CV Kalman (x,y,v,x)ᵀ; LD2450 Cartesian fixes + LD6002 range-only update; provenance FUSED / RANGE-ONLY / UNASSIGNED / NO VITALS |
| Live proof | LD6002: 102.6 frames/s, 1702 B/s, 0 bad checksums; parser 376–488 k frames/s (~4000× headroom); 132+ tests green |

---

## 2. The wave picture (physics in six lines)

1. **Everything is fields.** A radar wire isn't "electrons pushing"; the *field* propagates at $c$ while electrons drift at ~0.07 mm/s (Part 3 section 1.2).
2. Maxwell's equations → wave equation → $c = 1/\sqrt{\mu_0\varepsilon_0}$, vacuum impedance $Z_0 = \sqrt{\mu_0/\varepsilon_0} \approx 376.73\ \Omega$.
3. **Wavelength sets everything:** $\lambda = c/f$ → λ = **12.49 mm @ 24 GHz**, **5.00 mm @ 60 GHz**. Small λ = small antennas, fine phase, stronger scattering from small features.
4. Oscillation → radiation: accelerating charge radiates $P = q^2a^2/(6\pi\varepsilon_0c^3)$ (Larmor). A 2.4 mm patch driven at 24 GHz is a coherent classical oscillator — "photon factories" producing $N = P/(hf) \approx 6.3\times10^{19}$ photons/s per 1 mW, so classical fields are exact there.
5. Matter answers: bound electrons = Lorentz oscillators → complex permittivity $\varepsilon_r$; free electrons = conductors → skin depth $\delta = \sqrt{2\rho/(\omega\mu)}$.
6. Noise floor is thermal: $P_n = kTB$ → **−114 dBm for 1 MHz at 290 K** ("−174 dBm/Hz" — the number every link budget starts from). At the atomic level: $k$ is energy per kelvin; the floor exists because charge is quantized.

---

## 3. How the radar measures anything (FMCW)

**Chirp:** transmit frequency ramps linearly $f(t)=f_0+\tfrac{B}{T}t$. The echo returns late by $\tau = 2R/c$; mixing TX with RX gives a constant **beat frequency**

$$f_b = S\,\tau = \frac{2BR}{c} \quad\Rightarrow\quad R = \frac{c\,f_b}{2B}$$

**Range resolution** — two targets separate if their beats differ by > 1/T:

$$\Delta R = \frac{c}{2B} \qquad (B = 250\ \mathrm{MHz\ LD2450} \Rightarrow \Delta R = 0.60\ \mathrm{m})$$

**Doppler (motion):** phase advances $\Delta\varphi = \tfrac{4\pi v T_c}{\lambda}$ per chirp → across $N$ chirps $f_d = \tfrac{2v}{\lambda}$ →

$$v = \frac{\lambda f_d}{2} \qquad (v_\mathrm{max} = \pm\tfrac{\lambda}{4T_c},\ v_\mathrm{res} = \tfrac{\lambda}{2N T_c})$$

**Vitals are phase, not just range:** chest moves ΔR ≈ 0.5–12 mm (heart+breath). The echo phase shifts

$$\Delta\varphi = \frac{4\pi\,\Delta R}{\lambda} \;\; (\times4^{\circ}/\mathrm{mm} \text{ at 24 GHz};\ \ \times\!12^{\circ}/\mathrm{mm} \text{ at 60 GHz})$$

→ displacement is read as phase modulation of the IF: bandpass 0.1–0.5 Hz (breath) and 0.8–2 Hz (heart). **60 GHz is ~2.5× more phase-sensitive** per mm — that's why the vitals radar is the LD6002; the LD2450's product firmware simply has no vitals message at all.

**Radar equation (returns fall as $R^4$ — two-way spread + target reradiation):**

$$P_r = \frac{P_t\,G_tG_r\,\lambda^2\,\sigma}{(4\pi)^3 R^4} \quad (\mathrm{dB\ form:}) \ 32.45\,\mathrm{dB} + 20\lg f_{\mathrm{MHz}} + 20\lg d_{\mathrm{km}})
$$

Worked: $P_t$=10 mW, G=8 dBi each, σ=1 m², R=1 m, 24 GHz → $P_r \approx 1.3\times10^{-11}$ W ≈ **−79 dBm** ≫ noise (−114 dBm) → healthy SNR at room range.

**Link budget (why the link is trivial):** FSPL $=(4\pi d/\lambda)^2$ → 80.05 dB @ 24 GHz, 10 m. SiO₂-grade air loses almost nothing at 24 GHz ($\gamma \approx 3.7$ dB/km rain); the **60 GHz oxygen peak (~15 dB/km)** limits range to a room — a feature for vitals privacy.

| RCS | Human body ≈ 0.3–1 m² (Mie region: size $x = 2\pi r/\lambda \gg 1$) |
|---|---|

---

## 4. Electronics rules the bench is built on

| Concept | Formula | One worked number / use |
|---|---|---|
| Ohm microscopically | $J=\sigma E,\ R = \rho L/A$ | why soldering beats breadboarding |
| Capacitor impedance | $Z_C = 1/j\omega C \to 0$ at HF | **why 0.1 µF sits at each power pin** (bypasses 100 MHz); a 10 µF electrolytic is 2 Ω there, a 0.1 µF ceramic is 0.02 Ω |
| RC cutoff | $f_c = 1/(2\pi RC)$ | UART @115200 ≈ square wave ~57.6 kHz fundamental τ ≪ bit time 8.7 µs — no filter needed on TX lines |
| Resonance | $f_0 = 1/(2\pi\sqrt{LC}),\ Q=\omega_0L/R$ | patch antenna; radar chirp filter stages |
| Linear regulator | $\eta = V_{out}/V_{in}$, $P_{diss}=(V_{in}-V_{out})I$ | AMS1117: 5→3.3 V @ 500 mA **= 0.85 W heat** — why the radar needs the ≥1 A module, not a devkit pin |
| Buck converter | $D = V_{out}/V_{in}$, η ≈ 90 % | planned MP1584 rail upgrade |
| Quantization | $\mathrm{SNR} = 6.02N + 1.76$ dB | 12-bit → 74 dB; oversized vs channel noise — hence ADC inside the module, we only see decoded frames |
| Nyquist | $f_s > 2B$ | app: 102.6 frames/s ≫ 2× (2 Hz heart) — safe sampling |
| UART budget | drift: $N$ bits · ppm error < 0.5 | 10-bit frames: 500 ppm max error; crystals = 20–50 ppm → 115200/256000 both fine |
| Kalman gain (1-D) | $K = \dfrac{P^-}{P^-+R},\ \hat x = \hat x^- + K(z-\hat x^-),\ P = (1-K)P^-$ | fusion.py 4-state version with $Q$ from σₐ=0.5 m/s² |
| Nearest-neighbour gate | Mahalanobis $d^2 = \nu^T P^{-1}\nu \le \chi^2_{2,0.95} = 5.991$ | ID association (tracking page = greedy NN only, Kalman stays in fusion) |
| Thermal noise | $V_n = \sqrt{4kTRB}$ | 10 kΩ, 1 MHz → 12.8 µV rms |

---

## 5. Protocols cheat sheet

**LD6002 TinyFrame** — `01 | ID(2,BE) | LEN(2,BE) | TYPE(2,BE) | HCK(1) | payload(LEN) | PCK(1)`
- HCK = $0xFF \oplus$ XOR(first 7 bytes); PCK = $0xFF \oplus$ XOR(payload); LEN=0 → PCK=0xFF.
- **Headers BE, every payload scalar LE** (that asymmetry bit us for days).
- Types: 0x0A38 status u8 (0 empty/1 person/2 measuring) · 0x0A18 state u16 · 0x0F09 quality u16 · 0x0A16 flag u32+dist f32 cm · 0x0A15 heart f32 · 0x0A14 breath f32 · 0x0A17 2×f32 · **0x0A04 = 20 B** (u32+2f32+i32+u32) · **0x0A13 = 12 B** (3×f32) · 0x0100 ASCII text.
- Invariant: `distance == 0 ⟺ flag == 0` — zero means *not measuring* → model inserts NaN gaps, never fake zeros.

**LD2450 frame (30 B)** — `AA FF 03 00 | T1(8) | T2(8) | T3(8) | 55 CC`, per target x/speed = **sign-magnitude** (bit15=1 → +(raw−0x8000), else −raw), **y = raw−0x8000** (offset binary), all LE, mm & cm/s. All-zero slot = no target (legal empty frame). Example `0E 03 B1 86 10 00 40 01` → x=−782 mm, y=1713 mm, v=−16 cm/s.

**RuView node packets (all LE, magic-delimited)**

| Magic | PL | struct | meaning |
|---|---|---|---|
| 0xC5110002 | 32 B | `<IBBHIbB2xffII` | VitalsPacket: br u16 (BPM×100), hr u32 (×10000), rssi i8≤−10, n u8, motion f32 |
| 0xC5110003 | 48 B | `<IBBHq`+8f | FeaturePacket: x1,y1..x3,y3 **mm**, n, mean\|speed\| cm/s |
| 0xC5110004 | 48 B | `<IBBHIbBBBffIfffBBHI` | Fused+mmWave: type byte (1=MR60BHA2, 2=LD2410, **3=LD2450**, 4=LD6002), confidence 0–100, dist cm |

Flags: PRESENCE 0x01 · FALL 0x02 · MOTION 0x04 (nodes set \|speed\|≥5 cm/s) · MMWAVE 0x08.

**Node firmware (ESP-IDF 5.5.5):** UART1 ring→`ld_uart` parser (prio 12) → frame queue → `rv_pub` (prio 9) publisher never blocks on UART; console & NVS on `csi_cfg` namespace; LED GPIO8: boot 3×, no-data 1 Hz, 1-target double, multi triple, error 100 ms for 5 s. Features @ frame rate (~11–15 Hz), vitals+fused @ 1 Hz (~112 B/s).

**App layering:** `protocol/ruview_proto` (stdlib parsers, frozen) → `serial_worker` (QThreads, batches, per-kind gen tokens; Disconnect raises `_user_stopped` *first* so queued signals can't resurrect the link) → Qt-free `model` (60 s RollingSeries, zero-filter, stale 0.5 s tracking / 3 s vitals, `valid_target`: 0.05<r≤6 m) → `ui` (3 views; capture readiness: ≥15 s stream, heart&dist>0, breath *excluded*; grab deferred 300 ms).

**CLI:** `uv run python -m ruview_vitals --replay f.bin --speed 8 --capture-at 12 --screenshot out.png · --port COM11 --baud 115200` · `uv run python -m unittest discover -s tests` · build: `uv run pyinstaller --noconfirm --clean ruview_vitals.spec` → 53.8 MB exe (in-exe `--port` enumeration is the known deferred caveat).

---

## 6. Ten decisions to memorize (the "why" layer)

1. **Own LDO rail for the radar** — devkit 3V3 browned out mid-frame (600 mA spikes).
2. **115200 not 1382400** — the vendor doc's baud was wrong; reading it caused a 0x00 flood. Probe = 20 checksum-valid frames in 2 s can't be faked.
3. **Own remarks: solder everything** — breadboards caused a week of intermittent COM links; solid common ground.
4. **NaN gaps, not zeros** — `dist==0 ⟺ flag==0`; zeros are "not measuring", plotting them fakes drops.
5. **Stale 0.5 s (tracking) vs 3 s (vitals)** — 11–15 fps means 0.5 s silence is a blackout; vitals legitimately pauses.
6. **Tracking page = greedy NN (no Kalman); Kalman lives in fusion** — stable IDs cheaply; filtering only where model noise matters.
7. **Generation tokens per kind** — stale signals from dying workers can't reconnect/leak across Attach cycles.
8. **Emit only upstream magics (0xC511…)** — single decoder shared node↔app↔server; `mmwave_type=3/4` patched upstream.
9. **Host bridge rewrites, not reflash** — S1/S3 semantics fixed at ingestion time, decoupled from firmware releases.
10. **Focus phases: bd silicon first** — PySide6-**Essentials** (78 MB, no WebEngine), src-layout, Qt-free models (headless-testable).

---

## 7. Pitfalls checklist (from the 21-item debug history)

- ✔ enumerate & check VID (stale COM10, Bluetooth ports) — never auto-open unknown COMs
- ✔ opening COM9 resets the C3 (counters restart — expected)
- ✔ never open COM11 while it streams (checksum storm illusion)
- ✔ CP210x fails silently at 1382400 — use FTDI for vendor tooling
- ✔ offscreen Qt on Windows = empty font DB → app registers segoe/consola itself
- ✔ capture bug: breath readiness excluded (IndexError stalls screenshots)
- ✔ `--port == --ruview-port` rejected; WSL can't share COM ports w/o usbipd (flaky) → flash Windows-side
- ✔ replay worker must publish *windowed* rates or the status bar shows fake 0.0 kB/s

---

## 8. Constants worth knowing by heart

| Symbol | Value | Use |
|---|---|---|
| $c$ | 2.998×10⁸ m/s | λ = c/f; 2R/c delay |
| λ (24 / 60 GHz) | 12.49 / 5.00 mm | patch size, Δφ/mm |
| $Z_0$ | 376.73 Ω (vacuum); 50 Ω (RF convention) | reflection Γ=(Z_L−Z_0)/(Z_L+Z_0) |
| $k$ | 1.381×10⁻²³ J/K | kTB = −174 dBm/Hz @290 K |
| $e$ | 1.602×10⁻¹⁹ C | charge quantum, P=CV²f |
| −174 dBm/Hz | + NF + 10lg B | every SNR budget |
| χ²₂(95 %) | 5.991 | Mahalanobis association gate |
| skin δ(Cu) | 0.27 µm @60 GHz | shields/EMC at mmWave |
| O₂ absorption | ~15 dB/km @60 GHz | why vitals max ≈ 1.5 m |
| FSPL @24 GHz | 80.05 dB @10 m | link budget baseline |
