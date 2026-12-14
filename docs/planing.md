# Planing hull resistance (Savitsky 1964), v0.5.0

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

**Outputs** for each speed: CV, CLβ, CL0, τ, λ, lp, LK, LC, the transom draft, Vm, Re, CF, the
wetted area, Df, RT, PE and RT/Δ. The plugin writes a note and, with the drawing boxes, a drawing
with the resistance chart, the trim chart and the table.

## Limits

The method gives a note outside the range of its data:

- CV from 0.6 to 13. Below CV 1.5 the hull is at the hump or slower and does not plane yet. Do not
  use the method there; use `resistance` (Holtrop or van Oortmerssen) for the displacement speeds.
- Trim from 2° to 15°, λ up to 4, deadrise from 10° to 30°.
- Dry chines (LC < 0) get a note: the lift equations are for wetted chines.
- If no trim from 0.2° to 25° balances the moments, the row has no result (the LCG is too far
  forward or aft for that speed).

Not in this version: the hump-speed methods (Blount-Fox, Fung), porpoising limits, spray rails,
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

`tests/test_planing.py` checks these values. `tests/test_plugin_planing.py` checks that the
plugin gives the same numbers as Python (the example, and the 100 ft hull with measured beam and
deadrise).
