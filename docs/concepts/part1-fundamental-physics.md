# Part 1 — Fundamental Physics: From Atoms to Waves

*Physics background for the RuView radar-vitals reference: HLK-LD6002 (≈60 GHz class) and HLK-LD2450 (24 GHz) mmWave radars with ESP32 nodes.*

**Conventions used throughout**

- All quantities are in SI base units unless explicitly stated otherwise (angles in radians unless marked $^\circ$).
- The imaginary unit is written $\mathrm{i}$, with the physics phasor convention $e^{\mathrm{i}(kz-\omega t)}$; the engineering convention $e^{\mathrm{j}\omega t}$ gives identical final results — pick one and stay with it.
- Every formula below is given as: **statement → symbol definitions with units → physical meaning → a worked numeric example with real SI numbers.**
- Constants are CODATA 2018 / SI-2019 exact values (see the appendix table).

### Reading map

| section  | Question it answers | Exam-style prompt it prepares |
|---|---|---|
| 1 | What are energy/charge/mass, and which level of description applies when? | "Why is classical EM enough for radar?" |
| 2 | How does an atom emit/absorb, how does an oscillator radiate, how does a wave drive bound electrons? | "Explain how an EM wave is produced at the atomic level." |
| 3 | Maxwell's equations, the wave equation, $c$ and $Z_0$, energy and power in fields | "Derive the wave speed from Maxwell." |
| 4 | Plane-wave kinematics, $\lambda f = c$, phase/group velocity, polarization | "Compute $\lambda$ at 24 GHz and 60 GHz." |
| 5 | What happens at an interface: Fresnel, TIR, VSWR | "Why is there reflection at all? Give the coefficient." |
| 6 | Refraction, diffraction, scattering regimes, dB, inverse square, extinction | "Why does 24 GHz attenuate more than 3 GHz in rain?" |
| 7 | Permittivity, conductors, skin depth, body reflection, material tables | "Why does radar see through paint but not metal?" |
| 8 | Blackbody, $kTB$, noise temperature, SNR-limited range, $k$ at the atomic level | "Where does −174 dBm/Hz come from?" |
| 9 | Time–bandwidth product, shot noise, zero-point energy | "State the uncertainty principle as used in signal processing." |
| 10 | Photon counts vs classical fields, correspondence | "Why can we ignore photons in radar?" |

---

## 1. Physical foundations

### 1.1 The three quantities radar engineering actually consumes

Radar reduces, in the end, to three kinds of physical quantity:

| Quantity | Symbol | Unit | Why radar cares |
|---|---|---|---|
| Energy | $E$ | joule (J) | Photon energy $hf$, thermal energy $kT$, stored field energy |
| Charge | $q$ | coulomb (C) | Source of $\vec{E}$; quantized in units of $e=1.602176634\times10^{-19}$ C (exact) |
| Mass | $m$ | kilogram (kg) | Sets how fast a charge responds: $a=qE/m$; electron $m_e=9.1093837015\times10^{-31}$ kg |

Everything else in this document is built from these three plus the two field constants $\varepsilon_0$ and $\mu_0$.

**Charge is quantized.** There is no half-electron. This single fact is the origin of *all* noise floors discussed in section 8–section 9 (shot noise, zero-point energy): if charge were continuous and fields classical, a perfectly quiet receiver would exist. It does not.

**Energy is exchanged in quanta.** An atom can only absorb or emit a photon whose energy equals a difference of its allowed energy levels (section 2.1):

$$E_{\text{photon}} = hf = \frac{hc}{\lambda}$$

- $E_{\text{photon}}$ — photon energy, J (or eV, $1\ \text{eV}=1.602176634\times10^{-19}$ J)
- $h = 6.62607015\times10^{-34}$ J·s — Planck constant (exact)
- $f$ — frequency, Hz ($= \text{s}^{-1}$)
- $\lambda$ — vacuum wavelength, m; $c = 2.99792458\times10^8$ m/s (exact)

**How to use it:** a 24.0 GHz photon carries

$$E = (6.62607015\times10^{-34})(2.40\times10^{10}) = 1.590\times10^{-23}\ \text{J} = 9.93\times10^{-5}\ \text{eV} \approx 99.3\ \mu\text{eV}.$$

Chemical bonds break at ~1 eV, DNA damage needs >4 eV. 99 µeV is ~10 000× too small: **mmWave radar is non-ionizing** by construction. Contrast: a 121.6 nm UV photon (hydrogen Lyman-α, section 2.1) is 10.2 eV — ionizing.

### 1.2 Levels of description

Physics describes the same radar at four nested levels. Knowing *which level you are standing on* prevents most conceptual errors:

1. **Quantum level** — atoms, electron orbitals, photons, $\hbar$. Needed for: emission/absorption spectra, noise floors, the fact that current is made of discrete electrons.
2. **Mesoscopic / device level** — band structure, transistors, Gunn diodes, plasma frequency. Needed for: how a 60 GHz oscillator is built, why copper shields, why skin depth exists.
3. **Classical field level** — Maxwell's equations, $\vec{E}$ and $\vec{H}$, wave equations, Fresnel coefficients, scattering integrals. Needed for: essentially all radar link budget, propagation and imaging work.
4. **Engineering level** — dB, VSWR, radar equation, kTB, RCS. Needed for: every number in a datasheet.

The **correspondence principle** connects them: quantum theory must reproduce classical electrodynamics whenever action $\gg \hbar$, i.e. whenever the number of photons in the relevant mode is huge (section 10).

### 1.3 Why classical EM is sufficient for radar

Three independent quantitative arguments, all checkable:

**(a) Photon occupation is enormous.** From section 10.1, 1 mW at 24 GHz is $6.29\times10^{19}$ photons/s. Over one coherence time $\tau_c \approx 1/B = 1\ \mu$s (B = 1 MHz) that is $6.29\times10^{13}$ photons in the mode. Relative intensity fluctuation of a coherent field is $1/\sqrt{N}$:

$$\frac{1}{\sqrt{6.29\times10^{13}}} = 4.0\times10^{-7}.$$

Quantum granularity is 130 dB below the signal — invisible.

**(b) Photon energy is far below thermal energy.** From section 8.5, $kT = 4.00\times10^{-21}$ J at 290 K:

$$\frac{hf}{kT}\bigg|_{24\ \text{GHz}} = \frac{1.590\times10^{-23}}{4.004\times10^{-21}} = 3.97\times10^{-3} \ll 1.$$

When $hf \ll kT$ the Planck distribution collapses to the classical Rayleigh–Jeans law (section 8.1) and *stimulated emission completely dominates absorption* — the field, not the photon, is the right object.

**(c) The source is macroscopic and coherent.** An antenna at 24 GHz drives $\sim10^{21}$ electrons with a common phase (worked example in section 2.3). Their far fields add *in phase*; the result is a classical plane wave whose quantum description is a coherent state with a sharply defined phase.

**Conclusion:** for transmit powers (mW), bandwidths (MHz–GHz) and temperatures (≥0 K) of any real radar, Maxwell's equations are exact to ~$10^{-7}$ relative. Quantum mechanics enters only through the *noise* (section 9), never through the *signal*.

---

## 2. The atom-level picture: how waves are made and how matter answers them

### 2.1 Electron energy levels and quantization

An electron bound in an atom cannot have arbitrary energy. In the Bohr model (historically decisive, still the fastest route to the numbers) the centripetal force is provided by Coulomb attraction and the angular momentum is restricted to integer multiples of $\hbar$:

$$\frac{m_e v_n^2}{r_n} = \frac{e^2}{4\pi\varepsilon_0 r_n^2}, \qquad m_e v_n r_n = n\hbar,\quad n=1,2,3,\dots$$

- $v_n$ — orbital speed, m/s; $r_n$ — orbital radius, m; $n$ — principal quantum number (dimensionless)
- $e$ — elementary charge, C; $\varepsilon_0 = 8.8541878128\times10^{-12}$ F/m

Solving for $r_n$ and the total energy $E_n = \tfrac12 m_e v_n^2 - e^2/(4\pi\varepsilon_0 r_n)$ gives the **Bohr energy levels**:

$$E_n = -\frac{m_e e^4}{2(4\pi\varepsilon_0)^2\hbar^2}\cdot\frac{1}{n^2} = -\frac{13.6\ \text{eV}}{n^2}$$

- $E_n$ — total energy of level $n$, J or eV (negative = bound; 0 = ionized)
- $\hbar = h/2\pi = 1.054571817\times10^{-34}$ J·s

**Physical meaning:** only a discrete ladder of energies is allowed; an electron must "jump" the whole rung, so the emitted/absorbed photon must carry exactly the rung difference. This is why atoms have line spectra instead of a continuum.

**How to use it:** hydrogen $n=2 \to n=1$:

$$\Delta E = 13.6\left(1 - \tfrac{1}{4}\right) = 10.2\ \text{eV} = 1.634\times10^{-18}\ \text{J}$$

$$f = \frac{\Delta E}{h} = \frac{1.634\times10^{-18}}{6.626\times10^{-34}} = 2.466\times10^{15}\ \text{Hz}, \qquad \lambda = \frac{c}{f} = 121.6\ \text{nm (ultraviolet)}.$$

Correct to 4 digits against the measured Lyman-α line at 121.567 nm.

**Relation to radar frequencies.** A microwave photon of 24 GHz ($1.59\times10^{-23}$ J $=9.9\times10^{-5}$ eV) is *ten thousand times* smaller than the smallest atomic transition in ordinary molecules (far-IR rotational lines start around $10^{-4}$–$10^{-3}$ eV, vibrational lines ~0.1 eV). At 24–60 GHz you are **far below** every electronic resonance of the target's atoms — which is exactly why the response is the smooth, lossy, classical dielectric behaviour of section 7 rather than sharp absorption lines.

### 2.2 Photon emission and absorption

$$|\Delta E| = |E_f - E_i| = hf = \frac{hc}{\lambda}$$

- $E_i, E_f$ — initial/final level energies, J
- $h$ — Planck constant, J·s; $f$ — photon frequency, Hz; $\lambda$ — vacuum wavelength, m

**Physical meaning:** energy conservation applied to a single transition. $E_f<E_i$ → emission; $E_f>E_i$ → absorption. Einstein's 1917 A/B coefficient analysis ([OpenStax Chemistry 2e section 6.2](https://openstax.org/books/chemistry-2e/pages/6-2-the-bohr-model)) shows that in thermal equilibrium at temperature $T$ the ratio of stimulated to spontaneous emission is

$$\frac{N_{\text{stim}}}{N_{\text{spont}}} = \frac{1}{e^{hf/kT}-1} \equiv \bar{n},$$

the mean photon number of a blackbody mode.

**How to use it:** at 24 GHz and $T=300$ K, $hf/kT = 3.9\times10^{-3}$, so $e^{hf/kT}-1 \approx hf/kT$ and $\bar{n} \approx kT/hf = 252$. Stimulated emission outnumbers spontaneous emission 252:1 — the medium *amplifies* an existing classical wave rather than emitting random phase noise. At optical frequencies ($hf\gg kT$) $\bar{n}\to e^{-hf/kT}\ll 1$ and spontaneous emission dominates: that is the distinction between a lamp/laser and a microwave oscillator.

### 2.3 How a Gunn / klystron / CMOS oscillator at 24 or 60 GHz "makes photons"

This is the classical–quantum bridge, and the honest answer has three layers.

**Layer 1 — the circuit (classical).** Every microwave oscillator is an energy reservoir plus a loss-compensating active device plus a frequency-selecting resonator ([Microwave Journal, "Microwave Oscillators: The State of the Technology"](https://www.microwavejournal.com/articles/1169-microwave-oscillators-the-state-of-the-technology)):

- **LC tank / VCO:** a parallel $L$–$C$ circuit oscillates at
  $$f_0 = \frac{1}{2\pi\sqrt{LC}} \;\Rightarrow\; \omega_0 = \frac{1}{\sqrt{LC}}.$$
  $f_0$ in Hz, $L$ in H, $C$ in F. A varactor (voltage-variable $C$) makes it a VCO ([Mini-Circuits VCO tutorial](https://www.minicircuits.com/pages/pdfs/vco5-4.pdf)); a cross-coupled CMOS pair supplies negative resistance to cancel the tank's finite $Q$ ([Voicu et al., mm-wave CMOS oscillators](https://doi.org/10.1155/2013/312618)).
- **Gunn diode:** bulk GaAs/InP biased into its *negative differential-resistance* region cancels the cavity's loss and sustains oscillation ([Wikipedia: Gunn diode](https://en.wikipedia.org/wiki/Gunn_diode)); the frequency is set by the waveguide/cavity it is mounted in.
- **Klystron:** a DC electron beam is velocity-modulated by a gap cavity, drifts until it **bunches**, then gives energy to an output cavity — a classical bunching amplifier turned oscillator.

  **How to use it:** pick $L = 50$ pH (a realistic on-chip inductor at 60 GHz, cf. [Cambridge HF VCO chapter](https://www.cambridge.org/hn/files/5413/6698/2360/HFIC_chapter_10_HF_VCO_design.pdf)); for $f_0=60$ GHz, $\omega_0 = 2\pi\times6\times10^{10} = 3.770\times10^{11}$ rad/s:
  $$C = \frac{1}{\omega_0^2 L} = \frac{1}{(3.770\times10^{11})^2(5.0\times10^{-14})} = \frac{1}{7.107\times10^{9}} = 1.41\times10^{-13}\ \text{F} = 141\ \text{fF}.$$
  141 fF is two fingers of transistor gate — which is why 60 GHz VCOs are built in 65 nm/40 nm CMOS with all parasitics counted.

**Layer 2 — the radiation (classical electrodynamics).** Charges that accelerate radiate. The Larmor power of a point charge $q$ with acceleration $a$ is

$$P = \frac{q^2 a^2}{6\pi\varepsilon_0 c^3}$$

- $P$ — radiated power, W; $q$ — charge, C; $a$ — acceleration magnitude, m/s²; $c$ — m/s
- $\varepsilon_0$ — F/m

An oscillating current in the tank/antenna is exactly an oscillating acceleration; the antenna's far field is the coherent sum of the Larmor fields of $\sim10^{21}$ electrons.

**How to use it:** one conduction electron in a 60 GHz antenna oscillating with amplitude $A = 1$ nm has $a_{\max}=\omega^2 A = (3.770\times10^{11})^2(10^{-9}) = 1.42\times10^{14}$ m/s², so

$$P_1 = \frac{(1.602\times10^{-19})^2(1.42\times10^{14})^2}{6\pi(8.854\times10^{-12})(2.998\times10^{8})^3} = \frac{5.18\times10^{-10}}{4.50\times10^{15}} = 1.15\times10^{-25}\ \text{W}.$$

**Layer 3 — the photons (quantum).** Quantize the classical radiated field. Each emitted photon at 60 GHz has $E = hf = 3.976\times10^{-23}$ J, so one electron radiates

$$\frac{P_1}{hf} = \frac{1.15\times10^{-25}}{3.976\times10^{-23}} = 2.9\times10^{-3}\ \text{photons/s}.$$

To radiate **1 mW** you therefore need

$$N_e = \frac{10^{-3}}{1.15\times10^{-25}} = 8.7\times10^{21}\ \text{electrons oscillating in phase}.$$

**Meaning:** the oscillator does not "emit a photon" the way an atom does; it produces a *coherent state* of the electromagnetic field — the quantum state whose expectation value is exactly the classical wave, with $N \gg 1$ photons per coherence time (section 10). Stimulated emission inside a laser/maser is a *different* mechanism (population inversion, section 2.2); a Gunn diode or CMOS VCO does not use it. The classical and quantum descriptions agree because $N$ is astronomically large.

Stored tank energy check: $U = \tfrac12 C V_0^2$ with $C = 141$ fF, $V_0 = 1$ V gives $U = 7.0\times10^{-11}$ J $= 1.8\times10^{12}$ photons at 60 GHz — again, a macroscopic photon number.

### 2.4 Atomic polarization: the Lorentz oscillator model

When an EM wave arrives, its $\vec{E}$ pushes the bound electrons of the target's atoms. The simplest model that gets the physics right is a damped harmonic oscillator ([Wikipedia: Lorentz oscillator model](https://en.wikipedia.org/wiki/Lorentz_oscillator_model); [van Driel, Modulated-Optical lecture notes section 1.7](https://www.physics.utoronto.ca/~phy485/LaserPhysics/dloads/ModOptNotes2010.pdf)):

$$m_e \frac{d^2\vec{r}}{dt^2} + \frac{m_e}{\tau}\frac{d\vec{r}}{dt} + m_e\omega_0^2 \vec{r} = -e\vec{E}(t)$$

- $\vec{r}$ — electron displacement from equilibrium, m
- $\tau$ — damping (scattering) time, s; $\gamma = 1/\tau$ — damping rate, rad/s
- $\omega_0$ — resonance angular frequency of the bound electron, rad/s
- $m_e$ — kg; $e$ — C; $\vec{E}$ — driving field, V/m

With $\vec{E} = \vec{E}_0 e^{-\mathrm{i}\omega t}$ the steady-state displacement is $\vec{r}(\omega) = \frac{-e/m_e}{\omega_0^2-\omega^2-\mathrm{i}\omega\gamma}\vec{E}(\omega)$, giving one electron's **complex polarizability**

$$\hat\alpha(\omega) = \frac{e^2/m_e}{(\omega_0^2-\omega^2) - \mathrm{i}\omega\gamma} \quad [\text{C·m}^2/\text{V} = \text{F·m}^2]$$

and, for $N$ oscillators per m³, the macroscopic **polarization** $\vec{P} = N\hat\alpha\vec{E}$ and **relative permittivity**

$$\varepsilon_r(\omega) = 1 + \frac{N\hat\alpha(\omega)}{\varepsilon_0} = 1 + \frac{N e^2}{\varepsilon_0 m_e}\frac{1}{\omega_0^2-\omega^2-\mathrm{i}\omega\gamma}$$

- $\vec{P}$ — polarization density, C/m²; $\varepsilon_r$ — dimensionless (complex if lossy)

**Physical meaning:**

- $\omega \ll \omega_0$: response is **in phase** with the field, $\varepsilon_r$ real and $>1$ → transparent dielectric, wave slowed ($v = c/\sqrt{\varepsilon_r}$). This is the case for *all* radar frequencies acting on ordinary matter, because $\omega_0$ for electronic transitions sits in the UV ($\sim10^{15}$–$10^{16}$ rad/s) while $\omega_{24\,\text{GHz}} = 1.51\times10^{11}$ rad/s.
- $\omega \approx \omega_0$: resonance, large imaginary part → **absorption** and anomalous dispersion.
- $\omega \gg \omega_0$: electron cannot follow, $\varepsilon_r \to 1$ → transparent again.

**How to use it:** take a dilute solid with $N = 10^{28}$ m⁻³ and an electronic resonance at $f_0 = 10^{15}$ Hz ($\omega_0 = 6.28\times10^{15}$ rad/s), negligible damping, driven at 24 GHz ($\omega = 1.51\times10^{11}$ rad/s $\ll\omega_0$):

$$\varepsilon_r \approx 1 + \frac{N e^2}{\varepsilon_0 m_e \omega_0^2} = 1 + \frac{(10^{28})(1.602\times10^{-19})^2}{(8.854\times10^{-12})(9.109\times10^{-31})(6.28\times10^{15})^2}$$

$$= 1 + \frac{2.57\times10^{-10}}{(8.065\times10^{-42})(3.95\times10^{31})} = 1 + \frac{2.57\times10^{-10}}{3.19\times10^{-10}} = 1.81.$$

A real, positive, essentially lossless dielectric constant — exactly the behaviour measured for plastics ($\varepsilon_r \approx 2$–4, section 7.5).

**How much does the electron actually move?** In the $\omega\ll\omega_0$ limit the displacement is $r \approx eE/(m_e\omega_0^2)$. With the same $\omega_0 = 6.28\times10^{15}$ rad/s and a field of $E = 100$ V/m (a strong radar field at range):

$$r = \frac{(1.602\times10^{-19})(100)}{(9.109\times10^{-31})(6.28\times10^{15})^2} = \frac{1.602\times10^{-17}}{3.60\times10^{1}} = 4.4\times10^{-19}\ \text{m}.$$

That is $8\times10^{-9}$ of the Bohr radius ($a_0 = 5.29\times10^{-11}$ m). **The electron barely moves** — the response is a tiny, perfectly linear, in-phase wobble of $\sim10^{-19}$ m. This is why (a) the dielectric response is linear in $E$ for any practical field strength (no saturation until fields an astronomically larger), (b) matter is not destroyed by radar fields, and (c) $\varepsilon_r$ is a *measurable constant* rather than a field-dependent function.

**Bound vs free electrons.** The restoring force $-m_e\omega_0^2\vec r$ is what makes an electron *bound*. Set $\omega_0 \to 0$ (no restoring force — a conduction electron) and you get the Drude response of section 7.2/section 7.4: conduction, skin effect, plasma reflection. Same equation, opposite limit.

### 2.5 Plasma frequency (brief)

For free electrons ($\omega_0=0$, damping neglected),

$$\varepsilon_r(\omega) = 1 - \frac{\omega_p^2}{\omega^2}, \qquad \omega_p = \sqrt{\frac{N_f e^2}{m_e \varepsilon_0}}$$

- $\omega_p$ — plasma angular frequency, rad/s; $N_f$ — free-electron density, m⁻³

**Meaning:** for $\omega < \omega_p$, $\varepsilon_r < 0$, the wave number $k = \tfrac{\omega}{c}\sqrt{\varepsilon_r}$ becomes imaginary → the field is evanescent (exponentially decaying), and the surface **reflects** almost everything. For $\omega > \omega_p$ the metal becomes transparent (this happens in the UV for metals — see [U Alberta optical properties of metals](https://sites.ualberta.ca/~khchow/phys362_related/lec18_no3.pdf)).

**How to use it — copper:** $N_f = 8.5\times10^{28}$ m⁻³,

$$\omega_p = \sqrt{\frac{(8.5\times10^{28})(1.602\times10^{-19})^2}{(9.109\times10^{-31})(8.854\times10^{-12})}} = \sqrt{\frac{2.18\times10^{-9}}{8.07\times10^{-42}}} = 1.64\times10^{16}\ \text{rad/s},$$

$$f_p = \frac{\omega_p}{2\pi} = 2.6\times10^{15}\ \text{Hz} \ \ (\text{ultraviolet}).$$

Compare $f_{24\,\text{GHz}}/f_p = 2.4\times10^{10}/2.6\times10^{15} = 9.2\times10^{-6}$. Deep below plasma frequency → copper is an essentially perfect mirror at radar frequencies (section 7.3 quantifies "essentially").

---

## 3. Maxwell's equations

### 3.1 The four equations — differential form

$$\nabla\cdot\vec{D} = \rho_f \qquad\text{(Gauss, electricity)}$$
$$\nabla\times\vec{E} = -\frac{\partial\vec{B}}{\partial t} \qquad\text{(Faraday induction)}$$
$$\nabla\cdot\vec{B} = 0 \qquad\text{(Gauss, magnetism — no magnetic charge)}$$
$$\nabla\times\vec{H} = \vec{J}_f + \frac{\partial\vec{D}}{\partial t} \qquad\text{(Ampère–Maxwell)}$$

| Symbol | Meaning | Unit |
|---|---|---|
| $\vec{E}$ | electric field | V/m |
| $\vec{D} = \varepsilon_0\varepsilon_r\vec{E}$ | electric displacement | C/m² |
| $\vec{B} = \mu_0\mu_r\vec{H}$ | magnetic flux density | T (tesla) |
| $\vec{H}$ | magnetic field | A/m |
| $\rho_f$ | free charge density | C/m³ |
| $\vec{J}_f$ | free current density | A/m² |
| $\varepsilon_0,\ \mu_0$ | vacuum permittivity/permeability | F/m, H/m |

**Meaning, one line each:** charges create $\vec{D}$; changing $\vec{B}$ creates a curly $\vec{E}$; magnetic poles don't exist; currents *and* changing $\vec{D}$ create a curly $\vec{H}$.

**The displacement current $\partial\vec{D}/\partial t$ is Maxwell's addition** and it is the entire reason light exists. Ampère's original law ($\nabla\times\vec{H}=\vec{J}_f$) in a charge-free region gives $\nabla\cdot\vec{J}_f=0$ and no time-derivative term — no wave equation, no propagation in vacuum. With $\partial\vec{D}/\partial t$ the two curl equations become self-sustaining.

### 3.2 Integral form

$$\oint_S \vec{D}\cdot d\vec{A} = \int_V \rho_f\, dV$$
$$\oint_C \vec{E}\cdot d\vec{l} = -\frac{d}{dt}\int_S \vec{B}\cdot d\vec{A}$$
$$\oint_S \vec{B}\cdot d\vec{A} = 0$$
$$\oint_C \vec{H}\cdot d\vec{l} = \int_S \vec{J}_f\cdot d\vec{A} + \frac{d}{dt}\int_S \vec{D}\cdot d\vec{A}$$

- $\oint_S(\cdot)\,d\vec{A}$ — surface integral over a closed surface, units (field)×m²
- $\oint_C(\cdot)\,d\vec{l}$ — line integral around a closed loop, units (field)×m
- $\int_V \rho_f dV$ — total free charge in the volume, C; $\int_S \vec{J}_f\cdot d\vec{A}$ — total current through the surface, A

**Meaning:** the microscopic curl/divergence statements re-expressed as *measurable totals* — flux through a can, EMF around a loop. Stokes' and divergence theorems convert one form into the other; they are the same physics.

**How to use it (capacitor displacement current):** a 1 pF capacitor driven at 60 GHz with 1 V amplitude carries conduction current only in the wires, but between the plates $\partial D/\partial t$ acts exactly like a current of

$$I_D = \omega C V = (3.77\times10^{11})(10^{-12})(1) = 0.377\ \text{A},$$

which is why a "gap" in a circuit at mmWave is not an open circuit.

### 3.3 Derivation of the wave equation

Work in a source-free ($\rho_f=0,\ \vec{J}_f=0$), homogeneous, isotropic, linear, non-conducting region: $\vec{D}=\varepsilon\vec{E}$, $\vec{B}=\mu\vec{H}$.

1. Take the curl of Faraday: $\nabla\times(\nabla\times\vec{E}) = -\mu\,\partial(\nabla\times\vec{H})/\partial t$.
2. Substitute Ampère–Maxwell: $= -\mu\varepsilon\,\partial^2\vec{E}/\partial t^2$.
3. Vector identity $\nabla\times(\nabla\times\vec{E}) = \nabla(\nabla\cdot\vec{E}) - \nabla^2\vec{E}$; Gauss gives $\nabla\cdot\vec{E}=0$.
4. Therefore

$$\boxed{\ \nabla^2\vec{E} = \mu\varepsilon\frac{\partial^2\vec{E}}{\partial t^2}\ }$$

and identically $\nabla^2\vec{H} = \mu\varepsilon\,\partial^2\vec{H}/\partial t^2$.

- $\nabla^2$ — Laplacian, m⁻²; $\partial^2/\partial t^2$ — s⁻²; $\mu\varepsilon$ has units (H/m)(F/m) = s²/m²

**Meaning:** this is the classic 3D wave equation $\nabla^2\psi = v^{-2}\partial_t^2\psi$ with speed $v = 1/\sqrt{\mu\varepsilon}$ ([Feynman Lectures Vol. II Ch. 20](https://www.feynmanlectures.caltech.edu/II_20.html); [MIT 6.776 lecture notes](https://ocw.mit.edu/courses/6-776-high-speed-communication-circuits-spring-2005/05126e43ce52f3dc8ba9809b0692eadb_lec3.pdf)). Any function $\vec{E}(\vec r \pm \vec v t)$ solves it; the plane-wave ansatz $\vec{E} = \vec{E}_0 e^{\mathrm{i}(\vec k\cdot\vec r-\omega t)}$ gives the **dispersion relation**

$$k^2 = \mu\varepsilon\omega^2, \qquad k = \frac{2\pi}{\lambda},\ \omega = 2\pi f.$$

### 3.4 Speed of light from the constants

$$c = \frac{1}{\sqrt{\mu_0\varepsilon_0}}$$

- $\mu_0 = 1.25663706127\times10^{-6}$ H/m, $\varepsilon_0 = 8.8541878128\times10^{-12}$ F/m

$$\mu_0\varepsilon_0 = (1.25663706\times10^{-6})(8.85418781\times10^{-12}) = 1.11265006\times10^{-17}\ \text{s}^2/\text{m}^2$$

$$\sqrt{\mu_0\varepsilon_0} = 3.3356410\times10^{-9}\ \text{s/m} \;\Rightarrow\; c = 2.99792458\times10^{8}\ \text{m/s}.$$

**Meaning:** the speed of light is not a postulate about light — it is *forced* on you by the measured values of two static electrical constants. Before 1865 nobody knew $c$ was an electromagnetic constant; after Maxwell, optics became a branch of electromagnetism.

**How to use it (in a medium):** in a plastic with $\varepsilon_r = 2.5$, $\mu_r = 1$:

$$v = \frac{1}{\sqrt{\mu_0\mu_r\varepsilon_0\varepsilon_r}} = \frac{c}{\sqrt{\varepsilon_r}} = \frac{2.998\times10^{8}}{1.581} = 1.896\times10^{8}\ \text{m/s},$$

i.e. the wave is 1.58× slower, wavelength shrinks by the same factor, frequency unchanged.

### 3.5 Wave impedance of free space and the E–H–B triangle

From the plane-wave solution of Maxwell (section 3.3), $\vec E\perp\vec H\perp\vec k$ and

$$Z_0 \equiv \frac{E}{H} = \sqrt{\frac{\mu_0}{\varepsilon_0}}, \qquad B = \mu_0 H = \frac{E}{c}$$

$$Z_0 = \sqrt{\frac{1.25663706\times10^{-6}}{8.85418781\times10^{-12}}} = \sqrt{1.4192695\times10^{5}} = 376.7303\ \Omega$$

- $Z_0$ — intrinsic (wave) impedance of vacuum, Ω (ohm) — a *ratio of fields*, not a resistor
- $H$ — A/m; $E$ — V/m; $B$ — T

**Note on the famous "377 Ω":** in the pre-2019 SI, $\mu_0=4\pi\times10^{-7}$ was exact and $c$ exact, giving $Z_0 = \mu_0 c = 120\pi = 376.9911\ \Omega$. Since 2019 $\mu_0$ is a measured constant and CODATA gives $376.7303\ \Omega$. Both round to "377 Ω"; the difference (0.07 %) never matters in radar budgets ([Zahn, MIT OCW Ch. 7](https://ocw.mit.edu/courses/res-6-002-electromagnetic-field-theory-a-problem-solving-approach-spring-2008/85a1dfee83863a0bad0dee5c7305ec30_MITRES_6_002S08_chapter7.pdf), [CERN RF Basics](https://doi.org/10.5170/cern-2013-001.71)).

**Physical meaning:** $Z_0$ converts between the two field amplitudes of a plane wave, exactly as a characteristic impedance converts voltage and current on a transmission line. In a medium $Z = \sqrt{\mu/\varepsilon} = Z_0/\sqrt{\varepsilon_r}$ (non-magnetic).

**How to use it:** if an antenna terminal sees $E_0 = 30$ V/m, then

$$H_0 = \frac{E_0}{Z_0} = \frac{30}{376.73} = 7.96\times10^{-2}\ \text{A/m}, \qquad B_0 = \frac{E_0}{c} = \frac{30}{2.998\times10^{8}} = 1.00\times10^{-7}\ \text{T} = 0.10\ \mu\text{T}.$$

### 3.6 Energy density, Poynting vector, power flow

**Energy density (electric + magnetic):**

$$w = \frac{1}{2}\varepsilon_0 E^2 + \frac{B^2}{2\mu_0}$$

- $w$ — energy density, J/m³; instantaneous fields V/m and T

For a plane wave $B = E/c$ so the two terms are *equal* (energy is shared 50/50 between the fields) and $w = \varepsilon_0 E^2$. Averaging over one cycle of $E = E_0\cos(\omega t-kz)$:

$$\langle w \rangle = \frac{1}{2}\varepsilon_0 E_0^2 = \frac{E_0^2}{2Z_0 c}$$

**Poynting vector (power flow density):**

$$\vec{S} = \vec{E}\times\vec{H} \quad [\text{W/m}^2], \qquad \langle S\rangle = \frac{E_0^2}{2Z_0}$$

- $\vec S$ — instantaneous power per unit area, W/m²; direction = energy flow direction

**Poynting theorem (conservation of field energy):**

$$-\frac{\partial w}{\partial t} = \nabla\cdot\vec{S} + \vec{J}\cdot\vec{E}$$

Meaning: the decrease of stored field energy equals the energy flowing out plus the work done on charges (Joule heating). ([Mansuripur, arXiv:1404.2526](https://arxiv.org/pdf/1404.2526); [Berkeley EE117 lecture 22](https://rfic.eecs.berkeley.edu/courses/ee117/pdf/lecture22.pdf))

**How to use it — 1 mW isotropic at 1 m.** A 1 mW source radiating uniformly fills a sphere of area $4\pi r^2$:

$$S = \frac{P}{4\pi r^2} = \frac{1.0\times10^{-3}}{4\pi(1)^2} = 7.96\times10^{-5}\ \text{W/m}^2$$

$$E_0 = \sqrt{2Z_0 S} = \sqrt{2(376.73)(7.96\times10^{-5})} = \sqrt{5.99\times10^{-2}} = 0.245\ \text{V/m}$$

$$H_0 = \frac{0.245}{376.73} = 6.50\times10^{-4}\ \text{A/m}.$$

Sanity: 0.245 V/m at 1 m from a 1 mW isotropic source — the familiar "field strength of a milliwatt" number, and the seed of the inverse-square law derived in section 6.5.

**Worked example (single value of $\langle S\rangle$):** $E_0 = 10$ V/m gives $\langle S\rangle = 10^2/(2\times376.73) = 13.3$ W/m².

---

## 4. Plane waves

### 4.1 Phase, angular frequency, wave number, $\lambda$–$f$ relation

The canonical travelling plane wave (propagating in $+z$):

$$E_x(z,t) = E_0\cos(\omega t - kz + \phi)$$

$$\omega = 2\pi f = \frac{2\pi}{T}, \qquad k = \frac{2\pi}{\lambda}, \qquad c = \lambda f = \frac{\omega}{k}$$

| Symbol | Name | Unit |
|---|---|---|
| $E_0$ | field amplitude | V/m |
| $\omega$ | angular frequency | rad/s |
| $f$ | ordinary frequency | Hz |
| $T=1/f$ | period | s |
| $k$ | wave number (phase constant) | rad/m |
| $\lambda$ | wavelength | m |
| $\phi$ | initial phase | rad |

**Meaning:** $\omega$ = how fast the wave oscillates in time at a fixed point; $k$ = how fast it oscillates in space at a fixed instant; $c=\omega/k$ = how fast a constant phase (e.g. a crest) travels. The relation $\lambda f = c$ in vacuum is the definition of the band.

**How to use it — the two radar wavelengths (compute explicitly):**

$$\lambda_{24} = \frac{c}{f} = \frac{2.99792458\times10^{8}}{2.40\times10^{10}} = 1.2491\times10^{-2}\ \text{m} = \mathbf{12.49\ mm}$$

$$\lambda_{60} = \frac{2.99792458\times10^{8}}{6.00\times10^{10}} = 4.9965\times10^{-3}\ \text{m} = \mathbf{4.997\ mm \approx 5.0\ mm}$$

and for comparison $\lambda_{3\,\text{GHz}} = 99.93$ mm ≈ 10 cm.

Companion numbers for the same two bands:

| | 24.0 GHz | 60.0 GHz |
|---|---|---|
| $\omega = 2\pi f$ | $1.5080\times10^{11}$ rad/s | $3.7699\times10^{11}$ rad/s |
| $k = 2\pi/\lambda$ | 503.1 rad/m | 1257.6 rad/m |
| $T = 1/f$ | 41.67 ps | 16.67 ps |
| $hf$ | $1.590\times10^{-23}$ J (99.3 µeV) | $3.976\times10^{-23}$ J (248 µeV) |

**Why 5 mm matters for vitals:** a chest-wall displacement $\Delta R$ produces a *round-trip* phase shift

$$\Delta\varphi = \frac{2\pi}{\lambda}\,(2\Delta R) = \frac{4\pi \Delta R}{\lambda}$$

- $\Delta\varphi$ — rad; $\Delta R$ — displacement, m; $\lambda$ — m

**How to use it:** 1 mm of chest motion at 60 GHz: $\Delta\varphi = 4\pi(1)/4.997 = 2.515$ rad $= 144.1^\circ$. At 24 GHz: $4\pi(1)/12.491 = 1.006$ rad $= 57.6^\circ$. **60 GHz is 2.50× more phase-sensitive to the same motion** — one reason LD6002-class sensors target sub-mm vital signs. (The factor 2 is because the wave travels to the chest and back.)

### 4.2 Phase velocity vs group velocity

$$v_p = \frac{\omega}{k} \quad\text{(speed of a constant phase / crest)}, \qquad v_g = \frac{d\omega}{dk} \quad\text{(speed of the envelope / information)}$$

- $v_p, v_g$ — m/s; $\omega$ rad/s; $k$ rad/m

In a dispersive medium with refractive index $n(\omega)$ (so $\omega = ck/n$):

$$v_p = \frac{c}{n(\omega)}, \qquad v_g = \frac{c}{n(\omega) + \omega\,\dfrac{dn}{d\omega}}$$

**Meaning:** crests can outrun the packet. For **normal dispersion** ($dn/d\omega>0$) $v_g < v_p$ and $v_g<c$ always; near a resonance (**anomalous dispersion**, $dn/d\omega<0$, $n$ complex) the naive $d\omega/dk$ can exceed $c$ — but then the wave is also strongly attenuated and the "envelope" of a single frequency is not a signal ([UT Austin dispersion notes](https://web2.ph.utexas.edu/~vadim/Classes/2024s-g/dispersion.pdf); [UIUC Phase and Group Velocity](https://courses.physics.illinois.edu/phys436/sp2014/Phase_group_vel.html)). In vacuum $n=1$ exactly, $v_p = v_g = c$.

**How to use it:** medium with $n=1.50$ at the carrier and $dn/d\omega = 1.0\times10^{-12}$ s/rad at $\omega = 1.508\times10^{11}$ rad/s (24 GHz):

$$v_g = \frac{2.998\times10^{8}}{1.50 + (1.508\times10^{11})(1.0\times10^{-12})} = \frac{2.998\times10^{8}}{1.50+0.151} = \frac{2.998\times10^{8}}{1.651} = 1.816\times10^{8}\ \text{m/s}.$$

$v_p = c/1.5 = 1.999\times10^{8}$ m/s, so $v_g < v_p < c$ as required for normal dispersion.

### 4.3 Polarization

Polarization = the trajectory traced by the tip of $\vec{E}$ in the plane transverse to propagation.

- **Linear:** $\vec{E}$ stays along one line. Two orthogonal components in phase.
- **Circular:** two equal orthogonal components, exactly $90^\circ$ apart → tip traces a circle. Handness set by which component leads.
- **Elliptical:** general case (unequal amplitudes and/or phase difference $\ne 90^\circ$).

Jones-vector description (monochromatic wave along $z$):

$$\vec{E} = \begin{pmatrix} E_x \\ E_y \end{pmatrix} = \begin{pmatrix} E_{0x}e^{\mathrm{i}\delta_x} \\ E_{0y}e^{\mathrm{i}\delta_y}\end{pmatrix}, \qquad \delta = \delta_y - \delta_x$$

- $E_{0x}, E_{0y}$ — V/m; $\delta$ — relative phase, rad

| Condition | State |
|---|---|
| $\delta = 0$ or $\pi$ | linear (angle $\alpha = \arctan(E_{0y}/E_{0x})$) |
| $\delta = \pm\pi/2$ and $E_{0x}=E_{0y}$ | circular |
| otherwise | elliptical (axial ratio $= E_{\max}/E_{\min}$) |

**Polarization-mismatch loss** (antenna or reflector):

$$L_{\text{pol}} = -20\log_{10}\left|\hat{e}_t\cdot\hat{e}_r\right| \quad [\text{dB}]$$

- $\hat e_t, \hat e_r$ — unit polarization vectors of transmit and receive antennas (dimensionless); for circular use the Jones vectors and the full overlap $|\hat t^*\cdot\hat r|^2$

**Meaning:** an antenna only collects the component of $\vec{E}$ along its own polarization. Crossed polarizations ideally receive nothing.

**How to use it:** (a) transmit vertical, receive tilted $30^\circ$: $|\hat t\cdot\hat r| = \cos30^\circ = 0.866$, $L = -20\log_{10}(0.866) = 1.25$ dB. (b) transmit linear, receive circular: overlap $=1/\sqrt2$, $L = -20\log_{10}(0.707) = 3.01$ dB — the classic "3 dB loss" of a circular/linear mismatch.

**Why it matters for radar:** (i) every antenna has a polarization and every target rotates it (a tilted chest wall, a wet surface, double-bounce paths); (ii) rain is non-spherical (oblate drops) and *depolarizes* the wave differently for H and V — this is why ITU rain attenuation is tabulated separately for horizontal and vertical polarization (section 6.3); (iii) LD2450's patch antennas are linearly polarized, so target orientation modulates the return as much as distance does.

---

### 4.4 Near field and far field (why the radar equation assumes "far")

An antenna aperture of greatest dimension $D$ has a **radiating near field / far field boundary** at the Fraunhofer distance

$$d_F = \frac{2D^2}{\lambda}$$

- $d_F$ — far-field (Fraunhofer) distance, m; $D$ — largest linear dimension of the antenna aperture, m; $\lambda$ — m

**Meaning:** for $r < d_F$ the wavefronts are spherical-but-distorted (reactive components present, amplitude and phase pattern not yet frozen); for $r > d_F$ the pattern shape settles and the $1/r$ field, $E/H = Z_0$ plane-wave relations used in section 3.6 and the radar equation (section 8.4) hold to within $\lambda/16$ of phase across the aperture.

**How to use it:** (a) a 12 mm patch antenna at 24 GHz: $d_F = 2(0.012)^2/0.01249 = 0.023$ m — 2.3 cm, so every practical LD2450 link is far-field. (b) A 30 cm lens array at 60 GHz: $d_F = 2(0.30)^2/0.004997 = 36.0$ m — at the LD6002's 1–2 m vital-signs stand-off the target sits in the *radiating near field*, which is why short-range mmWave work sometimes uses near-field focusing instead of the plain free-space $1/R^2$ model. (c) The same 30 cm aperture at 24 GHz: $d_F = 2(0.3)^2/0.01249 = 14.4$ m — dropping the frequency quadruples the far-field distance for a fixed physical aperture, since $d_F \propto 1/\lambda \propto f$.

---

## 5. Wave behaviour at boundaries

### 5.1 The impedance analogy: a wave is a voltage divider

When a wave crosses an interface between media of wave impedances $Z_1$ and $Z_2$, the boundary conditions ($\vec E_\parallel$ and $\vec H_\parallel$ continuous) give exactly the transmission-line result:

$$\Gamma = \frac{Z_2 - Z_1}{Z_2 + Z_1}, \qquad t = \frac{2Z_2}{Z_2+Z_1} = 1 + \Gamma$$

- $\Gamma$ — (voltage/field) reflection coefficient, dimensionless, generally complex
- $t$ — field transmission coefficient at the boundary, dimensionless
- $Z_1, Z_2$ — wave impedances of the two media, Ω ($Z = \sqrt{\mu/\varepsilon}$; for non-magnetic media $Z = Z_0/\sqrt{\varepsilon_r}$)

**Meaning:** a wave "sees" an impedance step exactly as a voltage wave on a 50 Ω cable sees a 75 Ω load: part reflects, part transmits, and the *field* obeys Kirchhoff-style addition at the boundary. If $Z_1 = Z_2$, $\Gamma = 0$ — **impedance matching = no reflection.**

**How to use it:** air ($Z_1 = 376.73$ Ω) onto a plastic radome with $\varepsilon_r = 2.5$ ($Z_2 = 376.73/1.581 = 238.3$ Ω):

$$\Gamma = \frac{238.3 - 376.73}{238.3 + 376.73} = \frac{-138.4}{615.0} = -0.225,\qquad |\Gamma|^2 = 0.0507.$$

5.1 % of the *power* reflects off each radome face; two faces ≈ 10 % — a real, budget-visible number.

### 5.2 Fresnel equations at normal incidence

With refractive indices $n_1, n_2$ ($n = c/v = \sqrt{\varepsilon_r\mu_r}$, dimensionless), normal incidence ($\theta_i=0$):

$$r = \frac{n_1 - n_2}{n_1 + n_2}, \qquad t = \frac{2n_1}{n_1+n_2}, \qquad R = |r|^2, \qquad T = \frac{n_2}{n_1}|t|^2 = 1-R$$

- $r, t$ — field (amplitude) coefficients, dimensionless
- $R$ — reflectance (fraction of *power* reflected), dimensionless
- $T$ — transmittance (fraction of power transmitted), dimensionless; $R+T=1$ for lossless media

([Wikipedia: Fresnel equations](https://en.wikipedia.org/wiki/Fresnel_equations); [HyperPhysics: Fresnel's equations](http://hyperphysics.phy-astr.gsu.edu/hbase/phyopt/freseq.html))

**Meaning:** $r$ is a *field* ratio (can be negative = 180° phase flip); $R$ is the power ratio you measure with a power meter. Never square $r$ twice.

**How to use it — air → glass:** $n_1=1$, $n_2=1.5$:

$$r = \frac{1-1.5}{1+1.5} = -0.200, \qquad R = (-0.2)^2 = 0.040 = 4.0\%, \qquad T = 96.0\%.$$

4 % per surface — the reason an antireflection-coated window and a radar radome both exist.

**How to use it — air → human skin at 60 GHz:** skin relative permittivity $\varepsilon_r \approx 8$ (real part at 60 GHz, [Acconeer radar principles](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)) gives $n_2 = \sqrt{8} = 2.828$:

$$r = \frac{1 - 2.828}{1 + 2.828} = -0.478, \qquad R = 0.228 = \mathbf{22.8\ \%}.$$

**The body reflects ~23 % of incident 60 GHz power at normal incidence** — that is why it is a good radar target (and why the skin is a *lossy* mirror, section 7.4).

### 5.3 Fresnel equations at oblique incidence

**Snell's law** (refraction):

$$n_1\sin\theta_i = n_2\sin\theta_t$$

- $\theta_i$ — angle of incidence from the normal, rad or degrees; $\theta_t$ — angle of transmission, same units

**Fresnel amplitude coefficients** (non-magnetic media, $\mu_1=\mu_2=\mu_0$):

$$r_s = \frac{n_1\cos\theta_i - n_2\cos\theta_t}{n_1\cos\theta_i + n_2\cos\theta_t} \qquad (\vec{E}\ \text{perpendicular to the plane of incidence})$$

$$r_p = \frac{n_2\cos\theta_i - n_1\cos\theta_t}{n_2\cos\theta_i + n_1\cos\theta_t} \qquad (\vec{E}\ \text{parallel to the plane of incidence})$$

$$R_s = |r_s|^2, \qquad R_p = |r_p|^2$$

- Subscripts $s$ (German *senkrecht*) and $p$ — the two independent linear polarizations; any oblique wave is a superposition of them
- Sign conventions for $r_p$ differ between textbooks by an overall minus; magnitudes $R_p$ are convention-independent

**Brewster's angle** — the angle at which $r_p = 0$ exactly:

$$\theta_B = \arctan\!\left(\frac{n_2}{n_1}\right)$$

**Meaning:** at $\theta_B$ a $p$-polarized wave is *fully transmitted*; the reflected wave is therefore purely $s$-polarized. This is polarization-by-reflection, used in polarizing sheets, and (with complex $\varepsilon$) as a *pseudo*-Brewster angle in lossy media such as skin.

**How to use it — air → glass at $\theta_i = 60^\circ$:**

$$\sin\theta_t = \frac{1\cdot\sin 60^\circ}{1.5} = \frac{0.8660}{1.5} = 0.5774 \;\Rightarrow\; \theta_t = 35.26^\circ,\ \cos\theta_i = 0.500,\ \cos\theta_t = 0.8165$$

$$r_s = \frac{(1)(0.500) - (1.5)(0.8165)}{(1)(0.500) + (1.5)(0.8165)} = \frac{-0.7247}{1.7247} = -0.420 \;\Rightarrow\; R_s = 17.7\%$$

$$r_p = \frac{(1.5)(0.500) - (1)(0.8165)}{(1.5)(0.500) + (1)(0.8165)} = \frac{-0.0665}{1.5665} = -0.0425 \;\Rightarrow\; R_p = 0.18\%$$

Nearly 100× difference between the two polarizations at the same angle — at $\theta_i=\theta_B=\arctan 1.5 = 56.31^\circ$, $R_p$ is exactly 0.

**How to use it — Brewster for air→skin** ($n_2 = 2.828$): $\theta_B = \arctan(2.828) = 70.5^\circ$. Grazing-ish incidence on a body therefore transmits $p$-polarization best and reflects $s$-polarization best.

### 5.4 Total internal reflection

Only possible going from dense to rare ($n_1 > n_2$). Set $\theta_t = 90^\circ$ in Snell's law:

$$\sin\theta_c = \frac{n_2}{n_1}$$

- $\theta_c$ — critical angle of incidence, rad/degrees

For $\theta_i > \theta_c$ there is no real $\theta_t$: the transmitted wave becomes evanescent (section 6.4), $|r| = 1$ but with a phase shift, and **all power returns** ([HyperPhysics: total internal reflection](https://hyperphysics.gsu.edu/hbase/phyopt/totint.html)).

**How to use it:**

| Interface | $n_1$ | $\theta_c = \arcsin(1/n_1)$ |
|---|---|---|
| glass → air | 1.50 | $\arcsin(0.667) = 41.8^\circ$ |
| water → air | 1.333 | $\arcsin(0.750) = 48.6^\circ$ |
| skin → air (60 GHz, $n=\sqrt{8}$) | 2.828 | $\arcsin(0.354) = 20.7^\circ$ |

Note the geometry: for *air → skin* (the radar's actual direction) total internal reflection is impossible ($n_1<n_2$); what happens instead is the "grazing-incidence threshold" — beyond ~75–80° incidence almost everything reflects anyway because $\cos\theta_i\to0$ in the Fresnel formulas ([Adekola et al., mmWave air–skin reflectance](https://doi.org/10.1590/2179-10742026v25i1297205)).

### 5.5 Standing waves and VSWR

Incident + reflected waves on the same side of the boundary interfere:

$$E_{\text{tot}} = E_0e^{\mathrm{i}kz}\left(1 + \Gamma e^{-2\mathrm{i}kz}\right) \;\Rightarrow\; |E|_{\max} = |E_0|(1+|\Gamma|),\quad |E|_{\min} = |E_0|(1-|\Gamma|)$$

maxima and minima are spaced $\lambda/2$ apart.

$$\text{VSWR} = \frac{|E|_{\max}}{|E|_{\min}} = \frac{1+|\Gamma|}{1-|\Gamma|}, \qquad |\Gamma| = \frac{\text{VSWR}-1}{\text{VSWR}+1}$$

$$\text{Return loss: } RL = -20\log_{10}|\Gamma| \ \ [\text{dB}], \qquad \text{Mismatch loss: } ML = -10\log_{10}(1-|\Gamma|^2)\ \ [\text{dB}]$$

- VSWR — voltage standing-wave ratio, dimensionless (1 = perfect match, ∞ = total reflection)
- $RL$ — dB, positive for passive loads; $RL = 20$ dB means reflected power is 1 % of incident
- $ML$ — dB of *delivered* power lost to reflection (not dissipated anywhere — it just goes back)

([Analog Devices: VSWR definition](https://www.analog.com/en/resources/technical-articles/voltage-standing-wave-ratio-definition-and-formula.html); [RF Cafe VSWR/RL tables](https://www.rfcafe.com/references/electrical/vswr.htm); [RF Engineer Network](https://rfengineer.net/vswr-return-loss/))

**Meaning:** VSWR is the standing-wave depth on the line/antenna; it is the impedance mismatch expressed as a measurable voltage ratio. The antenna band is conventionally where VSWR < 2.

**How to use it:**

| Given | Compute | Result |
|---|---|---|
| $\|\Gamma\| = 0.20$ | VSWR $=1.2/0.8$; $RL = -20\log_{10}0.2$; $ML = -10\log_{10}(0.96)$ | VSWR $=1.50$, $RL = 13.98$ dB, $ML = 0.18$ dB |
| VSWR $=2.0$ | $\|\Gamma\| = 1/3$; $RL = -20\log_{10}(1/3)$ | $\|\Gamma\| = 0.333$, $RL = 9.54$ dB |
| $\|\Gamma\| = 0.50$ | VSWR $=1.5/0.5$; $ML = -10\log_{10}0.75$ | VSWR $=3.00$, $RL = 6.02$ dB, $ML = 1.25$ dB |

The VSWR = 2 / $RL\approx9.5$ dB row is the universal "acceptable antenna match" rule of thumb.

---

### 5.6 Surface roughness: when does a boundary stop being a mirror?

A real wall or target is not a plane. The **Rayleigh criterion** declares a surface *specular* (mirror-like) when the extra path length from the bump relative to the smooth surface is below $\lambda/8$:

$$h_{\text{rms}} < \frac{\lambda}{8\cos\theta_i}$$

- $h_{\text{rms}}$ — root-mean-square surface height deviation, m
- $\theta_i$ — incidence angle from the normal, rad; $\lambda$ — m

Equivalently, the phase jitter $\Delta\varphi = (4\pi h_{\text{rms}}\cos\theta_i)/\lambda < \pi/2$. A rougher surface scatters energy into many directions (diffuse scattering) instead of a single specular reflection; in a roughness-modified Fresnel model the specular coefficient is damped by a factor $\rho_s = \exp[-8(\pi h_{\text{rms}}\cos\theta_i/\lambda)^2]$ ([Utah ECE 5325 lecture 8](https://span.ece.utah.edu/uploads/lecture08-s13.pdf)).

**Meaning for radar:** roughness is *relative to the wavelength*. The same painted wall is a mirror at 3 GHz and a diffuse scatterer at 60 GHz.

**How to use it:** a concrete wall with $h_{\text{rms}} = 2$ mm at normal incidence:

| Band | $\lambda$ | $\lambda/8$ | Roughness verdict |
|---|---|---|---|
| 3 GHz | 99.9 mm | 12.5 mm | 2 mm ≪ 12.5 mm → **specular** |
| 24 GHz | 12.49 mm | 1.56 mm | 2 mm > 1.56 mm → marginally **diffuse** |
| 60 GHz | 4.997 mm | 0.62 mm | 2 mm ≫ 0.62 mm → **diffuse scatterer** |

A 2 mm-rough concrete face therefore reflects coherently at 3 GHz but scatters incoherently at 60 GHz — the mmWave "specular glint from smooth objects only" behaviour seen in real radar data.

---

## 6. Propagation phenomena

### 6.1 Refraction

Refraction is the bending of a ray when the wave speed changes with position. At a single flat interface it is Snell's law (section 5.3); in a *graded* medium $\theta(z)$, the ray equation follows from Fermat's principle:

$$n_1\sin\theta_1 = n_2\sin\theta_2 = \text{const along a ray}$$

- $n$ — refractive index, dimensionless; $\theta$ — angle from the local normal, rad

**Meaning:** waves bend *toward* the slower (higher-$n$) medium. In the atmosphere, temperature/humidity gradients make $n$ depend on height (typically $n-1 \approx 3\times10^{-4}$ at the surface, decreasing with altitude), so rays curve downward — which is why radar "sees" slightly beyond the geometric horizon. Engineers fold this into an **equivalent Earth radius** $k_e = 4/3$ ([ITU-R P.526](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf): "an equivalent Earth radius of 8 500 km may be taken", i.e. $\tfrac43\times6371$ km).

**How to use it:** a ray leaving an antenna at $0.5^\circ$ depression with $k_e=4/3$ reaches the horizon at

$$d \approx \sqrt{2 k_e R_e h} = \sqrt{2(1.333)(6.371\times10^{6})(10)} = 4.12\times10^{3}\ \text{m} = 4.12\ \text{km}$$

for a 10 m antenna height — 14 % farther than the flat-Earth $\sqrt{2R_e h}=3.57$ km. Irrelevant for an 8 m LD2450 link, decisive for a 100 km link.

**Snell worked example (flat interface):** air → water ($n_2 = 1.333$) at $\theta_i = 30^\circ$:

$$\sin\theta_t = \frac{\sin 30^\circ}{1.333} = \frac{0.5}{1.333} = 0.3751 \;\Rightarrow\; \theta_t = 22.03^\circ.$$

### 6.2 Diffraction: Huygens–Fresnel

**Huygens–Fresnel principle:** every point on a wavefront is a secondary source of spherical wavelets; the field at any later point is the coherent sum (integral) of all wavelets reaching it ([Wikipedia: Huygens–Fresnel principle](https://en.wikipedia.org/wiki/Huygens%E2%80%93Fresnel_principle)). This is why waves bend around corners into the geometric shadow.

The quantitative version divides the wavefront into **Fresnel zones**: the $n$-th zone is the locus of points whose path from the source is $n\lambda/2$ longer than the direct path. Zone radius at distance $d_1$ from the source and $d_2$ from the observer:

$$r_n \approx \sqrt{\frac{n\lambda d_1 d_2}{d_1+d_2}}$$

- $r_n$ — radius of the $n$-th Fresnel zone, m; $\lambda$ — m; $d_1, d_2$ — m

**Meaning:** the first Fresnel zone must be clear of obstructions or the direct and diffracted fields interfere destructively. The classic rule: keep 60 % of the first Fresnel zone clear for "line of sight to behave like line of sight" ([UBC ECE 7860 lecture 3](https://people.ece.ubc.ca/~edc/7860/lectures/lec3.pdf); [ITU-R P.526 section 2.1](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf)).

**How to use it — 24 GHz vs 3 GHz clearance:** $d_1 = d_2 = 5$ m.

$$r_1(24\ \text{GHz}, \lambda=0.01249\ \text{m}) = \sqrt{\frac{(0.01249)(5)(5)}{10}} = \sqrt{0.03123} = 0.177\ \text{m}$$

$$r_1(3\ \text{GHz}, \lambda=0.09993\ \text{m}) = \sqrt{\frac{(0.09993)(25)}{10}} = \sqrt{0.2498} = 0.500\ \text{m}.$$

At 24 GHz you must keep the path clear to **±17.7 cm**; at 3 GHz, ±50 cm. Higher frequency = tighter clearance requirement — the exact opposite of the usual "higher frequency diffracts less" statement, and both are true: the *zone* shrinks with $\sqrt{\lambda}$, and the *shadow* behind an obstacle sharpens as $\lambda$ shrinks.

**Knife-edge diffraction.** For a single sharp obstacle of height $h$ above the TX–RX line, with distances $d_1$ (TX→edge) and $d_2$ (edge→RX), the dimensionless **Fresnel–Kirchhoff parameter** is

$$\nu = h\sqrt{\frac{2(d_1+d_2)}{\lambda\, d_1 d_2}}$$

- $\nu$ — dimensionless; $h$ — clearance of the edge above the line of sight, m (negative if the edge is below)

The diffracted field is the complex Fresnel integral $F(\nu) = \frac{1+\mathrm{i}}{2}\int_\nu^\infty e^{-\mathrm{i}\pi t^2/2}dt$, giving loss $G_d = 20\log_{10}|F(\nu)|$ dB, with the landmark values $G_d(0) = -6$ dB (edge exactly on the line of sight → half power), $G_d(\nu\lesssim-1)\approx0$, and $\approx-20\log_{10}(0.5-0.4\nu)$ deep in shadow ([Utah ECE 5325 lecture 8](https://span.ece.utah.edu/uploads/lecture08-s13.pdf); [UBC lecture 3](https://people.ece.ubc.ca/~edc/7860/lectures/lec3.pdf)).

**How to use it:** 24 GHz ($\lambda = 0.01249$ m), $d_1 = d_2 = 10$ m, edge height $h = 1$ m:

$$\nu = 1\cdot\sqrt{\frac{2(20)}{(0.01249)(100)}} = \sqrt{\frac{40}{1.249}} = \sqrt{32.0} = 5.66 \;\Rightarrow\; \text{deep shadow, } G_d \lesssim -20\ \text{dB}.$$

With $h = 0.3$ m: $\nu = 1.70$, loss ≈ −10 dB. With $h=0$: −6 dB. Doubling the frequency at fixed geometry multiplies $\nu$ by $\sqrt2$, i.e. roughly 1.4× the diffraction loss — mmWave links are much less forgiving of obstacle grazing.

### 6.3 Scattering regimes: Rayleigh, Mie, geometric optics

When a wave meets an object of radius $r$, the regime is set by the **size parameter**

$$x = \frac{2\pi r}{\lambda} = \frac{2\pi r f}{c}$$

- $x$ — dimensionless size parameter; $r$ — scatterer radius, m; $\lambda$ — m (some texts use $x = \pi D/\lambda$ with diameter $D$ — identical)

| Regime | Condition | Behaviour | Cross-section scaling |
|---|---|---|---|
| **Rayleigh** | $x \ll 1$ | induced dipole re-radiates; isotropic-ish, strong $\lambda$ dependence | $\sigma_s = \frac{8\pi}{3}k^4 r^6\left|\frac{m^2-1}{m^2+2}\right|^2 \propto \frac{r^6}{\lambda^4}$ |
| **Mie (resonance)** | $x \sim 1$ | complex multipole resonances, strong forward scattering | oscillates around $\sim2\pi r^2$ |
| **Geometric optics** | $x \gg 1$ | specular reflection + shadowing; ray methods valid | $\sigma \to \pi r^2$; $Q_{\text{ext}}\to2$ (extinction paradox) |

- $\sigma_s$ — scattering cross-section, m²; $k = 2\pi/\lambda$ rad/m; $m$ — complex refractive index of the particle relative to the host (dimensionless); $Q_{\text{ext}} = \sigma_{\text{ext}}/(\pi r^2)$ — extinction efficiency

([Durham rain-attenuation paper](https://durham-repository.worktribe.com/preview/1206086/35895.pdf) section 3.2.2 for the $X=\pi D/\lambda$ regime map; [ITU-R P.838-3](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf) for the fitted engineering form; [TelecomCalculators regime summary](https://telecomcalculators.com/calculators/rf-wireless-propagation/rain-attenuation/))

**Why 24 GHz attenuates in rain more than 3 GHz — full worked answer.**

*Step 1 — locate the regimes.* Raindrop radii span 0.25–2.5 mm (Marshall–Palmer distribution). Take $r = 1$ mm.

$$x_{3\,\text{GHz}} = \frac{2\pi(10^{-3})}{0.09993} = 0.063 \ (\text{Rayleigh}), \qquad x_{24\,\text{GHz}} = \frac{2\pi(10^{-3})}{0.01249} = 0.503 \ (\text{Mie transition})$$

*Step 2 — Rayleigh cross-sections.* With $| (m^2-1)/(m^2+2)|^2 \approx 0.9$ for liquid water at microwaves (from $\varepsilon \approx 34-\mathrm{i}36$ at 24 GHz, section 7.4):

$$\sigma_s(3\ \text{GHz}) = \frac{8\pi}{3}(62.9)^4(10^{-3})^6(0.9) = 8.38\times1.56\times10^{7}\times10^{-18}\times0.9 = 1.18\times10^{-10}\ \text{m}^2$$

$$\sigma_s(24\ \text{GHz}) = \frac{8\pi}{3}(503.1)^4(10^{-3})^6(0.9) = 8.38\times6.41\times10^{10}\times10^{-18}\times0.9 = 4.84\times10^{-7}\ \text{m}^2$$

$$\frac{\sigma_s(24)}{\sigma_s(3)} = 4.1\times10^{3} \approx \left(\frac{24}{3}\right)^4 = 4096.$$

The $f^4$ law alone gives a **4000× larger scattering cross-section** at 24 GHz — and at 24 GHz the drop is leaving the Rayleigh regime so Mie resonance pushes it even higher.

*Step 3 — the engineering number (ITU-R P.838-3).* Specific attenuation follows the power law

$$\gamma_R = k R^{\alpha} \quad [\text{dB/km}]$$

- $\gamma_R$ — specific attenuation, dB/km; $R$ — rain rate, mm/h; $k,\alpha$ — frequency- and polarization-dependent coefficients (dimensionless)

From [ITU-R P.838-3 Table 5](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf), horizontal polarization: at 3 GHz $k = 1.390\times10^{-4}$, $\alpha = 1.2322$; at 24 GHz $k = 0.1425$, $\alpha = 1.0101$. For heavy rain $R = 25$ mm/h:

$$\gamma_R(3\ \text{GHz}) = 1.390\times10^{-4}\times25^{1.2322} = 1.390\times10^{-4}\times52.8 = 7.3\times10^{-3}\ \text{dB/km}$$

$$\gamma_R(24\ \text{GHz}) = 0.1425\times25^{1.0101} = 0.1425\times25.8 = 3.68\ \text{dB/km}$$

$$\frac{\gamma_R(24)}{\gamma_R(3)} = 505.$$

**Answer to the exam question:** because at 3 GHz raindrops are electrically small ($x=0.063$, Rayleigh, $\sigma\propto f^4$) while at 24 GHz they are comparable to the wavelength ($x\approx0.5$, Mie), the scattering cross-section per drop grows by ~4000× and the fitted ITU coefficients grow by ~500× in $\gamma_R$ for the same rain rate. Over a 1 km path that is 3.7 dB vs 0.007 dB.

**Why the human body is Mie/geometric, not Rayleigh:** a torso of radius $r \approx 0.25$ m gives

$$x_{24\,\text{GHz}} = \frac{2\pi(0.25)}{0.01249} = 126, \qquad x_{60\,\text{GHz}} = \frac{2\pi(0.25)}{0.004997} = 314.$$

Both $\gg1$ → **geometric optics**: specular-ish reflection from the front surface, a shadow behind it, $\sigma \approx \pi r^2 \approx 0.20$ m² for a 25 cm-radius cylinder cross-section (actual chest RCS at mmWave is typically 0.2–1 m² depending on aspect and wetness). A 1 mm chest-wall displacement is $x_{\text{motion}} = 2\pi(0.5\ \text{mm})/\lambda = 0.25$ at 60 GHz — small compared with the target but *large compared with the wavelength in phase terms* (section 4.1: 144° of phase), which is precisely how a vital-signs radar works.

### 6.4 Absorption, attenuation in dB, Beer–Lambert

A lossy medium has complex permittivity $\hat\varepsilon = \varepsilon' - \mathrm{i}\varepsilon''$ (section 7.1), so the wave number becomes complex $k = \beta - \mathrm{i}\alpha$ and the field decays as $e^{-\alpha z}$:

$$E(z) = E_0 e^{-\alpha z} \quad\Rightarrow\quad \text{power} \propto e^{-2\alpha z}$$

$$A_{\text{dB}} = 10\log_{10}\frac{P_{\text{in}}}{P_{\text{out}}} = 20\log_{10}e^{\alpha L} = 8.686\,\alpha L = \frac{4.343\,L}{d_a}$$

- $A_{\text{dB}}$ — attenuation, dB; $\alpha$ — amplitude attenuation constant, Np/m; $L$ — path length, m; $d_a = 1/\alpha$ — amplitude decay length, m
- 1 neper = 8.686 dB (amplitude), so 4.343 = $10\log_{10}e$

**Decibel definition (memorize both forms):**

$$P\text{ in dB: } \Delta = 10\log_{10}\frac{P_2}{P_1}, \qquad \text{field in dB: } \Delta = 20\log_{10}\frac{E_2}{E_1}$$

**How to use it:** (a) 10 dB/km over a 250 m indoor link: $A = 10\times0.25 = 2.5$ dB → power ratio $10^{0.25} = 1.78$, i.e. 44 % of the power lost. (b) A field falling from 10 V/m to 1 V/m: $20\log_{10}(0.1) = -20$ dB (power ratio 0.01 — 100×). (c) $e^{-\alpha L}$ with $\alpha L = 1$ Np → 8.686 dB.

### 6.5 Inverse square law (derived)

An isotropic source of power $P$ [W] radiates uniformly in all directions. By energy conservation, the same total power crosses any concentric sphere ([Northwestern radiative-transfer notes](https://faculty.wcas.northwestern.edu/yoram/teaching/23astron441CP2013/00web/01papers/rlChap1.pdf); [MIT 2.71 optics solutions](https://ocw.mit.edu/courses/2-71-optics-spring-2009/cccec858e2885efcddc225f264f58530_MIT2_71S09_gsol1.pdf)):

$$P = \oint_S \vec{S}\cdot d\vec{A} = S(r)\cdot 4\pi r^2 = \text{const}$$

$$\boxed{S(r) = \frac{P}{4\pi r^2}}$$

- $S(r)$ — power flux density at radius $r$, W/m²; $P$ — radiated power, W; $r$ — m

Because $S \propto E_0^2$ (section 3.6), the **field amplitude** falls as $1/r$:

$$E_0(r) = \frac{\sqrt{2 Z_0 P}}{2\sqrt{\pi}\, r} \propto \frac{1}{r}$$

**Meaning:** $1/r^2$ in *intensity* is just geometry — the same energy spread over a sphere whose area grows as $r^2$. It is not a property of light; it is a property of three-dimensional space.

**How to use it:** 1 mW at 1 m → $S = 7.96\times10^{-5}$ W/m² (computed in section 3.6). At 3 m:

$$S = \frac{10^{-3}}{4\pi(3)^2} = 8.84\times10^{-6}\ \text{W/m}^2 = \frac{7.96\times10^{-5}}{9}$$

exactly 1/9 (−9.54 dB) of the 1 m value: doubling/tripling distance costs $20\log_{10}n$ dB for amplitude $\propto1/r$ — 6.02 dB per doubling. In *radar* the wave makes the trip twice, so received power goes as $1/R^4$ (section 8.4): 12.04 dB per doubling.

### 6.6 Extinction

Extinction = scattering + absorption of power from the beam:

$$\sigma_{\text{ext}} = \sigma_{\text{sca}} + \sigma_{\text{abs}} \quad [\text{m}^2], \qquad Q_{\text{ext}} = \frac{\sigma_{\text{ext}}}{\pi r^2}$$

For a population with number density $n(r)$ [m⁻³ m⁻¹] the volume extinction coefficient is

$$\beta_{\text{ext}} = \int_0^\infty n(r)\,\sigma_{\text{ext}}(r)\,dr \quad [\text{m}^{-1}]$$

and the beam obeys **Beer–Lambert**:

$$I(L) = I_0 e^{-\beta_{\text{ext}} L}, \qquad A_{\text{dB}} = 4.343\,\beta_{\text{ext}} L$$

- $I$ — irradiance, W/m²; $\beta_{\text{ext}}$ — m⁻¹; $L$ — m

**Meaning:** "extinction" is what a *transmission* link measures (how much beam is lost); "scattering cross-section" is what a *radar* measures (how much is redirected back). Same $\sigma_{\text{ext}}$, two different questions.

**How to use it:** rain with $\beta_{\text{ext}} = 4\times10^{-4}$ m⁻¹ (from section 6.3 step 3: 3.68 dB/km = $4.343\times\beta\times1000$ → $\beta = 8.5\times10^{-4}$ m⁻¹ at 24 GHz, 25 mm/h). Over a 500 m path:

$$A = 4.343\times(8.5\times10^{-4})\times500 = 1.84\ \text{dB}.$$

Also note the **extinction paradox**: as $x\to\infty$, $Q_{\text{ext}}\to2$, not 1 — a large particle removes twice its geometric cross-section from the beam (one "shadow" worth of absorption/reflection plus one worth of diffraction).

---

### 6.7 Atmospheric gas absorption (the 60 GHz oxygen band)

Molecules with permanent magnetic dipole moments (O₂) or permanent electric dipoles (H₂O) absorb at discrete rotational lines; at sea-level pressure collisional (pressure) broadening smears neighbouring lines into bands. ITU-R [P.676](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.676-13-202208-I%21%21PDF-E.pdf) gives the specific attenuation as a line-by-line sum:

$$\gamma = \gamma_O + \gamma_W = 0.1820\,f\,N''(f)\quad [\text{dB/km}]$$

- $\gamma$ — total gaseous specific attenuation, dB/km; $\gamma_O$ — dry-air (O₂ + pressure-induced N₂ + Debye) part, dB/km; $\gamma_W$ — water-vapour part, dB/km
- $f$ — frequency, GHz; $N''(f)$ — imaginary part of the frequency-dependent complex refractivity (dimensionless)

**Meaning:** between ~57 and 64 GHz the oxygen fine-structure lines merge into one broad absorption complex peaking right at 60 GHz; water vapour has its own resonance at 22.2 GHz and rises again above 150 GHz. ([ITU-R P.676 benchmark values](https://telecomcalculators.com/calculators/rf-wireless-propagation/atmospheric-attenuation/); [Grass et al., 60 GHz ISM overview](https://doi.org/10.1017/s1759078711000249))

**Standard atmosphere (1013.25 hPa, 15 °C, 7.5 g/m³) benchmark:**

| $f$ | $\gamma_O$ | $\gamma_W$ | $\gamma_{\text{total}}$ | Character |
|---|---|---|---|---|
| 10 GHz | 0.008 dB/km | 0.005 dB/km | 0.013 dB/km | window |
| 24 GHz | ~0.03 dB/km | ~0.06 dB/km | **≈0.1 dB/km** | between the 22.2 GHz H₂O peak and the 28 GHz window |
| 60 GHz | 15.10 dB/km | 0.22 dB/km | **15.32 dB/km** | O₂ absorption peak |
| 94 GHz | 0.06 dB/km | 0.45 dB/km | 0.51 dB/km | W-band window |

**How to use it:** over a **10 m** indoor vitals-sensing path at 60 GHz,

$$A_{\text{gas}} = 15.32\ \text{dB/km} \times 0.010\ \text{km} = 0.15\ \text{dB}$$

— irrelevant (1.5 % of power). Over **1 km**: $15.3$ dB — an insurmountable link-budget penalty, and over 5 km, 77 dB. At 24 GHz the same 10 m costs $0.001$ dB. **Two consequences for this project:** (i) LD6002 (≈60 GHz) is inherently a *short-range* sensor — the atmosphere itself enforces it, on top of the $1/R^4$ radar law; (ii) the O₂ band is the reason 60 GHz was chosen for short-range, spatially reuseable, low-intercept links (attenuation is a feature, not a bug). LD2450 (24 GHz) sits in a near-transparent atmospheric window, which is why 24 GHz is the automotive/presence band.

---

## 7. Interaction of RF with matter

### 7.1 Dielectric constant and permittivity

$$\vec{D} = \varepsilon_0\varepsilon_r\vec{E}, \qquad \varepsilon_r(\omega) = \varepsilon'(\omega) - \mathrm{i}\varepsilon''(\omega), \qquad \tan\delta = \frac{\varepsilon''}{\varepsilon'}$$

- $\varepsilon_r$ — relative permittivity (dielectric constant), dimensionless
- $\varepsilon'$ — storage (real) part; $\varepsilon''$ — loss (imaginary) part
- $\tan\delta$ — loss tangent, dimensionless (material "how lossy am I" figure of merit)
- $n = \sqrt{\varepsilon_r\mu_r}$ — refractive index (non-magnetic: $n\approx\sqrt{\varepsilon_r}$)

**Meaning:** $\varepsilon'$ tells you how much the material polarizes (slows the wave, sets reflection), $\varepsilon''$ tells you how much field energy it converts to heat. Convention note: some engineering texts write $\varepsilon_r = \varepsilon' + \mathrm{i}\varepsilon''$ with $e^{-\mathrm{i}\omega t}$; check the sign convention before trusting a tabulated imaginary part.

**How to use it:** $\varepsilon_r = 8$ at 60 GHz for skin → $n = 2.83$, $Z = 376.73/2.83 = 133$ Ω, and $R = |(1-2.83)/(1+2.83)|^2 = 22.8\%$ (section 5.2).

### 7.2 Conductors vs dielectrics

| Property | Conductor (Cu, Al, body fluids) | Dielectric (plastic, drywall, air) |
|---|---|---|
| Free carriers | many ($N_f\sim10^{28}$ m⁻³) | essentially none |
| $\sigma$ | $\sim10^{7}$ S/m | $\lesssim10^{-10}$ S/m |
| $\varepsilon_r$ | not meaningful as a real constant; use $\sigma$ | 1.0–10 real, small $\tan\delta$ |
| Behaviour at 24/60 GHz | reflective, skin-effect limited | transmissive, small reflection |
| Model | Drude ($\omega_0=0$) | Lorentz ($\omega_0\gg\omega$, section 2.4) |

The crossover criterion for "good conductor" at frequency $\omega$ is $\sigma/(\omega\varepsilon_0\varepsilon_r) \gg 1$. **How to use it:** copper at 60 GHz: $\sigma/(\omega\varepsilon_0) = 5.8\times10^{7}/(3.77\times10^{11}\times8.85\times10^{-12}) = 5.8\times10^{7}/3.34 = 1.7\times10^{7} \gg1$ → excellent conductor. Drywall ($\sigma\approx10^{-4}$ S/m) at 60 GHz: $10^{-4}/3.34 = 3\times10^{-5}\ll1$ → pure dielectric.

### 7.3 Skin depth

Inside a good conductor the field (and current density) decays exponentially:

$$J(z) = J_0 e^{-z/\delta}, \qquad \boxed{\ \delta = \sqrt{\frac{2\rho}{\omega\mu}} = \sqrt{\frac{1}{\pi f \mu \sigma}}\ }$$

- $\delta$ — skin depth (1/e depth for *amplitude*), m
- $\rho$ — resistivity, Ω·m ($\rho = 1/\sigma$)
- $\omega = 2\pi f$ — rad/s; $f$ — Hz
- $\mu = \mu_0\mu_r$ — permeability, H/m ($\mu_r\approx1$ for Cu/Al)
- $\sigma$ — conductivity, S/m

Related: **surface resistance** $R_s = \dfrac{1}{\sigma\delta} = \sqrt{\dfrac{\pi f\mu}{\sigma}}$ [Ω/sq]; absorption through thickness $t$: $A_{\text{dB}} \approx 8.686\,t/\delta$.

([Wikipedia: skin effect](https://en.wikipedia.org/wiki/Skin_effect); [turn2engineering skin-depth calculator](https://turn2engineering.com/calculators/skin-depth-calculator); [engicalchub guide](https://engicalchub.com/guides/skin-depth-guide/); [RF Engineer Network](https://rfengineer.net/rf-fundamentals/skin-effect/))

**Meaning:** time-varying fields induce eddy currents whose own field cancels the driving field inside the metal; only a thin surface layer carries current. The depth scales as $1/\sqrt{f}$: ten times the frequency → 3.16× thinner layer.

**How to use it — copper,50 Hz (mains) vs 60 GHz (LD6002), $\rho = 1.68\times10^{-8}$ Ω·m, $\mu_r = 1$:**

At 50 Hz, $\omega\mu = 2\pi(50)(1.2566\times10^{-6}) = 3.948\times10^{-4}$:

$$\delta_{50} = \sqrt{\frac{2(1.68\times10^{-8})}{3.948\times10^{-4}}} = \sqrt{8.51\times10^{-5}} = 9.23\times10^{-3}\ \text{m} = \mathbf{9.23\ mm}$$

At 60 GHz, $\omega\mu = 2\pi(6\times10^{10})(1.2566\times10^{-6}) = 4.738\times10^{5}$:

$$\delta_{60} = \sqrt{\frac{2(1.68\times10^{-8})}{4.738\times10^{5}}} = \sqrt{7.09\times10^{-14}} = 2.66\times10^{-7}\ \text{m} = \mathbf{0.266\ \mu m}$$

Check by scaling: $\delta_{60} = \delta_{50}/\sqrt{1.2\times10^{9}} = 9.23\ \text{mm}/3.46\times10^{4} = 0.267$ µm ✓ (values in µm for copper: 9 220 at 50 Hz, 65 at 1 MHz, 2.06 at 1 GHz, 0.266 at 60 GHz).

**Consequences:**
- A **1 µm** copper film at 60 GHz gives $A = 8.686\times10^{-6}/2.66\times10^{-7} = 32.7$ dB of absorption alone — before counting reflection (which is ~99.9 % anyway). Metal is opaque.
- A 35 µm PCB trace at 60 GHz uses only $35/0.266 = 132$ skin depths of its thickness — effectively the whole trace, but at 50 Hz the same trace uses 0.0038 δ and the current fills it uniformly.
- $R_s$(60 GHz) $= 1/[(5.8\times10^{7})(2.66\times10^{-7})] = 0.065$ Ω/sq — why RF traces are plated and why hollow waveguides are legal.

### 7.4 Why the human body reflects mmWave: water and complex permittivity

The body is ~60 % water by mass, and water is a *polar* molecule: its permanent dipole moment $\approx1.85$ D tries to follow the field. The follow-up fails as frequency approaches the dipolar relaxation rate — described by the **Debye relaxation** ([LSBU water complex dielectric](https://water.lsbu.ac.uk/water/complex_dielectric.html); [Ellison et al. 2007](https://doi.org/10.1063/1.2360986); [Kaatze & Uhlendorf 1981](https://doi.org/10.1524/zpch.1981.126.2.151)):

$$\hat\varepsilon_r(\omega) = \varepsilon_\infty + \frac{\varepsilon_s - \varepsilon_\infty}{1 + \mathrm{i}\omega\tau_D}$$

- $\varepsilon_s = 78.4$ — static (low-frequency) relative permittivity of water at 25 °C, dimensionless
- $\varepsilon_\infty = 5.16$ — high-frequency ("optical") limit of the microwave dispersion
- $\tau_D = 8.27$ ps — Debye relaxation time at 25 °C, s
- $\omega$ — rad/s; relaxation frequency $f_R = 1/(2\pi\tau_D) = 19.3$ GHz

**How to use it — water at 24 GHz:** $\omega\tau_D = (1.508\times10^{11})(8.27\times10^{-12}) = 1.247$

$$\hat\varepsilon_r = 5.16 + \frac{73.24}{1 + \mathrm{i}1.247} = 5.16 + \frac{73.24(1-\mathrm{i}1.247)}{2.555} = \mathbf{33.8 - \mathrm{i}35.7}$$

**Water at 60 GHz:** $\omega\tau_D = (3.770\times10^{11})(8.27\times10^{-12}) = 3.118$

$$\hat\varepsilon_r = 5.16 + \frac{73.24(1-\mathrm{i}3.118)}{10.72} = \mathbf{12.0 - \mathrm{i}21.3}$$

Both are large, lossy complex numbers. Consequences:

1. **Big impedance mismatch with air** → strong reflection. Using $n=\sqrt{|\hat\varepsilon|}$: at 24 GHz $|\hat\varepsilon| = 49.2 \Rightarrow n\approx7.0$; at 60 GHz $|\hat\varepsilon| = 24.4 \Rightarrow n\approx4.9$. Then $R = |(1-n)/(1+n)|^2$ gives ≈59 % and ≈50 % respectively — the same order as the published air–skin values of **~48 % at 24 GHz** and **37–48 % across 24–94 GHz** from Cole–Cole tissue modelling ([Adekola et al. 2026](https://doi.org/10.1590/2179-10742026v25i1297205)) and the measured **~61.5 % at 80–100 GHz** skin reflectance ([PMC7085580](https://pmc.ncbi.nlm.nih.gov/articles/PMC7085580/)). Practical radar tables use the real part only: skin $\varepsilon'\approx8$ at 60 GHz → 22 % ([Acconeer](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)).
2. **Enormous loss tangent** ($\tan\delta \approx 1.06$ at 24 GHz) → the wave is absorbed within a fraction of a millimetre. Penetration depth at 60 GHz is **0.5–1 mm** ([Adekola et al.](https://doi.org/10.1590/2179-10742026v25i1297205)); at 24 GHz a few mm. Radar sees the *surface* of the body, not inside it — but that surface moves with the chest wall, which is all a vital-signs radar needs.
3. **Dispersion across the band:** $\hat\varepsilon$ changes markedly between 24 and 60 GHz, so reflectivity and penetration are frequency-dependent — you cannot carry a 24 GHz calibration to a 60 GHz sensor.

### 7.5 Reflectivity of materials: the table concept

For a wave crossing from medium 1 to medium 2 at normal incidence, the *power* reflectivity is

$$\gamma = \left(\frac{\sqrt{\varepsilon_1} - \sqrt{\varepsilon_2}}{\sqrt{\varepsilon_1} + \sqrt{\varepsilon_2}}\right)^2 = \left(\frac{n_1-n_2}{n_1+n_2}\right)^2$$

([Acconeer radar principles, Table 1](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html) — values below at 60 GHz, air on the left)

| Material | $\text{Re}(\varepsilon_r)$ @ 60 GHz | $\gamma$ vs air |
|---|---|---|
| Air | 1 | 0 |
| Textile (clothing) | 2.0 | 0.029 |
| Polypropylene | 2.2 | 0.038 |
| Polyethylene | 2.3 | 0.042 |
| Wood | 2.4 | 0.046 |
| ABS plastic | 2.5–4.0 | 0.05–0.11 |
| Plaster / drywall | 2.7 | 0.059 |
| Polycarbonate | 2.75 | 0.06 |
| Concrete | 4.0 | 0.11 |
| Phone glass | 6.9 | 0.20 |
| Human skin | 8 | 0.22 |
| Water | 11.1 | 0.28 |
| Metal | (conductor) | 1.00 |

**How to use it — verify two rows.** Textile $\varepsilon_r = 2$: $\sqrt2 = 1.414$, $\gamma = [(1-1.414)/(1+1.414)]^2 = (0.414/2.414)^2 = 0.1715^2 = 0.0294$ ✓. Concrete $\varepsilon_r = 4$: $\sqrt4 = 2$, $\gamma = [(1-2)/(1+2)]^2 = (1/3)^2 = 0.111$ ✓.

**Reading the table:** every air→material boundary costs a few percent of power; the *material itself* then absorbs according to $\varepsilon''$ (not shown). Clothing, plaster and plastic are nearly transparent; skin and water are the strong reflectors; metal is total.

### 7.6 Why radar sees through paint and clothing but not through metal

**(a) Through clothing:** a shirt is $\varepsilon_r\approx2$ with tiny $\tan\delta$ — 2.9 % reflection at the fabric face, negligible absorption over 1 mm of cloth. The wave continues to the skin, which reflects 22–48 %. Net: clothing is an anti-reflection-coating-sized nuisance, not a barrier. (Airport mmWave body scanners exploit exactly this: they image the skin and any concealed object with different $\varepsilon$.)

**(b) Through wall paint / plaster / drywall:** $\varepsilon_r\approx2.7$, low loss. Two interfaces (air→paint, paint→air inside) cost ~12 % total power; a 12 mm plasterboard sheet at 24 GHz adds well under 1 dB of absorption. This is why mmWave presence sensors work through enclosures ([TI, "Leveraging the 60-GHz RF band"](https://www.ti.com/lit/wp/spry328/spry328.pdf): "detect people and objects through a variety of materials such as glass and drywall").

**(c) Not through metal:** for $\omega\ll\omega_p$ (section 2.5) $\varepsilon_r<0$, so $k$ is imaginary and the field decays over $\delta = 0.266$ µm at 60 GHz (section 7.3). Reflection is $R = 1-4Z_1/|Z_2|\to1$ (essentially 100 %), and what little enters dies within a quarter micron. A metal foil 1 µm thick is already a 99.99 % mirror at 60 GHz. **There is no "seeing through metal" at these frequencies** — the only routes are diffraction around the object (section 6.2) or a much lower frequency (below ~100 MHz for thin steel).

**(d) The trade-off, stated once:** lower frequency penetrates obstacles better but diffracts more, resolves worse, and needs bigger antennas; higher frequency (60 GHz) reflects more from surfaces, penetrates less, but gives $\lambda/2 \approx 2.5$ mm angular resolution and 2.5× the phase sensitivity to chest motion (section 4.1). This is the central design axis between LD2450 (24 GHz, longer range, better penetration) and LD6002-class (60 GHz, shorter range, finer resolution).

---

### 7.7 Penetration depth in a lossy dielectric (not the same as skin depth)

For a *dielectric* (not a good conductor) the decay comes from $\varepsilon''$, and the field attenuation constant at normal incidence into a lossy half-space is

$$\alpha = \frac{\omega}{c}\,\text{Im}\!\left(\sqrt{\hat\varepsilon_r}\right), \qquad \delta_{\text{pen}} = \frac{1}{\alpha} \quad\text{(field 1/e depth)}$$

- $\alpha$ — amplitude attenuation constant, Np/m; $\delta_{\text{pen}}$ — penetration depth, m
- $\hat\varepsilon_r = \varepsilon'-\mathrm{i}\varepsilon''$ — complex relative permittivity (section 7.1); $\omega$ — rad/s

Note the two conventions to keep straight: in a **conductor** the same mathematics gives $\delta = \sqrt{2\rho/\omega\mu}$ (section 7.3) because loss is *conduction* ($\sigma$ dominates); in a **dielectric** loss is $\varepsilon''$ (dipolar relaxation). And $1/\alpha$ is the *field* 1/e depth; the *intensity* falls as $e^{-2\alpha z}$, so the power 1/e depth is $\delta_{\text{pen}}/2$. Vendor datasheets mix these freely — always check which one a "penetration depth" number uses.

**How to use it — 60 GHz into skin:** with $\hat\varepsilon_r \approx 12-\mathrm{i}21$ from section 7.4, take the principal square root (polar form, then Cartesian):

$$|\hat\varepsilon_r| = \sqrt{12^2+21^2} = 24.2,\quad \arg = \arctan(-21/12) = -60.3^\circ \;\Rightarrow\; \sqrt{\hat\varepsilon_r} = 4.92\,e^{-30.1^\circ} = 4.26 - \mathrm{i}2.47$$

$$\alpha = \frac{(3.770\times10^{11})}{(2.998\times10^{8})}(2.47) = 1258\times2.47 = 3107\ \text{Np/m}$$

$$\delta_{\text{pen}} = \frac{1}{3107} = 3.2\times10^{-4}\ \text{m} = \mathbf{0.32\ mm\ (field)},\quad \text{power 1/e depth} = 0.16\ \text{mm}.$$

Published dosimetry for skin at 60 GHz gives **0.5–1 mm** penetration ([Adekola et al.](https://doi.org/10.1590/2179-10742026v25i1297205)) — same order, with the difference explained by the shallower $\varepsilon''$ of the cornified outer layer versus bulk water (section 7.4 note 3). **The operational consequence:** 60 GHz radar interacts only with the skin surface and its motion; 24 GHz penetrates several millimetres. Neither reaches the lungs or blood directly — vital signs are read from the *mechanical displacement* of the reflecting surface (section 4.1), not from absorbed energy.

---

## 8. Thermal physics of sensing

### 8.1 Blackbody radiation, Planck's law, Wien, Stefan–Boltzmann

A blackbody is a perfect absorber/emitter. **Planck's law** (spectral radiance per unit frequency):

$$B_\nu(\nu, T) = \frac{2h\nu^3}{c^2}\frac{1}{e^{h\nu/kT}-1} \quad [\text{W}\,\text{m}^{-2}\text{Hz}^{-1}\text{sr}^{-1}]$$

- $B_\nu$ — spectral radiance, W per m² per Hz per steradian
- $\nu$ — frequency, Hz; $T$ — absolute temperature, K; $h$ — J·s; $k$ — J/K; $c$ — m/s

([OpenStax University Physics Vol. 3 section 6.1](https://openstax.org/books/university-physics-volume-3/pages/6-1-blackbody-radiation); [Wikipedia: Planck's law](https://en.wikipedia.org/wiki/Planck%27s_law))

**Two limits you must know by heart:**

- **Rayleigh–Jeans (classical)**: $hf \ll kT$ → $e^{hf/kT}-1 \approx hf/kT$, so $B_\nu \approx \dfrac{2\nu^2 kT}{c^2}$ — linear in $T$, independent of $h$. Valid for all radar frequencies at room temperature.
- **Wien**: $hf \gg kT$ → $B_\nu \approx \dfrac{2h\nu^3}{c^2}e^{-hf/kT}$.

**Wien displacement law** (peak of the spectrum vs temperature):

$$\lambda_{\max} T = 2.8978\times10^{-3}\ \text{m·K}$$

**Stefan–Boltzmann law** (total emitted power per unit area):

$$\langle S\rangle = \sigma_{\text{SB}} T^4, \qquad \sigma_{\text{SB}} = \frac{2\pi^5k^4}{15c^2h^3} = 5.670374\times10^{-8}\ \text{W}\,\text{m}^{-2}\text{K}^{-4}$$

**How to use them:**

1. *Peak of human thermal emission:* $\lambda_{\max} = 2.8978\times10^{-3}/310 = 9.35\ \mu$m (mid/far IR) — the design band of thermal cameras, and utterly unrelated to 24 GHz radar.
2. *Rayleigh–Jeans check at 24 GHz:* $hf/kT$ at 300 K $=1.590\times10^{-23}/(1.381\times10^{-23}\times300) = 3.84\times10^{-3}\ll1$ ✓, so $B_\nu \approx 2(2.4\times10^{10})^2(4.14\times10^{-21})/(8.99\times10^{16}) = 5.3\times10^{-17}$ W m⁻² Hz⁻¹ sr⁻¹.
3. *Net radiative loss of a person:* skin $T_s = 310$ K, room $T_a = 293$ K, area $A = 1.7$ m², emissivity $\epsilon\approx0.98$:
   $$\sigma_{\text{SB}}T_s^4 = 5.670\times10^{-8}(310)^4 = 524\ \text{W/m}^2,\quad \sigma_{\text{SB}}T_a^4 = 466\ \text{W/m}^2$$
   $$P_{\text{net}} = \epsilon A(524-466) = 0.98\times1.7\times58 = 97\ \text{W}.$$
   Gross emission is huge, but the room radiates back almost as much — the net ~100 W matches the textbook human heat balance.

**Why this section is in a radar document:** the same $kT$ that drives radiative heat balance *is* the receiver noise floor (section 8.2). Thermal physics and radar range are the same subject.

### 8.2 Johnson–Nyquist noise: the $kTB$ derivation sketch

**Statement (one-sided, available power):**

$$\boxed{P_n = kTB} \qquad \Longleftrightarrow \qquad \overline{v_n^2} = 4kTRB$$

- $P_n$ — available noise power from a resistor into a matched load, W
- $k = 1.380649\times10^{-23}$ J/K — Boltzmann constant (exact)
- $T$ — absolute temperature of the resistor, K
- $B$ — measurement bandwidth, Hz
- $\overline{v_n^2}$ — mean-square noise voltage (open circuit), V²; $R$ — resistance, Ω

**Derivation sketch (Nyquist 1928):** chop a lossless transmission line of length $L$ into thermal equilibrium with a resistor. The line supports standing modes spaced $\Delta f = c/(2L)$ apart; in bandwidth $B$ there are $2LB/c$ modes; classical equipartition gives each mode $kT$ of energy; the power delivered to a matched termination is energy × (escape rate) and works out to $kTB$, independent of $L$, $R$ and $c$. Equivalently, for the voltage form: $\overline{v_n^2}=4kTRB$ follows from the fluctuation–dissipation theorem, and a matched load absorbs half the open-circuit voltage, so

$$P_n = \frac{\overline{v_n^2}}{4R} = \frac{4kTRB}{4R} = kTB.$$

([Wikipedia: Johnson–Nyquist noise](https://en.wikipedia.org/wiki/Johnson%E2%80%93Nyquist_noise); [Conyso verified table](https://conyso.com/johnson-nyquist-thermal-noise.html); [W1GHZ noise notes](http://www.w1ghz.org/QEX/Noise_Measurement_and_Generation.pdf); [Mahafza radar appendix](https://dsp-book.narod.ru/RSAD/C1828_PDF_AppA.pdf))

**Meaning:** every resistor at $T>0$ generates white noise because its charge carriers jiggle randomly. It is *unavoidable* — it is thermodynamics, not a defect. The reference temperature $T_0 = 290$ K (17 °C) was chosen so that $kT_0 \approx 4.00\times10^{-21}$ J and the noise density comes out to a round $-174$ dBm/Hz.

**How to use it — the required worked example, $B = 1$ MHz, $T = 290$ K:**

$$kTB = (1.380649\times10^{-23})(290)(10^{6}) = 4.004\times10^{-15}\ \text{W}$$

$$P_n[\text{dBm}] = 10\log_{10}\!\big(4.004\times10^{-15}\times10^{3}\big) = 10\log_{10}(4.004\times10^{-12}) = \mathbf{-113.98\ dBm}$$

Spectral density: $kT_0 = 4.004\times10^{-21}$ W/Hz $= -173.99$ dBm/Hz ≈ **−174 dBm/Hz**.

Noise voltage across 50 Ω: $v_n = \sqrt{4kTRB} = \sqrt{4(4.004\times10^{-15})(50)} = \sqrt{8.01\times10^{-13}} = 8.95\times10^{-7}$ V $= \mathbf{0.895\ \mu V_{rms}}$ (matches published tables to 4 digits).

**Rule of thumb:** noise floor in dBm $= -174 + 10\log_{10}B[\text{Hz}] + \text{NF}$. For $B = 1$ MHz: $-174 + 60 = -114$ dBm, + noise figure.

### 8.3 Noise temperature

Every noise source in a receiver can be referred back to an equivalent input temperature:

$$P_n = kT_s B, \qquad T_e = (F-1)T_0$$

- $T_s$ — system noise temperature, K (antenna temperature + receiver equivalent)
- $T_e$ — receiver noise temperature, K; $F$ — noise factor (linear, $F\ge1$); $T_0 = 290$ K
- Noise figure $\text{NF} = 10\log_{10}F$ dB

**Meaning:** "how much hotter would the input have to be to produce the noise this amplifier adds?" A perfect amplifier has $F=1$, $T_e=0$ K; a decent LNA has NF ≈ 1.5 dB → $F = 1.41$ → $T_e = (1.41-1)(290) = 119$ K.

**How to use it:** an LNA with NF = 3 dB ($F = 2.00$) followed by a mixer with NF = 8 dB ($F = 6.31$) and mixer gain $G_2$ — Friis cascade:

$$F_{\text{total}} = F_1 + \frac{F_2-1}{G_1}$$

With $G_1 = 20$ dB (100): $F_{\text{total}} = 2.00 + 5.31/100 = 2.053$ → NF = 3.12 dB, $T_e = 305$ K. **The first stage dominates** — the classic reason the LNA goes right after the antenna.

### 8.4 Why SNR limits radar range: the radar equation

$$\text{SNR} = \frac{P_r}{kT_s B\,F} = \frac{P_t G_t G_r \lambda^2 \sigma}{(4\pi)^3 R^4 L} \cdot \frac{1}{kT_s B F}$$

- $P_t$ — transmit power, W; $G_t, G_r$ — antenna gains (linear, dimensionless); $\lambda$ — m
- $\sigma$ — target radar cross-section, m²; $R$ — range, m; $L$ — miscellaneous system losses (linear)
- $P_r$ — received power, W; $kT_sBF$ — noise power, W (section 8.2/section 8.3)

([Mahafza, radar textbook appendix](https://dsp-book.narod.ru/RSAD/C1828_PDF_AppA.pdf))

**Meaning:** $P_r \propto 1/R^4$ because of two inverse-square legs (section 6.5) while noise is fixed at $kTB$. Therefore **range is not set by power alone but by SNR** — and the $R^{-4}$ exponent means doubling range costs 12 dB of SNR, not 6.

**How to use it — a plausible 24 GHz presence sensor:** $P_t = 10$ mW, $G_t = G_r = 10$ dBi (×10 linear), $\lambda = 0.01249$ m, $\sigma = 1$ m² (human torso), $R = 3$ m, $B = 1$ MHz, $T_s = 290$ K, $F = 1$ (ideal), $L = 1$.

$$P_r = \frac{(10^{-2})(10)(10)(0.01249)^2(1)}{(4\pi)^3(3)^4} = \frac{(1)(1.560\times10^{-4})}{1984.4\times81} = \frac{1.560\times10^{-4}}{1.607\times10^{5}} = 9.71\times10^{-10}\ \text{W} = -60.1\ \text{dBm}$$

$$N = kTB = 4.004\times10^{-15}\ \text{W} = -114.0\ \text{dBm} \;\Rightarrow\; \text{SNR} = -60.1 - (-114.0) = \mathbf{53.9\ dB}.$$

Comfortable. Now hold everything fixed and solve for the SNR-limited maximum range at SNR = 10 dB (a typical detection threshold): $R_{\max} = R\cdot[(53.9-10)/1]^{1/4}$ in dB terms → $R_{\max} = 3\times10^{43.9/40} = 3\times10^{1.098} = 3\times12.5 = 37.6$ m. **The entire system performance collapses onto one ratio, $P_r/N$** — which is why every radar spec sheet leads with SNR, and why section 8.2's $kTB$ is the fundamental limit.

### 8.5 The Boltzmann constant at the atomic level

$$k_B = 1.380649\times10^{-23}\ \text{J/K (exact)}$$

- $k_B$ converts *temperature* (a statistical property of many particles) into *energy per degree of freedom* (a mechanical quantity)

Equipartition: each quadratic degree of freedom of a classical system carries $\tfrac12 kT$ on average. In a resistor at temperature $T$:

$$\langle E\rangle_{\text{mode}} = kT, \qquad \frac{1}{2}kT \text{ kinetic} + \frac{1}{2}kT \text{ potential}$$

**How to use it:** at $T = 290$ K,

$$kT = (1.380649\times10^{-23})(290) = 4.004\times10^{-21}\ \text{J} = \frac{4.004\times10^{-21}}{1.602\times10^{-19}} = 0.0250\ \text{eV} = 25.0\ \text{meV}.$$

Compare with:
- a 24 GHz photon: $99.3\ \mu$eV → $hf/kT = 3.97\times10^{-3}$ (section 1.3)
- a 60 GHz photon: $248\ \mu$eV → $hf/kT = 9.9\times10^{-3}$
- a chemical bond: ~1–4 eV

So at radar frequencies **thermal energy beats photon energy by a factor of ~250**, which is simultaneously (a) why the Rayleigh–Jeans classical field description is valid, (b) why thermal noise — not quantum noise — sets the receiver floor, and (c) why $kTB$, not $hfB$, is the number to put in a link budget.

---

## 9. Quantum limits that survive into signal processing

### 9.1 Time–bandwidth product (Heisenberg in the DSP lab)

The Fourier uncertainty principle: a signal cannot be simultaneously narrow in time and narrow in frequency. With duration and bandwidth defined as normalized second moments of $|x(t)|^2$ and $|X(f)|^2$:

$$\boxed{\ \Delta t\,\Delta f \ge \frac{1}{4\pi}\ }$$

- $\Delta t$ — effective time duration, s
- $\Delta f$ — effective spectral bandwidth, Hz
- Equality holds **only** for a Gaussian pulse/window

([DSPRelated: Spectral Audio Signal Processing, Uncertainty Principle](https://www.dsprelated.com/freebooks/sasp/Uncertainty_Principle.html); the same bound appears as $\Delta t\,\Delta f\ge 1/(4\pi)$ in [arXiv:2101.06707](https://ar5iv.labs.arxiv.org/html/2101.06707))

**Practical form (Gaussian pulse, FWHM of *intensity*):** $\Delta t\,\Delta f = \dfrac{2\ln 2}{\pi} = 0.441$.

**Meaning for radar:** range resolution comes from bandwidth, Doppler resolution from observation time, and you cannot have both arbitrarily. A short pulse has a wide spectrum; a long pulse has a narrow one. **Pulse compression** breaks the naive trade-off by *chirping* a long pulse so that $T B \gg 1$ and the matched filter compresses it back to $\tau \approx 1/B$ with SNR gain $= TB$ ([Wikipedia: chirp compression](https://en.wikipedia.org/wiki/Chirp_compression); [Mahafza Ch. 7](https://dsp-book.narod.ru/RSAD/C1828_PDF_C07.pdf)):

$$\Delta R = \frac{c}{2B}, \qquad \text{compression gain} = T\cdot B$$

- $\Delta R$ — range resolution, m; $B$ — swept/measured bandwidth, Hz; $T$ — pulse duration, s

**How to use it:**

| Bandwidth $B$ | Range resolution $\Delta R = c/(2B)$ |
|---|---|
| 1 MHz (LD6002-style narrowband phase measurement) | 150 m |
| 100 MHz | 1.5 m |
| 1 GHz | 0.15 m = 15 cm |
| 4 GHz | 0.037 m = 3.75 cm |

And a chirp: $T = 100\ \mu$s, $B = 1$ GHz → $TB = 10^5$ → compressed pulse $\tau \approx 1/B = 1$ ns, peak-voltage gain $\sqrt{TB} \approx 316$ (50 dB in power terms, before weighting losses). The same $TB$ product appears as the matched-filter SNR improvement — Heisenberg's inequality wearing an engineering hat.

**Vital-signs corollary:** to measure a 1 Hz breathing modulation you must integrate ≥ ~1 s of phase history ($\Delta t \gtrsim 1$ s), which by the uncertainty principle limits your frequency resolution to ≲1 Hz — exactly why the LD6002 reports heart rate only after several seconds of stable data and why the app's 60 s rolling window exists (AGENTS.md section 2: "breath needs 30–60 s of stillness").

### 9.2 Shot noise

Thermal noise comes from *equilibrium* agitation; shot noise comes from the *discreteness of charge* in a directed current. Poisson statistics of independent carriers crossing a barrier give the Schottky (1918) result:

$$S_I(f) = 2q\bar{I} \quad [\text{A}^2/\text{Hz}], \qquad i_{n,\text{rms}} = \sqrt{2q\bar{I}B}$$

- $S_I$ — one-sided current noise spectral density, A²/Hz
- $q = 1.602176634\times10^{-19}$ C — carrier charge (exact)
- $\bar I$ — average DC current, A; $B$ — bandwidth, Hz

([UC Davis shot-noise notes](https://123.physics.ucdavis.edu/shot_files/ShotNoise.pdf); [Schoelkopf, quantum noise lecture](https://boulderschool.yale.edu/sites/default/files/files/Schoelkopf_Extra_Shot_Noise_Lecture.pdf); [arXiv:cond-mat/0605025](https://arxiv.org/html/cond-mat/0605025))

**Meaning:** current is not a smooth fluid — it is a stream of bullets. If $\bar I$ is large the bullets average out; if it is small, the granularity shows. Shot noise is *white* (flat in $f$ up to $1/\tau_{\text{transit}}$, ~100 GHz for a diode) and *temperature independent* — unlike thermal noise. It sets the floor for any detector that counts discrete carriers (photodiodes, mixer diodes, the ADC's own sampling of a signal).

**How to use it:** a detector biased at $\bar I = 1\ \mu$A with $B = 1$ MHz:

$$i_n = \sqrt{2(1.602\times10^{-19})(10^{-6})(10^{6})} = \sqrt{3.20\times10^{-19}} = 5.66\times10^{-10}\ \text{A} = 0.566\ \text{nA}_{rms}$$

Compare with thermal noise current in the same 50 Ω, 290 K, 1 MHz (section 8.2): $i_{\text{th}} = v_n/R = 0.895\ \mu\text{V}/50\ \Omega = 17.9$ nA — **30× larger** than shot noise at 1 µA. So for ordinary radar receivers at realistic bias currents, thermal noise dominates; shot noise only takes over when the signal-induced photocurrent becomes large or the temperature is cryogenic.

Also relevant: **flicker ($1/f$) noise** dominates below ~10 kHz in CMOS ([arXiv:cond-mat/0605025](https://arxiv.org/html/cond-mat/0605025)) — the reason FMCW radars demodulate to a *beat frequency* above the $1/f$ corner rather than measuring DC.

### 9.3 The quantum noise floor: zero-point energy

Every electromagnetic mode of frequency $f$ has a ground-state energy

$$E_0 = \frac{1}{2}hf \quad \text{per mode (zero-point energy)}$$

- $E_0$ — J; $h$ — J·s; $f$ — Hz; "mode" = one standing-wave/field configuration (one polarization × one spatial pattern × one frequency bin)

**How to use it:** at 24 GHz, $E_0 = \tfrac12(1.590\times10^{-23}) = 7.95\times10^{-24}$ J $= 49.6\ \mu$eV. This is the energy that remains in a mode even at $T=0$ — the reason a perfectly cooled amplifier still has noise.

**Quantum-limited noise power per Hz:**

$$N_q = hf \quad [\text{W/Hz}]$$

**How to use it — compare quantum vs thermal at radar frequencies:**

| | 24 GHz | 60 GHz |
|---|---|---|
| $hf$ (quantum floor) | $1.590\times10^{-23}$ W/Hz $= -198.0$ dBm/Hz | $3.976\times10^{-23}$ W/Hz $= -194.0$ dBm/Hz |
| $kT_0$ (thermal floor, 290 K) | $4.004\times10^{-21}$ W/Hz $= -174.0$ dBm/Hz | same |
| Excess of thermal over quantum | **24.0 dB** | **20.0 dB** |

So even an *ideal* quantum-limited receiver would be 20–24 dB quieter than any room-temperature receiver — and real receivers are worse than room temperature by their noise figure. **Thermal noise, not quantum noise, is the binding constraint at 24–60 GHz** (consistent with section 8.5: $kT \gg hf$).

**Where the quantum limit does bite — photon counting.** For a coherent signal of power $P$ detected over bandwidth $B$, the number of photons per resolution cell is

$$N_{\text{cell}} = \frac{P}{hfB}$$

and a quantum-limited (shot-noise-limited) coherent receiver achieves $\text{SNR} \le N_{\text{cell}}$. **How to use it:** $P = 1$ nW at 24 GHz, $B = 1$ MHz:

$$N_{\text{cell}} = \frac{10^{-9}}{(1.590\times10^{-23})(10^{6})} = 6.29\times10^{7} \;\Rightarrow\; \text{SNR}_{\max} = 78.0\ \text{dB}.$$

The corresponding *thermal* SNR would be $P/kTB = 10^{-9}/4.004\times10^{-15} = 2.50\times10^{5} = 54.0$ dB. Thermal is 24 dB worse — again the 24 dB gap of the table above. Quantum limits matter for optical/radar *hybrids*, single-photon LIDAR and quantum illumination; not for an LD6002.

---

## 10. Wave–particle duality: photon counting vs the classical field

### 10.1 Photon flux — the number that decides which description to use

$$N_\gamma = \frac{P}{E_{\text{photon}}} = \frac{P}{hf} \quad [\text{photons/s}]$$

- $N_\gamma$ — photon rate, s⁻¹; $P$ — average optical/RF power, W; $E_{\text{photon}} = hf$ — J

([Photon flux calculator with worked examples](https://cdfoley.com/tools/photon-flux/); [Photonica photon-energy glossary](https://www.photonica.io/glossary/photon-energy); [COSSETI photon-count table](http://www.coseti.org/9202-003.htm))

**The required worked example — 1 mW at 24 GHz:**

$$E_{\text{photon}} = hf = (6.62607015\times10^{-34})(2.40\times10^{10}) = 1.590\times10^{-23}\ \text{J}$$

$$\boxed{N_\gamma = \frac{1.0\times10^{-3}}{1.590\times10^{-23}} = 6.29\times10^{19}\ \text{photons/s}}$$

Companion values:

| Power / frequency | Photon energy | Photons per second |
|---|---|---|
| 1 mW @ 24.0 GHz | $1.590\times10^{-23}$ J = 99.3 µeV | $6.29\times10^{19}$ |
| 1 mW @ 60.0 GHz | $3.976\times10^{-23}$ J = 248 µeV | $2.52\times10^{19}$ |
| 1 mW @ 532 nm (green) | $3.734\times10^{-19}$ J = 2.33 eV | $2.68\times10^{15}$ |
| 1 µW @ 24 GHz | $1.590\times10^{-23}$ J | $6.29\times10^{16}$ |

A milliwatt at 24 GHz carries **23 000× more photons** than a milliwatt of green light — because the photons are 16 000× cheaper in energy.

### 10.2 Why the classical field description is not just adequate but exact

Put the numbers together:

1. **Photons per coherence time:** with $B = 1$ MHz, $\tau_c \approx 1/B = 1\ \mu$s, so 1 mW at 24 GHz contains
   $$N = (6.29\times10^{19})(10^{-6}) = 6.29\times10^{13}\ \text{photons per coherence cell}.$$
   The relative shot-to-signal fluctuation of a coherent state is
   $$\frac{\sqrt{N}}{N} = \frac{1}{\sqrt{N}} = \frac{1}{8.0\times10^{6}} = 1.2\times10^{-7} = -138\ \text{dB}.$$
   Quantum granularity sits 138 dB below the signal — under any conceivable radar dynamic range.

2. **Photon energy vs thermal energy:** $hf/kT = 3.97\times10^{-3}$ at 24 GHz (section 8.5). Planck's law is then indistinguishable from the classical Rayleigh–Jeans law, and stimulated emission dominates ($\bar n \approx 252$, section 2.2): the field *is* the correct dynamical variable.

3. **Source size:** section 2.3 showed $8.7\times10^{21}$ electrons oscillating in phase to make 1 mW at 60 GHz. A classical current distribution $\vec J(\vec r,t)$ with $\sim10^{21}$ emitters, phase-locked over centimetres, has a well-defined classical field whose quantum state is a coherent state $|\alpha\rangle$ with $\langle \hat n\rangle = |\alpha|^2 = N \gg 1$ and $\Delta n = \sqrt N$.

**When the classical picture fails (for completeness):**

| Regime | Photon number | Correct description |
|---|---|---|
| Radar at 24/60 GHz, mW–W, room temp | $10^{13}$–$10^{21}$ per coherence cell | **classical Maxwell** |
| Single-photon LIDAR / QKD receiver | $10^{-2}$–$10^{0}$ | photon counting, Poisson statistics |
| Thermal imaging at 94 GHz, cooled | $\bar n \approx kT/hf \sim 1$ | quantum/semi-classical statistics |
| Laboratory cavity, $T\to0$ | $\bar n \to 0$, energy $\to \tfrac12 hf$ | zero-point field (section 9.3) |

**The exam answer, in one paragraph:** *an EM wave is produced at the atomic level by accelerating charges — in an oscillator, by bunching electrons (klystron), by negative-resistance oscillation in a Gunn diode, or by a resonant LC tank with an active device — and each accelerating charge radiates according to the Larmor formula; the quantization of that radiated field gives photons of energy $E=hf$, but because a radar oscillator locks $\sim10^{21}$ electrons into phase, the resulting state contains $\sim10^{19}$ photons per milliwatt per second (or $\sim10^{13}$ per coherence time), so its fluctuations are $\sim10^{-7}$ relative and the classical Maxwell description is exact for all practical purposes. Quantum mechanics survives only in the noise floors: $kTB$ from equipartition, $2qI$ from charge discreteness, $\tfrac12 hf$ zero-point energy — and at 24–60 GHz even those are 20–24 dB below the thermal floor, so classical thermal noise sets the radar's range.*

---

## Appendix A — Constants (CODATA 2018 / SI 2019)

| Constant | Symbol | Value | Unit |
|---|---|---|---|
| Speed of light (exact) | $c$ | $2.99792458\times10^{8}$ | m/s |
| Planck constant (exact) | $h$ | $6.62607015\times10^{-34}$ | J·s |
| Reduced Planck constant | $\hbar$ | $1.054571817\times10^{-34}$ | J·s |
| Boltzmann constant (exact) | $k$ | $1.380649\times10^{-23}$ | J/K |
| Elementary charge (exact) | $e$ | $1.602176634\times10^{-19}$ | C |
| Electron mass | $m_e$ | $9.1093837015\times10^{-31}$ | kg |
| Vacuum permittivity | $\varepsilon_0$ | $8.8541878128\times10^{-12}$ | F/m |
| Vacuum permeability | $\mu_0$ | $1.25663706127\times10^{-6}$ | H/m |
| Free-space impedance | $Z_0=\sqrt{\mu_0/\varepsilon_0}$ | $376.7303$ | Ω |
| Stefan–Boltzmann constant | $\sigma_{\text{SB}}$ | $5.670374419\times10^{-8}$ | W m⁻² K⁻⁴ |
| Wien displacement constant | $b$ | $2.897771955\times10^{-3}$ | m·K |
| Electronvolt | eV | $1.602176634\times10^{-19}$ | J |
| Standard noise temperature | $T_0$ | 290 | K |
| Noise density at $T_0$ | $kT_0$ | $4.004\times10^{-21}$ (−174.0 dBm/Hz) | W/Hz |

## Appendix B — Exam-question drill sheet

**Q1. Explain how an EM wave is produced at the atomic level.**
A charge at rest has a static field; a charge *accelerating* radiates (Larmor, $P = q^2a^2/6\pi\varepsilon_0c^3$). In an atom, an electron dropping between quantized levels $E_i\to E_f$ emits a photon of exactly $hf = E_i-E_f$ (section 2.1–2.2). In an oscillator, the mechanism is *not* a single atomic transition: a Gunn diode's negative resistance, a klystron's electron bunching, or a CMOS LC tank drives a macroscopic current that accelerates charges coherently; the radiated classical field corresponds to a coherent state with $N = P/hf$ photons (section 2.3). Answer both halves — quantized atomic emission *and* classical oscillator radiation — and connect them with $E=hf$ and $N\gg1$.

**Q2. Derive the wave speed from Maxwell.**
Take $\nabla\times\vec E = -\mu\partial_t\vec H$ and $\nabla\times\vec H = \varepsilon\partial_t\vec E$ in a source-free homogeneous medium; curl the first, substitute the second, use $\nabla\cdot\vec E=0$ and $\nabla\times(\nabla\times\vec E)=\nabla(\nabla\cdot\vec E)-\nabla^2\vec E$ to get $\nabla^2\vec E = \mu\varepsilon\,\partial_t^2\vec E$; compare with $\nabla^2\psi = v^{-2}\partial_t^2\psi$ → $v = 1/\sqrt{\mu\varepsilon}$; in vacuum $c = 1/\sqrt{\mu_0\varepsilon_0} = 2.998\times10^8$ m/s (section 3.3–3.4).

**Q3. Why does 24 GHz attenuate more than 3 GHz in rain?**
Size parameter $x = 2\pi r/\lambda$: 0.063 at 3 GHz (Rayleigh, $\sigma\propto f^4$) vs 0.50 at 24 GHz (Mie transition) for a 1 mm drop → cross-section ratio ≈ 4096 (section 6.3). Engineering form: ITU-R P.838-3 $\gamma = kR^\alpha$ gives 3.68 dB/km vs 0.0073 dB/km at 25 mm/h — a factor of ~500.

**Q4. Why does the human body reflect mmWave?**
Water's Debye relaxation ($\varepsilon_s=78.4$, $\tau=8.27$ ps, $f_R=19.3$ GHz) puts $\hat\varepsilon \approx 34-\mathrm{i}36$ at 24 GHz and $\approx12-\mathrm{i}21$ at 60 GHz — large and lossy → strong impedance mismatch with air ($R\approx22$–48 %) and sub-millimetre penetration (section 7.4).

**Q5. Why can radar see through clothing but not metal?**
Clothing/plaster have $\varepsilon_r\approx2$–3 with tiny loss → a few percent reflection and negligible absorption (section 7.5 table). Metal has $\omega_p\sim10^{15}$ Hz $\gg\omega$ → $\varepsilon_r<0$, evanescent field, skin depth 0.266 µm at 60 GHz → >99.99 % reflection (section 7.3, section 7.6).

**Q6. Where does the $-174$ dBm/Hz number come from?**
$kT_0 = (1.380649\times10^{-23})(290) = 4.004\times10^{-21}$ W/Hz; $10\log_{10}(4.004\times10^{-18}\text{ mW}) = -174.0$ dBm/Hz (section 8.2). For $B = 1$ MHz: $-114$ dBm.

**Q7. Why is classical EM valid for radar?**
$N = P/hf = 6.29\times10^{19}$ photons/s per mW at 24 GHz; $1/\sqrt{N_{\text{coh}}} \sim10^{-7}$; $hf/kT = 4\times10^{-3}\ll1$ → Rayleigh–Jeans regime and stimulated-emission-dominated field (section 1.3, section 10).

**Q8. What sets radar range?**
SNR: $P_r \propto \sigma G^2\lambda^2/R^4$ vs fixed noise $kTB F$ → $R_{\max}\propto (P_t\sigma)^{1/4}$; each doubling of range costs 12 dB (section 8.4).

**Q9. State and use the time–bandwidth product.**
$\Delta t\,\Delta f\ge1/4\pi$ (Gaussian equality 0.441 FWHM); range resolution $\Delta R = c/2B$ (1 GHz → 15 cm); pulse compression $TB\gg1$ gives SNR gain $TB$ (section 9.1).

**Q10. Compare skin depth in copper at 50 Hz and 60 GHz.**
$\delta = \sqrt{2\rho/\omega\mu}$ → 9.23 mm at 50 Hz, 0.266 µm at 60 GHz; a 1 µm film gives 32.7 dB absorption at 60 GHz (section 7.3).

## Appendix C — Formula index (name only)

1. Photon energy $E = hf = hc/\lambda$
2. Bohr energy levels $E_n = -13.6\ \text{eV}/n^2$
3. Bohr quantization of angular momentum $mvr = n\hbar$
4. Photon transition energy $|\Delta E| = hf$
5. Mean photon number / stimulated-to-spontaneous ratio $\bar n = 1/(e^{hf/kT}-1)$
6. LC tank resonance $f_0 = 1/(2\pi\sqrt{LC})$
7. Larmor radiated power $P = q^2a^2/(6\pi\varepsilon_0c^3)$
8. Lorentz-oscillator equation of motion
9. Lorentz complex polarizability $\hat\alpha(\omega)$
10. Lorentz relative permittivity $\varepsilon_r(\omega)$
11. Plasma frequency $\omega_p = \sqrt{N_fe^2/(m_e\varepsilon_0)}$
12. Maxwell's equations (differential form)
13. Maxwell's equations (integral form)
14. Electromagnetic wave equation $\nabla^2\vec E = \mu\varepsilon\,\partial_t^2\vec E$
15. Dispersion relation $k^2 = \mu\varepsilon\omega^2$
16. Speed of light $c = 1/\sqrt{\mu_0\varepsilon_0}$
17. Free-space impedance $Z_0 = \sqrt{\mu_0/\varepsilon_0}$
18. Plane-wave field relation $B = E/c$, $H = E/Z_0$
19. Electromagnetic energy density $w = \tfrac12\varepsilon_0E^2 + B^2/2\mu_0$
20. Poynting vector $\vec S = \vec E\times\vec H$ and $\langle S\rangle = E_0^2/2Z_0$
21. Poynting theorem $-\partial_t w = \nabla\cdot\vec S + \vec J\cdot\vec E$
22. Wavelength–frequency relation $c = \lambda f$, $\omega = 2\pi f$, $k = 2\pi/\lambda$
23. Round-trip vital-sign phase shift $\Delta\varphi = 4\pi\Delta R/\lambda$
24. Phase and group velocities $v_p = \omega/k$, $v_g = d\omega/dk$
25. Group velocity in a dispersive medium $v_g = c/(n+\omega\,dn/d\omega)$
26. Jones vector / polarization states
27. Polarization mismatch loss $L = -20\log_{10}|\hat e_t\cdot\hat e_r|$
28. Wave-impedance reflection (transmission-line) coefficient $\Gamma = (Z_2-Z_1)/(Z_2+Z_1)$
29. Field transmission coefficient $t = 2Z_2/(Z_1+Z_2)$
30. Fresnel normal-incidence amplitude coefficients $r, t$
31. Normal-incidence reflectance/transmittance $R = |r|^2$, $T = 1-R$
32. Snell's law $n_1\sin\theta_i = n_2\sin\theta_t$
33. Fresnel oblique coefficients $r_s, r_p$
34. Brewster angle $\theta_B = \arctan(n_2/n_1)$
35. Critical angle / total internal reflection $\sin\theta_c = n_2/n_1$
36. Standing-wave maxima/minima $|E|_{\max,\min} = |E_0|(1\pm|\Gamma|)$
37. VSWR $= (1+|\Gamma|)/(1-|\Gamma|)$
38. Return loss $RL = -20\log_{10}|\Gamma|$
39. Mismatch loss $ML = -10\log_{10}(1-|\Gamma|^2)$
40. Equivalent-Earth-radius refraction $k_e = 4/3$
41. Fresnel zone radius $r_n = \sqrt{n\lambda d_1d_2/(d_1+d_2)}$
42. Fresnel–Kirchhoff knife-edge parameter $\nu$
43. Complex Fresnel integral $F(\nu)$ and knife-edge loss
44. Size parameter $x = 2\pi r/\lambda$
45. Rayleigh scattering cross-section $\sigma_s = \tfrac{8\pi}{3}k^4r^6|(m^2-1)/(m^2+2)|^2$
46. ITU-R rain power law $\gamma_R = kR^\alpha$
47. Decibel definitions (power $10\log_{10}$, field $20\log_{10}$)
48. Beer–Lambert law $I = I_0e^{-\beta L}$
49. Neper–dB conversion $1\ \text{Np} = 8.686$ dB
50. Inverse-square law $S = P/4\pi r^2$
51. Extinction $\sigma_{\text{ext}} = \sigma_{\text{sca}} + \sigma_{\text{abs}}$, $Q_{\text{ext}} = \sigma_{\text{ext}}/\pi r^2$
52. Complex permittivity and loss tangent $\tan\delta = \varepsilon''/\varepsilon'$
53. Skin depth $\delta = \sqrt{2\rho/\omega\mu}$
54. Surface resistance $R_s = 1/(\sigma\delta) = \sqrt{\pi f\mu/\sigma}$
55. Conductor absorption $A_{\text{dB}} = 8.686\,t/\delta$
56. Conductor-vs-dielectric criterion $\sigma/(\omega\varepsilon_0\varepsilon_r) \gg 1$ vs $\ll 1$
57. Debye relaxation permittivity $\hat\varepsilon = \varepsilon_\infty + (\varepsilon_s-\varepsilon_\infty)/(1+\mathrm{i}\omega\tau_D)$
58. Material reflectivity $\gamma = [(\sqrt{\varepsilon_1}-\sqrt{\varepsilon_2})/(\sqrt{\varepsilon_1}+\sqrt{\varepsilon_2})]^2$
59. Planck's law $B_\nu(\nu,T)$
60. Rayleigh–Jeans limit $B_\nu \approx 2\nu^2kT/c^2$
61. Wien approximation $B_\nu \approx (2h\nu^3/c^2)e^{-hf/kT}$
62. Wien displacement law $\lambda_{\max}T = 2.898\times10^{-3}$ m·K
63. Stefan–Boltzmann law $\langle S\rangle = \sigma_{\text{SB}}T^4$
64. Net grey-body radiative exchange $P = \epsilon\sigma_{\text{SB}}A(T_s^4-T_a^4)$
65. Johnson–Nyquist available power $P_n = kTB$
66. Johnson–Nyquist voltage $\overline{v_n^2} = 4kTRB$
67. Noise-density rule of thumb $-174 + 10\log_{10}B + \text{NF}$
68. Noise temperature $T_e = (F-1)T_0$
69. Friis cascade noise factor $F = F_1 + (F_2-1)/G_1$
70. Radar equation $\text{SNR} = P_tG_tG_r\lambda^2\sigma/[(4\pi)^3R^4LkT_sBF]$
71. Equipartition energy $kT$ per mode
72. Time–bandwidth product $\Delta t\,\Delta f \ge 1/4\pi$
73. Gaussian pulse time–bandwidth product $\Delta t\,\Delta f = 2\ln2/\pi = 0.441$
74. Radar range resolution $\Delta R = c/2B$
75. Chirp compression gain $= TB$, compressed width $\tau \approx 1/B$
76. Shot noise spectral density $S_I = 2q\bar I$
77. Shot-noise RMS current $i_n = \sqrt{2q\bar IB}$
78. Zero-point energy per mode $E_0 = \tfrac12 hf$
79. Quantum noise power per Hz $N_q = hf$
80. Photons per resolution cell $N_{\text{cell}} = P/(hfB)$
81. Photon flux $N_\gamma = P/hf$
82. Rayleigh roughness criterion $h_{\text{rms}} < \lambda/(8\cos\theta_i)$
83. Roughness damping factor $\rho_s = \exp[-8(\pi h_{\text{rms}}\cos\theta_i/\lambda)^2]$
84. Atmospheric gaseous attenuation $\gamma = \gamma_O + \gamma_W = 0.1820\,f\,N''(f)$ (ITU-R P.676)
85. Dielectric penetration depth $\delta_{\text{pen}} = c/[\omega\,\text{Im}(\sqrt{\hat\varepsilon_r})]$
86. Fraunhofer (far-field) distance $d_F = 2D^2/\lambda$

## Appendix D — Unit conversions and quick identities

Every one of these is used repeatedly in the sections above; each row is verifiable in one line.

| From | To | Identity | Worked value |
|---|---|---|---|
| dBm | W | $P[\text{W}] = 10^{(P[\text{dBm}]-30)/10}$ | 0 dBm = 1 mW; −60.1 dBm = 9.7 µW; −114 dBm = 4.0 fW |
| W | dBm | $P[\text{dBm}] = 10\log_{10}(P[\text{W}]) + 30$ | 10 mW → +10 dBm; 1 W → +30 dBm; 1 µW → −30 dBm |
| field ratio | dB | $\Delta[\text{dB}] = 20\log_{10}(E_2/E_1)$ | ×2 → +6.02 dB; ×10 → +20 dB; ×0.5 → −6.02 dB |
| power ratio | dB | $\Delta[\text{dB}] = 10\log_{10}(P_2/P_1)$ | ×2 → +3.01 dB; ×1000 → +30 dB; 1/1000 → −30 dB |
| neper | dB | $1\ \text{Np} = 8.686$ dB; $10\log_{10}e = 4.343$ | $e^{-1}$ in field = −8.686 dB in power |
| frequency | wavelength | $\lambda[\text{m}] = 0.299792458/f[\text{GHz}]$ | 24 GHz → 12.491 mm; 60 GHz → 4.997 mm |
| wavelength | frequency | $f[\text{GHz}] = 299.792458/\lambda[\text{mm}]$ | 5 mm → 59.96 GHz |
| $f$ | $\omega$ | $\omega = 2\pi f$ | 24 GHz → $1.508\times10^{11}$ rad/s |
| $\lambda$ | $k$ | $k = 2\pi/\lambda$ | 12.491 mm → 503.1 rad/m |
| time | energy (photon) | $E[\text{eV}] = 4.135667\times10^{-15} \cdot f[\text{Hz}]$ | 24 GHz → $9.93\times10^{-5}$ eV |
| wavelength | energy | $E[\text{eV}] = 1239.842/\lambda[\text{nm}]$ | 121.6 nm → 10.20 eV |
| $T$ (K) | energy | $kT[\text{eV}] = 8.617333\times10^{-5}\,T$ | 290 K → 0.0250 eV = 25.0 meV |
| $\varepsilon_r$ | $n$ | $n = \sqrt{\varepsilon_r}$ (non-magnetic) | $\varepsilon_r = 8$ → $n = 2.828$ |
| $n$ | $Z$ | $Z = Z_0/n = 376.73/n\ \Omega$ | $n=2.828$ → 133.2 Ω |
| $\delta$ (Cu) | any $f$ | $\delta[\mu\text{m}] = 2.06/\sqrt{f[\text{GHz}]}$ | 1 GHz → 2.06 µm; 60 GHz → 0.266 µm |
| $\delta$ (Cu) | any $f$ | $\delta[\text{mm}] = 0.066/\sqrt{f[\text{MHz}]}$ | 1 MHz → 0.066 mm; 50 Hz ($5\times10^{-5}$ MHz) → 9.33 mm |
| noise floor | bandwidth | $N[\text{dBm}] = -174 + 10\log_{10}B[\text{Hz}] + \text{NF}$ | 1 MHz, NF 0 → −114 dBm |
| $kTB$ | voltage | $v_n = \sqrt{4kTRB}$ | 50 Ω, 290 K, 1 MHz → 0.895 µV rms |
| range resolution | bandwidth | $\Delta R[\text{m}] = 149.9/B[\text{MHz}]$ | 1000 MHz → 0.150 m |
| far field | aperture | $d_F = 2D^2/\lambda$ | $D=30$ cm @ 60 GHz → 36.0 m |
| VSWR | $\|\Gamma\|$ | $\|\Gamma\| = (\text{VSWR}-1)/(\text{VSWR}+1)$ | 1.5:1 → 0.20 → 14.0 dB return loss |
| rain rate | attenuation | $\gamma = kR^\alpha$ [ITU-R P.838-3] | 25 mm/h @ 24 GHz → 3.68 dB/km |

---

### Sources used (in addition to inline links above)

- [Feynman Lectures Vol. II Ch. 20 — Solutions of Maxwell's Equations in Free Space](https://www.feynmanlectures.caltech.edu/II_20.html)
- [MIT OCW 6.776 — Maxwell's equations in free space, wave equation](https://ocw.mit.edu/courses/6-776-high-speed-communication-circuits-spring-2005/05126e43ce52f3dc8ba9809b0692eadb_lec3.pdf)
- [CERN RF Basics I & II — wave impedance, $Z_0\approx377\ \Omega$](https://doi.org/10.5170/cern-2013-001.71)
- [Mansuripur — Foundational Equations of Classical Electrodynamics](https://arxiv.org/pdf/1404.2526)
- [Wikipedia — Fresnel equations](https://en.wikipedia.org/wiki/Fresnel_equations) · [HyperPhysics — Fresnel / TIR](http://hyperphysics.phy-astr.gsu.edu/hbase/phyopt/freseq.html)
- [ITU-R P.838-3 — Specific attenuation model for rain](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.838-3-200503-I!!PDF-E.pdf)
- [ITU-R P.526 — Propagation by diffraction](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.526-15-201910-S%21%21PDF-E.pdf)
- [Wikipedia — Skin effect](https://en.wikipedia.org/wiki/Skin_effect) · [turn2engineering skin-depth calculator](https://turn2engineering.com/calculators/skin-depth-calculator)
- [Adekola et al. — Reflectance and transmittance of mmWaves at the air-human skin interface, 24–94 GHz](https://doi.org/10.1590/2179-10742026v25i1297205)
- [Alabaster — Permittivity of human skin in the mmWave band](https://whitehorseradar.co.uk/PublicationsUPDAT/jrnl_2003_IEEelecletters_skin.pdf) · [PMC7085580 — Reflectance of human skin](https://pmc.ncbi.nlm.nih.gov/articles/PMC7085580/)
- [Acconeer — mmWave radar principles, material reflectivity table](https://docs.acconeer.com/en/latest/pcr%5Ftech/radar%5Fprinciples.html)
- [Texas Instruments — Leveraging the 60-GHz RF band for mmWave sensing](https://www.ti.com/lit/wp/spry328/spry328.pdf)
- [LSBU — Water complex dielectric and polarization](https://water.lsbu.ac.uk/water/complex_dielectric.html) · [Ellison et al. 2007 — Permittivity of pure water](https://doi.org/10.1063/1.2360986)
- [OpenStax — Blackbody radiation](https://openstax.org/books/university-physics-volume-3/pages/6-1-blackbody-radiation) · [Wikipedia — Planck's law](https://en.wikipedia.org/wiki/Planck%27s_law)
- [Wikipedia — Johnson–Nyquist noise](https://en.wikipedia.org/wiki/Johnson%E2%80%93Nyquist_noise) · [W1GHZ — Noise measurement and generation](http://www.w1ghz.org/QEX/Noise_Measurement_and_Generation.pdf)
- [DSPRelated — Uncertainty Principle](https://www.dsprelated.com/freebooks/sasp/Uncertainty_Principle.html) · [Wikipedia — Chirp compression](https://en.wikipedia.org/wiki/Chirp_compression)
- [UC Davis — Shot noise](https://123.physics.ucdavis.edu/shot_files/ShotNoise.pdf) · [Schoelkopf — Quantum shot-noise lecture](https://boulderschool.yale.edu/sites/default/files/files/Schoelkopf_Extra_Shot_Noise_Lecture.pdf)
- [Microwave Journal — Microwave Oscillators: State of the Technology](https://www.microwavejournal.com/articles/1169-microwave-oscillators-the-state-of-the-technology) · [Wikipedia — Gunn diode](https://en.wikipedia.org/wiki/Gunn_diode)
- [Voicu, Pepe & Zito — Millimetre-wave CMOS oscillators](https://doi.org/10.1155/2013/312618) · [Mini-Circuits — VCO concepts](https://www.minicircuits.com/pages/pdfs/vco5-4.pdf)
- [Wikipedia — Lorentz oscillator model](https://en.wikipedia.org/wiki/Lorentz_oscillator_model) · [van Driel — Classical model for the dielectric function](https://www.physics.utoronto.ca/~phy485/LaserPhysics/dloads/ModOptNotes2010.pdf)
- [OpenStax Chemistry 2e — The Bohr model](https://openstax.org/books/chemistry-2e/pages/6-2-the-bohr-model) · [PhysicsLAB — Bohr model derivation](https://physicslab.org/Document.aspx?doctype=3&filename=AtomicNuclear_BohrModelDerivation.xml)
- [Photon flux calculator](https://cdfoley.com/tools/photon-flux/) · [Photonica — photon energy](https://www.photonica.io/glossary/photon-energy)


