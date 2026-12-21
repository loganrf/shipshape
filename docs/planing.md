# Planing hull resistance (Savitsky 1964, Blount-Fox, porpoising), v0.5.0 and v0.9.0

Shipshape calculates the calm-water resistance of a planing hull by the method of Savitsky (1964).
At each speed, the method finds the running trim, the wetted lengths, the friction, the total
resistance RT and the effective power PE.

Results are not from approved software. Check them before design use.

**Plugin:** entry `planing` (Planing hull resistance (Savitsky)). **Python:** `shipshape planing`,
`planing.savitsky`.

## Inputs

| Input | Plugin field | Python option | Default |
| --- | --- | --- | --- |
| Hull (optional) | **Hull bodies** | `design.sc --hull Hull` | None. With a hull, the beam and the deadrise are measured, and a loading condition can be used |
| Weight and G | **Loading condition**, or **Displacement** and **LCG** | `--loading --condition`, or `--displacement --lcg` | With a condition: Δ, LCG and KG of the condition |
| LCG | **LCG from AP** | `--lcg` | m in the ship frame. With no hull, give it from the transom |
| VCG | **VCG above the keel** | `--vcg` | The KG of the condition. No VCG: the simple case |
| Simple case | **Simple case** | `--simple` | Off |
| Thrust line | **Thrust line below G**, **Thrust line angle** | `--f`, `--epsilon` | 0 m, 0° (general case only) |
| Chine beam | **Chine beam** (0: measure) | `--beam` | The largest breadth of the section at the LCG |
| Deadrise | **Deadrise** (0: measure) | `--deadrise` | The bottom slope at the LCG, from 3 % to 10 % of the beam above the keel |
| Roughness allowance ΔCF | **Roughness allowance** | `--dcf` | 0.0004 (Savitsky) |
| Speeds | **First speed**, **Last speed**, **Number of speeds** | `--speeds 10:40:5` | 10 to 40 kn |
| Radius of gyration in pitch | **Radius of gyration in pitch** | `--r-g` | 0.25 of the hull length (with a hull). With no hull and no value: no dynamic porpoising check |
| Marked speeds | **Cruise speed**, **Top speed** | `--cruise-speed`, `--top-speed` | None. Added to the speeds, given under `marked`, and called out on the resistance chart (RT and PE) |

The LCG for the method is measured from the transom. Shipshape takes the transom at the aft end
of the hull body (`--transom` sets another x).

For a hull with flared topsides above the chine, the measured beam is too large: give the chine beam.

## The method

- CV = V / √(g b), CLβ = Δ / (½ ρ V² b²).
- CLβ = CL0 − 0.0065 β CL0^0.6, and CL0 = τ^1.1 (0.012 λ^0.5 + 0.0055 λ^2.5 / CV²) give λ, the mean
  wetted length / beam, at a trim τ.
- The centre of pressure: lp = λ b (0.75 − 1 / (5.21 CV² / λ² + 2.39)) forward of the transom.
- The friction Df on the wetted bottom area λ b² / cos β, at the mean bottom speed Vm, with
  ITTC-1957 CF + ΔCF.
- **Simple case** (all forces go through G, the thrust is horizontal): the trim is where lp is at
  the LCG. RT = Δ tan τ + Df / cos τ.
- **General case** (VCG given): the trim is where the moments about G are zero:
  Δ [c (1 − sin τ sin(τ+ε)) / cos τ − f sin τ] + Df (a − f) = 0, with c = LCG − lp and
  a = VCG − b tan β / 4. RT is the horizontal part of the thrust.
- The wetted keel and chine lengths: LK, LC = λ b ± b tan β / (2π tan τ). The keel draft at the
  transom is LK sin τ.

## Near the hump: Blount and Fox (1976)

Savitsky's equations give too little resistance near the hump. Blount and Fox ("Small-craft
power prediction", Marine Technology 13(1), 1976) multiply the Savitsky resistance by a factor M
from model tests:

M = 0.98 + 2 (LCG/b)^1.45 e^(−2 (Fn∇ − 0.85)) − 3 (LCG/b) e^(−3 (Fn∇ − 0.85))

with Fn∇ = V / √(g ∇^(1/3)) and b the chine beam. Each row with Fn∇ of 1.0 or more gets M,
RT B-F = M × RT and PE B-F = M × PE. Below Fn∇ 1.0 a note tells you that there is no factor.
M goes to 0.98 at high speed, so the plain Savitsky values are the ones to use there. Use RT B-F
between the hump and full planing (about Fn∇ 1 to 3). For the published example (LCG/b 1.85), M
is 1.51 at 10 kn (Fn∇ 1.28), 1.11 at 20 kn and 0.98 at 60 kn. We found no published numeric
example for M: the tests check it by hand only.

## Porpoising

The porpoising limit is the trim above which a prismatic hull porpoises, as a function of
√(CLβ/2) and the deadrise. It comes from the model tests of Day and Haag (1952), as plotted in
Savitsky (1964). The curves for β 0°, 10° and 20° are cubic fits from OpenPlaning
(E. Castro-Feliciano, MIT licence). Between them the limit is a quadratic in β. Each row gets the
limit τ lim and `porpoising` (true when τ is above τ lim, with a note).

- √(CLβ/2) above 0.30 (slow): no check (a note).
- √(CLβ/2) below 0.13 (fast) or deadrise above 20°: the limit is extrapolated (a note).
- To stop porpoising, move G forward, add trim tabs, or add beam.

## Dynamic porpoising check (v0.9.0)

The Day and Haag limit is for prismatic hulls with G at a usual position. The dynamic check looks
at the heave and pitch motions of the running hull itself (Faltinsen, "Hydrodynamics of
High-Speed Marine Vehicles", 2005, section 9.4.1). The code follows OpenPlaning
(E. Castro-Feliciano, MIT licence), with the Savitsky (1964) wetted lengths that Shipshape uses.

1. At the running trim, Shipshape makes the 2 × 2 matrices of heave and pitch:
   - Mass: the mass of the hull, the mass × r_g² in pitch, and the added mass of the bottom in the
     region before the chines are wet and in the wet-chine region (wedge constant K, eq. 9.63).
   - Damping: from the change of the lift with the trim (Savitsky) and the added mass in heave.
   - Restoring: the change of the vertical force and of the moment about G when the hull moves up
     or pitches a small amount (central differences of the same force model: lift, friction,
     weight and the thrust that balances the drag).
2. The 4 roots s of det(M s² + B s + C) = 0 are the heave-pitch modes. If a root has a real part
   of 0 or more, a motion grows: the hull porpoises (`dyn_stable` false, with a note). Otherwise
   `settling` = 3 / |Re s| of the slowest mode, in s.

The check needs the VCG (it is not for the simple case), a deadrise from 4° to 40° (the range of
the wedge constant) and wetted chines. Each case without the check gets a note.

The two checks can disagree. For the published example below with G moved aft to 10 ft from the
transom, at 40 kn the trim (2.58°) is below the Day and Haag limit (3.06°), but the dynamic check
finds a mode that grows. Use the dynamic check when G or the hull is not like the prismatic test
models.

**Check:** the OpenPlaning README (v0.4.9) prints the running state and the matrices of the
Savitsky (1976) example boat (13.07 m/s, 827 400 N, b 7.315 m, LCG 10.67 m, β 15°, r_g 6.095 m).
From the same running state, Shipshape gives the same mass and damping matrices (to 1 in 10⁵).
From the printed matrices, Shipshape gives the printed settling time of 7.098 s. The restoring
matrix is not compared, because the README example has a trim flap and the Savitsky (1976)
wetted lengths. `tests/test_planing.py` and the Rust tests check these values.

**Outputs** for each speed: CV, CLβ, CL0, τ, λ, lp, LK, LC, the transom draft, Vm, Re, CF, the
wetted area, Df, RT, PE and RT/Δ, then Fn∇, the porpoising limit and check, the dynamic check (`dyn_stable`, `settling`), M, RT B-F and PE B-F. The plugin writes a note and, with the drawing boxes, a drawing
with the resistance chart, the trim chart and the table.

## Limits

The method gives a note outside the range of its data:

- CV from 0.6 to 13. Below CV 1.5 the hull is at the hump or slower and does not plane yet. Do not
  use the method there; use `resistance` (Holtrop or van Oortmerssen) for the displacement speeds.
- Trim from 2° to 15°, λ up to 4, deadrise from 10° to 30°.
- Dry chines (LC < 0) get a note: the lift equations are for wetted chines.
- If no trim from 0.2° to 25° balances the moments, the row has no result (the LCG is too far
  forward or aft for that speed).

Not in this version: Fung's method, spray rails,
steps, warped bottoms, flaps and trim tabs, and waves.

## Check: a published example

Savitsky (2009), "The effect of bottom warp on the performance of planing hulls" (SNAME New York
section, March 2009), uses the 1964 method for a 32 ft monohull: Δ 10 000 lb, chine beam 7.8 ft,
deadrise 12.5°, LCG 14.4 ft forward of the transom, no roughness allowance, simple case. The paper
reads its results from curves, so they are approximate.

| V (kn) | CV | τ (°) | λ | RT (kN) | PE (kW) | RT/Δ | Paper: τ, RT/Δ |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 20 | 2.13 | 2.96 | 3.60 | 4.76 | 49.0 | 0.107 | about 3°, 0.10 |
| 30 | 3.20 | 2.66 | 2.91 | 6.41 | 98.9 | 0.144 | |
| 40 | 4.26 | 1.99 | 2.69 | 8.49 | 174.7 | 0.191 | 2°, 0.20 (CLβ 0.036; ours 0.036) |
| 50 | 5.33 | 1.51 | 2.61 | 11.39 | 293.0 | 0.256 | |
| 60 | 6.39 | 1.19 | 2.56 | 15.05 | 464.5 | 0.338 | about 1°, 0.35 |

The same example with the hump factor and the porpoising limit (τ lim):

| V (kn) | Fn∇ | M | RT B-F (kN) | τ (°) | τ lim (°) |
| --- | --- | --- | --- | --- | --- |
| 10 | 1.28 | 1.51 | 3.74 | 2.01 | - (too slow) |
| 20 | 2.56 | 1.11 | 5.27 | 2.96 | 8.39 |
| 40 | 5.13 | 0.98 | 8.33 | 1.99 | 3.06 |
| 60 | 7.69 | 0.98 | 14.75 | 1.19 | 2.36 (extrapolated) |

The trim stays below the limit: the hull does not porpoise. With G at 6 ft from the transom, the
trim at 40 kn is 3.49°, above the limit of 3.06°.

`tests/test_planing.py` checks these values. `tests/test_plugin_planing.py` checks that the
plugin gives the same numbers as Python (the example, and the 100 ft hull with measured beam and
deadrise).
