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

