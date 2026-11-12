# Part 3 — Electronics, Circuits & Signal Processing

**Project:** RuView Vitals — HLK-LD6002 + HLK-LD2450 radars → ESP32-C3 (USB CDC) / FTDI serial → Python PySide6 desktop app.

This part is the engineering foundation behind every hardware and software choice in the project: why the radar gets its own AMS1117 rail, why UART runs at 115200 with no RC filter, why 0.1 µF ceramics sit next to power pins, why the app's Kalman filter is 4-state, and why protocol verification used byte counters instead of an oscilloscope. Every formula below is stated, its symbols are defined with SI units and physical meaning, and a worked numeric example follows using real numbers from this bench or realistic lab values.

**Contents:** section 1 charge/drift/resistivity → section 2 KCL-KVL, Thévenin, max-power → section 3 C, L, RC/RL transients, impedance, resonance → section 4 filters, Bode, anti-aliasing → section 5 diodes, BJT/MOSFET, CMOS power, logic levels → section 6 linear vs switching regulation, decoupling, PDN → section 7 sampling, quantization, jitter, ADC architectures → section 8 UART timing, BER, baud tolerance, USB/FTDI gotchas → section 9 windows, decimation, Kalman (1-D and 4-state), alpha-beta, data association → section 10 thermal noise, ground loops, EMI, ESD, error statistics → section 11 Joule heating, derating, Arrhenius, MTBF → section 12 oscilloscope bandwidth, logic analyzers, why counters won → Appendix: ten exam-style problems, fully worked.

---

## 1. Charge, Current, Voltage from Physics

### 1.1 Electric charge is quantized

$$Q = n\,e$$

- $Q$ — total electric charge, coulombs ($\mathrm{C}$). Physical meaning: the amount of charge on a body; one coulomb is the charge transported by a constant current of one ampere in one second.
- $n$ — integer number of elementary charges (dimensionless). Physical meaning: charge cannot be divided below the electron; it comes in discrete packets.
- $e$ — elementary charge, $e = 1.602\times10^{-19}\ \mathrm{C}$. Physical meaning: magnitude of the charge on a proton or (negatively) on an electron.

**How to use it:** A capacitor plate charged by a 1 mA current for 1 ms holds $Q = I\,t = 10^{-3}\times10^{-3} = 10^{-6}\ \mathrm{C}$, which is $n = 10^{-6}/1.602\times10^{-19} \approx 6.24\times10^{12}$ elementary charges — about six trillion electrons, a perfectly countable, discrete amount on a macroscopic scale.

### 1.2 Drift velocity — how slowly charge actually moves

Current is not electrons racing down the wire; it is a slow drift superimposed on random thermal motion.

$$v_d = \frac{I}{n\,q\,A}$$

- $v_d$ — drift velocity of charge carriers, metres per second ($\mathrm{m/s}$). Physical meaning: the average net velocity of electrons along the conductor under an applied field.
- $I$ — electric current, amperes ($\mathrm{A}$). Physical meaning: rate of charge flow, $I = \mathrm{d}Q/\mathrm{d}t$.
- $n$ — free carrier number density, per cubic metre ($\mathrm{m^{-3}}$). For copper, $n \approx 8.5\times10^{28}\ \mathrm{m^{-3}}$.
- $q$ — carrier charge magnitude, $q = e = 1.602\times10^{-19}\ \mathrm{C}$ for electrons.
- $A$ — conductor cross-sectional area, square metres ($\mathrm{m^2}$).

**How to use it:** 1 A through 1 mm² ($A = 10^{-6}\ \mathrm{m^2}$) of copper:
$$v_d = \frac{1}{8.5\times10^{28} \times 1.602\times10^{-19} \times 10^{-6}} \approx 7.3\times10^{-5}\ \mathrm{m/s} \approx 0.07\ \mathrm{mm/s}.$$
Electrons drift slower than a snail — yet the *signal* (the field) propagates at near light speed. This is why the serial link works: information travels as the electromagnetic wave, not as the drifting electrons.

### 1.3 Microscopic Ohm's law: current density

$$\vec{J} = \sigma\,\vec{E}$$

- $\vec{J}$ — current density, amperes per square metre ($\mathrm{A/m^2}$). Physical meaning: current per unit cross-sectional area, $\vec{J} = I/A$ for uniform flow.
- $\sigma$ — electrical conductivity, siemens per metre ($\mathrm{S/m}$). Physical meaning: how easily a material conducts; $\sigma = 1/\rho$ where $\rho$ is resistivity. Copper: $\sigma \approx 5.8\times10^{7}\ \mathrm{S/m}$.
- $\vec{E}$ — electric field inside the conductor, volts per metre ($\mathrm{V/m}$). Physical meaning: force per unit charge, $\vec{E} = \vec{F}/q$; it is what pushes the carriers.

This is Ohm's law written for a point inside the material instead of across two terminals. The macroscopic $V = IR$ is the integral of this local law over a wire's length and area.

**Drude model (why $\sigma$ has the value it does):**

$$\sigma = \frac{n\,e^{2}\,\tau}{m_e}$$

- $\tau$ — mean free time between electron–lattice collisions, seconds ($\mathrm{s}$); in copper at room temperature $\tau \approx 2.5\times10^{-14}\ \mathrm{s}$.
- $m_e$ — electron mass, $m_e = 9.109\times10^{-31}\ \mathrm{kg}$.

**How to use it:** $\sigma = (8.5\times10^{28})(1.602\times10^{-19})^{2}(2.5\times10^{-14})/(9.109\times10^{-31}) \approx 5.9\times10^{7}\ \mathrm{S/m}$ — the measured conductivity of copper, derived from first principles. Conductivity is high because copper has many free carriers *and* a long collision time; semiconductors have small $n$, hence small $\sigma$, hence (next section) large $\rho$.

### 1.4 Resistance from resistivity

$$R = \rho\,\frac{L}{A}$$

- $R$ — resistance, ohms ($\Omega$). Physical meaning: opposition to current flow; the ratio $V/I$ for a uniform conductor.
- $\rho$ — resistivity, ohm-metres ($\Omega\cdot\mathrm{m}$). Physical meaning: an intrinsic material property, independent of shape. Copper at 20 °C: $\rho = 1.68\times10^{-8}\ \Omega\cdot\mathrm{m}$.
- $L$ — length of the conductor, metres ($\mathrm{m}$).
- $A$ — cross-sectional area, square metres ($\mathrm{m^2}$).

**How to use it:** 10 cm of 22 AWG copper wire ($A = 5\times10^{-7}\ \mathrm{m^2}$):
$$R = 1.68\times10^{-8} \times \frac{0.1}{5\times10^{-7}} = 3.36\times10^{-3}\ \Omega \approx 3.4\ \mathrm{m\Omega}.$$
Even a short, thin wire has milliohms — but at 0.5 A radar supply spikes the drop is $V = IR = 1.7$ mV, negligible. The *ground* wires and long USB leads matter more: a 1 m USB cable ground of 50 mΩ carries the return of every digital edge; 500 mA of switching return gives 25 mV of ground bounce. This is the origin of the noise-coupling arguments in section 6 and section 10.

**Temperature dependence (why things drift when warm):**

$$\rho(T) = \rho_0\left[1 + \alpha\,(T - T_0)\right]$$

- $\alpha$ — temperature coefficient of resistivity, per kelvin ($\mathrm{K^{-1}}$); copper $\alpha \approx 3.9\times10^{-3}\ \mathrm{K^{-1}}$.
- $T$, $T_0$ — final and reference temperatures, kelvin or Celsius (difference only).

**How to use it:** Copper at 50 °C instead of 20 °C: $R = 3.4\ \mathrm{m\Omega} \times [1 + 3.9\times10^{-3}\times30] = 3.4\times1.117 = 3.8$ mΩ — an 11.7 % increase. Precision shunts and sense resistors need temperature-compensated alloys for this reason; a warm radar rail is measurably more lossy than a cold one.

### 1.5 Macroscopic Ohm's law

$$V = I\,R$$

- $V$ — potential difference (voltage), volts ($\mathrm{V}$). Physical meaning: energy per unit charge between two points, $V = \mathrm{d}W/\mathrm{d}q$.
- $I$ — current, amperes ($\mathrm{A}$).
- $R$ — resistance, ohms ($\Omega$).

**How to use it:** The LD6002 radar draws a nominal 100 mA from its 3.3 V rail through a path with 200 mΩ total resistance (connector + traces + wire): $V_{drop} = 0.1 \times 0.2 = 20$ mV, so the radar actually sees 3.28 V — inside spec, but it is why the AMS1117 is placed physically close and why heavy wires are soldered rather than breadboarded.

**Microscopic vs macroscopic, reconciled:** integrate $\vec{J} = \sigma\vec{E}$ over a wire of length $L$ and area $A$: $I = JA = \sigma E A = \sigma (V/L) A = V/(\rho L/A)$, i.e. $V = I R$ with $R = \rho L/A$. The two descriptions are the same physics at different scales: $V=IR$ is a terminal measurement; $J=\sigma E$ is what each electron experiences locally.

### 1.6 Current continuity and potential

**Continuity equation (charge conservation in differential form):**

$$\nabla \cdot \vec{J} = -\frac{\partial \rho}{\partial t}$$

- $\nabla\cdot\vec{J}$ — divergence of current density ($\mathrm{A/m^3}$): net current flowing out of an infinitesimal volume.
- $\partial\rho/\partial t$ — rate of change of volume charge density ($\mathrm{C/(m^3\cdot s)}$).

In steady state ($\partial\rho/\partial t = 0$) charge does not accumulate: what enters a volume leaves it — the differential form of KCL (section 2.1). At circuit frequencies the quasi-static approximation holds: electromagnetic propagation delays (nanoseconds per metre) are negligible compared with bit periods (microseconds), so a wire is one node, not a transmission line — the foundational assumption of all lumped-circuit analysis in this document.

**Potential difference as line integral of the field:**

$$V_{ab} = -\int_b^a \vec{E}\cdot \mathrm{d}\vec{l}$$

- $V_{ab}$ — potential of point $a$ relative to $b$ ($\mathrm{V}$); the integral runs along the path from $b$ to $a$.

**How to use it:** uniform field $E = 0.0172$ V/m over a 1 m wire (section 1.3): $V = 0.0172$ V — matching the $IR$ drop computed from $R = 17.2$ mΩ at 1 A. The "voltage drop" of Ohm's law *is* the work done per coulomb against the field that the Drude collisions dissipate as lattice vibrations (heat) — the microscopic origin of Joule heating (section 11.1).

---

## 2. Circuit Laws & Network Analysis

### 2.1 Kirchhoff's current law (KCL)

$$\sum_{k=1}^{N} i_k(t) = 0 \quad \text{at every node}$$

- $i_k(t)$ — instantaneous current in the $k$-th branch entering (or leaving, by sign convention) the node, amperes ($\mathrm{A}$).
- $N$ — number of branches meeting at the node (dimensionless).

**Physical meaning:** charge cannot pile up at a point in a lumped circuit (conservation of charge). What flows in must flow out.

**How to use it:** At the AMS1117 output node: current in from the pass transistor = current out to the radar (0.5 A) + current into the output capacitor (transient, initially large during a supply step) + quiescent current to ground (~5 mA for AMS1117). During a radar burst the capacitor term dominates for microseconds: the cap supplies the spike, then the regulator catches up.

### 2.2 Kirchhoff's voltage law (KVL)

$$\sum_{k=1}^{M} v_k(t) = 0 \quad \text{around every closed loop}$$

- $v_k(t)$ — instantaneous voltage drop across the $k$-th element in the loop, volts ($\mathrm{V}$).
- $M$ — number of elements in the loop (dimensionless).

**Physical meaning:** energy is conserved — the electric field is conservative at circuit frequencies (quasi-static regime), so the potential returns to its starting value after one traversal.

**How to use it:** Loop from the 5 V wall charger through the AMS1117 to the radar: $+5\ \mathrm{V} - V_{drop,reg} - 3.3\ \mathrm{V} - I R_{wiring} = 0$. With $I = 0.5$ A, $R_{wiring} = 0.1\ \Omega$: $V_{drop,reg} = 5 - 3.3 - 0.05 = 1.65$ V — the regulator burns exactly that difference (see section 6).

### 2.3 Superposition

For any linear network with several independent sources, the response in any branch equals the sum of the responses caused by each source acting alone (all other voltage sources shorted, all other current sources opened):

$$v = \sum_{j} v^{(j)}$$

- $v$ — total response (voltage or current) at the point of interest ($\mathrm{V}$ or $\mathrm{A}$).
- $v^{(j)}$ — response due to source $j$ alone, same units as $v$.

**Constraint:** valid only for linear elements (R, L, C, linear amplifiers) — not for diodes or saturated transistors.

**How to use it (numeric):** Two batteries, $V_1 = 5$ V with $R_1 = 100\ \Omega$ and $V_2 = 3$ V with $R_2 = 200\ \Omega$, share a load $R_L = 1\ \mathrm{k\Omega}$ to ground, all meeting at one node. Conductances: $G_1 = 10$ mS, $G_2 = 5$ mS, $G_L = 1$ mS. With $V_2$ shorted (only $V_1$ acting): $v^{(1)} = 5\times10/(10+5+1) = 3.125$ V. With $V_1$ shorted (only $V_2$ acting): $v^{(2)} = 3\times5/16 = 0.9375$ V. Total by superposition: $v = 3.125 + 0.9375 = 4.06$ V. Direct nodal solve $v = (50+15)/16 = 4.06$ V ✓ — superposition and node analysis agree, as they must for linear networks.

**How to use it:** To find the voltage at a node fed by both a 3.3 V logic rail and a 5 V sensor rail through a resistor divider: compute the node voltage with the 5 V source replaced by a short (only 3.3 V acting), then with the 3.3 V source shorted (only 5 V acting), and add. If the two rails share a ground path with resistance $R_g$, superposition immediately shows the coupling: the logic rail's current creates a $I R_g$ term that appears as noise on the sensor rail — the formal justification for separate regulator rails in section 6.

### 2.4 Thévenin's theorem

Any linear two-terminal network is equivalent to one voltage source in series with one resistor:

$$V_{Th} = V_{oc}, \qquad R_{Th} = \frac{V_{oc}}{I_{sc}}$$

- $V_{Th}$ — Thévenin equivalent voltage, volts ($\mathrm{V}$): the open-circuit voltage at the terminals.
- $R_{Th}$ — Thévenin equivalent resistance, ohms ($\Omega$): the resistance looking into the terminals with all independent sources deactivated (voltage sources shorted, current sources opened).
- $V_{oc}$ — open-circuit terminal voltage ($\mathrm{V}$).
- $I_{sc}$ — short-circuit terminal current ($\mathrm{A}$).

**How to use it (numeric):** A sensor node: 3.3 V rail through 10 kΩ, output loaded by 100 kΩ input impedance. Open circuit: $V_{oc} = 3.3$ V (no current, no drop across the 10 kΩ). Short circuit: $I_{sc} = 3.3/10^{4} = 330\ \mathrm{\mu A}$. So $R_{Th} = 3.3/(3.3\times10^{-4}) = 10\ \mathrm{k\Omega}$ — as expected, the series resistor. Now with the real 100 kΩ load: $V_{load} = 3.3\times100/(10+100) = 3.0$ V — a 9 % droop, instantly calculable without re-analyzing the whole divider.

### 2.5 Norton's theorem

The same network is also equivalent to one current source in parallel with one resistor:

$$I_N = I_{sc}, \qquad R_N = R_{Th}$$

- $I_N$ — Norton equivalent current, amperes ($\mathrm{A}$): the short-circuit current.
- $R_N$ — Norton resistance ($\Omega$): numerically equal to $R_{Th}$; the two models are source transformations of each other: $V_{Th} = I_N R_N$.

**How to use it (both):** An FTDI TX pin driving a long UART wire: measure (or read from the datasheet) $V_{oc} = 3.3$ V and $I_{sc} = 20$ mA → $R_{Th} = 3.3/0.020 = 165\ \Omega$. Now any load — a 1 kΩ pull-up, a 50 pF cable capacitance, an ESD diode — can be analyzed without revisiting the chip's internals: just the 3.3 V source plus 165 Ω.

### 2.6 Maximum power transfer

$$P_L = \frac{V_{Th}^{2}\,R_L}{(R_{Th} + R_L)^{2}}, \qquad \text{maximum when } R_L = R_{Th}, \qquad P_{L,\max} = \frac{V_{Th}^{2}}{4 R_{Th}}$$

- $P_L$ — power delivered to the load, watts ($\mathrm{W}$).
- $R_L$ — load resistance, ohms ($\Omega$).
- $P_{L,\max}$ — maximum possible load power ($\mathrm{W}$), achieved at matched load.

For complex impedances the condition generalizes to conjugate matching: $Z_L = Z_{Th}^{*}$ (resistances equal, reactances equal and opposite).

**Why 50 Ω antenna systems care:** RF generators, spectrum analyzers, coaxial cables and antennas are all built to a 50 Ω characteristic impedance — a historical compromise between the air-filled coax voltage-handling optimum (~300 Ω) and minimum-attenuation optimum (~77 Ω) [Maximum power transfer theorem](https://en.wikipedia.org/wiki/Maximum_power_transfer_theorem). At match, a 1 V (rms) open-circuit antenna EMF with 50 Ω source impedance delivers

$$P_{L,\max} = \frac{1^{2}}{4\times 50} = 5\ \mathrm{mW} = 7\ \mathrm{dBm}$$

into a 50 Ω load. Mismatch to 75 Ω (a common TV impedance) gives $P = V_{Th}^2 R_L/(R_{Th}+R_L)^2 = 1\times75/(50+75)^2 = 75/15625 = 4.8$ mW — 4 % below the matched 5 mW. The penalty grows sharply with mismatch; a total mismatch ($R_L \to \infty$ or $0$) delivers zero. In *radar* terms this is why the LD2450's 24 GHz front end and the LD6002's antenna port are matched at the factory — reflected power means half the transmit energy never leaves the board, directly reducing detection range. (Our project uses the radars as complete modules; this theorem explains the vendor's internal design choices, not our wiring.)

**Efficiency caveat:** at matched load the *circuit* is only 50 % efficient (half the power is lost in $R_{Th}$). Power-transfer matching is for weak-signal RF, not for power supplies — a battery is deliberately operated with $R_L \gg R_{Th}$.

**Reflected power and return loss (RF extension):**

$$\Gamma = \frac{Z_L - Z_0}{Z_L + Z_0}, \qquad RL = -20\log_{10}|\Gamma|\ \ \mathrm{dB}, \qquad P_{ref} = |\Gamma|^{2} P_{fwd}$$

- $\Gamma$ — reflection coefficient (dimensionless, complex for reactive loads): fraction of the incident voltage wave reflected at the interface.
- $Z_0$ — reference (line) impedance, 50 Ω for standard RF systems ($\Omega$).
- $RL$ — return loss (dB): positive number, higher = better match.
- $P_{fwd}$, $P_{ref}$ — forward and reflected power ($\mathrm{W}$).

**How to use it:** a 75 Ω antenna on a 50 Ω system: $\Gamma = (75-50)/(75+50) = 0.2$ → $RL = -20\log_{10}(0.2) = 14$ dB (decent), $P_{ref} = 0.04$ → only 4 % of power reflected, 96 % delivered — consistent with the 4 % mismatch loss computed above. Total mismatch (open, $\Gamma = 1$): $RL = 0$ dB, all power reflected — the transmitter sees its own wave back, which is why real transmitters carry foldback protection. Radar front ends quote return loss figures like >10 dB to certify that the antenna actually radiates the chirp.

### 2.7 Node analysis intuition

Choose reference node (ground), assign unknown voltages $v_1 \dots v_n$ to the remaining nodes, write one KCL per unknown node with branch currents expressed as $(v_a - v_b)/R$ (or via conductance $G = 1/R$), and solve the linear system:

$$\mathbf{G}\,\mathbf{v} = \mathbf{i}$$

- $\mathbf{G}$ — $n\times n$ conductance matrix, siemens ($\mathrm{S}$).
- $\mathbf{v}$ — vector of unknown node voltages ($\mathrm{V}$).
- $\mathbf{i}$ — vector of currents injected by independent sources ($\mathrm{A}$).

**How to use it:** A two-rail supply with a shared ground resistor $R_g = 50$ mΩ: the digital rail draws $i_d(t)$ (spiky), the analog/radar rail $i_a(t)$. Solving the two-node system yields $v_{analog} = V_{rail} - (i_d + i_a)R_g$ — the digital spikes appear *directly* on the analog rail. This single equation is the mathematical statement of why the radar needs its own regulator and why ground bounce is a first-order effect, not a curiosity: 0.5 A of switching return × 50 mΩ = 25 mV of noise injected into every measurement.

---

## 3. Energy Storage Elements: Capacitors, Inductors, Transients, Resonance

### 3.1 Capacitor physics

A capacitor stores energy in its electric field. For a parallel-plate idealization:

$$C = \frac{\varepsilon_r\,\varepsilon_0\,A}{d}, \qquad Q = C\,V, \qquad E_C = \frac{1}{2}C V^{2}$$

- $C$ — capacitance, farads ($\mathrm{F}$). Physical meaning: charge stored per volt applied; practically used in $\mathrm{\mu F}$, $\mathrm{nF}$, $\mathrm{pF}$.
- $\varepsilon_r$ — relative permittivity (dielectric constant), dimensionless; vacuum ceramic $\approx 1$, FR-4 $\approx 4.3$, X7R ceramic effective $\approx 2000$–$4000$.
- $\varepsilon_0$ — vacuum permittivity, $\varepsilon_0 = 8.854\times10^{-12}\ \mathrm{F/m}$.
- $A$ — plate overlap area, $\mathrm{m^2}$; $d$ — plate separation, $\mathrm{m}$.
- $Q$ — stored charge, $\mathrm{C}$; $V$ — voltage across the plates, $\mathrm{V}$.
- $E_C$ — stored energy, joules ($\mathrm{J}$).

**How to use it:** A 10 µF decoupling capacitor charged to 3.3 V stores $E = \tfrac12 \times 10^{-5} \times 3.3^{2} = 5.4\times10^{-5}\ \mathrm{J} = 54\ \mathrm{\mu J}$ and holds $Q = CV = 33\ \mathrm{\mu C}$. If the regulator stalls for 100 µs while the radar draws 0.5 A, the capacitor alone can supply $\Delta V = I\,\Delta t/C = 0.5\times10^{-4}/10^{-5} = 5$ V — far more than the 3.3 V rail, so it *can* bridge short gaps; this is exactly why bulk capacitance exists (section 6).

Dielectric insight: inserting a dielectric with $\varepsilon_r$ multiplies $C$ by $\varepsilon_r$ because the dielectric polarizes and partially cancels the field, allowing more charge at the same voltage. It also introduces **dielectric absorption** and a voltage coefficient (X7R loses ~50 % of nominal C at rated voltage) — real capacitor behaviour that bench measurements of ripple will confirm.

### 3.2 Inductor physics (Faraday's law)

$$\mathcal{E} = -N\frac{\mathrm{d}\Phi}{\mathrm{d}t}, \qquad L = \frac{N\,\Phi}{I}, \qquad v_L = L\,\frac{\mathrm{d}i}{\mathrm{d}t}, \qquad E_L = \frac{1}{2}L I^{2}$$

- $\mathcal{E}$ — induced electromotive force, volts ($\mathrm{V}$); the minus sign is Lenz's law (the induced emf opposes the change that produced it).
- $N$ — number of turns (dimensionless); $\Phi$ — magnetic flux through one turn, webers ($\mathrm{Wb}$).
- $L$ — inductance, henries ($\mathrm{H}$): flux linkage per ampere.
- $v_L$ — voltage across the inductor ($\mathrm{V}$); $\mathrm{d}i/\mathrm{d}t$ — rate of change of current ($\mathrm{A/s}$).
- $E_L$ — stored magnetic energy, joules ($\mathrm{J}$).

**Physical meaning:** an inductor stores energy in its magnetic field and *resists changes in current* — the voltage across it is proportional not to the current but to how fast the current is changing.

**How to use it:** A 100 µH inductor carrying 0.2 A stores $E = \tfrac12 \times 10^{-4} \times 0.04 = 2\times10^{-6}\ \mathrm{J} = 2\ \mathrm{\mu J}$. If current must rise by 1 A in 10 µs (a MOSFET turn-on), the inductor demands $v = L\,\mathrm{d}i/\mathrm{d}t = 10^{-4}\times 10^{5} = 10$ V across it — far above the 3.3 V rail. This is the flyback/spike mechanism behind every switching converter's ringing and every diode's necessity (section 5, section 6).

### 3.3 RC transient response — derivation

Series RC circuit, uncharged capacitor, step voltage $V$ applied at $t=0$. KVL gives

$$V = iR + \frac{q}{C}, \qquad i = \frac{\mathrm{d}q}{\mathrm{d}t} \;\Longrightarrow\; R\frac{\mathrm{d}q}{\mathrm{d}t} + \frac{q}{C} = V$$

This is a first-order linear ODE. With $q(0)=0$, the solution is $q(t) = CV\left(1 - e^{-t/RC}\right)$, and since $v_C = q/C$:

$$\boxed{v_C(t) = V\left(1 - e^{-t/\tau}\right)}, \qquad \tau = R\,C$$

- $v_C(t)$ — capacitor voltage at time $t$ ($\mathrm{V}$).
- $V$ — applied step voltage ($\mathrm{V}$).
- $\tau$ — time constant, seconds ($\mathrm{s}$); $\tau = RC$ has units of ohm × farad = second.
- $t$ — time since the step, seconds ($\mathrm{s}$).

The corresponding current: $i(t) = (V/R)\,e^{-t/\tau}$ — exponentially decaying from $V/R$ to zero.

**How to use it:** $R = 10\ \mathrm{k\Omega}$, $C = 100\ \mathrm{nF}$ → $\tau = 10^{4}\times10^{-7} = 10^{-3}\ \mathrm{s} = 1\ \mathrm{ms}$. Charging to a 3.3 V step:
- $t = \tau = 1$ ms: $v_C = 3.3(1 - e^{-1}) = 3.3\times0.632 = 2.09$ V (63.2 % — the defining property of $\tau$).
- $t = 3\tau = 3$ ms: $v_C = 3.3(1 - e^{-3}) = 3.3\times0.950 = 3.14$ V (95 %).
- $t = 5\tau = 5$ ms: $v_C = 3.3\times0.993 = 3.28$ V (99.3 % — conventionally "fully charged").

Discharge from $V$ through $R$: $v_C(t) = V e^{-t/\tau}$ — same $\tau$, decaying instead of rising.

**Rule of thumb:** five time constants to settle; one time constant to 63 %; $\tau\ln 2 = 0.693\tau$ to half.

### 3.4 RL transient response

Series RL circuit, step voltage $V$, initially zero current:

$$i(t) = \frac{V}{R}\left(1 - e^{-t/\tau_L}\right), \qquad \tau_L = \frac{L}{R}$$

- $i(t)$ — inductor current at time $t$ ($\mathrm{A}$).
- $V/R$ — final (steady-state) current, set by resistance alone ($\mathrm{A}$).
- $\tau_L$ — RL time constant, seconds ($\mathrm{s}$); $\tau_L = L/R$ (henry/ohm = second).

**How to use it:** $L = 1\ \mathrm{mH}$, $R = 100\ \Omega$ → $\tau_L = 10^{-3}/10^{2} = 10\ \mathrm{\mu s}$. With $V = 3.3$ V the current reaches 63 % of its final $33$ mA in 10 µs and 99 % in 50 µs. Practical meaning for this project: when the ESP32-C3 GPIO drives an inductive load (a relay coil, a long cable modeled as inductance), the current cannot change instantly — the voltage spikes until the current has ramped, which is why flyback diodes are mandatory and why cable inductance slows edge rates (relevant to UART integrity, section 8).

### 3.5 Phasors and complex impedance

For sinusoidal steady state at angular frequency $\omega = 2\pi f$, a voltage $v(t) = V_m\cos(\omega t + \phi)$ is represented by the phasor $\mathbf{V} = V_m\angle\phi$. Element laws become algebraic:

$$Z_R = R, \qquad Z_C = \frac{1}{j\omega C} = -\frac{j}{\omega C}, \qquad Z_L = j\omega L$$

- $Z$ — complex impedance, ohms ($\Omega$); real part = resistance, imaginary part = reactance.
- $j$ — imaginary unit, $j^2 = -1$ (electrical engineering uses $j$ to avoid clashing with current $i$).
- $\omega$ — angular frequency, radians per second ($\mathrm{rad/s}$), $\omega = 2\pi f$ with $f$ in hertz.
- $R$, $C$, $L$ — resistance ($\Omega$), capacitance ($\mathrm{F}$), inductance ($\mathrm{H}$).

Physical meaning: $Z_C$ decreases with frequency (capacitors pass high frequencies, block DC: $\omega\to0 \Rightarrow |Z_C|\to\infty$); $Z_L$ increases with frequency (inductors block high frequencies, pass DC: $\omega\to0 \Rightarrow |Z_L|\to0$).

**How to use it:** At $f = 1$ MHz ($\omega = 6.28\times10^{6}$ rad/s):
- 100 pF capacitor: $|Z_C| = 1/(6.28\times10^{6}\times10^{-10}) = 15.9\ \mathrm{k\Omega}$ — essentially an open circuit to 1 MHz.
- 10 µH inductor: $|Z_L| = 6.28\times10^{6}\times10^{-5} = 62.8\ \Omega$ — a modest impedance.

Series combination $Z = R + j(\omega L - 1/(\omega C))$; the imaginary parts cancel at resonance (next subsection).

**Combination rules (phasor domain):**

$$\text{Series: } Z_{eq} = \sum_k Z_k, \qquad \text{Parallel: } \frac{1}{Z_{eq}} = \sum_k \frac{1}{Z_k}$$

Same rules as resistors, but with complex arithmetic. **How to use it:** $R = 100\ \Omega$ in series with a 1 µF capacitor at 2 kHz: $Z_C = -j/(2\pi\times2000\times10^{-6}) = -j79.6\ \Omega$; $Z_{eq} = 100 - j79.6\ \Omega$; magnitude $|Z| = \sqrt{100^2 + 79.6^2} = 128\ \Omega$; phase $\phi = \arctan(-79.6/100) = -38.5°$ — current *leads* voltage by 38.5° (capacitive circuit). With a 5 V source: current $= 5/128 = 39$ mA, and only the 100 Ω part dissipates real power: $P = I^2R = 0.039^2\times100 = 152$ mW; the capacitor's 79.6 Ω "reactance" dissipates nothing — it shuttles energy in and out of the field each half cycle (section 3.8).

### 3.6 RLC series resonance

Resonance occurs when $X_L = X_C$, i.e. $\omega_0 L = 1/(\omega_0 C)$:

$$\omega_0 = \frac{1}{\sqrt{LC}}, \qquad f_0 = \frac{1}{2\pi\sqrt{LC}}$$

- $\omega_0$ — resonant angular frequency ($\mathrm{rad/s}$).
- $f_0$ — resonant frequency, hertz ($\mathrm{Hz}$).
- $L$, $C$ — the inductance and capacitance forming the tank ($\mathrm{H}$, $\mathrm{F}$).

At resonance the series impedance is purely resistive and minimal ($Z = R$), so current peaks; in a parallel tank the opposite holds (impedance peaks).

**Quality factor:**

$$Q = \frac{\omega_0 L}{R} = \frac{1}{R}\sqrt{\frac{L}{C}}, \qquad BW = \frac{f_0}{Q}$$

- $Q$ — quality factor, dimensionless: stored energy per cycle divided by dissipated energy per cycle; equivalently, resonance sharpness.
- $BW$ — 3 dB bandwidth, hertz: the width of the resonance between the half-power points.

**How to use it (worked LC example):** Tank with $L = 10\ \mathrm{\mu H}$, $C = 100\ \mathrm{pF}$:

$$f_0 = \frac{1}{2\pi\sqrt{10^{-5}\times10^{-10}}} = \frac{1}{2\pi\times3.16\times10^{-8}} \approx 5.03\ \mathrm{MHz}$$

With series resistance $R = 10\ \Omega$:

$$Q = \frac{2\pi\times5.03\times10^{6}\times10^{-5}}{10} = \frac{316}{10} \approx 31.6, \qquad BW = \frac{5.03\ \mathrm{MHz}}{31.6} \approx 159\ \mathrm{kHz}$$

The tank accepts a 159 kHz-wide band centred at 5.03 MHz; energy oscillates between the electric field of the capacitor and the magnetic field of the inductor 5 million times per second, losing only 1/31.6 of it per radian to heat. Doubling $R$ halves $Q$ and doubles $BW$ — loss broadens the resonance. This is the same mathematics behind every radio's channel selector and behind the LC ripple filters in switching supplies (section 6).

**Damping ratio link (used in section 4):**

$$\zeta = \frac{1}{2Q}$$

- $\zeta$ — damping ratio, dimensionless; $\zeta < 1/\sqrt{2} \approx 0.707$ means an underdamped (peaking) response, $\zeta = 0.707$ is maximally flat (Butterworth), $\zeta > 1$ overdamped.

**How to use it:** $Q = 31.6$ → $\zeta = 0.016$ — a very lightly damped, sharply peaking response: at $f_0$ the series RLC current is $Q$ times the off-resonance value. A $Q = 0.707$ filter (Butterworth) has $\zeta = 0.707$ and no peaking at all.

### 3.7 Parallel (tank) resonance

Parallel RLC driven by an ideal current source: admittances add, $Y = 1/R + j\omega C + 1/(j\omega L)$. At $\omega_0 = 1/\sqrt{LC}$ the susceptances cancel ($j\omega_0 C = -1/(j\omega_0 L)$), so $Y = 1/R$ and the tank impedance peaks:

$$Z_{\parallel}(\omega_0) = R, \qquad Q_{\parallel} = R\sqrt{\frac{C}{L}} = \frac{R}{\omega_0 L} = \omega_0 C R, \qquad BW = \frac{f_0}{Q_{\parallel}}$$

- $Q_{\parallel}$ — quality factor of the parallel tank (dimensionless): now *larger* $R$ means *less* damping (an ideal current source sees only $R$), opposite to the series case where larger $R$ meant more loss.
- All other symbols as in section 3.6.

**How to use it:** $L = 10\ \mathrm{\mu H}$, $C = 100$ pF, $R = 100\ \mathrm{k\Omega}$ (a realistic coil shunt resistance): $f_0 = 5.03$ MHz (same as section 3.6 — resonance frequency depends only on $L,C$), $Q_{\parallel} = 10^{5}\sqrt{10^{-10}/10^{-5}} = 10^{5}\times10^{-2.5} = 10^{5}\times3.16\times10^{-3} = 316$, $BW = 5.03\ \mathrm{MHz}/316 = 15.9$ kHz. The tank presents 100 kΩ at resonance and falls off as a band-pass on either side — the same mathematics as section 3.6 viewed through impedance instead of current. Any LC "tank" on a board (crystal load networks, RF matching, buck output) obeys these three formulas.

### 3.8 Energy density in the fields

The energy of section 3.1–3.2 lives in the *fields*, not "in the component":

$$u_E = \frac{1}{2}\varepsilon E^{2}\ \ \mathrm{(J/m^3)}, \qquad u_B = \frac{B^{2}}{2\mu}\ \ \mathrm{(J/m^3)}$$

- $u_E$, $u_B$ — electric and magnetic energy densities ($\mathrm{J/m^3}$).
- $\varepsilon$ — permittivity ($\mathrm{F/m}$); $E$ — electric field ($\mathrm{V/m}$); $B$ — magnetic flux density ($\mathrm{T}$); $\mu$ — permeability ($\mathrm{H/m}$).

**How to use it:** 0.1 µF charged to 3.3 V stores $E = \tfrac12 CV^2 = 5.45\times10^{-7}$ J (section 3.1). If the dielectric is 1 mm thick between 1 cm² plates: $E = V/d = 3300$ V/m, volume $= 10^{-6}\ \mathrm{m^3}$, $u_E = \tfrac12\times8.854\times10^{-12}\times(3300)^{2} = 4.8\times10^{-5}$ J/m³ × $10^{-6}$ m³ = $4.8\times10^{-11}$ J — far below the terminal formula's answer because most of the 0.1 µF comes from the high-$\varepsilon_r$ ceramic, not this air gap. The lesson: terminal formulas ($\tfrac12CV^2$, $\tfrac12LI^2$) are exact bookkeeping for circuit theory; field densities explain *where* the energy physically resides and why dielectric strength (V/m) limits how compact a capacitor can be.

---

## 4. Filters: RC, LC, Active, Bode, and Anti-Aliasing

### 4.1 RC low-pass transfer function and cutoff

Voltage divider formed by $R$ in series and $C$ to ground, output across $C$:

$$H(j\omega) = \frac{V_{out}}{V_{in}} = \frac{1}{1 + j\omega RC}, \qquad |H(f)| = \frac{1}{\sqrt{1 + (f/f_c)^{2}}}, \qquad \boxed{f_c = \frac{1}{2\pi RC}}$$

- $H(j\omega)$ — complex transfer function, dimensionless: the ratio of output to input phasor at each frequency.
- $f_c$ — cutoff (−3 dB) frequency, hertz ($\mathrm{Hz}$): the frequency at which output power is halved ($|H| = 1/\sqrt{2} = 0.707$).
- $R$, $C$ — the resistor ($\Omega$) and capacitor ($\mathrm{F}$) forming the network.
- $f$ — frequency of the input sinusoid ($\mathrm{Hz}$).

**Phase:** $\angle H = -\arctan(f/f_c)$ — a first-order low-pass lags by 45° at $f_c$, approaching −90° far above it.

**How to use it (design example):** Want $f_c = 1$ kHz. Pick $C = 100$ nF (a standard ceramic value):

$$R = \frac{1}{2\pi f_c C} = \frac{1}{2\pi \times 10^{3}\times10^{-7}} = 1.59\ \mathrm{k\Omega} \;\Rightarrow\; \text{use } 1.6\ \mathrm{k\Omega}\ \text{(E24)}$$

Resulting $f_c = 1/(2\pi\times1.6\times10^{3}\times10^{-7}) = 995$ Hz. At 10 kHz the attenuation is $|H| = 1/\sqrt{1+(10)^2} \approx 0.0995 \approx -20$ dB — exactly one decade of frequency buys one decade of attenuation, the signature of a first-order (−20 dB/decade) roll-off.

### 4.2 RC high-pass

Output taken across $R$ instead of $C$:

$$H(j\omega) = \frac{j\omega RC}{1 + j\omega RC}, \qquad f_c = \frac{1}{2\pi RC}$$

Same cutoff formula; the network passes frequencies above $f_c$ and attenuates below, with $+20$ dB/decade rising slope and a +90° → 0° phase lead.

**How to use it:** DC-blocking (AC-coupling) a sensor signal: with $C = 1\ \mathrm{\mu F}$ and $R = 10\ \mathrm{k\Omega}$, $f_c = 1/(2\pi\times10^{4}\times10^{-6}) = 15.9$ Hz — heart-rate band signals (0.5–3 Hz) would be *heavily* attenuated (at 1 Hz, $|H| \approx 0.06$), so an AC-coupling stage like this would destroy the vitals information. It would be correct for removing a 50 Hz mains hum only if the corner were placed above the signal band — a concrete example of why filter design must start from the signal's bandwidth, not from habit.

### 4.3 Why UART lines and radar outputs don't need RC filters — but ADC inputs do

A UART bit at 115200 baud lasts $T_b = 1/115200 = 8.68\ \mathrm{\mu s}$; its harmonics extend to roughly $0.35/t_r$ with typical edge rise times $t_r \approx 50$–$100$ ns → spectral content to ~4–7 MHz (section 12). An RC low-pass with $f_c$ low enough to "clean" the line would round the bits: to keep the 10 %–90 % distortion negligible you need $f_c \gg 1/(2\pi t_r)$, i.e. tens of MHz — which filters nothing useful, because the line's problem (if any) is EMI pickup, not bandwidth (handled by wire length and shielding, section 10). The radar's *digital* UART output is already a clean two-level signal; the noisy part (the RF/IF chain) never leaves the radar module.

An ADC input, by contrast, is a different story: any signal energy above $f_s/2$ **aliases** into the band of interest (section 7). There, an RC low-pass with $f_c$ at or below $f_s/2$ is mandatory. Design example for a 10 kSPS ADC sampling a 0–4 kHz signal: $f_c = 4$ kHz → $R = 1.6$ kΩ, $C = 25$ nF (use 22 nF → $f_c = 4.5$ kHz). The same two-component circuit, opposite justification.

### 4.4 LC filter (second order)

Series $L$, shunt $C$:

$$f_c = \frac{1}{2\pi\sqrt{LC}}, \qquad |H(f)| \approx \frac{1}{\sqrt{\left[1-(f/f_c)^2\right]^2 + (f/(Q f_c))^{2}}}$$

- $f_c$ — corner frequency ($\mathrm{Hz}$).
- $Q$ — quality factor of the LC section; without damping resistance $Q$ is ideally infinite (lossless), real coils have winding $R$.

**Roll-off:** −40 dB/decade (second order) — twice as steep as RC.

**How to use it:** Switching-supply output filter: $L = 10\ \mathrm{\mu H}$, $C = 22\ \mathrm{\mu F}$ → $f_c = 1/(2\pi\sqrt{10^{-5}\times2.2\times10^{-5}}) = 1/(2\pi\times1.48\times10^{-5}) = 10.7$ kHz. A 500 kHz switching ripple is $(500/10.7)^{2} \approx 2180$ times down in amplitude ≈ −67 dB — a textbook reason bucks use LC rather than RC (section 6).

### 4.5 Active filters

An op-amp plus R and C can realize low-pass, high-pass, band-pass and notch responses without bulky inductors, with gain and buffering. The Sallen–Key low-pass (second order):

$$H(s) = \frac{\omega_0^{2}}{s^{2} + 2\zeta\omega_0 s + \omega_0^{2}}, \qquad \omega_0 = \frac{1}{\sqrt{R_1 R_2 C_1 C_2}}$$

- $s$ — complex frequency variable, $s = \sigma + j\omega$ ($\mathrm{rad/s}$); evaluating on the $j\omega$ axis gives the frequency response.
- $\omega_0$ — natural (corner) angular frequency ($\mathrm{rad/s}$).
- $\zeta$ — damping ratio (section 3.6): $\zeta = 1/\sqrt{2}$ for Butterworth (maximally flat), $\zeta < 1/\sqrt{2}$ for Chebyshev (steeper transition, passband ripple), $\zeta > 1/\sqrt{2}$ for Bessel (flattest group delay).

**How to use it:** Second-order Butterworth at $f_0 = 1$ kHz: $\omega_0 = 6283$ rad/s; choose equal $R$ and derive $C$s: $R = 10$ kΩ, $C = 1/(2\pi\times10^{3}\times10^{4}) = 15.9$ nF (use 15 nF), gain 1.6 for Sallen–Key equal-component. Roll-off −40 dB/decade with no passband peaking. Multiple sections cascade to higher order: $n$ sections → −$20n$ dB/decade.

### 4.6 Filter order and roll-off (general)

$$\text{Asymptotic roll-off} = -20\,n\ \mathrm{dB/decade} = -6\,n\ \mathrm{dB/octave}$$

- $n$ — filter order (number of reactive elements / poles), dimensionless.
- dB/decade — attenuation change per 10× frequency change; dB/octave — per 2× frequency change.

**How to use it:** A 4th-order filter attenuates at −80 dB/decade: one decade above $f_c$ it is 10 000× down. To reject a 100 kHz switching spike from a 1 kHz signal band with a 4th-order filter whose $f_c = 2$ kHz: 100/2 = 50× above $f_c$ → 80·log₁₀(50) ≈ −136 dB. Whether that matters depends on the spur's original amplitude — filter math always pairs with a noise budget.

### 4.7 Bode plots

Magnitude in decibels and phase vs frequency (log scale):

$$|H|_{\mathrm{dB}} = 20\log_{10}|H(j\omega)|, \qquad \angle H(\omega) = \arctan\frac{\Im\{H\}}{\Re\{H\}}$$

- $|H|_{\mathrm{dB}}$ — magnitude response in decibels (dimensionless ratio → dB).
- $\Im$, $\Im$ — imaginary and real parts of the complex transfer function.

**How to use it:** $|H| = 0.707$ → $20\log_{10}(0.707) = -3.01$ dB (the cutoff). $|H| = 10$ → +20 dB (10× voltage gain). $|H| = 1/10$ → −20 dB. For the 1 kHz RC above: at 10 kHz, $|H| = 0.0995$ → $20\log_{10}(0.0995) = -20.0$ dB. Bode's gain-phase theorem also says a minimum-phase first-order roll-off of −20 dB/decade is accompanied by −90° total phase lag — phase margin in control loops (and signal group-delay distortion in filters) follows from the same curve.

### 4.7b Group delay

$$\tau_g(\omega) = -\frac{\mathrm{d}\phi}{\mathrm{d}\omega}$$

- $\tau_g$ — group delay, seconds ($\mathrm{s}$): the time delay experienced by a narrowband packet centred at $\omega$.
- $\phi$ — phase of $H(j\omega)$ (rad); $\omega$ — angular frequency (rad/s).

Constant group delay across a band = all frequency components delayed equally = waveform shape preserved (no dispersion). An RC low-pass has $\tau_g = \tau/(1+(f/f_c)^2)$ — delay *falls* with frequency, so a multi-frequency pulse's components arrive at different times and the pulse smears.

**How to use it:** first-order RC at DC ($f \ll f_c$): $\tau_g \approx RC = \tau$. With $f_c = 1$ kHz ($\tau = 159\ \mathrm{\mu s}$), a 100 Hz signal component is delayed 158 µs, a 900 Hz component only 88 µs — a 70 µs differential delay. For the vitals charts (content < 3 Hz, $f_c \gg 3$ Hz) $\tau_g$ is essentially constant and tiny — filters are chosen so the *displayed* waveform's timing is not distorted; a high-$Q$ or sharp-cutoff filter would instead smear transients and could shift apparent heart-beat timing by clinically misleading amounts.

### 4.8 Q, damping, and peaking

$$\zeta = \frac{1}{2Q}, \qquad \text{peak magnitude of 2nd-order LP} \approx Q \ \text{(for } Q > 1/\sqrt{2}\text{ near } \omega_0)$$

- $\zeta$ — damping ratio (dimensionless); $Q$ — quality factor.

**How to use it:** A filter with $Q = 5$ has $\zeta = 0.1$ and a resonant peak of roughly $Q$-related magnitude $1/(2\zeta) = 5$ (+14 dB) at $\omega_0$ — signals near $f_0$ are *amplified*, and the step response rings at frequency $\omega_0\sqrt{1-\zeta^{2}}$ with decay envelope $e^{-\zeta\omega_0 t}$. For vitals charting, ringing is unacceptable (it invents oscillations in the trace), so display smoothing uses moving averages or critically damped filters (section 9), never high-$Q$ sections.

### 4.9 Anti-aliasing requirement tied to Nyquist

The Nyquist–Shannon theorem (section 7) requires $f_s > 2B$ for band-limited signals of bandwidth $B$. Any content above $f_s/2$ folds back:

$$f_{\text{alias}} = |f - k\,f_s| \quad \text{for the integer } k \text{ minimizing the result}$$

Therefore an ADC's analog front end must low-pass filter to $B \le f_s/2$ before sampling. Practical design: set $f_c \approx 0.4\,f_s$ (a little below Nyquist) with enough order that stopband attenuation at the worst-case interferer meets the dynamic-range budget.

**How to use it:** Sampling at $f_s = 100$ Hz a signal that should contain only 0–40 Hz, but with a 60 Hz interference spike present: Nyquist = 50 Hz, so 60 Hz would alias to $|60 - 100| = 40$ Hz — indistinguishable from a real 40 Hz signal component. A 2nd-order RC with $f_c = 40$ Hz attenuates 60 Hz by $\sqrt{1+(60/40)^{2}}^{-2} \approx 1/3.25$ ≈ −10 dB — marginal. Push $f_c$ to 30 Hz and use a 4th order: attenuation $(\sqrt{1+4})^{-4} = 1/25$ ≈ −28 dB. The alias cannot be removed *after* sampling — filtering must happen in the analog domain (or the oversampled digital domain before decimation, section 9).

### 4.10 Filter design worksheet (anti-alias for a hypothetical front end)

Suppose we instrumented a raw LD6002 IF tap (we do not — section 7.6 — but the exercise is the exam question): signal band 0–5 Hz (vitals), sampling $f_s = 100$ Hz.

1. Nyquist = 50 Hz; target stopband: 50 Hz and above, where chirp/IF leakage and mains harmonics live.
2. Choose corner: $f_c = 0.4 f_s = 40$ Hz (transition band 40–50 Hz).
3. Choose order: mains at 50/60 Hz needs ≥ −40 dB → 2nd order (−40 dB/decade at 10× corner doesn't reach; at 60 Hz = 1.5× corner a 2nd order gives only $\left(\sqrt{1+1.5^2}\right)^{-2} = -10.9$ dB) → cascade two RC stages (with a buffer between, or Sallen–Key) → $-2\times10.9 = -22$ dB at 60 Hz; 3 stages → −33 dB.
4. Component values for $f_c = 40$ Hz: $RC = 1/(2\pi\times40) = 3.98$ ms; $R = 100$ kΩ → $C = 39.8$ nF → 39 nF (E24) or 47 nF giving 33.9 Hz.

**Take-away:** filter order is bought with components, active stages and phase delay; the practical art is specifying *how much attenuation at which interfering frequency* before choosing topology — never the reverse.

---

## 5. Diodes & Transistors at a Useful Level

### 5.1 The p-n junction

A p-n junction forms when p-type (hole-rich) and n-type (electron-rich) silicon meet: carriers diffuse across the junction and recombine, leaving a **depletion region** of fixed ionized dopant atoms with no mobile carriers — a built-in electric field opposing further diffusion. Equilibrium is reached when drift balances diffusion.

**Built-in potential:**

$$V_{bi} = \frac{kT}{q}\,\ln\!\left(\frac{N_A N_D}{n_i^{2}}\right)$$

- $V_{bi}$ — built-in (contact) potential, volts ($\mathrm{V}$); typically 0.6–0.9 V for silicon.
- $k$ — Boltzmann constant, $k = 1.381\times10^{-23}\ \mathrm{J/K}$.
- $T$ — absolute temperature, kelvin ($\mathrm{K}$); $q = e = 1.602\times10^{-19}\ \mathrm{C}$.
- $N_A$, $N_D$ — acceptor and donor doping concentrations ($\mathrm{cm^{-3}}$).
- $n_i$ — intrinsic carrier concentration of silicon, $n_i \approx 1.0\times10^{10}\ \mathrm{cm^{-3}}$ at 300 K.

**How to use it:** $N_A = N_D = 10^{17}\ \mathrm{cm^{-3}}$: $V_{bi} = 0.0259\times\ln(10^{34}/10^{20}) = 0.0259\times\ln(10^{14}) = 0.0259\times32.2 = 0.83$ V — the familiar ~0.8 V contact potential. It is *not* measurable as a terminal voltage (it is internal, cancelled by the meter's own junction), but it sets the forward-bias threshold: the external forward voltage must overcome it before significant current flows.

### 5.2 Diode equation (Shockley)

$$I_D = I_s\left(e^{V_D/(n V_T)} - 1\right), \qquad V_T = \frac{kT}{q} \approx 25.85\ \mathrm{mV\ at\ 300\ K}$$

- $I_D$ — diode current, amperes ($\mathrm{A}$).
- $I_s$ — reverse saturation current, amperes ($\mathrm{A}$); typically $10^{-12}$–$10^{-9}$ A for small-signal silicon diodes.
- $V_D$ — voltage across the diode, forward positive ($\mathrm{V}$).
- $n$ — ideality factor, dimensionless, 1–2 (1 for diffusion-dominated, 2 for recombination-dominated).
- $V_T$ — thermal voltage, volts ($\mathrm{V}$): the natural voltage scale of semiconductor junctions at temperature $T$.

**How to use it:** At $V_D = 0.7$ V, $n = 1$, 300 K: $I_D = I_s(e^{0.7/0.02585} - 1) = I_s(e^{27.1}) = I_s\times6\times10^{11}$. With $I_s = 1$ pA → $I_D = 0.6$ mA. A 60 mV increase to 0.76 V multiplies current by $e^{0.06/0.02585} \approx 10$ — **one decade of current per 60 mV** at room temperature. This exponential is why the "0.7 V forward drop" is a useful approximation: over any practical current range the diode voltage moves only tens of millivolts while current changes orders of magnitude. It is also why two diodes in parallel share current badly (a 10 mV mismatch doubles one diode's current) and why rectifiers are heat-sinked: $P = V_D I_D = 0.7\times1 = 0.7$ W per ampere conducted.

### 5.3 Rectification

- **Half-wave:** one diode passes the positive half-cycle; output frequency = input frequency; PIV (peak inverse voltage) ≥ $V_{peak}$.
- **Full-wave bridge:** four diodes; both half-cycles steered to the load; output ripple frequency = 2× line frequency; PIV ≥ $V_{peak}$; two diode drops in the path.

**How to use it:** 5 V AC-adapter secondary (7.1 V peak) full-wave rectified → 100 Hz ripple (from 50 Hz mains), then a 470 µF filter: ripple $V_{pp} \approx I/(2fC) = 0.5/(100\times4.7\times10^{-4}) = 10.6$ V — far too much, so a regulator is needed (section 6). At 1 kHz switching frequency the same capacitor gives $0.5/(2000\times4.7\times10^{-4}) = 0.53$ V. Rectification + smoothing + regulation is the complete linear-supply chain; the AMS1117 in this project performs the last stage.

### 5.4 Zener regulation

A diode biased into reverse breakdown at a designed voltage $V_Z$ holds an approximately constant voltage over a wide current range:

$$V_{out} = V_Z + I_Z\,r_z, \qquad R_s = \frac{V_{in} - V_Z}{I_Z + I_L}$$

- $V_Z$ — Zener breakdown voltage ($\mathrm{V}$); $I_Z$ — current through the Zener ($\mathrm{A}$).
- $r_z$ — dynamic (incremental) Zener resistance ($\Omega$): the slope of the V–I curve in breakdown.
- $R_s$ — series current-limiting resistor ($\Omega$); $I_L$ — load current ($\mathrm{A}$); $V_{in}$ — unregulated input ($\mathrm{V}$).

**How to use it:** 5 V rail → 3.3 V reference with a 3.3 V Zener, $I_Z = 10$ mA, load 1 mA: $R_s = (5 - 3.3)/0.011 = 155\ \Omega$ (use 150 Ω). Power in $R_s = 1.7^{2}/150 = 19$ mW; Zener power $= 3.3\times0.01 = 33$ mW. Zeners are simple but *inefficient* (the series resistor burns $V_{in}-V_Z$ continuously, just like a linear regulator) and noisy (reverse breakdown has shot noise); for the radar rail the AMS1117's active feedback gives better regulation at similar dissipation (section 6).

### 5.5 BJT as switch and amplifier

$$I_C = \beta\,I_B, \qquad V_{CE,sat} \approx 0.1\text{–}0.2\ \mathrm{V}, \qquad g_m = \frac{I_C}{V_T}$$

- $I_C$, $I_B$ — collector and base currents ($\mathrm{A}$).
- $\beta$ — current gain (dimensionless), typically 50–300 for small-signal BJTs.
- $V_{CE,sat}$ — collector-emitter saturation voltage ($\mathrm{V}$): the "on" drop when fully switched.
- $g_m$ — transconductance ($\mathrm{S}$ = A/V): how much collector current changes per volt of base-emitter drive.

**How to use it:** Switch a 100 mA LED load with $\beta = 100$: $I_B = 100\ \mathrm{mA}/100 = 1$ mA base drive; force $\beta_{forced} = 10$ for reliable saturation → $I_B = 10$ mA from a 3.3 V GPIO through $R_B = (3.3 - 0.7)/0.01 = 260\ \Omega$ (use 240 Ω). Dissipation in the saturated switch: $P \approx V_{CE,sat} I_C = 0.15\times0.1 = 15$ mW — cool. In the linear (active) region the same device would burn $V_{CE}I_C$ = e.g. 2 V × 0.1 A = 0.2 W — 13× hotter. Hence: switches spend their lives saturated or cut off, never in the middle, unless amplifying.

### 5.6 MOSFET as switch

$$I_D = 0 \ \ (V_{GS} < V_{th}), \qquad I_D \approx \frac{1}{2}\mu_n C_{ox}\frac{W}{L}(V_{GS}-V_{th})^{2} \ \ (V_{GS} > V_{th},\ \text{saturation})$$

In deep triode (ohmic) region a fully enhanced MOSFET behaves as a resistance $R_{DS(on)}$:

$$V_{DS} = I_D\,R_{DS(on)}, \qquad P_{cond} = I_D^{2}\,R_{DS(on)}$$

- $V_{GS}$, $V_{th}$ — gate-source voltage and threshold voltage ($\mathrm{V}$); typical logic-level $V_{th} = 1$–$2$ V, fully enhanced at $V_{GS} = 4.5$–$10$ V.
- $\mu_n$ — electron mobility ($\mathrm{m^2/V\cdot s}$); $C_{ox}$ — gate oxide capacitance per area ($\mathrm{F/m^2}$); $W/L$ — channel width/length ratio (dimensionless).
- $R_{DS(on)}$ — on-resistance ($\Omega$); modern power MOSFETs: 1–100 mΩ.

**How to use it:** A MOSFET with $R_{DS(on)} = 20$ mΩ switching 2 A: $P_{cond} = 4\times0.02 = 80$ mW, $V_{drop} = 40$ mV. Compare a BJT at $V_{CE,sat} = 0.2$ V: $P = 0.4$ W — five times worse. This is why power stages (buck converters, motor drivers) use MOSFETs, and why CMOS logic (the ESP32's own gates) has essentially zero static conduction: in the off state the channel is an open circuit, in the on state $R_{DS(on)}$ is small but no current flows *through the gate* (MOS gate oxide is an insulator — see next subsection).

### 5.7 Why ESP32 uses CMOS: charge and gate oxide

A CMOS inverter = PMOS pull-up + NMOS pull-down. The gate is a capacitor: oxide separates gate metal from channel. Steady state:

- Input high → NMOS on, PMOS off → output low; **no DC path** from $V_{DD}$ to ground.
- Input low → PMOS on, NMOS off → output high; again no DC path.

**Static power ≈ 0** (only subthreshold + gate-oxide leakage, typically µW–mW for a whole MCU at rest). Power is spent only while *switching*, charging and discharging load capacitances:

$$\boxed{P_{dyn} = \alpha\,C_L\,V_{DD}^{2}\,f}$$

- $P_{dyn}$ — dynamic switching power, watts ($\mathrm{W}$).
- $\alpha$ — activity factor (dimensionless, 0–1): fraction of clock cycles a node actually toggles; typical 0.1–0.5 for clocked logic, 1 for a free-running output.
- $C_L$ — total load capacitance being charged/discharged, farads ($\mathrm{F}$): gate oxide capacitance of the next stage + wiring parasitics; a typical MCU GPIO pin: 5–15 pF.
- $V_{DD}$ — supply voltage, volts ($\mathrm{V}$).
- $f$ — switching frequency, hertz ($\mathrm{Hz}$).

**How to use it (worked, realistic pin):** One GPIO driving $C_L = 10$ pF at $f = 100$ MHz, $V_{DD} = 3.3$ V, $\alpha = 1$:

$$P = 1 \times 10\times10^{-12} \times (3.3)^{2} \times 100\times10^{6} = 10^{-11}\times10.89\times10^{8} = 10.9\ \mathrm{mW}$$

Energy per full cycle (charge + discharge) $= C_L V^2 = 10.9$ pJ. Halving the supply to 1.65 V cuts this to 2.7 mW — the $V^2$ term is why dynamic voltage scaling saves power. At $\alpha = 0.1$ (more realistic for a data bus) the same pin averages 1.1 mW. ESP32-C3's WiFi radio, not its GPIOs, dominates active power (hundreds of mW), but the *principle* — power ∝ capacitance × voltage² × frequency — is the same everywhere in the chip, and it is why the firmware's choice to keep the CPU in light sleep between radar frames reduces both heat and supply noise.

### 5.8 Logic levels and pull-ups

CMOS input thresholds (ESP32-class, 3.3 V supply, per [ESP32-WROOM datasheet](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf)):

$$V_{IH} \ge 0.75\,V_{DD} \ (=2.48\ \mathrm{V}), \qquad V_{IL} \le 0.25\,V_{DD} \ (=0.83\ \mathrm{V}), \qquad V_{OH} \ge 0.8\,V_{DD}, \qquad V_{OL} \le 0.1\,V_{DD}$$

- $V_{IH}$/$V_{IL}$ — minimum high / maximum low input voltage ($\mathrm{V}$): anything above $V_{IH}$ is a logic 1, below $V_{IL}$ a logic 0; the gap between $V_{IL}$ and $V_{IH}$ is the **noise margin** (here ~1.65 V).
- $V_{OH}$/$V_{OL}$ — guaranteed output high/low levels ($\mathrm{V}$).

**Open-drain and pull-ups:** some buses (I²C, one-wire, interrupt lines) let devices only *pull low*; an external resistor returns the line high:

$$R_{P(\min)} = \frac{V_{CC} - V_{OL(\max)}}{I_{OL}}, \qquad t_r \approx 0.8473\,R_P C_b$$

- $R_P$ — pull-up resistance ($\Omega$); $V_{OL(\max)}$ — max low output voltage ($\mathrm{V}$); $I_{OL}$ — sink current the device must absorb at $V_{OL}$ ($\mathrm{A}$).
- $t_r$ — bus rise time from $V_{IL}$ to $V_{IH}$ ($\mathrm{s}$); $C_b$ — bus capacitance ($\mathrm{F}$).

**How to use it:** $V_{CC} = 3.3$ V, $V_{OL} = 0.4$ V, $I_{OL} = 3$ mA → $R_{P(\min)} = (3.3-0.4)/0.003 = 967\ \Omega$. Upper bound from rise time: I²C fast-mode requires $t_r < 300$ ns with $C_b = 100$ pF → $R_P < 300\ \mathrm{ns}/(0.8473\times100\ \mathrm{pF}) = 3.5\ \mathrm{k\Omega}$. Standard value 4.7 kΩ sits between the two bounds at 100 pF (giving $t_r = 0.8473\times4700\times10^{-10} = 398$ ns — fine for standard-mode 100 kHz, marginal for 400 kHz). Too small a pull-up wastes current ($3.3/1000 = 3.3$ mA per line, continuously); too large makes edges slow and the bus vulnerable to capacitive load. This trade-off (DC current vs RC speed) is the same one that limits any open-collector bus, and the reason I²C is short-range while UART (push-pull drivers, no pull-ups needed) runs happily on the FTDI leads in this project.

**Internal vs external pull-ups on ESP32-C3:** the C3's GPIOs offer weak internal pull-ups of $R_{PU} \approx 45\ \mathrm{k\Omega}$ ([ESP32 datasheet](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf)). **How to use it:** a 45 kΩ pull-up against 100 pF of line capacitance gives $\tau = 45\times10^{3}\times10^{-10} = 4.5\ \mathrm{\mu s}$ rise — comparable to a full UART bit period at 115200 (8.68 µs) and far too slow for any fast bus; the internal pull-up is fine for a slow button or BOOT-strapping level (section 8.6's GPIO9), never for a data bus. This is the quantitative content of the folk rule *"internal pull-ups are for strapping, external resistors are for buses."*

**Logic-level translation between 5 V and 3.3 V worlds:** if a 5 V peripheral's $V_{OH} = 5$ V drives a 3.3 V input rated $V_{IH,max} = V_{DD}+0.3 = 3.6$ V, the input's ESD diodes clamp and draw current $I = (5 - 3.6)/R_{series}$; with $R_{series} = 1\ \mathrm{k\Omega}$: 1.4 mA — tolerable but wasteful and noisy; proper fix is a level shifter or divider $R_1/R_2$ with $V_{out} = V_{in}R_2/(R_1+R_2)$: choose $R_1 = 2\ \mathrm{k\Omega}$, $R_2 = 3.3\ \mathrm{k\Omega}$ → 5 V maps to 3.13 V, safe for the 3.3 V input. The bench rule that avoids all of this: keep every UART in this project at 3.3 V logic (FTDI's VCCIO and the C3 are both 3.3 V) — voltage domains are a system-level choice made once, not a per-connection gamble.

---

## 6. Power Electronics for This Project

### 6.1 Linear regulator principle: pass element as a variable resistor

A linear regulator (LDO = low-dropout regulator) is a **controlled variable resistor** in series with the load. An error amplifier compares the output against a bandgap reference and drives the pass transistor's gate/base so that:

$$V_{out} = V_{ref}\left(1 + \frac{R_1}{R_2}\right) \quad \text{(adjustable version)}, \qquad V_{out} = V_{ref} \quad \text{(fixed version)}$$

- $V_{out}$ — regulated output voltage ($\mathrm{V}$); $V_{ref}$ — internal reference ($\mathrm{V}$), typically 1.25 V for 1117-class parts.
- $R_1$, $R_2$ — feedback divider resistors ($\Omega$).

Whatever voltage the pass element must drop, it dissipates as heat. There is no switching, no inductor, no ripple — just thermodynamics.

**Dropout voltage:** the minimum input–output difference at which regulation is maintained:

$$V_{dropout} = V_{in} - V_{out}\big|_{\min}, \qquad \text{AMS1117: } V_{dropout} \approx 1.2\ \mathrm{V\ at\ } 1\ \mathrm{A}$$

([UMW AMS1117 datasheet](https://www.umw-ic.com/static/pdf/97f48ff83d3c89a0ab54538a9382e2eb.pdf): "typical voltage dropout is only 1.2 V at 1A", $V_{dropout} = V_{BE} + V_{SAT}$ — the NPN+PNP pass stack's own junction drops.)

**How to use it:** 3.3 V output needs $V_{in} \ge 3.3 + 1.2 = 4.5$ V at full 1 A load. A 5 V USB/wall supply gives 1.7 V of headroom — adequate. A 3.7 V lithium cell cannot feed a 3.3 V AMS1117 at high current (3.7 − 3.3 = 0.4 V < 1.2 V dropout) — it would fall out of regulation as the battery sags. Choosing a regulator = checking dropout against the worst-case input.

### 6.2 Efficiency of a linear regulator

$$\boxed{\eta_{linear} = \frac{V_{out}}{V_{in}}} \qquad (\text{ignoring quiescent current } I_q)$$

- $\eta$ — efficiency (dimensionless, often %): output power divided by input power.
- $V_{in}$, $V_{out}$ — input and output voltages ($\mathrm{V}$).

Because $P_{out} = V_{out} I$ and $P_{in} = V_{in} I$ (same current flows through the pass element), the ratio is just the voltage ratio. Current cancels — efficiency of a linear regulator depends *only* on the voltage drop, not the load.

**How to use it:** 5 V → 3.3 V: $\eta = 3.3/5 = 66\%$ — 34 % of the input power is destroyed as heat regardless of load current. 12 V → 3.3 V: $\eta = 27.5\%$ — mostly a heater. This is the fundamental limitation that makes bucks attractive for large drops (section 6.6).

### 6.3 Power dissipated in a linear regulator

$$\boxed{P_{diss} = (V_{in} - V_{out})\,I_{out} + V_{in}\,I_q}$$

- $P_{diss}$ — power converted to heat in the regulator ($\mathrm{W}$).
- $I_{out}$ — load current ($\mathrm{A}$); $I_q$ — quiescent current drawn by the control circuitry ($\mathrm{A}$), ~5–10 mA for AMS1117 (usually negligible next to the load term).

**How to use it (the exam-style calculation):** AMS1117-3.3, $V_{in} = 5$ V, $I_{out} = 500$ mA:

$$P_{diss} = (5 - 3.3)\times0.5 = 1.7 \times 0.5 = 0.85\ \mathrm{W}$$

At 1 A: $P = 1.7$ W. Temperature rise with SOT-223 thermal resistance $\theta_{JA} \approx 75$ °C/W (with modest copper pour):

$$\Delta T = P_{diss}\,\theta_{JA} = 0.85 \times 75 \approx 64\ ^\circ\mathrm{C}$$

In a 25 °C room the junction sits near 89 °C — uncomfortably hot, close to the 125 °C thermal-shutdown limit at higher currents or ambient. **This is why heatsinking/copper area and rail choice matter**: the same chip at 100 mA dissipates 0.17 W → ΔT 13 °C → mild. Efficiency, dissipation, and thermal resistance must be checked together: $T_J = T_A + (V_{in}-V_{out})I\,\theta_{JA} < T_{J,\max}$.

### 6.4 Why the radar got its own ≥1 A AMS1117 rail

Three engineering reasons, all traceable to the equations above:

1. **Current budget.** The LD6002 module can draw bursts approaching 0.5–1 A during RF transmission cycles. A typical ESP32 devkit's onboard 3.3 V regulator is often rated 500 mA *total* for WiFi + MCU + peripherals; adding the radar risks exceeding it → brownout (section 6.7) or thermal shutdown of the devkit regulator — with the symptom of mysterious resets.
2. **Noise coupling into measurements.** Radar signal processing is a millivolt-scale problem (the vital signs are extracted from tiny phase changes in the reflected chirp). Any shared supply impedance $R_{shared}$ converts the digital return currents into voltage noise directly on the radar's supply: $V_{noise} = I_{spikes} R_{shared}$. With $I_{spikes} = 200$ mA and $R_{shared} = 100$ mΩ (breadboard + long wires), 20 mV of supply ripple sits on a rail whose noise budget for the internal ADC reference is far tighter. A dedicated AMS1117 with its own capacitor bank and short wiring isolates the radar's ground current path from the rest of the system.
3. **Headroom.** The dedicated rail (wall charger 5 V → AMS1117 → 3.3 V) delivers $I_{out}$ up to 1 A with $V_{in}-V_{out} = 1.7$ V > dropout, at $\eta = 66\%$ and $P_{diss} \le 1.7$ W — hot but manageable with copper pour, versus a shared rail that would be both current-starved and noise-coupled. The bench rule recorded in AGENTS.md — *"Radar on its own AMS1117 rail with ≥1 A; never power the radar from a devkit 3V3"* — is this calculation in one sentence.

### 6.5 Decoupling capacitors: bulk + 0.1 µF ceramic

Every IC's supply pin needs local charge storage. The canonical combination:

- **Bulk capacitor** (10–100 µF, electrolytic or tantalum/ceramic): reservoir for millisecond-scale and high-current demands; low-frequency impedance.
- **Local ceramic** (0.1 µF = 100 nF, sometimes + 1 µF): fast charge for nanosecond-scale digital switching edges; placed *directly at the power pin*.

**Why placed at the power pin — the inductance argument:** a PCB trace has inductance ~1 nH/mm. The impedance of the path from capacitor to pin:

$$Z_{path} = 2\pi f L_{path}$$

- $Z_{path}$ — inductive impedance of the connecting trace/via ($\Omega$).
- $L_{path}$ — path inductance ($\mathrm{H}$); $f$ — frequency of the current transient ($\mathrm{Hz}$).

**How to use it:** 10 mm of trace ≈ 10 nH. A digital load demanding a 100 mA edge in 10 ns corresponds to frequency content around $f \approx 0.35/t_r = 35$ MHz. Path impedance at 35 MHz: $Z = 2\pi\times3.5\times10^{7}\times10^{-8} = 2.2\ \Omega$. Voltage droop at the pin: $V = I Z = 0.1\times2.2 = 220$ mV — a 6.7 % collapse of a 3.3 V rail from *one* pin edge if the capacitor is 10 mm away. Move the cap to 1 mm (1 nH): $Z = 0.22\ \Omega$, droop 22 mV. Placement, not value, dominates high-frequency performance — which is the exam answer to *"why is 0.1 µF placed near the power pin?"*

**Capacitor impedance vs frequency (real capacitor with ESR and ESL):**

$$Z_C(f) = \mathrm{ESR} + j\left(2\pi f L_{ESL} - \frac{1}{2\pi f C}\right), \qquad f_{SRF} = \frac{1}{2\pi\sqrt{L_{ESL} C}}$$

- ESR — equivalent series resistance ($\Omega$) — dielectric and electrode losses.
- ESL — equivalent series inductance ($\mathrm{H}$) — package/lead inductance (~0.5–2 nH for 0402/0603 ceramics, 5–15 nH for electrolytics).
- $f_{SRF}$ — self-resonant frequency ($\mathrm{Hz}$): below it the part is capacitive ($|Z|$ falls with $f$); above it, inductive ($|Z|$ rises with $f$) — the capacitor stops working as a capacitor.

**How to use it:** 0.1 µF 0603 with $L_{ESL} = 1$ nH: $f_{SRF} = 1/(2\pi\sqrt{10^{-9}\times10^{-7}}) = 1/(2\pi\times10^{-8}) = 15.9$ MHz. At 1 MHz: $|Z_C| = 1/(2\pi\times10^{6}\times10^{-7}) = 1/0.628 = 1.59\ \Omega$; at 10 MHz: 0.159 Ω — until ESL takes over at 15.9 MHz, after which impedance rises (at 100 MHz: $2\pi\times10^{8}\times10^{-9} = 0.63\ \Omega$). A 10 µF bulk cap with $L_{ESL} = 5$ nH has $f_{SRF} = 1/(2\pi\sqrt{5\times10^{-9}\times10^{-5}}) = 1/(2\pi\times7.07\times10^{-7}) = 225$ kHz — great below 200 kHz, useless at 10 MHz. **Complementary pairs work because their usable bands are complementary**: bulk handles 1 kHz–200 kHz, 0.1 µF handles 200 kHz–15 MHz; above that only pin-package capacitance and planes remain. Ferrite beads bridge the upper decades (impedance ≈ 600 Ω @ 100 MHz typical).

**Rule of thumb recap:** ≥10 µF bulk per power entry + 0.1 µF ceramic per IC power pin (plus 1 µF for fast digital cores), all with short, wide, via-stitched paths — exactly the topology on the radar rail and the C3 board.

**AMS1117 output-capacitor stability (why the datasheet says 10–22 µF tantalum):** the regulator's feedback loop uses the output capacitor as part of its compensation; the loop's phase margin depends on the capacitor's impedance *at the loop crossover* (tens of kHz for AMS1117). Tantalum has moderate, temperature-stable ESR (~0.1–1 Ω) that provides a zero in the loop transfer function; a zero-ESR ceramic can make the loop underdamped and oscillate. ([EVVO/UMW AMS1117 datasheets](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6440/AMS1117-3.3.pdf): "requires an output capacitor for device stability… 22 µF tantalum covers all cases"; minimum 10 µF.) **How to use it:** on the radar rail, fit the specified 10–22 µF tantalum (or a ceramic with a small series resistance) at the regulator output, plus the ceramics at the *load* — regulator stability and load decoupling are two different jobs for two different capacitor banks.

**Placement rule, quantified:** target loop inductance for a decoupling capacitor is minimized by same-side placement and short vias; TI's layout guidance puts the cap within ~500 mil (12.7 mm) of the power pin and shows ~18 % loop-inductance reduction for 300 mil closer placement ([TI DRA7xx layout notes](https://www.ti.com/document-viewer/DRA782/datasheet/step-4-frequency-analysis-swps040-po0001)). Combined with the 10 mm-vs-1 mm droop example above: **every millimetre between the ceramic and the pin is nanohenries you pay for at every edge.**

### 6.6 LDO vs buck converter

**Buck (step-down switching regulator):** a switch chops $V_{in}$ into pulses, an LC filter smooths them:

$$D = \frac{V_{out}}{V_{in}} \ \text{(ideal, continuous conduction)}, \qquad \eta_{buck} \approx 85\text{–}95\%$$

- $D$ — duty cycle (dimensionless, 0–1): fraction of each switching period the high-side switch is on.

Output ripple:

$$\Delta V_{out} \approx \frac{\Delta I_L}{8 f_s C_{out}} + \Delta I_L\cdot \mathrm{ESR}, \qquad \Delta I_L = \frac{V_{out}(1-D)}{L f_s}$$

- $\Delta I_L$ — inductor ripple current, peak-to-peak ($\mathrm{A}$).
- $f_s$ — switching frequency ($\mathrm{Hz}$), typically 0.5–2 MHz for modern bucks.
- $C_{out}$ — output capacitance ($\mathrm{F}$); ESR — its equivalent series resistance ($\Omega$).

**How to use it:** 5 V → 3.3 V at 500 mA, $f_s = 500$ kHz, $L = 10\ \mathrm{\mu H}$, $C_{out} = 22\ \mathrm{\mu F}$, ESR = 5 mΩ:
- $D = 3.3/5 = 0.66$
- $\Delta I_L = 3.3\times(1-0.66)/(10^{-5}\times5\times10^{5}) = 1.122/5 = 0.22$ A
- Capacitive ripple: $0.22/(8\times5\times10^{5}\times2.2\times10^{-5}) = 0.22/88 = 2.5$ mV
- ESR ripple: $0.22\times0.005 = 1.1$ mV → total ≈ 3.6 mV

At 90 % efficiency the same 5 V→3.3 V, 500 mA conversion dissipates $P = V_{out}I(1/\eta - 1) = 1.65\times(1.111-1) = 0.18$ W — **5× less heat than the linear regulator's 0.85 W**. That is the trade:

| | Linear (AMS1117) | Buck |
|---|---|---|
| Efficiency | $V_{out}/V_{in}$ = 66 % | 85–95 % |
| Heat at 500 mA, 5→3.3 V | 0.85 W | 0.18 W |
| Output noise | essentially none (no switching) | mV-level ripple at $f_s$ and harmonics |
| Complexity/cost | 1 cap + 1 cap | inductor + diode/ sync FET + compensation |
| EMI | none | radiated/conducted switching noise |

**Why this project uses AMS1117 for the radar anyway:** the radar's own supply rejection and internal ADC tolerate a quiet linear rail far better than a chirping buck; the 0.85 W is acceptable with copper pour; and simplicity wins on a bench rig. bucks would be chosen if the input were 12 V or the current several amps.

### 6.7 Power integrity, brownout, inrush

**Brownout:** MCUs reset when $V_{DD}$ sags below a threshold. ESP32-class brownout detectors trip around 2.4–2.7 V (configurable). Symptom: resets that correlate with WiFi TX or radar bursts — the supply droops under a step load because regulator loop bandwidth (tens of kHz for AMS1117) cannot react to a 100 ns edge; only the decoupling caps hold the rail up (section 6.5). Diagnosis: scope the rail at the IC pin (not the regulator output!) during the burst.

**Inrush:** charging an empty bulk capacitor at power-on looks like a short:

$$I_{inrush} = \frac{V_{in}}{R_{path}}, \qquad E_{charge} = \frac{1}{2}C V^{2}$$

**How to use it:** 100 µF discharged, connected to 5 V through 0.2 Ω of connector/wire resistance: initial current $= 5/0.2 = 25$ A (limited only by path resistance and supply foldback) decaying with $\tau = RC = 0.2\times100\ \mathrm{\mu s} = 20\ \mathrm{\mu s}$. Total energy dumped: $\tfrac12\times10^{-4}\times25 = 1.25$ mJ — small, but 25 A through a USB connector's contact resistance can weld or oxidize contacts over many cycles, and it can trip the host port's current limit. Soft-start circuits, NTC thermistors, or staggered rail startup exist precisely for this.

**Power-distribution integrity chain (summary):** wall/USB source → bulk cap at entry → regulator with input/output caps → distributed plane → 0.1 µF at each pin → die/pin capacitance. Impedance of the PDN must stay below a target $Z_{target} = \Delta V_{allowed}/I_{transient}$ across the frequency range of interest. **How to use it:** allowing 100 mV droop for a 1 A transient → $Z_{target} = 0.1\ \Omega$ from DC to ~100 MHz; a single 0.1 µF at 15 MHz has 0.1 Ω only near its SRF, so multiple values in parallel (10 µF + 1 µF + 0.1 µF + planes) flatten the impedance curve — the "impedance vs frequency" view of decoupling.

**Mid-frequency impedance valley (the classic decoupling pitfall):** between the bulk cap's SRF (~100 kHz–1 MHz) and the 0.1 µF's SRF (~15 MHz), *both* capacitors may already be inductive or too small to hold the target — the PDN impedance peaks there. **How to use it:** 10 µF at 1 MHz: $|Z_C| = 1/(2\pi\times10^{6}\times10^{-5}) = 16\ \mathrm{m\Omega}$ ✓; but at 5 MHz with $L_{ESL} = 5$ nH: $|Z_L| = 2\pi\times5\times10^{6}\times5\times10^{-9} = 157\ \mathrm{m\Omega}$ ✗ — the bulk cap is now a 157 mΩ *inductor*. The 0.1 µF at 5 MHz: $|Z_C| = 32\ \mathrm{m\Omega}$ ✓ saves the day. Add a 1 µF (SRF ~5 MHz for 2 nH ESL) and the valley fills. This is why vendor reference designs list *three* values per rail — it is impedance-curve engineering (section 6.8's PSRR view is the regulator-side half of the same problem).

### 6.8 Power-supply rejection ratio (PSRR) and why ripple matters to the radar

$$\mathrm{PSRR} = 20\log_{10}\frac{\Delta V_{in}(f)}{\Delta V_{out}(f)}\ \ \mathrm{dB}$$

- PSRR — power-supply rejection ratio at frequency $f$ (dB): how much of the input ripple is attenuated before reaching the output.
- $\Delta V_{in}(f)$, $\Delta V_{out}(f)$ — input and output ripple amplitudes at frequency $f$ ($\mathrm{V}$).

Key property: PSRR *falls with frequency* — the error amplifier's loop gain (which does the rejecting) rolls off, and beyond the loop bandwidth the output capacitor alone filters (section 6.5). A typical LDO: 60–80 dB at 100 Hz, ~40 dB at 10 kHz, ~10 dB at 1 MHz, ≈0 dB beyond its loop crossover (tens of kHz for AMS1117).

**How to use it:** a buck upstream with 50 mV of ripple at 500 kHz feeding an LDO with PSRR ≈ 5 dB at 500 kHz: output ripple $= 50\ \mathrm{mV}/10^{5/20} = 50/1.78 = 28$ mV — the LDO barely helps at switching frequency! Only input/output capacitors (section 6.5) attenuate the 500 kHz component. This is exactly why the radar's rail choice matters: if its supply carried a buck's ripple, the internal ADC reference would see millivolts of 500 kHz noise that no LDO loop can remove — hence a quiet linear chain from a wall charger (section 6.4), and why bench power supplies are specified by ripple, not just by volts and amps.

### 6.9 System power budget (the whole bench)

$$P_{total} = \sum_i V_i I_i, \qquad I_{5V} = \sum_{\text{on 5 V}} I_i, \qquad \eta_{chain} = \frac{P_{useful}}{P_{drawn\ from\ wall}}$$

**How to use it (this project's bench):** wall charger 5 V:
- LD6002 radar via its AMS1117: up to 0.5–1 A bursts → budget 1 A (the "≥1 A rail" rule, section 6.4);
- ESP32-C3 node (USB CDC): active ~80–250 mA depending on WiFi (our firmware keeps WiFi off by default → ~80 mA);
- FTDI FT232RL + indicator LEDs: ~50 mA;
- Total worst case ≈ 1.33 A at 5 V = 6.7 W drawn; useful power delivered to electronics ≈ 3.3 V × (0.5 A + 0.08 A) ≈ 1.9 W plus FTDI's own 5 V draw — chain efficiency from wall to silicon ≈ 30–40 % because linear regulators burn the differences (section 6.2). A "5 V 2 A" wall wart covers it with margin; a 500 mA one would brown out during a radar burst — the arithmetic behind the hardware shopping list.

---

## 7. ADC Theory

### 7.1 Sampling theorem (Nyquist–Shannon) and a derivation sketch

**Theorem:** a continuous signal $x(t)$ band-limited to bandwidth $B$ hertz can be reconstructed exactly from samples taken at rate

$$\boxed{f_s > 2B}$$

- $f_s$ — sampling frequency ($\mathrm{Hz}$); $B$ — highest frequency component in the signal ($\mathrm{Hz}$); $2B$ — the **Nyquist rate**.

**Derivation sketch:** sampling multiplies by an impulse train $s(t) = \sum_n \delta(t - nT_s)$, $T_s = 1/f_s$. Multiplication in time = convolution in frequency: the sampled spectrum $\hat{X}_s(f) = \frac{1}{T_s}\sum_k X(f - kf_s)$ — the original spectrum $X(f)$ (nonzero only for $|f| \le B$) repeated at every multiple of $f_s$. If $f_s > 2B$, the replicas do **not overlap**: a low-pass filter at $B$ recovers $X(f)$ intact, hence $x(t)$ exactly. If $f_s \le 2B$, adjacent replicas collide — **aliasing** — and the overlapping tails add irreversibly; no digital processing can separate them afterward.

**Exact reconstruction (sinc interpolation):**

$$x(t) = \sum_{n=-\infty}^{\infty} x(nT_s)\,\operatorname{sinc}\!\left(\frac{t - nT_s}{T_s}\right), \qquad \operatorname{sinc}(u) = \frac{\sin(\pi u)}{\pi u}$$

- $x(nT_s)$ — sample values ($\mathrm{V}$, or whatever the signal's unit is); $T_s$ — sample period ($\mathrm{s}$).
- $\operatorname{sinc}$ — normalized sinc: each sample contributes a sinc-shaped interpolation kernel centred at its time stamp; the sum reconstructs the band-limited waveform exactly between samples.

**How to use it (intuition):** sample a 1 kHz sine at $f_s = 8$ kHz: 8 samples per cycle; the sinc sum of those 8 numbers per period reproduces the sine perfectly — including the value *between* samples, which was never measured. Every DAC (audio, radar chirp generators) and every chart renderer that "connects the dots with a smooth curve" is implicitly running a truncated version of this sum. The truncation (finite window) is exactly why real renderers show slight ripple — the same phenomenon as filter sidelobes (section 9.4).

**Aliasing demo with numbers:** $f_s = 100$ Hz. A 70 Hz input appears at $|70 - 100| = 30$ Hz in the output — a *different* signal than what was applied. A 90 Hz input → 10 Hz. A 130 Hz input → 30 Hz (same alias as 70 Hz: frequencies $f$ and $kf_s \pm f$ are indistinguishable). The mapping $f \mapsto |f - kf_s|$ is many-to-one: information above $f_s/2$ is folded, not lost quietly but *misrepresented as valid low-frequency content*.

**Aliasing table (worked, $f_s = 1$ kHz):**

| Input $f$ | Aliased $f_{out} = |f - k f_s|$ | Comment |
|---|---|---|
| 200 Hz | 200 Hz | below Nyquist (500 Hz) — correct |
| 490 Hz | 490 Hz | just under Nyquist — correct |
| 510 Hz | 490 Hz | folds down — **indistinguishable from 490 Hz** |
| 800 Hz | 200 Hz | folds onto the 200 Hz tone |
| 1200 Hz | 200 Hz | second Nyquist zone maps to same 200 Hz |
| 1990 Hz | 10 Hz | near-$f_s$ tone masquerades as DC-adjacent 10 Hz |

Any of the last four rows produces a 200 Hz (or 10 Hz) output *no digital filter can attribute to its true source* — the corruption is already in the samples. Anti-alias filtering (section 4.9) must reject rows 2–5 before the ADC.

**Effective noise bandwidth of an RC filter:** white noise of density $N_0$ ($\mathrm{W/Hz}$) passed through an RC low-pass has total output power $N_0 \times B_{ENBW}$ with

$$B_{ENBW} = \int_0^{\infty} |H(f)|^{2}\,\mathrm{d}f = \frac{1}{4RC} = \frac{\pi f_c}{2} \approx 1.57\,f_c$$

- $B_{ENBW}$ — equivalent (power) bandwidth ($\mathrm{Hz}$): the brick-wall bandwidth passing the same noise power.

**How to use it:** RC with $f_c = 1$ kHz: $B_{ENBW} = 1.57$ kHz — 57 % *more* noise than the naive "$f_c$" suggests. This matters when quoting SNR: a "1 kHz filter" admits 1.57 kHz of white noise. (The signal's own bandwidth may still be 1 kHz; the discrepancy is the filter's slowly decaying skirt: $|H|^2 = 1/(1+(f/f_c)^2)$ integrates to $f_c\pi/2$.) Practical example from this project: the radar's internal chirp/IF processing happens at MHz rates *inside* the module; the vital-signs frames it emits over UART are already decimated products of that internal ADC (section 7.6). Our 102.6 frames/s stream carries only <3 Hz information (section 9), so its Nyquist rate of 51.3 Hz is amply satisfied.

### 7.2 Quantization and the SNR formula

An $N$-bit ADC maps a full-scale range $V_{FS}$ onto $2^{N}$ levels with step size (LSB):

$$\Delta = \frac{V_{FS}}{2^{N}}$$

- $\Delta$ — quantization step / LSB size ($\mathrm{V}$); $N$ — resolution in bits; $V_{FS}$ — full-scale voltage range ($\mathrm{V}$).

Quantization error is bounded by $\pm\Delta/2$ and, for busy signals, well modeled as uniform on $[-\Delta/2, +\Delta/2]$ with rms value:

$$e_{q,\mathrm{rms}} = \frac{\Delta}{\sqrt{12}}$$

The rms of a full-scale sine is $V_{FS}/(2\sqrt2)$. Their ratio in dB:

$$\mathrm{SNR}_{ideal} = 10\log_{10}\frac{(V_{FS}/2\sqrt{2})^{2}}{\Delta^{2}/12} = 10\log_{10}\left(\frac{3}{2}\,2^{2N}\right)$$

$$\boxed{\mathrm{SNR} = 6.02\,N + 1.76\ \mathrm{dB}}$$

- $\mathrm{SNR}$ — signal-to-noise ratio for a full-scale sine input, decibels (dB).
- $6.02 = 20\log_{10}2$: each extra bit doubles the levels and adds 6.02 dB.
- $1.76 = 10\log_{10}(3/2)$: the sine-to-uniform-noise factor.

([Analog Devices MT-001](https://www.analog.com/media/en/training-seminars/tutorials/MT-001.pdf) and [MT-229](https://www.analog.com/media/en/training-seminars/tutorials/MT-229.pdf) give the full derivation.)

**How to use it (worked 12-bit):** $\mathrm{SNR} = 6.02\times12 + 1.76 = 72.24 + 1.76 = \mathbf{74.0\ dB}$. With $V_{FS} = 3.3$ V: $\Delta = 3.3/4096 = 806\ \mathrm{\mu V}$; quantization noise $= 806/\sqrt{12} = 233\ \mathrm{\mu V_{rms}}$; full-scale sine rms $= 3.3/(2\sqrt2) = 1.167$ V; ratio $= 1.167/2.33\times10^{-4} = 5008$ → $20\log_{10}(5008) = 74.0$ dB ✓. 16-bit: $6.02\times16+1.76 = 98.1$ dB — 40 dB (100×) better, purely from finer steps.

### 7.3 ENOB: effective number of bits

Real ADCs have thermal noise, distortion, reference noise and jitter beyond quantization. Measure SINAD (signal-to-noise-and-distortion, dB) and convert:

$$\boxed{\mathrm{ENOB} = \frac{\mathrm{SINAD} - 1.76}{6.02}}$$

- ENOB — effective number of bits (bits): the resolution an ideal ADC would need to match the real device's SINAD.
- SINAD — measured signal-to-noise-and-distortion ratio (dB).

**How to use it:** A "12-bit" ADC measuring 68 dB SINAD has $\mathrm{ENOB} = (68-1.76)/6.02 = 11.0$ bits — one full bit of the datasheet resolution is noise floor. A delta-sigma marketed as 24-bit with 100 dB SINAD: ENOB = (100−1.76)/6.02 = 16.3 bits — the "24 bits" are oversampled bit-stream resolution, not 24 clean bits. Always quote ENOB at a stated sample rate and input frequency ([ADI MT-003](https://www.analog.com/media/en/training-seminars/tutorials/MT-003.pdf)).

### 7.3b Oversampling: trading rate for resolution

Oversampling by factor $M$ (sampling at $M f_s$ and low-pass + decimating by $M$) spreads the *same* quantization noise power over $M\times$ more bandwidth, so the in-band noise drops by $\sqrt{M}$ in rms:

$$\mathrm{SNR}_{\text{oversampled}} = 6.02N + 1.76 + 10\log_{10}M\ \ \mathrm{dB}$$

- $M$ — oversampling ratio (dimensionless): $f_{sample}/(2B)$ relative to the minimum Nyquist rate.

**How to use it:** sample a 1 kHz-bandwidth signal at 65.536 kHz instead of 2 kHz: $M = 32.8 \approx 32$ → gain $10\log_{10}32 = 15$ dB ≈ 2.5 extra bits. Combined with a 12-bit ADC: 74 + 15 = 89 dB ≈ 14.5 effective bits. With *noise-shaped* delta-sigma modulators (first-order shaping pushes noise to high frequencies before decimation) the gain is $10\log_{10}M \times (2L+1)/... $ for order $L$ — much steeper, which is how 24-bit ΔΣ parts achieve ~20 ENOB. This is also the mathematical basis of *averaging* in section 9.4: averaging $N$ samples = decimating an $N\times$ oversampled stream.

### 7.4 Sample-and-hold and aperture jitter

A sample-and-hold (track/hold) captures the input at an instant and freezes it while the converter decides the bits. The capture is not instantaneous: the **aperture uncertainty** $t_j$ (rms jitter of the sampling instant) produces an amplitude error proportional to the signal's slope:

$$v_{err} = \left|\frac{dv}{dt}\right|_{\max} t_j, \qquad \left|\frac{dv}{dt}\right|_{\max} = 2\pi f_{in} V_{peak}$$

- $v_{err}$ — rms voltage error from jitter ($\mathrm{V}$); $t_j$ — rms aperture jitter ($\mathrm{s}$).
- $f_{in}$ — input frequency ($\mathrm{Hz}$); $V_{peak}$ — input amplitude ($\mathrm{V}$).

**How to use it:** 10 MHz sine at 1 V peak into a converter with $t_j = 10$ ps: slope $= 2\pi\times10^{7}\times1 = 6.28\times10^{7}$ V/s → $v_{err} = 6.28\times10^{7}\times10^{-11} = 0.63$ mV rms. Compare a 12-bit 3.3 V ADC's LSB = 0.81 mV (section 7.2): **jitter alone consumes most of an LSB at 10 MHz** — even a perfect 12-bit quantizer would be ruined by a 10 ps clock. Jitter-induced SNR: $\mathrm{SNR}_j = -20\log_{10}(2\pi f_{in} t_j)$ = $-20\log_{10}(6.28\times10^{7}\times10^{-11}) = -20\log_{10}(6.28\times10^{-4}) = 64$ dB. This is why high-speed ADCs demand low-jitter oscillators, and why the LD6002's internal MHz-rate sampling clock is the radar vendor's problem, not ours — we only ever see the post-processed frames.

Acquisition time: after hold, the S/H switch closes and the hold capacitor must charge to within ½ LSB of the input through the switch resistance: $\tau = R_{sw}C_{SH}$, needing ~9–10 τ for 12 bits — this bounds the ADC's maximum sample rate independently of conversion time.

### 7.5 SAR vs delta-sigma ADC

**SAR (successive-approximation register):** one sample-and-hold, then a binary search using an internal DAC and comparator: $N$ clock cycles for $N$ bits. One conversion per sample; input bandwidth can exceed $f_s/2$ (so the *analog* input still needs anti-aliasing); power scales with sample rate; moderate resolution (8–18 bit) at kSPS–MSPS. ([ADI: selecting the right ADC](https://www.analog.com/en/resources/technical-articles/selecting-the-right-adc-for-your-application.html), [TI SAR & Delta-Sigma basics](https://www.ti.com/content/dam/videos/external-videos/en-us/8/3816841626001/6273976070001.mp4/subassets/sar-delta-signma-adcs-understanding-basic-operation-presentation.pdf))

**Delta-sigma (ΔΣ):** oversamples at $K f_s$ (K = 64–256), noise-shapes quantization noise out of band, then decimates digitally to a lower output rate with high resolution. The averaging gives high linearity and built-in anti-aliasing relaxation (the digital decimation filter does the band-limiting *after* sampling — but only because the modulator's own front end still limits bandwidth). Ideal for low-bandwidth precision (weight scales, audio, sensor DC).

**How to choose (for this project's context):** neither is used by us directly — but if we added an analog front-end (e.g. reading a raw ECG or the radar's IF), a 12-bit 100 kSPS SAR with a 4th-order 40 kHz anti-alias would be the natural choice for a few-kHz signal; a 24-bit ΔΣ at 1 kSPS would be chosen for microvolt-level DC measurements. The radar modules integrate their own ADCs (next subsection).

### 7.6 Why the radar's internal ADC is never seen by us

The LD6002 is an FMCW vital-signs radar: it transmits a chirp, mixes the reflection with the transmitted signal to produce an IF (intermediate frequency) signal, and digitizes that IF at MHz rates with an internal ADC — typically SAR-class — then runs FFTs, phase extraction and heart/breath separation **on-chip**. The output presented to the world is not samples: it is *decoded frames* (TinyFrame packets at 115200 baud, section 8) containing heart rate in bpm, breath rate in rpm, distance in cm.

Consequences for our system:
- **No anti-aliasing design is needed on our side** — the analog band-limiting happened inside the radar before its ADC; the UART stream is already a decimated, validated product.
- **No ADC noise budget on our side** — quantization, jitter and SINAD of the radar's converter are vendor parameters affecting the *quality of the bpm number*, not anything we can calibrate in software.
- **Our "sampling" problem is purely the frame stream** — 102.6 frames/s of already-filtered values, treated as a discrete time series in section 9. The MHz IF, the chirp bandwidth, the FFT bin spacing: all invisible. This is a deliberate architectural boundary — one of the reasons the project uses complete radar modules instead of raw mmWave front ends.

### 7.7 Worked ADC chain budget (the calculation behind any ADC selection)

Composite converter performance, every term in dB:

$$\mathrm{SNR}_{total}^{-1} = \mathrm{SNR}_{quant}^{-1} + \mathrm{SNR}_{thermal}^{-1} + \mathrm{SNR}_{jitter}^{-1} + \mathrm{SNR}_{dist}^{-1} \ \Rightarrow \ \text{dB values subtract: } \mathrm{SNR}_{dB} = -10\log_{10}\!\sum_i 10^{-\mathrm{SNR}_{i,dB}/10}$$

Equivalently the strongest single impairment dominates: total is within 3 dB of the *worst* term.

**How to use it (design a 12-bit 100 kSPS acquisition):** 
- quantization (12 bit): 74.0 dB (section 7.2),
- thermal noise of a 1 kΩ source at room temp in 50 kHz ENBW: $V_n = \sqrt{4kTRB} = \sqrt{4\times1.38\times10^{-23}\times300\times10^{3}\times5\times10^{4}} = 2.9\ \mathrm{\mu V_{rms}}$; full-scale 3.3 V sine rms 1.17 V → 111 dB (negligible),
- jitter 10 ps at $f_{in} = 50$ kHz: $\mathrm{SNR}_j = -20\log_{10}(2\pi\times5\times10^{4}\times10^{-11}) = -20\log_{10}(3.14\times10^{-6}) = 110$ dB (negligible),
- THD of the driver: −80 dB.

Combined: $\approx -10\log_{10}(10^{-7.4} + 10^{-11.1} + 10^{-11} + 10^{-8}) \approx 73.9$ dB → **quantization-limited**, ENOB 11.98. Conclusion: at 12 bits and audio-band inputs, the ADC's own LSB size is the wall; to go further buy more bits, not a better oscillator. Reverse the example to 16 bits at 1 MHz input with 20 ps jitter: $\mathrm{SNR}_j = -20\log_{10}(2\pi\times10^{6}\times2\times10^{-11}) = -20\log_{10}(1.26\times10^{-4}) = 78$ dB < 98.1 dB quantization → now **jitter-limited**, and a cleaner clock buys real bits. That crossover — which term dominates — is the entire art of converter budgeting.

---

## 8. Digital Serial & Timing

### 8.1 Bits per second vs baud

$$\text{bit rate} = \text{baud} \times \log_2 M$$

- bit rate — information bits transmitted per second ($\mathrm{bit/s}$ or bps).
- baud — symbols transmitted per second (baud, sym/s).
- $M$ — number of distinct symbols per symbol period (dimensionless).

**How to use it:** UART is binary (two levels, $M = 2$): bit rate = baud exactly — 115200 baud = 115200 bit/s. QPSK ($M = 4$) at 115200 baud carries $115200\times2 = 230400$ bit/s. Confusing the two is a classic exam trap; on a UART line they coincide, which is why the terms are used interchangeably in the project's logs.

### 8.2 UART frame format and timing

One asynchronous frame (8N1 = 8 data bits, no parity, 1 stop bit):

1. **Idle:** line high (mark).
2. **Start bit:** one bit period low (space) — the falling edge that synchronizes the receiver.
3. **Data bits:** 8 bits, **LSB first**.
4. **Parity bit (optional):** even/odd — single-bit error detection; our link uses **none** (checksums in the packet layer do that job).
5. **Stop bit(s):** one (or two) bit periods high — returns line to idle and gives the receiver a guaranteed edge for the next start.

Bit period:

$$T_b = \frac{1}{\text{baud}}$$

**How to use it:** 115200 baud → $T_b = 1/115200 = 8.68\ \mathrm{\mu s}$. An 8N1 frame = 10 bit periods = $86.8\ \mathrm{\mu s}$ per byte → raw capacity $= 115200/10 = 11\,520$ bytes/s. The measured LD6002 stream is 1702 B/s (102.6 frames/s × ~17 bytes) → utilization $= 1702/11520 = 14.8\%$ of the link — 6.8× headroom. **Why 115200 was chosen:** it is the slowest standard rate that carries the stream with large margin for bursts (10 valid frames per message group arrive back-to-back: 10 frames × 17 B × 10 bits = 1700 bits = 14.8 ms of line time, against a frame group period of ~97 ms — no overrun risk), it is universally supported by USB-serial bridges and by the radar's fixed firmware, and it keeps edge rates slow enough (≈10 MHz spectral content) to run on short soldered wires without transmission-line effects.

Timing diagram (ASCII): line stays at logic 1; a 0 starts each byte; 8 sampled bits; back to 1:

```
idle  |<start>| D0 D1 D2 D3 D4 D5 D6 D7 |<stop> idle
 1  ____|_____|__|__|__|__|__|__|__|__|__|‾‾‾‾‾‾‾‾
      0      b0 b1 ... b7                 1
      |<------------ 10 × Tb ------------>|
```

**When is a UART wire a transmission line?** Rule: if the one-way propagation delay $\tau_p$ exceeds ~⅓ of the signal rise time $t_r$, reflections matter and termination is needed ([lumped vs distributed criterion](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html)). Propagation on PCB/wire ≈ 5–7 ns/m.

**How to use it:** FTDI/CH34x UART edges: $t_r \approx 50$ ns → lumped if $\tau_p < 17$ ns → wire length < ~3 m. Our wires: 5–20 cm → $\tau_p < 1.4$ ns ≪ 17 ns — **strictly lumped**, no termination, no reflections worth naming. Had the link been a 20 m RS-485 run at the same edge rate, $\tau_p \approx 140$ ns > 17 ns → terminate with the 120 Ω characteristic impedance or watch ringing corrupt bits. Same signal, different geometry, different physics — the reason the project's "short and soldered" wires (section 10.3) are an EMC *and* a signal-integrity decision.

### 8.3 16× oversampling receiver

The receiver runs a clock at 16× the nominal baud rate:

$$f_{os} = 16 \times \text{baud} \quad (115200 \times 16 = 1.8432\ \mathrm{MHz})$$

On the start-bit falling edge it counts 8 ticks (half a bit) to land at the **center** of the start bit, verifies it is still low (rejects noise glitches), then counts 16 ticks per bit — always sampling at bit centers, where the eye is widest. Many UARTs vote 2-of-3 around the center sample for extra noise immunity ([Infineon UART component](https://www.infineon.com/assets/row/public/documents/cross-divisions/396/infineon-component-uart-v2.50-software-module-datasheets-en.pdf); [TI UART overview](https://www.ti.com/content/dam/videos/external-videos/zh-tw/9/3816841626001/6313217959112.mp4/subassets/uart_protocol_overview_and_error_sources_0.pdf)).

**How to use it (why 16× and not 2×):** start-edge detection uncertainty is one oversampling tick $= T_b/16 = 6.25\%$ of a bit. Sampling at the center leaves ±50 % margin; combined with baud mismatch (next subsection) the budget must fit inside ±(50 % − 6.25 %). At 8× oversampling the edge uncertainty doubles to 12.5 % — halving the timing margin — which is why 16× is the standard choice, and why ST's USART offers 8× only for high baud rates where the absolute tick is still fine.

### 8.4 Bit error rate vs SNR (Q-function)

For coherent BPSK over an additive white Gaussian noise channel:

$$\boxed{\mathrm{BER_{BPSK}} = Q\left(\sqrt{\frac{2E_b}{N_0}}\right)}, \qquad Q(x) = \frac{1}{\sqrt{2\pi}}\int_x^{\infty} e^{-t^{2}/2}\,\mathrm{d}t$$

- BER — bit error rate (dimensionless): fraction of bits received wrong.
- $E_b$ — energy per bit ($\mathrm{J}$); $N_0$ — noise power spectral density ($\mathrm{W/Hz}$); $E_b/N_0$ — the normalized SNR per bit (dimensionless, usually dB).
- $Q(x)$ — Gaussian tail probability: the chance a standard normal exceeds $x$.

([Wikipedia: bit error rate](https://en.wikipedia.org/wiki/Bit_error_rate); [Baylor ELC4350 handout](https://web.ecs.baylor.edu/faculty/dong/elc4350/DigitalModulation_Handout.pdf))

**How to use it:** $E_b/N_0 = 10.5$ dB → linear 11.22 → $\sqrt{2\times11.22} = 4.74$ → $Q(4.74) \approx 10^{-6}$: one error per million bits. At 115200 bit/s that is an error every 8.7 seconds if it were an RF link. **UART is not BPSK over AWGN** — it is baseband NRZ over a short wire with huge voltage margins — but the Q-function result explains two project realities: (a) why a wired UART with clean grounds runs at effectively zero BER for months (SNR ≈ 40 dB+ → $Q$ underflows to negligible), and (b) why any real-world bit errors we *do* see must come from something other than thermal noise: ground bounce, EMI bursts, baud mismatch or buffer overruns (section 10, deterministic vs stochastic).

**Working the Q-function (table):**

| $E_b/N_0$ (dB) | $\sqrt{2E_b/N_0}$ | BER $= Q(\cdot)$ |
|---|---|---|
| 0 | 0 | $5\times10^{-1}$ |
| 6 | 3.46 | $2.7\times10^{-4}$ |
| 9.6 | 4.28 | $9.6\times10^{-6}$ |
| 10.5 | 4.74 | $1.1\times10^{-6}$ |
| 13 | 5.68 | $6.6\times10^{-9}$ |

Approximation for hand calculation: $Q(x) \approx e^{-x^{2}/2}/(x\sqrt{2\pi})$ for $x \gtrsim 3$. **How to use it:** a link needing BER $< 10^{-5}$ must operate above ~9.6 dB $E_b/N_0$; add 6 dB of margin for fading/interference → design for ~16 dB. For the project's TTL UART: measured SNR of a 3.3 V swing against ~1 mV of noise is ≈ 70 dB → BER astronomically below any countable rate — confirming that observed errors would indicate *structural* faults (section 10.7), not Gaussian noise.

### 8.5 Clock accuracy: ppm, crystal tolerance, baud mismatch

Both ends derive baud from their own clocks; relative error accumulates across the frame:

$$\varepsilon_{frame} \approx N_{bits} \times \left|\frac{f_{TX} - f_{RX}}{f_{nom}}\right| \quad \text{(must stay} < 0.5\ \text{bit)}$$

- $\varepsilon_{frame}$ — sampling-point drift at the last bit, in bit-periods (dimensionless).
- $N_{bits}$ — bits from start edge to the last sampled bit (9.5 for 8N1).

**How to use it:** 8N1 → $N = 9.5$; tolerance $\varepsilon < 0.5/9.5 = 5.3\%$ — split between the two ends, roughly ±2.6 % each in the worst case. Common cheap crystals are ±50–100 ppm = ±0.005–0.01 %, i.e. **500× inside budget**: $115200\times100\times10^{-6} = 11.5$ baud error, negligible. A *wrong* baud setting (e.g. 9600 vs 115200) is a 12× error → every frame garbles; a marginal mismatch of 3–4 % (e.g. one end at 115200, other at 110500 from a wrong clock divider) produces intermittent, position-dependent corruption — the last data bits fail first, stop bit reads as garbage → "framing error". **Why baud mismatch garbles:** the receiver's sample points walk out of the bit centers by $\varepsilon_{frame}$ bits; once drift exceeds half a bit it samples the *neighboring* bit's level.

### 8.6 USB CDC vs FTDI bridge

Two ways the byte stream reaches the PC:

- **FTDI FT232RL (COM11, the LD6002 link):** a dedicated USB–UART chip. The radar's UART TX/RX connect to the FTDI; the FTDI's own crystal drives baud generation; Windows loads a driver and exposes a COM port. Robust, isolates the radar from USB protocol details.
- **USB CDC on the ESP32-C3 (COM9):** the C3 implements USB Full-Speed device firmware-side; *the MCU's own clock* generates baud for the USB packets; no external bridge chip. VID 0x303A identifies it (used by the app's auto source detection).

**DTR/RTS auto-reset gotcha:** classic ESP32 boards wire the bridge's DTR and RTS to EN (chip enable / reset) and the boot-strapping pin (GPIO0 on ESP32, **GPIO9 on ESP32-C3**), so `esptool` can enter the download bootloader by toggling modem-control lines ([Espressif: boot mode selection](https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html): "esptool resets ESP32 automatically by asserting DTR and RTS… connected to GPIO9 and EN pins"; "ESP32 will enter the serial bootloader when GPIO0 [C3: GPIO9] is held low on reset"). Consequence observed on this bench: **opening COM9 asserts DTR/RTS and resets the C3** — counters restart, the node re-enumerates, and a naive app sees a stream gap. The project treats this as normal behavior (the reconnect/backoff logic in `main_window.py` absorbs it) rather than a bug. It does *not* affect COM11: the FTDI-to-LD6002 path has no such wiring — the radar's UART is a dumb link with no boot pins.

**Flow control absence:** the link runs without RTS/CTS or XON/XOFF. Justified by arithmetic: capacity 11 520 B/s vs demand 1702 B/s (14.8 %); a host-side reader stall would need to exceed the OS/USB buffer depth before bytes are lost — USB CDC buffers and pyserial's internal queue absorb seconds of Python-GIL stalls. The byte counter and checksum statistics in the diagnostics panel are the *software* substitute for hardware flow control: any loss shows up immediately as a counter mismatch (section 10).

### 8.7 Framing error probability and parity

With per-bit BER $p$ and an $N$-bit frame (start + data + parity + stop):

$$P_{\text{frame error}} = 1 - (1-p)^{N} \approx N p \ \ \text{for small } p$$

- $P_{\text{frame error}}$ — probability at least one bit in the frame is wrong (dimensionless); $N$ — bits per frame (10 for 8N1); $p$ — bit error rate.

Parity adds one bit and detects all *odd* bit-error counts within a frame; the probability of an undetected (even-count) error is

$$P_{\text{undetected}} = \sum_{k\ \text{even},\,k\ge2} \binom{N}{k} p^{k}(1-p)^{N-k} \approx \binom{N}{2}p^{2}$$

**How to use it:** at $p = 10^{-6}$, 8N1: $P_{frame} \approx 10\times10^{-6} = 10^{-5}$ — one bad frame per 100 000 frames ≈ every 16 minutes at 102.6 fps. With parity, undetected $\approx \binom{11}{2}p^{2} = 55\times10^{-12}$ — effectively zero. **Why this project skips parity:** the packet layer already carries header and payload XOR checksums (stronger than parity — they detect multi-bit errors and most burst errors), so UART parity would be redundant bits on an already-protected link; the observed 0/1550 checksum failures (section 10.6) is the end-to-end evidence that the layered scheme works. Layered defense: parity protects *bits*, checksums protect *packets*, counters protect *streams*.

---

## 9. Signal Processing Essentials for the App

### 9.1 Sampling of the vitals time series

The app receives $f_s = 102.6$ frames/s of heart, breath and distance values. Nyquist check:

$$f_s = 102.6\ \mathrm{Hz} \;\Rightarrow\; f_{Nyquist} = \frac{f_s}{2} = 51.3\ \mathrm{Hz}$$

Physiological bands: heart 40–180 bpm $= 0.67$–$3$ Hz; breath 4–40 rpm $= 0.067$–$0.67$ Hz. Margin: $51.3/3 = 17\times$ above the highest physiological frequency — **massive oversampling**. The frame stream is safe against aliasing in its own right; the only aliasing risk is introduced later by the app's own decimation for display (next subsection).

### 9.2 Rolling windows

A rolling (sliding) window of the last $W$ seconds keeps statistics local and bounded:

$$\bar{x}_{k} = \frac{1}{N}\sum_{i=0}^{N-1} x_{k-i}, \qquad N = \lceil W f_s \rceil$$

- $\bar{x}_k$ — windowed mean at frame $k$; $x_{k-i}$ — sample $i$ frames ago; $N$ — window length in samples; $W$ — window duration ($\mathrm{s}$).

**How to use it:** $W = 60$ s (the `RollingSeries` horizon in `model.py`): $N = 60\times102.6 = 6156$ frames ≈ 6156 × 17 B ≈ 105 kB of history per channel — trivial memory, and every KPI (mean/min/max) is a single pass over a numpy slice with cached arrays. The window sets the *time resolution of the statistics*: a 60 s mean of heart rate cannot respond faster than ~60 s, which matches the physiological smoothing we want (heart rate variability is meaningful over 10 s+), while the raw chart still plots every frame.

**Mean-variance trade of a finite window:** averaging $N$ samples of white noise with variance $\sigma^2$ reduces the *estimate's* variance to $\sigma^2/N$ — the standard error:

$$\sigma_{\bar{x}} = \frac{\sigma}{\sqrt{N}}$$

- $\sigma_{\bar{x}}$ — standard deviation of the windowed mean (same unit as $x$).

**How to use it:** raw per-frame heart-rate readings with $\sigma = 3$ bpm (radar jitter): a single frame has ±3 bpm; the 60 s mean of 6156 frames has $\sigma_{\bar{x}} = 3/\sqrt{6156} = 0.04$ bpm — statistically trivial, but *biased* if the underlying rate is trending (the mean lags the trend by ~$W/2$). Windows are therefore chosen for the **trend timescale** of interest: KPI cards use long windows (stable readout), charts show raw data (full dynamics), and staleness rules (3 s in `model.py`) decide when *any* of it is too old to display — noise reduction never justifies showing stale numbers.

### 9.3 Downsampling/decimation and anti-aliasing when charting

Plotting 102.6 points/s × 60 s = 6156 points into a ~1000-pixel-wide chart wastes CPU and produces visual moiré. Decimating by integer $M$ requires low-pass filtering to $f_s/2M$ first (section 4.9):

$$\text{choose } M \text{ s.t. } f_{out} = \frac{f_s}{M}, \qquad f_{c,\text{AA}} \le \frac{f_{out}}{2}$$

**How to use it:** display target 10 Hz: $M = 10$ (102.6 → 10.26 Hz), anti-alias cutoff ≤ 5.13 Hz. With $R = 10$ kΩ: $C = 1/(2\pi\times10^{4}\times5) = 3.18\ \mathrm{\mu F}$ → use 3.3 µF (standard) giving $f_c = 4.8$ Hz. For a *chart* the practical alternative is no filter at all but honest decimation of a signal whose content is already < 3 Hz (section 9.1): at 10 Hz output, Nyquist is 5 Hz > 3 Hz maximum content — aliasing is negligible without a filter. The rule to remember: **decimate only after confirming the signal's real bandwidth is below the new Nyquist**, or filter first.

### 9.4 Moving average vs Kalman filter

**Moving average (MA):**

$$y_k = \frac{1}{N}\sum_{i=0}^{N-1} x_{k-i}$$

- $y_k$ — smoothed output at frame $k$; $N$ — window length (samples).

Properties: for white input noise with variance $\sigma^2$, output variance $= \sigma^2/N$ (noise reduced by $\sqrt{N}$); group delay $= (N-1)/(2f_s)$ seconds; frequency response $|\mathrm{sinc}|$-shaped with sidelobes (some frequencies leak through). **How to use it:** $N = 8$ at 102.6 Hz: noise ÷ $\sqrt8 = 2.83$, delay $= 7/(2\times102.6) = 34$ ms, first null at $f_s/N = 12.8$ Hz. Cheap, predictable, no model — but the delay is fixed and it does not estimate *velocity*, only smooths *position*.

**Moving-average frequency response (why the nulls matter):**

$$H_{MA}(f) = \frac{1}{N}\left|\frac{\sin(\pi N f/f_s)}{\sin(\pi f/f_s)}\right| \quad (\text{Dirichlet kernel}), \qquad f_{\text{null},k} = \frac{k f_s}{N},\ k=1,2,\dots$$

**How to use it:** $N = 8$, $f_s = 102.6$ Hz: nulls at 12.8, 25.7, 38.5, 51.3 Hz… — the MA is a comb that *annihilates* periodic interference at exactly those frequencies but only attenuates (not removes) everything between. If the radar supply ripple appeared as a 12.8 Hz modulation of the heart-rate series, an 8-frame moving average would suppress it to zero — a lucky coincidence of parameters, not a design guarantee. First sidelobe: −13.3 dB (the classic rectangular-window sidelobe level) — poor out-of-band rejection compared to a Hamming-windowed FIR or a Kalman. Lesson: moving average is a *boxcar window*; know its transfer function before trusting it to remove a specific interferer.

**Exponential moving average (EMA) — the recursive cousin:**

$$y_k = (1-\alpha)\,y_{k-1} + \alpha\,x_k, \qquad \tau_{EMA} \approx \frac{1-\alpha}{\alpha}\,T_s, \qquad \alpha = \frac{T_s}{T_s + \tau_{target}}$$

- $\alpha$ — smoothing factor (dimensionless, 0–1); $T_s$ — sample period ($\mathrm{s}$); $\tau_{target}$ — desired time constant ($\mathrm{s}$).

**How to use it:** want a 1 s time constant at $T_s = 1/102.6 = 9.75$ ms: $\alpha = 0.00975/(1+0.00975) = 0.00966 \approx 1/104$ — average of ~104 samples' worth of memory, equivalent to MA with $N \approx (2-\alpha)/\alpha \approx 206$. Equivalent noise bandwidth: $B_{EMA} = \alpha f_s/(2(2-\alpha)) = 0.00966\times102.6/3.98 = 0.25$ Hz — a sub-hertz smoother suitable for a heart-rate trend line. The EMA is a special case of the 1-D Kalman with fixed gain $K = \alpha$ and implicit $q/r$ ratio; the Kalman's only advantage is *adapting* $K$ when $q$ or $r$ change (section 9.4).

**1-D Kalman filter — derivation of the gain.** Model: constant state plus process noise $w_k \sim \mathcal{N}(0, q)$, measurement $z_k = x_k + v_k$ with $v_k \sim \mathcal{N}(0, r)$.

*Predict:*

$$\hat{x}_k^- = \hat{x}_{k-1}, \qquad P_k^- = P_{k-1} + q$$

- $\hat{x}_k^-$ — a priori (predicted) state estimate ($\mathrm{cm}$, or whatever unit).
- $P_k^-$ — a priori estimate error variance (unit²): how uncertain the prediction is.
- $\hat{x}_{k-1}$ — previous posterior estimate; $q$ — process-noise variance (unit² per step): how much the true state may wander between steps.

*Update (the gain derivation):* form the estimate as a blend of prediction and measurement,

$$\hat{x}_k = \hat{x}_k^- + K\,(z_k - \hat{x}_k^-)$$

The posterior error is $x_k - \hat{x}_k = (1-K)(x_k - \hat{x}_k^-) - K v_k$; with uncorrelated prediction error (variance $P^-$) and measurement noise (variance $r$):

$$P = \mathbb{E}[(x-\hat{x})^2] = (1-K)^2 P^- + K^2 r$$

Minimize: $\mathrm{d}P/\mathrm{d}K = -2(1-K)P^- + 2Kr = 0 \;\Rightarrow\; K(P^- + r) = P^-$:

$$\boxed{K = \frac{P^-}{P^- + r}}, \qquad \hat{x}_k = \hat{x}_k^- + K(z_k - \hat{x}_k^-), \qquad P_k = (1-K)\,P_k^-$$

- $K$ — Kalman gain (dimensionless, 0–1): the optimal weight given to the *new measurement*; $1-K$ is the weight on the prediction.
- $z_k$ — measurement at step $k$ (unit); $r$ — measurement-noise variance (unit²).

Sanity of the result: $K \to 1$ when $r \ll P^-$ (trust the measurement completely — e.g. first sample with huge prior uncertainty); $K \to 0$ when $r \gg P^-$ (ignore the noisy measurement and keep predicting). Substituting $K$ back: $P = P^- r/(P^- + r)$ — the harmonic combination of the two uncertainties, always smaller than either: **every measurement, however noisy, shrinks uncertainty**.

This blend form has an equivalent interpretation: with two independent estimates $\hat{x}_1$ (variance $\sigma_1^2$) and $\hat{x}_2$ (variance $\sigma_2^2$), the minimum-variance weighted average weights each by the *other's* variance: $\hat{x} = (\sigma_2^2 \hat{x}_1 + \sigma_1^2 \hat{x}_2)/(\sigma_1^2+\sigma_2^2)$ — the Kalman gain is exactly that weighting with $\sigma_1^2 = P^-$, $\sigma_2^2 = r$ ([JMU CS354 notes](https://w3.cs.jmu.edu/spragunr/CS354_F22/lectures/kalman_filter/kalman.pdf); the matrix form minimizes $\mathrm{tr}(\mathbf{P})$ — [Welch & Bishop TR95-041](https://www.cs.utexas.edu/~pstone/Courses/395Tfall05/readings/Welch+Bishop-TR-95.pdf)).

**Steady-state gain:** iterating $P_{k} = (P_k^- )r/(P_k^- + r)$ with $P_k^- = P_{k-1} + q$ converges to the fixed point of $P = ((P+q)r)/(P+q+r)$, i.e. the positive root of

$$P^2 + qP - qr = 0 \;\Rightarrow\; P_\infty = \frac{-q + \sqrt{q^2 + 4qr}}{2}$$

**How to use it:** $q = 0.1$ cm², $r = 1.0$ cm² → $P_\infty = (-0.1 + \sqrt{0.01+0.4})/2 = (-0.1+0.640)/2 = 0.27$ cm², $K_\infty = (0.27+0.1)/(0.27+0.1+1.0) = 0.37/1.37 = 0.27$. The filter has converged to "trust the prediction 73 %, the measurement 27 %" every step — a fixed low-pass smoother whose bandwidth is set by the ratio $q/r$. Changing sensor quality ($r$) or target dynamics ($q$) re-tunes the filter automatically; a moving-average filter would need manual $N$ changes to do the same ([kalmanfilter.net](https://kalmanfilter.net/kalman1d_pn.html)).

**Numeric worked example (LD6002-style range, cm):** prior after prediction $\hat{x}^- = 25.0$ cm, $P^- = 4.0$ cm²; sensor noise $r = 1.0$ cm²; fresh reading $z = 26.5$ cm.

$$K = \frac{4.0}{4.0+1.0} = 0.80, \qquad \hat{x} = 25.0 + 0.80(26.5 - 25.0) = 26.2\ \mathrm{cm}, \qquad P = (1-0.80)\times4.0 = 0.80\ \mathrm{cm^2}$$

Uncertainty dropped 4.0 → 0.80 cm² in one step. Next step with $q = 0.1$: $P^- = 0.9$; reading $z = 26.0$: $K = 0.9/1.9 = 0.474$; $\hat{x} = 26.2 + 0.474(26.0-26.2) = 26.11$ cm; $P = 0.526\times0.9 = 0.47$ cm². The gain shrinks as certainty grows — the filter naturally trades responsiveness for smoothness.

### 9.5 Why `fusion.py` uses a 4-state CV Kalman $(x, y, v_x, v_y)$

The LD2450 reports *positions*; to coast through missed detections and to fuse the LD6002's *range*, velocity must be part of the state. Constant-velocity (CV) model with state $\mathbf{x} = [x,\ y,\ v_x,\ v_y]^{\mathsf{T}}$:

$$\mathbf{x}_k = \mathbf{F}\,\mathbf{x}_{k-1} + \mathbf{w}_k, \qquad \mathbf{F} = \begin{bmatrix} 1 & 0 & \Delta t & 0 \\ 0 & 1 & 0 & \Delta t \\ 0 & 0 & 1 & 0 \\ 0 & 0 & 0 & 1 \end{bmatrix}, \qquad \mathbf{z}_k = \mathbf{H}\mathbf{x}_k + \mathbf{v}_k$$

- $\mathbf{x}_k$ — state vector ($\mathrm{m}$, $\mathrm{m/s}$): position and velocity in the radar's x–y frame.
- $\mathbf{F}$ — state transition matrix (dimensionless): $x_k = x_{k-1} + v_{k-1}\Delta t$ — plain kinematics.
- $\Delta t$ — time between radar frames ($\mathrm{s}$): LD2450 at ~11 fps → $\Delta t \approx 0.091$ s.
- $\mathbf{w}_k$ — process noise vector ($\mathrm{m}$, $\mathrm{m/s}$): model error (a person accelerates; CV is only approximate).
- $\mathbf{H}$ — measurement matrix: identity for direct x/y fixes; for the LD6002 range-only update $z = \sqrt{x^2+y^2}$, $\mathbf{H} = [\,x/r,\ y/r,\ 0,\ 0\,]$ is the linearization of a nonlinear observation (an EKF-style update), gated by range band, ±60° bearing and Mahalanobis $\chi^2$ test (per `fusion.py`).

Matrix Kalman equations (the 1-D versions of section 9.4, now 4×4):

$$\hat{\mathbf{x}}^-_k = \mathbf{F}\hat{\mathbf{x}}_{k-1}, \quad \mathbf{P}^-_k = \mathbf{F}\mathbf{P}_{k-1}\mathbf{F}^{\mathsf{T}} + \mathbf{Q}, \quad \mathbf{K}_k = \mathbf{P}^-_k\mathbf{H}^{\mathsf{T}}(\mathbf{H}\mathbf{P}^-_k\mathbf{H}^{\mathsf{T}} + \mathbf{R})^{-1}, \quad \hat{\mathbf{x}}_k = \hat{\mathbf{x}}^-_k + \mathbf{K}_k(\mathbf{z}_k - \mathbf{H}\hat{\mathbf{x}}^-_k)$$

- $\mathbf{P}$ — 4×4 state error covariance (m², m²/s², …): uncertainty of each state and their correlations.
- $\mathbf{Q}$ — process noise covariance (from assumed acceleration jitter $\sigma_a$).
- $\mathbf{R}$ — measurement noise covariance (LD2450 position accuracy, e.g. $(0.05\ \mathrm{m})^2$).

**Noise tuning intuition:**
- Increase $\sigma_a$ in $\mathbf{Q}$ → the model admits more wandering → $\mathbf{K}$ grows → track follows measurements tightly, reacts fast, but jitters. Use when targets maneuver (walking person turning).
- Increase $\mathbf{R}$ (or trust the radar less) → $\mathbf{K}$ shrinks → smooth, stable tracks that coast confidently, but lag real motion and forgive a stuck sensor. Use for slow, steady targets.
- Ratio $\mathbf{Q}/\mathbf{R}$ sets the effective bandwidth: high ratio ≈ low-pass wide (responsive); low ratio ≈ narrow (smooth). A useful starting point for walking humans with LD2450-class noise: $\sigma_a \approx 1$–$2\ \mathrm{m/s^2}$, $\sigma_{meas} \approx 0.05$–$0.10$ m.

**Coasting logic:** when a frame misses the target, skip the measurement update but still run the prediction — $\hat{\mathbf{x}}^-$ advances along $\mathbf{F}$ using the velocity estimate, so the track continues to the expected position with growing $\mathbf{P}$ (via $\mathbf{Q}$). After a bounded coast time ($\mathrm{COAST\_FLAG\_S}$ in fusion provenance, and the 0.5 s track staleness in `TrackingModel`), the track is flagged stale/deleted — $\mathbf{P}$ growth makes the Kalman gain for a reappearing target large, so re-acquisition snaps quickly.

### 9.6 Alpha-beta filter: the simpler cousin

Fixed-gain version of the CV Kalman (gains precomputed, not adapted per step):

$$\hat{x}^- = \hat{x} + \hat{v}\,\Delta t, \qquad \hat{x} = \hat{x}^- + \alpha\,(z - \hat{x}^-), \qquad \hat{v} = \hat{v}^- + \frac{\beta}{\Delta t}(z - \hat{x}^-)$$

- $\alpha$ — position gain (dimensionless, 0–1); $\beta$ — velocity gain (dimensionless).
- $\hat{v}$ — velocity estimate ($\mathrm{m/s}$); $z$ — measurement ($\mathrm{m}$).

([Wikipedia: alpha-beta filter](https://en.wikipedia.org/wiki/Alpha_beta_filter) — "gains are manually selected and static… a Kalman filter's gain is computed recursively at each time step".)

**How to use it:** $\alpha = 0.6$, $\beta = 0.15$, $\Delta t = 0.091$ s: a 0.1 m prediction residual corrects position by 6 cm and adds $0.15/0.091 \times 0.1 = 0.16$ m/s to velocity. Trade-offs: no covariance bookkeeping (half the arithmetic of the matrix Kalman), but fixed gains cannot adapt when noise conditions change; with stationary $\mathbf{Q}$, $\mathbf{R}$ the Kalman gains *converge* to constants equal to the alpha-beta gains — so alpha-beta is exactly a Kalman filter with pre-converged gains. The project uses the full 4-state Kalman in fusion because $\mathbf{R}$ genuinely differs between the LD2450 (position fixes) and the LD6002 (range-only) measurements, and because the $\chi^2$ gating needs $\mathbf{P}$.

### 9.7 Greedy nearest-neighbor tracking vs Hungarian (cost gate 0.6 m)

After prediction, detections must be associated to tracks. **Greedy nearest neighbor:** repeatedly take the globally closest (track, detection) pair and commit it, subject to a gate:

$$\text{cost}(i,j) = \|\hat{\mathbf{x}}_i^- - \mathbf{z}_j\|_2, \qquad \text{accept iff } \text{cost} < G \ (= 0.6\ \mathrm{m})$$

- cost — Euclidean distance between predicted track position and detection ($\mathrm{m}$).
- $G$ — association gate ($\mathrm{m}$): beyond it, no match — detection becomes a tentative track, track enters coast.

**Why greedy suffices here:** with ≤ 3 simultaneous targets (LD2450 hardware limit) and a 0.6 m gate that physically separates people, greedy is $O(n^2)$ and optimal in practice — conflicts (two tracks claiming one detection) are rare, and the tie-break keeps IDs stable. **Hungarian (global assignment)** solves $\min \sum c_{ij}\sigma_{ij}$ exactly in $O(n^3)$; it wins only when targets cross paths and costs are ambiguous. Cost function can also be Mahalanobis distance $\sqrt{\mathbf{v}^{\mathsf{T}}\mathbf{S}^{-1}\mathbf{v}}$ (with $\mathbf{S} = \mathbf{H}\mathbf{P}\mathbf{H}^{\mathsf{T}} + \mathbf{R}$) to scale the gate by uncertainty — wide gate when uncertain, tight when confident; the project's fixed 0.6 m Euclidean gate is the deliberately simple choice for a ≤ 3-target indoor scene.

**Numeric gate check:** predicted track at $(1.20, 0.80)$ m, detection at $(1.35, 0.85)$ m: cost $= \sqrt{0.15^2 + 0.05^2} = 0.158$ m < 0.6 m → associated. A second detection at $(2.10, 1.40)$ m: cost $= \sqrt{0.90^2+0.60^2} = 1.08$ m > 0.6 m → rejected from this track; if no other track claims it, it seeds a new tentative track — the M-of-N confirmation logic then requires N frames before displaying it, suppressing single-frame ghosts.

### 9.8 Mahalanobis gating (the statistically principled version)

The Euclidean gate has a fixed radius regardless of how uncertain the prediction is. The Mahalanobis distance scales the residual by the innovation covariance $\mathbf{S} = \mathbf{H}\mathbf{P}^-\mathbf{H}^{\mathsf{T}} + \mathbf{R}$:

$$d_M^{2} = (\mathbf{z} - \mathbf{H}\hat{\mathbf{x}}^-)^{\mathsf{T}}\,\mathbf{S}^{-1}\,(\mathbf{z} - \mathbf{H}\hat{\mathbf{x}}^-)$$

- $d_M^2$ — squared Mahalanobis distance (dimensionless): residual measured in units of its own standard deviation.
- $\mathbf{S}$ — innovation covariance (unit²): total uncertainty of the predicted measurement (state uncertainty projected into measurement space, plus sensor noise).

Acceptance rule: $d_M^2 \le \chi^2_{p, dof}$, the chi-square quantile for probability $p$ and degrees of freedom = measurement dimension (2 for x/y fixes, 1 for range-only).

**How to use it:** 2-D measurement, 95 % gate → $\chi^2_{0.95, 2} = 5.99$. A residual of $(0.15, 0.05)$ m with $S = \mathrm{diag}(0.10^2, 0.10^2)$ m² (prediction uncertain by 10 cm): $d_M^2 = (0.15/0.1)^2 + (0.05/0.1)^2 = 2.25 + 0.25 = 2.50 < 5.99$ → accept. The *same* 0.158 m residual when the prediction is tight ($S = \mathrm{diag}(0.02^2, 0.02^2)$): $d_M^2 = (0.15/0.02)^2 + (0.05/0.02)^2 = 56 + 6 = 62 \gg 5.99$ → reject. The gate *breathes* with uncertainty — wide while coasting, tight after a fresh fix — which a fixed 0.6 m Euclidean circle cannot do. The project's fusion code uses the fixed gate for simplicity at ≤ 3 targets; the Mahalanobis form is the upgrade path if target density or sensor noise varies widely (it is also the same $\chi^2$ machinery used for the LD6002 range gate, where the innovation is scalar).

---

## 10. Noise & Interference Engineering

### 10.1 Thermal (Johnson–Nyquist) noise — the floor everything sits on

Random thermal motion of charge carriers produces a noise voltage across any resistance, in any bandwidth:

$$\boxed{V_{n,\mathrm{rms}} = \sqrt{4 k T R B}}, \qquad P_{n} = k T B$$

- $V_{n,\mathrm{rms}}$ — rms noise voltage ($\mathrm{V}$); white (flat) spectrum from DC to GHz.
- $k$ — Boltzmann constant, $1.381\times10^{-23}\ \mathrm{J/K}$.
- $T$ — absolute temperature ($\mathrm{K}$); room temperature 300 K.
- $R$ — resistance generating the noise ($\Omega$).
- $B$ — measurement bandwidth ($\mathrm{Hz}$).
- $P_n$ — available noise power ($\mathrm{W}$): independent of $R$ (matched-load theorem).

([Stanford EE252 notes](https://web.stanford.edu/class/ee252/handouts/antenna_noise.pdf): $\langle V^2\rangle = 4kTRB$; matched power $= kTB$.)

**How to use it:** $R = 50\ \Omega$, $B = 1$ MHz, $T = 300$ K:

$$V_n = \sqrt{4\times1.381\times10^{-23}\times300\times50\times10^{6}} = \sqrt{8.29\times10^{-13}\ \mathrm{V^2}} = 9.1\times10^{-7}\ \mathrm{V} = 0.91\ \mathrm{\mu V_{rms}}$$

Noise power: $P_n = kTB = 1.381\times10^{-23}\times300\times10^{6} = 4.14\times10^{-15}$ W $= -114$ dBm — the familiar "−174 dBm/Hz" thermal floor scaled to 1 MHz. This is the irreducible noise of any 50 Ω system; every radar sensitivity figure is quoted above it.

### 10.2 Ground loops

A ground loop exists when a signal references ground at two points that are connected by another conductive path, forming a loop. Currents from unrelated sources (mains leakage, motor returns) flow in the loop; its area $A$ picks up changing magnetic flux:

$$V_{noise} = -\frac{\mathrm{d}\Phi}{\mathrm{d}t} = -A\frac{\mathrm{d}B}{\mathrm{d}t}$$

- $V_{noise}$ — induced loop noise voltage ($\mathrm{V}$); $\Phi$ — magnetic flux through the loop ($\mathrm{Wb}$); $A$ — loop area ($\mathrm{m^2}$); $B$ — ambient flux density ($\mathrm{T}$).

**How to use it:** a 0.05 m² loop (e.g. signal wire + earthed cable shield + bench) in a 50 Hz field changing by 10 µT over the loop: $V \approx 0.05\times2\pi\times50\times10^{-5} = 157\ \mathrm{\mu V}$ — small, but a 1 m loop near a switching supply at 100 kHz with 1 mT ripple gives $0.05\times2\pi\times10^{5}\times10^{-3} = 31$ V of induced EMF in the worst case (shielded by cancellation only if the field is uniform). Countermeasures used in this project: single-point grounds (radar rail returns to its own regulator, not through the MCU), short soldered wiring (small $A$), no long shielded pigtails (a shield grounded at both ends *is* a loop — ground at one end ([discussion](https://forums.raspberrypi.com/viewtopic.php?t=310091))).

### 10.3 EMI/EMC basics and why UART wires are short and soldered

- **Emission:** every current loop is a loop antenna; radiated power grows with loop area and $\mathrm{d}I/\mathrm{d}t$ ([Microchip EMI/EMC/ESD note](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/00002587A.pdf): "EMI radiated energy is a function of the current loop area, the single most important factor").
- **Susceptibility:** the same loop law works in reverse — external fields induce voltages in *our* loops.
- **Immunity (our case):** the LD6002 UART (TTL levels, 3.3 V, no RS-232 drivers) has noise margin $V_{IH} - V_{IL} \approx 1.65$ V (section 5.8). An interference spike must exceed ~1.65 V *at the receiver pin* to flip a bit — hard for a 10 cm soldered wire next to a wall charger, easy for a 3 m unshielded lead running parallel to a motor cable.

Project practice follows directly: wires are **short and soldered** (few cm → tiny loop area, no breadboard contact resistance), the radar sits on its own supply (its ground currents cannot share the MCU's return impedance), and the serial path is point-to-point with no long connectors. Shielding (foil/braid) would be added only if EMI were measured — not needed at bench scale.

**Shielding effectiveness (when it would be needed):**

$$SE = 20\log_{10}\frac{E_0}{E_1}\ \ \mathrm{dB}, \qquad A = 8.686\,\frac{t}{\delta}\ \ \mathrm{dB}, \qquad \delta = \sqrt{\frac{\rho}{\pi f \mu}}$$

- $SE$ — shielding effectiveness (dB): ratio of field strength without shield ($E_0$) to with shield ($E_1$), both in V/m.
- $A$ — absorption (skin-effect) loss (dB); $t$ — shield thickness (m); $\delta$ — skin depth (m): the depth at which fields fall to $1/e$.
- $\rho$ — resistivity ($\Omega\cdot$m); $f$ — frequency (Hz); $\mu$ — permeability ($\mathrm{H/m}$; $\mu_0 = 4\pi\times10^{-7}$ for non-magnetic metals).

Real enclosures are limited not by absorption but by *reflection loss* at the metal boundary and by *aperture leakage* (seams, connectors, cables) — a shielded cable with a long inductive pigtail ground can leak worse than a short unshielded wire.

**How to use it:** copper at 100 MHz: $\delta = \sqrt{1.68\times10^{-8}/(\pi\times10^{8}\times4\pi\times10^{-7})} = \sqrt{1.68\times10^{-8}/397} = 6.5\ \mathrm{\mu m}$. A 0.1 mm (100 µm) foil is ~15 skin depths: $A = 8.686\times15 = 130$ dB of absorption — material is never the problem; seams and cable entries are. This is why the project's EMI story is about **loop area and wiring** (section 10.3), not about buying shielded enclosures: at 115200 baud over soldered centimetre-scale wires, the coupling mechanisms that matter are conductive (shared ground, section 10.2) and near-field inductive — both killed by geometry, not by foil.

### 10.4 ESD (electrostatic discharge)

Human-body model: a person charges to $V_{ESD}$ and discharges through ~150 pF and ~1.5 kΩ:

$$I_{peak} \approx \frac{V_{ESD}}{R_{HBM}}, \qquad E = \frac{1}{2}C_{HBM}V_{ESD}^{2}$$

**How to use it:** $V = 2$ kV: $I_{peak} = 2000/1500 = 1.3$ A for ~150 ns; energy $= \tfrac12\times150\times10^{-12}\times4\times10^{6} = 0.3$ mJ. Small energy, lethal current density for sub-micron gate oxides (section 5.7) — a 3 kV zap can punch through a GPIO's ESD diodes or latch up CMOS. The FTDI's metal USB shell, the C3's on-die ESD structures, and careful handling (grounding oneself before touching the bench) are the practical defenses; TVS diodes on exposed lines would be added if the enclosure had user-accessible connectors.

### 10.5 Crosstalk

Adjacent conductors couple through mutual capacitance and inductance:

$$V_{crosstalk} \approx C_m R\frac{\mathrm{d}V_{aggressor}}{\mathrm{d}t} + M\frac{\mathrm{d}I_{aggressor}}{\mathrm{d}t}$$

- $C_m$ — mutual capacitance ($\mathrm{F}$); $M$ — mutual inductance ($\mathrm{H}$); aggressor is the interfering line.

**How to use it:** 5 pF coupling over a 1 kΩ victim termination, aggressor swinging 3.3 V in 10 ns: $V = 5\times10^{-12}\times10^{3}\times(3.3/10^{-8}) = 1.65$ mV — harmless on UART. But coupling into a high-impedance ADC node (1 MΩ) gives 0.33 V — catastrophic. Hence: digital and analog sections physically separated on the board, radar rail decoupled from MCU rail, and the app's serial lines kept away from the radar's supply wires in the bench harness.

### 10.6 Effect of noise on serial frames: why 0 bad checksums over 1550 frames matters

The protocol layer (TinyFrame: header XOR + payload XOR checksums) turns analog noise into a *countable* statistic. Observed on the live COM11 run: **1550 frames, 0 bad checksums**. Statistical meaning via the rule of three (95 % confidence upper bound when zero events are seen in $n$ trials):

$$\mathrm{FER}_{95\%} < \frac{3}{n} = \frac{3}{1550} = 1.9\times10^{-3}\ \text{per frame}$$

- FER — frame error rate (dimensionless); $n$ — number of frames observed.

Per-bit interpretation: each frame carries header + ~17 payload bytes + checksums ≈ 200 bits → $n_{bits} \approx 1550\times200 = 3.1\times10^{5}$ bits with zero errors:

$$\mathrm{BER}_{95\%} < \frac{3}{3.1\times10^{5}} \approx 10^{-5}$$

Consistent with section 8.4: a wired UART with good grounds sits orders of magnitude below this bound. The number matters because it converts "it worked on my desk" into a quantitative reliability claim: at the observed rate, expect fewer than one corrupted frame in ~500 frames (≈ 5 s of stream) even at the 95 % bound — and in practice zero.

### 10.7 Deterministic vs stochastic errors

- **Stochastic (random) errors:** thermal noise, EMI bursts, crosstalk glitches. They hit random frames; frequency scales with SNR; they are what checksums and the Kalman filter are designed for. The 0/1550 statistic bounds them.
- **Deterministic (systematic) errors:** baud mismatch (section 8.5) — every frame fails the same way at the same bit position; wrong endian/parse (protocol bugs) — 100 % of frames wrong; buffer overrun — errors appear exactly when the reader stalls; zero-filtering bugs in `model.py` — distance "drops" to 0 exactly when the sensor reports flag = 0 (a *correct* behavior modeled as a bug in old captures). Deterministic errors do **not** average out: adding samples or smoothing cannot fix them, which is why protocol verification used byte counters and checksum tallies (section 12) — a systematic parse error shows as a 100 % mismatch immediately, while a stochastic noise problem shows as a slowly rising error count with SNR.

**Discrimination procedure (used on this bench):** vary one thing at a time — (1) if the error count *halves when baud is corrected*, it was deterministic timing; (2) if errors correlate with a fan/motor/charger being switched on, it is EMI (stochastic but environment-locked); (3) if errors appear only when the GUI is redraw-heavy, it is host-side overrun (software, not the wire); (4) if the count is flat at zero across hours and fixtures, the link is bounded by the section 10.6 statistic. This triage — change input, observe error-count response — is the experimental method applied to serial links, and it is far cheaper than scoping every frame.

**Burst errors vs random errors (why checksum *design* differs):** XOR checksums detect all *odd* weight errors and any single-byte burst up to the checksum width, but a carefully constructed even-weight error pattern can pass. Random (memoryless) bit errors at $p = 10^{-6}$ hit one bit at a time — XOR catches essentially all of them. Bursty interference (a 50 µs EMI transient = ~6 bit-times at 115200) flips a *cluster*; the probability the cluster length exceeds the checksum's guaranteed burst-detection length depends on polynomial choice — TinyFrame's XOR of header and payload separately bounds corruption *within* a field but does not guarantee detection of multi-byte burst patterns spanning both. **How to use it:** with 0 observed failures in 1550 frames the design is empirically fine for this bench; if a noisy environment ever shows errors, the upgrade is CRC-8/CRC-16 (guaranteed detection of bursts up to 8/16 bits) — a deterministic improvement over adding more XOR passes, chosen from the *type* of errors the discrimination procedure (above) reveals.

### 10.8 Common-mode vs differential noise budget

Single-ended TTL UART (our link) has no common-mode rejection: any voltage appearing on the ground reference subtracts directly from the signal margin:

$$V_{margin,\ eff} = V_{OH} - V_{IH}\ \text{or}\ V_{IL} - V_{OL}\ \text{minus}\ V_{ground,\ noise}$$

**How to use it:** ESP32-class static worst case: $V_{OH} \ge 0.8\times3.3 = 2.64$ V against $V_{IH} = 0.75\times3.3 = 2.48$ V → guaranteed high-side margin $= 0.16$ V; typical CMOS drives rail-to-rail ($V_{OH}\approx3.3$ V) giving ~0.8 V real margin. Ground noise of 0.3 V (a switching supply sharing the return) eats most of the worst-case margin and can flip bits — this is the quantitative reason grounds are kept short, separate and low-impedance (section 10.2, section 6.4). Differential standards (RS-422/485, USB) instead reject ground noise by measuring $V_+ - V_-$; at our distances and data rates the simple single-ended link with clean wiring is sufficient — and the checksum proves it (section 10.6).

---

## 11. Thermal & Reliability

### 11.1 Joule heating

Every resistive element dissipates:

$$P = I^{2}R = \frac{V^{2}}{R} = VI$$

- $P$ — power converted to heat ($\mathrm{W}$); $I$ — current ($\mathrm{A}$); $R$ — resistance ($\Omega$); $V$ — voltage across it ($\mathrm{V}$).

**How to use it:** AMS1117 at 0.5 A from 5 V to 3.3 V (section 6.3): $P = 1.7\times0.5 = 0.85$ W. Radar supply wiring with 0.1 Ω total at 0.5 A: $P = 0.25\times0.1 = 25$ mW (negligible). ESP32-C3 WiFi TX at 250 mA from 3.3 V with 80 % regulator efficiency: power from supply $= 0.825/0.8 \approx 1.0$ W, of which 0.2 W is regulator heat — the chip gets warm exactly when transmitting, correlating with the observed thermal behavior of the bench.

### 11.2 Component derating

Operate parts below their absolute maximum ratings:

- Capacitors: ceramic DC-bias derating (X7R at rated voltage can lose 50 % of nominal C), voltage derating to 50–80 % of rating.
- Resistors: power derating to 50–70 % of rated power (a 0603 0.1 W resistor at 0.1 W runs hot and drifts).
- Regulators: keep $T_J < T_{J,\max} - 20$ °C margin; AMS1117 thermal shutdown at ~125 °C, so design $P_{diss}\theta_{JA} < 100$ °C rise (section 6.3).

**How to use it:** a 10 µF 16 V X7R capacitor on a 5 V rail: effective C at 5 V bias ≈ 60–70 % of nominal — decoupling calculations (section 6.5) should use the biased value, not the datasheet's zero-bias number. A 0.5 W resistor in a 0.85 W spot: replace with two in series/parallel or a 1 W part — derating is why the bench rig uses generous copper and why the radar rail's regulator is the SOT-223 (large tab), not a SOT-23.

### 11.3 Why the radar runs warm

An FMCW radar module continuously runs a PA/LNA, a chirp synthesizer, an ADC and a DSP core: total electrical input of order 0.3–1 W in a package of a few cm². With $\theta_{JA}$ of a small module (50–100 °C/W) that is a 15–100 °C rise above ambient — warm to the touch, expected. Warmth is also *informative*: the module self-heats toward thermal equilibrium within minutes, after which its oscillator and bias points stabilize (early frames may show slight drift). Excessive heat (too hot to touch, >60 °C surface) would indicate over-current on the rail — check the AMS1117 dissipation and the actual current draw first (section 6.3).

### 11.4 MTBF intuition and acceleration

For a constant failure rate $\lambda$ (the useful-life region of the bathtub curve):

$$\mathrm{MTBF} = \frac{1}{\lambda}, \qquad \lambda_{\mathrm{system}} = \sum_{i} \lambda_i \ \text{(series components)}$$

- MTBF — mean time between failures ($\mathrm{h}$); $\lambda$ — failure rate ($\mathrm{h^{-1}}$); 1 FIT $= 10^{-9}\ \mathrm{h^{-1}}$.

Temperature acceleration follows the Arrhenius law:

$$AF = \exp\left[\frac{E_a}{k}\left(\frac{1}{T_{use}} - \frac{1}{T_{test}}\right)\right]$$

- AF — acceleration factor (dimensionless): how much faster failures occur at test vs use temperature.
- $E_a$ — activation energy ($\mathrm{eV}$), device-dependent (≈0.3–1.0 eV); $k = 8.617\times10^{-5}\ \mathrm{eV/K}$ ([NIST Arrhenius](https://www.itl.nist.gov/div898/handbook/apr/section1/apr151.htm); [JEDEC definition](https://www.jedec.org/standards-documents/dictionary/terms/arrhenius-equation-reliability)).

**How to use it:** electrolytic-style $E_a = 0.7$ eV, use at 50 °C (323 K), qualify at 125 °C (398 K):

$$AF = \exp\left[\frac{0.7}{8.617\times10^{-5}}\left(\frac{1}{323} - \frac{1}{398}\right)\right] = \exp[8123 \times 5.83\times10^{-4}] = e^{4.74} \approx 114$$

1000 h on test ≈ 114 000 h (13 years) at 50 °C — the formal version of the famous "10 °C rule" (lifetime halves per 10 °C rise, which is exactly what the exponential above approximates locally). A system of 200 parts at 100 FIT each: $\lambda_{sys} = 2\times10^{-5}\ \mathrm{h^{-1}}$ → MTBF $= 5\times10^{4}$ h ≈ 5.7 years — modest, which is why hobby-grade bench systems favor replaceable modules (a failed LD6002 is a swap, not a repair).

**Exponential reliability over a mission:**

$$R(t) = e^{-t/\mathrm{MTBF}}, \qquad P(\text{at least one failure in } t) = 1 - e^{-t/\mathrm{MTBF}}$$

- $R(t)$ — reliability: probability the system survives untouched for time $t$ (dimensionless).

**How to use it:** MTBF $5\times10^{4}$ h, running 8 h/day × 365 days = 2920 h/year: $R(\text{1 year}) = e^{-2920/50000} = 0.944$ → 5.6 % chance of *some* component failing in a year of lab use. For a system that must run a 24 h experiment: $R(24\ \mathrm{h}) = e^{-24/50000} \approx 0.9995$ — a 1-in-2000 chance, acceptable. MTBF does not predict *when* a given unit dies; it characterizes the population's failure rate — the classic misreading to avoid on exams.

### 11.5 Thermal resistance network

Junction temperature composes as a chain of thermal resistances (the thermal analog of a resistor divider):

$$T_J = T_A + P_{diss}\left(\theta_{JA}\right), \qquad \theta_{JA} = \theta_{JC} + \theta_{CS} + \theta_{SA}$$

- $T_J$, $T_A$ — junction and ambient temperatures (°C).
- $\theta_{JA}$ — junction-to-ambient thermal resistance (°C/W); $\theta_{JC}$ — junction-to-case; $\theta_{CS}$ — case-to-heatsink; $\theta_{SA}$ — heatsink-to-ambient.

**How to use it:** AMS1117 SOT-223 with $\theta_{JC} \approx 15$ °C/W and a modest copper pour giving $\theta_{SA} \approx 60$ °C/W → $\theta_{JA} \approx 75$ °C/W (as used in section 6.3). At $P = 0.85$ W: $T_J = 25 + 64 = 89$ °C. Adding a clip-on heatsink dropping $\theta_{SA}$ to 20 °C/W: $\theta_{JA} \approx 35$ → $T_J = 25 + 30 = 55$ °C — a 34 °C reduction from one component. The design rule: **dissipation × thermal resistance must keep $T_J$ below the rated maximum minus margin**; when it does not, the fix is more copper, a bigger package, less current — or a buck (section 6.6).

---

## 12. Measurement Practice

### 12.1 Oscilloscope bandwidth vs rise time

$$\boxed{t_r \approx \frac{0.35}{BW}} \qquad \text{(Gaussian-response scopes, } BW < 1\ \mathrm{GHz}\text{)}$$

- $t_r$ — 10 %–90 % rise time ($\mathrm{s}$); $BW$ — oscilloscope analog bandwidth ($\mathrm{Hz}$), the −3 dB point.
- Constant 0.35 for Gaussian roll-off; 0.40–0.45 for flat-response scopes >1 GHz ([Tektronix probe primer](https://www.tek.com/en/documents/whitepaper/abcs-probes-primer); [Fluke](https://www.fluke.com/en-in/learn/blog/oscilloscopes/what-is-the-relationship-between-oscilloscope-bandwidth-and-waveform-rise-time)).

Measurement-error rule: the scope's own rise time must be a fraction of the signal's. Total measured rise time:

$$t_{r,meas} = \sqrt{t_{r,signal}^{2} + t_{r,scope}^{2}} \quad \Rightarrow \quad t_{r,scope} \le \frac{t_{r,signal}}{5} \ \text{for} \ \approx 2\% \ \text{error}$$

- Rule: $BW_{scope} \ge 5 \times 0.35/t_{r,signal} \approx 1.75/t_{r,signal}$, or commonly stated $BW \ge 5\times f_{max}$ of the signal of interest.

**How to use it:** UART edge with $t_r = 10$ ns needs $t_{r,scope} \le 2$ ns → $BW \ge 0.35/2\ \mathrm{ns} = 175$ MHz. A 100 MHz scope ($t_r = 3.5$ ns) would measure a 10 ns edge as $\sqrt{10^2 + 3.5^2} = 10.6$ ns — 6 % error, acceptable for UART debugging, not for 1 GHz SERDES. Conversely, any cheap ≥50 MHz scope easily handles 115200-baud edges (8.68 µs bit periods) — bandwidth is never the constraint on this link; *channel count and decode support* are.

**Sample rate vs. analog bandwidth (the second spec that matters):** a scope must sample at least the Nyquist rate of its own analog bandwidth, and practically ~4× to reconstruct shapes:

$$f_{s,\ min} \ge 4\,BW_{analog} \ \text{(rule of thumb; } 2\times \text{ is theoretical Nyquist, } 4\!-\!5\times \text{ gives accurate display)}$$

([Keysight: "Limiting scope bandwidth to 1/4 the sample rate reduces frequency components above the Nyquist frequency"](https://res.cloudinary.com/iwh/image/upload/q_auto,g_center/assets/1/7/Keiysight_HD3_manual.pdf).)

**How to use it:** a 100 MHz scope sampling at 100 MSa/s sits exactly at Nyquist for its own bandwidth — mathematically adequate but display-aliased; 500 MSa/s (5×) renders edges faithfully. The instrument's own ADC obeys section 7.1 like any other: the *scope* must anti-alias (its analog front end is the anti-alias filter) or its screen lies. Second rule: for clean edges, $f_s \ge 0.4/t_r$ — a 3.5 ns edge ($BW=100$ MHz) needs $f_s \ge 114$ MSa/s.

**Record length and capture time:**

$$T_{capture} = \frac{N_{record}}{f_s}$$

- $T_{capture}$ — total time on screen at full resolution ($\mathrm{s}$); $N_{record}$ — memory depth (samples).

**How to use it:** 10 Mpt memory at 1 GSa/s → 10 ms — enough for ~1150 UART bit periods (≈ 115 bytes at 115200), i.e. a single frame's worth of deep zoom; at 1 MSa/s (zoomed out) → 10 s — hours of the LD6002 stream compressed. Choosing scope settings for serial work = trading $T_{capture}$ against $f_s$ through this one equation — the practical reason protocol verification (section 12.3) defaults to logic analyzers (huge time base at 1 sample/tick) or to byte counters (infinite time base, zero cost).

### 12.2 Logic analyzer vs scope for UART

| | Oscilloscope | Logic analyzer |
|---|---|---|
| Input | analog voltage vs time (2–4 ch) | digital high/low (8–32+ ch) |
| Best at | edge shape, ringing, overshoot, noise, supply droop, eye quality | protocol decode, timing, long captures, event ordering |
| Blind spot | few channels, short memory at high rate | cannot show *why* a level is marginal (analog margin) |
| UART use | measure $V_{OL}$, edge rate, ground bounce during frames | decode TX/RX bytes, verify baud, count framing errors |

([Rohde & Schwarz on serial debug](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html): "The oscilloscope especially shines when a protocol error is detected… an analog channel can show you if there is an analog issue at or around" the failing edge; logic analyzers "turn raw transitions into time-stamped events".) The project's UART problems (if any) would be diagnosed with a scope; the *protocol* (packet layout, checksums, field meaning) is diagnosed with a decoder or byte counters.

### 12.3 Why byte counters and checksum validation were used instead of scopes

The verification question for this project was never "what does the edge look like?" but "**is the stream correct, complete and reproducible over hours?**" A scope answers the first question for one frame at a time; it cannot accumulate statistics over 1550 frames. The chosen instruments:

1. **Byte counter** — bytes received vs bytes expected from the frame structure ($102.6\ \mathrm{frames/s} \times 17\ \mathrm{B} \approx 1744$ B/s expected, 1702 B/s observed, difference explained by frame-content variation). A shortfall = lost bytes (overrun, EMI); a surplus = line noise parsed as garbage. One number, continuous, catches *any* loss mechanism.
2. **Checksum validation** — TinyFrame header/payload XORs flag *corrupted* bytes (not just missing ones). 0 failures in 1550 frames bounds the BER (section 10.6). A scope would need to trigger on the rare bad frame and reconstruct the bit error by eye; the checksum counts them automatically.
3. **Protocol decoder semantics** — heart/breath/distance values cross-checked against known physiology (71 bpm, 11–21 rpm, 28.7 cm) and against the zero-invariant ($d = 0 \iff$ flag = 0), which no instrument but a parser can verify.

This is the general lesson: **choose the instrument that measures the quantity you actually care about.** Protocol correctness is a *statistical, long-duration, data-layer* property — byte counters and checksums measure it directly; an oscilloscope measures a *physical-layer, single-instance* property that, on a short soldered 115200 link, was never in doubt. The scope would be reached for only if those counters had shown errors — and then to distinguish deterministic causes (baud, grounding) from stochastic ones (EMI, section 10.7).

### 12.4 Probe technique and common measurement errors

Even a correctly specified scope measures wrong if the probe is misused:

1. **Ground-lead inductance:** the standard 10–15 cm ground clip lead forms an inductance $L_g \approx 10$ nH/cm → 150 nH at 15 cm. Resonating with the probe's 10 pF tip capacitance: $f = 1/(2\pi\sqrt{L C}) = 1/(2\pi\sqrt{1.5\times10^{-7}\times10^{-11}}) \approx 41$ MHz — so a "100 MHz" scope with a long ground lead *rings at ~40 MHz* on any fast edge, inventing overshoot that is not in the circuit. Fix: ground spring at the measurement point (mm-scale loop), which is the only way to trust edge measurements.
2. **Capacitive loading:** 10 pF tip + 100 pF cable on a node with 1 kΩ source impedance adds a pole at $f = 1/(2\pi\times10^{3}\times1.1\times10^{-10}) = 1.4$ MHz — the probe itself low-passes the signal it is measuring. On high-impedance analog nodes (radar IF, op-amp outputs) this changes the circuit; use ×10 probes (10 MΩ/10 pF → 1 pF effective) and re-check.
3. **Bandwidth double-counting:** system rise time $t_{r,sys} = \sqrt{t_{r,DUT}^2 + t_{r,scope}^2 + t_{r,probe}^2}$ — scope *and* probe *and* DUT edges combine in quadrature (section 12.1); a 100 MHz scope with a 100 MHz probe on a 3.5 ns DUT edge measures $\sqrt{3.5^2+3.5^2+3.5^2} = 6.1$ ns — 74 % error. The instrument chain, not just the box, must beat the 5× rule.

**How to use it (UART at 115200):** bit period 8.68 µs; even a 20× error in edge-time measurement (3.5 ns vs 70 ns) is irrelevant to *bit* timing — but overshoot from a bad ground lead could exceed the ±0.5 V input range of the FTDI's receiver and cause the very framing errors being investigated. So: for protocol work, byte counters; for "why does this link glitch", a ground-spring probe on the receiver pin — each instrument matched to its question (section 12.3).

---

## Appendix — Exam-style quick problems (worked)

1. **Compute AMS1117 dissipation at X mA:** $P = (V_{in}-V_{out})I$. 5→3.3 V at 100 mA: $1.7\times0.1 = 0.17$ W (ΔT ≈ 13 °C @ 75 °C/W). At 500 mA: 0.85 W (ΔT ≈ 64 °C). At 1 A: 1.7 W (ΔT ≈ 128 °C — over the limit without a heatsink/copper).
2. **Explain aliasing with a numeric example:** sample a 70 Hz sine at 100 Hz → it appears at $|70-100| = 30$ Hz; a genuine 30 Hz signal produces the identical samples — indistinguishable. Fix: filter to <50 Hz before sampling, or sample faster than 140 Hz.
3. **Derive the Kalman gain:** blend $\hat{x} = \hat{x}^- + K(z-\hat{x}^-)$; error variance $P = (1-K)^2P^- + K^2 r$; set $\mathrm{d}P/\mathrm{d}K = 0$ → $K = P^-/(P^-+r)$; then $P = (1-K)P^-$.
4. **Why is 0.1 µF placed near the power pin?** Trace inductance (~1 nH/mm) makes $Z = 2\pi f L$ dominate at the MHz frequencies of digital edges; 10 mm of trace = 10 nH = 2.2 Ω at 35 MHz → 220 mV droop for a 100 mA edge, vs 22 mV at 1 mm. Placement beats value; ceramics have the lowest ESL; bulk caps cover the low frequencies the local cap cannot.
5. **Quantization SNR of a 12-bit ADC:** $6.02\times12+1.76 = 74.0$ dB (full-scale sine); ENOB of a real 12-bit at 68 dB SINAD: $(68-1.76)/6.02 = 11.0$ bits.
6. **UART tolerance:** 8N1 needs relative baud error < 0.5/9.5 ≈ 5.3 %; ±20 ppm crystal → 0.002 % — irrelevant; a wrong divider (3 % off) is marginal and fails last bits first.
7. **LC resonance:** $L=10\ \mathrm{\mu H}$, $C=100\ \mathrm{pF}$ → $f_0 = 5.03$ MHz; $R=10\ \Omega$ → $Q = 31.6$, $BW = 159$ kHz.
8. **Thermal noise in 1 MHz, 50 Ω, 300 K:** $V_n = 0.91\ \mathrm{\mu V_{rms}}$, $P_n = -114$ dBm.
9. **Scope for a 10 ns edge:** $BW \ge 0.35/(10\ \mathrm{ns}/5) = 175$ MHz.
10. **CMOS pin power:** 10 pF, 100 MHz, 3.3 V → $P = CV^2f = 10.9$ mW (α = 1); halve $V_{DD}$ → quarter the power.
11. **Drift velocity:** 1 A in 1 mm² copper ($n = 8.5\times10^{28}\ \mathrm{m^{-3}}$): $v_d = I/(nqA) = 7.3\times10^{-5}$ m/s — signals travel as fields, not as drifting electrons.
12. **Thévenin of a loaded divider:** 5 V through 10 kΩ, open-circuit output: $V_{Th} = 5$ V, $R_{Th} = 10$ kΩ; a 100 kΩ load then sees $5\times100/110 = 4.55$ V.
13. **RC time constant:** 10 kΩ × 100 nF = 1 ms; 63 % at 1 ms, 95 % at 3 ms, 99.3 % at 5 ms.
14. **Anti-alias corner:** 100 Hz sampling, want attenuation by 50 Hz: 2nd-order RC at $f_c = 30$ Hz → $R = 100$ kΩ, $C = 53$ nF (use 47 nF → 33.9 Hz); 60 Hz interference down ~28 dB.
15. **Kalman steady state:** $q = 0.1$, $r = 1$ cm² → $P_\infty = 0.27$ cm², $K_\infty = 0.27$ — the converged gain, independent of initialization.

---

## Formula index (every equation in this part, by name)

**section 1 Physics:** charge quantization; drift velocity; current density (microscopic Ohm); Drude conductivity; resistance–resistivity; temperature dependence of resistivity; macroscopic Ohm; continuity equation; potential as field line integral.
**section 2 Networks:** KCL; KVL; superposition; Thévenin ($V_{Th}, R_{Th}$); Norton ($I_N, R_N$); maximum power transfer; reflection coefficient / return loss; node analysis ($\mathbf{Gv}=\mathbf{i}$).
**section 3 Energy storage:** parallel-plate capacitance; $Q=CV$; capacitor energy $\tfrac12CV^2$; Faraday emf; inductance $L=N\Phi/I$; $v=L\,\mathrm{d}i/\mathrm{d}t$; inductor energy $\tfrac12LI^2$; RC charging exponential; RC time constant; RL exponential; RL time constant; impedance of R/C/L; series/parallel impedance combination; series resonance $\omega_0=1/\sqrt{LC}$; $f_0=1/(2\pi\sqrt{LC})$; quality factor $Q=\omega_0L/R$; bandwidth $BW=f_0/Q$; damping ratio $\zeta=1/(2Q)$; parallel-tank resonance and $Q$; field energy densities.
**section 4 Filters:** RC low-pass transfer function; cutoff $f_c=1/(2\pi RC)$; RC high-pass transfer function; LC corner $1/(2\pi\sqrt{LC})$; Sallen–Key $\omega_0$; roll-off $-20n$ dB/decade; Bode magnitude $20\log_{10}|H|$; group delay; $Q$–damping–peaking; alias folding $|f-kf_s|$; anti-alias design relation; filter worksheet.
**section 5 Semiconductors:** built-in potential $V_{bi}$; Shockley diode equation; thermal voltage $V_T=kT/q$; Zener regulation / series resistor; BJT $I_C=\beta I_B$; transconductance $g_m=I_C/V_T$; MOSFET triode/saturation; MOSFET conduction loss; CMOS dynamic power $\alpha C V^2 f$; logic-level thresholds; pull-up minimum $R_P$; pull-up rise time $t_r=0.8473 R_P C_b$.
**section 6 Power:** LDO feedback $V_{out}$; dropout $V_{dropout}=V_{BE}+V_{SAT}$; linear efficiency $V_{out}/V_{in}$; linear dissipation $(V_{in}-V_{out})I$; junction temperature $T_J = T_A + P\theta_{JA}$; decoupling path impedance $2\pi f L$; capacitor impedance with ESR/ESL; self-resonant frequency $1/(2\pi\sqrt{L_{ESL}C})$; PDN target impedance; buck duty cycle $D=V_{out}/V_{in}$; inductor ripple $\Delta I_L$; output ripple $\Delta I_L/(8fC)+\Delta I_L\cdot ESR$; buck efficiency; inrush $I=V/R$; charge energy $\tfrac12CV^2$; PSRR; system power budget.
**section 7 ADC:** Nyquist criterion $f_s>2B$; sinc reconstruction; alias mapping; LSB step $\Delta=V_{FS}/2^N$; quantization rms $\Delta/\sqrt{12}$; $\mathrm{SNR}=6.02N+1.76$ dB; ENOB; oversampling gain $10\log_{10}M$; aperture error $(\mathrm{d}v/\mathrm{d}t)t_j$; jitter SNR $-20\log_{10}(2\pi f t_j)$; acquisition $\tau=R_{sw}C_{SH}$; composite SNR budget; effective noise bandwidth $\pi f_c/2$.
**section 8 Serial:** bit rate vs baud; bit period $T_b=1/\text{baud}$; frame capacity; 16× oversampling; BER $Q(\sqrt{2E_b/N_0})$; Q-function; baud drift $N_{bits}\varepsilon<0.5$; ppm tolerance; frame-error probability $1-(1-p)^N$; parity undetected-error probability; lumped-vs-distributed $\tau_p$ vs $t_r/3$.
**section 9 Signal processing:** Nyquist of the frame stream; windowed mean; standard error $\sigma/\sqrt{N}$; decimation anti-alias $f_c\le f_s/2M$; moving average; MA Dirichlet kernel and nulls; EMA recursion and time constant; 1-D Kalman predict; Kalman gain $P^-/(P^-+r)$; Kalman state/covariance update; steady-state $P_\infty$; 4-state CV transition matrix $\mathbf{F}$; matrix predict/update; process/measurement noise tuning; coasting; alpha-beta update; nearest-neighbor cost and gate; Mahalanobis distance and $\chi^2$ gate.
**section 10 Noise:** Johnson–Nyquist $V_n=\sqrt{4kTRB}$; available noise power $kTB$; induced loop EMF $\mathrm{d}\Phi/\mathrm{d}t$; shielding effectiveness $20\log_{10}(E_0/E_1)$; skin depth $\delta=\sqrt{\rho/\pi f\mu}$; absorption loss $8.686\,t/\delta$; ESD peak current $V/R$; crosstalk coupling; rule-of-three FER bound $3/n$; BER bound from zero errors; discrimination procedure; frame/parity error probabilities; common-mode margin.
**section 11 Thermal:** Joule heating $I^2R$; derating; Arrhenius acceleration factor; MTBF $=1/\lambda$; series failure rates; exponential reliability $e^{-t/\mathrm{MTBF}}$; thermal resistance network $\theta_{JA}=\theta_{JC}+\theta_{CS}+\theta_{SA}$.
**section 12 Measurement:** rise time–bandwidth $t_r=0.35/BW$; rise-time error quadrature; 5× scope rule; sample rate $\ge 4BW$; record length $T=N/f_s$; ground-lead resonance; probe loading pole.

---

## Epilogue — the signal chain end to end

One pass through the whole system, with the governing equation at each stage:

1. **Physics (section 1):** electrons drift at mm/s under $\vec{J}=\sigma\vec{E}$; copper's $\rho=1.68\times10^{-8}\ \Omega\cdot$m makes harness losses milliohms — wires are nearly ideal *conductors* but imperfect *grounds* (shared $IR$ drops couple noise).
2. **Regulation (section 6):** 5 V wall → AMS1117 → 3.3 V at $\eta = V_{out}/V_{in} = 66\%$, $P_{diss} = (V_{in}-V_{out})I$ — 0.85 W at 500 mA, the heat you feel; own ≥1 A rail isolates the radar's burst currents from the MCU (section 6.4).
3. **Decoupling (section 6.5):** bulk + 0.1 µF ceramics at pins hold the rail during nanosecond edges, because $Z=2\pi fL_{path}$ makes distant capacitance useless above a few MHz.
4. **Radar front end (vendor's domain, section 7.6):** FMCW chirp → mix → MHz IF → on-chip ADC ($\Delta = V_{FS}/2^N$, $\mathrm{SNR}=6.02N+1.76$ dB) → FFT/phase extraction → heart/breath/distance values. None of this analog chain leaves the module.
5. **Serialization (section 8):** values framed into TinyFrame packets, shifted out at 115200 baud ($T_b = 8.68\ \mathrm{\mu s}$), 8N1, no parity (checksums instead), 16× oversampled at the receiver; capacity 11 520 B/s vs demand 1702 B/s = 14.8 % utilization; clock error tolerance ±2.6 % per end vs ±0.002 % crystal reality.
6. **Link integrity (section 10):** Johnson noise at µV level, EMI at mV level, margins at hundred-mV level — the stack that yields 0 bad checksums in 1550 frames ($\mathrm{FER}_{95\%} < 1.9\times10^{-3}$).
7. **Host acquisition (section 7–section 8):** FTDI (COM11) or USB CDC (COM9, VID 0x303A) delivers bytes; opening COM9 toggles DTR/RTS → EN/GPIO9 → C3 reset (esptool auto-boot wiring) — a documented, deterministic quirk, absorbed by the app's reconnect logic.
8. **Discrete-time processing (section 9):** 102.6 frames/s ≫ 2×3 Hz Nyquist for heart; rolling 60 s windows ($\sigma_{\bar x}=\sigma/\sqrt N$) for KPIs; decimation with anti-aliasing for charts; 1-D Kalman ($K = P^-/(P^-+r)$) for smoothing, 4-state CV Kalman ($\mathbf{F}$, $\mathbf{Q}$, $\mathbf{R}$) in `fusion.py` for tracks; greedy 0.6 m-gated association for ≤ 3 targets.
9. **Validation (section 12):** byte counters + checksums over hours, not scope shots of single frames — the instrument matched to the statistical, data-layer question being asked.

Each arrow above is a formula in this document; each design choice is one of its worked examples.

---

---

*Sources consulted (beyond project-internal docs): [ADI MT-001 quantization SNR](https://www.analog.com/media/en/training-seminars/tutorials/MT-001.pdf) · [ADI MT-229](https://www.analog.com/media/en/training-seminars/tutorials/MT-229.pdf) · [ADI MT-003 ENOB](https://www.analog.com/media/en/training-seminars/tutorials/MT-003.pdf) · [ADI MT-007 aperture](https://www.analog.com/media/en/training-seminars/tutorials/MT-007.pdf) · [TI AN-236 sampling theorem](https://www.ti.com/lit/pdf/snaa079) · [TI Precision Labs UART](https://www.ti.com/content/dam/videos/external-videos/zh-tw/9/3816841626001/6313217959112.mp4/subassets/uart_protocol_overview_and_error_sources_0.pdf) · [Infineon UART component](https://www.infineon.com/assets/row/public/documents/cross-divisions/396/infineon-component-uart-v2.50-software-module-datasheets-en.pdf) · [allaboutcircuits: UART baud accuracy](https://www.allaboutcircuits.com/technical-articles/the-uart-baud-rate-clock-how-accurate-does-it-need-to-be) · [Espressif boot mode selection (ESP32-C3)](https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html) · [UMW AMS1117 datasheet](https://www.umw-ic.com/static/pdf/97f48ff83d3c89a0ab54538a9382e2eb.pdf) · [ADI LDO fundamentals](https://www.analog.com/en/lp/001/fundamentals-of-ldo-design-and-applications.html) · [TI SLVA477 buck power stage](https://www.ti.com/lit/an/slva477c/slva477c.pdf) · [ADI buck tutorial](https://www.analog.com/en/resources/technical-articles/dc-to-dc-buck-converter-tutorial.html) · [TI decoupling capacitors](https://www.ti.com/content/dam/videos/external-videos/de-de/9/3816841626001/6313253251112.mp4/subassets/notes-decoupling_capacitors.pdf) · [Microchip power/decoupling](https://ww1.microchip.com/downloads/en/DeviceDoc/power.pdf) · [Murata ESR/ESL frequency characteristics](https://article.murata.com/en-global/article/impedance-esr-frequency-characteristics-in-capacitors) · [MIT 6.012 CMOS power](https://ocw.mit.edu/courses/6-012-microelectronic-devices-and-circuits-fall-2009/9181057dd1fc814055e9f56f32d91cfa_MIT6_012F09_lec16_scaling.pdf) · [Harris & Harris CMOS VLSI power](https://pages.hmc.edu/harris/cmosvlsi/4e/lect/lect7.pdf) · [TI SCAA035 CMOS power](https://www.ti.com/lit/an/scaa035b/scaa035b.pdf) · [TI SLVA689 I²C pull-ups](https://www.ti.com/lit/pdf/slva689) · [ESP32-WROOM logic levels](https://cdn-shop.adafruit.com/product-files/3320/3320_module_datasheet.pdf) · [kalmanfilter.net 1-D Kalman](https://kalmanfilter.net/kalman1d_pn.html) · [UIUC Kalman derivation](https://courses.physics.illinois.edu/ece420/sp2022/7_UnderstandingKalmanFilter.pdf) · [Wikipedia alpha-beta filter](https://en.wikipedia.org/wiki/Alpha_beta_filter) · [Wikipedia bit error rate](https://en.wikipedia.org/wiki/Bit_error_rate) · [Baylor BPSK BER](https://web.ecs.baylor.edu/faculty/dong/elc4350/DigitalModulation_Handout.pdf) · [Stanford EE252 thermal noise](https://web.stanford.edu/class/ee252/handouts/antenna_noise.pdf) · [Wikipedia maximum power transfer](https://en.wikipedia.org/wiki/Maximum_power_transfer_theorem) · [Toronto ECE Thévenin/Norton](https://www.eecg.toronto.edu/~johns/ece331/topicSummaries/thevNort.pdf) · [UT Austin Drude/Ohm](https://web2.ph.utexas.edu/~vadim/Classes/2017f/Ohm.pdf) · [Stanford transient response](https://web.stanford.edu/class/archive/engr/engr40m.1178/slides/transient.pdf) · [Penn Physics 364 RC transients](https://www.hep.upenn.edu/Classes/Phys364_fall15/handouts/transients.pdf) · [UC Davis RLC resonance/Q](https://122.physics.ucdavis.edu/sites/default/files/files/Electronics/resonance_qfactr.pdf) · [MIT 6.071 filters](https://ocw.mit.edu/courses/6-071j-introduction-to-electronics-signals-and-measurement-spring-2006/21e9fbf2dd2229133864f1baac0b6335_12_filters.pdf) · [ADI analog filters chapter 8](https://www.analog.com/media/en/training-seminars/design-handbooks/basic-linear-design/chapter8.pdf) · [TI SLVA630 buck ripple](https://www.ti.com/lit/an/slva630a/slva630a.pdf) · [ADI SAR vs ΔΣ](https://www.analog.com/en/resources/technical-articles/precision-sar-sigma-delta-converters.html) · [TI SAR & delta-sigma basics](https://www.ti.com/content/dam/videos/external-videos/en-us/8/3816841626001/6273976070001.mp4/subassets/sar-delta-signma-adcs-understanding-basic-operation-presentation.pdf) · [Tektronix probe primer BW/rise-time](https://www.tek.com/en/documents/whitepaper/abcs-probes-primer) · [Fluke BW–rise-time](https://www.fluke.com/en-in/learn/blog/oscilloscopes/what-is-the-relationship-between-oscilloscope-bandwidth-and-waveform-rise-time) · [R&S serial debug with scope](https://www.rohde-schwarz.com/uk/products/test-and-measurement/essentials-test-equipment/rs-essentials-digital-oscilloscopes/debugging-serial-protocols-with-an-oscilloscope_256727.html) · [TI SLLA268 ground noise](https://www.ti.com/lit/an/slla268/slla268.pdf) · [Microchip EMI/EMC/ESD app note](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ApplicationNotes/ApplicationNotes/00002587A.pdf) · [NIST Arrhenius](https://www.itl.nist.gov/div898/handbook/apr/section1/apr151.htm) · [CDE reliability/MTBF](https://www.cde.com/resources/technical-papers/reliability.pdf) · [Drude/Ohm lecture (UT Austin)](https://web2.ph.utexas.edu/~vadim/Classes/2017f/Ohm.pdf) · [MIT OCW3.225 conductivity](https://ocw.mit.edu/courses/3-225-electronic-and-mechanical-properties-of-materials-fall-2007/386e36fc0277bd2f6cb8e49e14d0882d_lecture_1.pdf).*




