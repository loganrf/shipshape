# Resistance: phase 5, steps R1, R2 and R4

As of 13 Dec 2026. This is steps R1 (Python) and R2 (plugin entry) of phase 5 in the spec ("Requirements 4: resistance and
propulsion", RP-01 to RP-03). The design notes are in the doc "Shipshape resistance and
propulsion: options and plan".

## What it does

`shipshape.resistance` gives the calm-water resistance and the effective power of a
displacement hull at a range of speeds.

| Item | Function | Method |
| --- | --- | --- |
| RP-01 | `cf_ittc57` | ITTC-1957 friction line |
| RP-02 | `holtrop_mennen` | Holtrop and Mennen, "An approximate power prediction method", International Shipbuilding Progress 29, 1982 |
| RP-03 | `measure` | The inputs of RP-02, measured on the B-rep at a draft |

```bash
shipshape resistance tests/data/hull-100ft.sc --hull Hull --forward +Y --draft 1.2 --speeds 5:12:1 --out r.json
```

Options: `--stern pram|v|normal|u` (Cstern), `--appendages` (bodies) or `--sapp` (m²),
`--k2` (1+k2 of the appendages), `--ie-formula` and `--s-formula` (use Holtrop's formulas
in place of the measured iE and S), `--hull-speed` (stop at the hull speed 1.34 √LWL, LWL
in ft, about Fn 0.40: faster speeds are left out, the hull speed becomes the last speed and a
note tells you; the JSON always gives `hull_speed_kn`). `--cruise-speed` and `--top-speed` (kn) add those speeds, give their RT and PE under `marked`
in the JSON, and the plugin marks them on the RT and PE charts with callouts. An output file that ends in `.csv` gets the table only.
A `.json` file gets the measured inputs, the inputs used and the table.

The validity checks (input errors, the Holtrop-Mennen data range, 1+k1, laminar flow, the
units for small craft) are in [validity.md](validity.md).

## Measured inputs

`measure` uses the upright hydrostatics at the draft (L = LWL, B = BWL, ∇, LCB, Cm, Cwp and
the wetted area S). It also measures these values:

| Input | How |
| --- | --- |
| x_AP, x_FP | The ends of the waterline. LCB is in % of L from the middle of the waterline, + forward |
| AT | Area of the hull faces on the aft end plane of the waterline, below the waterplane (a transom normal to x). A raked or a pointed stern gives 0 |
| ABT, hB | Area and centroid height of the section at x_FP of the pieces that go forward of x_FP (a bulb). No bulb gives 0 |
| iE | Angle of a least-squares line through the waterline half-breadths at 1 %, 2 %, 3 %, 4 % and 5 % of LWL aft of x_FP. This skips the local shape at the stem |
| SAPP | Wetted area of the appendage bodies below the waterplane |

### At a loading condition

With `--loading` and `--condition` (and the plugin's "Loading condition" field), the solver
finds the free-floating position of the condition (HS-05, KG with the free-surface moment).
It measures the hull upright at the mean draft (the mean of the drafts at AP and FP), and it
uses the drafts at FP and AP as TF and TA. A heel above 0.5° gets a note: the method is for
the upright hull. The drafts are at AP (x = 0) and FP (x = Lpp, else the forward end of the
hull), not at the ends of the waterline.

The 100 ft hull at "Full load departure" (examples/hull-100ft/loading.json): Δ 110.7 t,
T AP 1.227 m, T FP 1.116 m (trim 0.111 m by the stern). At 9 kn, RT is 7.44 kN and PE is
34.5 kW. The Python run takes 33 s.

## V-06: the worked example of the 1982 paper

Single screw, 25 kn, L 205 m, B 32 m, T 10 m, ∇ 37 500 m³, lcb −0.75 %, ABT 20 m²,
hB 4 m, AT 16 m², SAPP 50 m², 1+k2 1.5, Cstern +10, iE 12.08°. Seawater 1025 kg/m³,
ν 1.18831 × 10⁻⁶ m²/s.

| Value | Paper | shipshape | Difference |
| --- | --- | --- | --- |
| S (formula), m² | 7381.45 | 7381.45 | 0.00 % |
| LR, m | 81.385 | 81.385 | 0.00 % |
| iE (formula), degrees | 12.08 | 12.08 | −0.02 % |
| RF, kN | 869.63 | 869.64 | 0.00 % |
| RAPP, kN | 8.83 | 8.84 | +0.07 % |
| RW, kN | 557.11 | 556.86 | −0.04 % |
| RB, kN | 0.049 | 0.049 | +0.4 % |
| RTR, kN | 0.00 | 0.00 | 0 |
| RA, kN | 221.98 | 220.57 | −0.63 % |
| RT, kN | 1793.26 | 1792.01 | −0.07 % |
| PE, kW | 23 063 | 23 047 | −0.07 % |

Gate V-06 passes for resistance: all components are within 1 %. The paper prints CA =
0.000352, which gives the RA of shipshape. The small difference in RA is in the paper.
The propulsion part of V-06 (w, t, ηR, η0) passes too: see [propulsion.md](propulsion.md).

The paper was read from an OCR copy. The example lcb (−0.75 %) agrees with the printed LR
(81.385 m) and iE (12.08°).

## The 100 ft hull at the DWL

Draft 1.2 m, seawater, no appendages, normal stern. Measured: L 29.024 m, B 5.944 m,
∇ 110.66 m³, lcb −2.12 %, Cp 0.620, Cm 0.862, S 160.11 m², AT 0.522 m², ABT 0, iE 11.1°.
Run time 7 s headless.

| Speed, kn | Fn | RF, kN | RW, kN | RTR, kN | RA, kN | RT, kN | PE, kW |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0.152 | 1.21 | 0.01 | 0.17 | 0.38 | 2.01 | 5.2 |
| 6 | 0.183 | 1.70 | 0.07 | 0.19 | 0.55 | 2.85 | 8.8 |
| 7 | 0.213 | 2.26 | 0.28 | 0.19 | 0.75 | 3.93 | 14.1 |
| 8 | 0.244 | 2.89 | 0.67 | 0.15 | 0.98 | 5.27 | 21.7 |
| **9 (cruise)** | **0.274** | **3.60** | **1.98** | **0.07** | **1.24** | **7.60** | **35.2** |
| 10 | 0.305 | 4.38 | 3.46 | 0.00 | 1.54 | 10.24 | 52.7 |
| 11 | 0.335 | 5.23 | 4.43 | 0.00 | 1.86 | 12.55 | 71.0 |
| 12 | 0.366 | 6.14 | 7.06 | 0.00 | 2.21 | 16.63 | 102.7 |

1+k1 is 1.198. RT includes (1+k1)·RF.

Findings:

1. **iE.** The measured iE is 11.1°. Holtrop's formula gives 23.7° for this hull. With the
   formula iE, RT at 9 kn is 8.14 kN (+7 %). The measured value is the better input,
   because the formula only knows the main dimensions.
2. **B/T is 4.95.** This is wide for the ships in Holtrop's data. Step R4 (Van Oortmerssen,
   small ships) and step R5 (OpenFOAM) are the cross-checks.
3. **RA is 16 % of RT at 9 kn.** Holtrop's correlation allowance CA is for ships; at
   L = 29 m it is large (CA = 0.00071). Use it with care for small craft.
4. **The transom is immersed 150 mm at the DWL.** RTR goes to 0 above about 9.6 kn, where the
   transom runs dry (FnT > 5).

## The plugin entry `resistance` (R2)

The entry "Resistance and effective power" is a port of `shipshape resistance`. It has the
same inputs: a draft or a loading condition, the speeds (first, last, count), the stern shape,
the appendage bodies or their wetted area, 1+k2, and the two formula check boxes. It gives:

- a note "Shipshape: resistance" with the inputs and the table;
- the drawing "Shipshape resistance" with the check boxes "Drawing: resistance and power
  charts" (RT, (1+k1)·RF and RW against speed; PE against speed) and "Drawing: table";
- the reply, with the keys of the Python JSON output.

Differences from Python:

- No R-03 retries (a failed host command fails the run). As in `hydro-table`, the hull is cut
  at the middle of its length first. The piece at midship is then cut there for Cm.
- If Cp is 0.95 or more (a box barge), the entry stops with an error, as the Python code does.

Tests: `tests/test_plugin_resistance.py` compares the plugin with Python on the 100 ft hull at
the DWL (all inputs within 1e-6, iE within 0.01°, every row within 1e-4), on the Wigley hull
with a rudder body and a U stern, and on the Wigley hull at a loading condition with trim.
`plugin/shipshape/tests/resistance-100ft.json` and `resistance-barge.json` are the `solidcraft
plugin test` cases. The 100 ft hull at the DWL uses 50 host calls and about 8 s.

**Fixed: the plugin's tank cut on the 100 ft hull.** With the conditions of
`examples/hull-100ft/loading.json`, `stab-gz`, `loading-report`, `tank-table` and `resistance`
stopped with "solid.split_body failed" (SolidCraft 0.62 kernel). The cause was not the
equilibrium. The tank volumes are cut from the hull with the planes of each tank box. A box
that goes down to z = 0 gives a plane that almost touches the keel, and the kernel cannot do
that cut on the full hull. The plugin cannot retry a failed cut (R-03). Now the plugin first
cuts each hull body on the centreplane (when the body crosses it), then cuts the tank box on
each half. All the tanks of the example get their volumes. At "Full load departure", 9 kn:
RT 7.44 kN. At "10 % arrival": 7.12 kN. At "Lightship": 6.93 kN.
`test_100ft_example_conditions` and `test_100ft_example_tanks_and_gz` check this.

## Step R4: sailing yachts and small ships (RP-09, RP-10)

`--method` (plugin field **Resistance method**) selects the method. The default is `holtrop`.
The same measured inputs are used. `measure` now also gives the LCF (`lcf`, % of L from the
middle of the waterline, + forward). `shipshape propulsion` and the plugin entry `propulsion`
take the same choice.

| Method | Function | For | Source |
| --- | --- | --- | --- |
| `holtrop` | `holtrop_mennen` | Ships and motor yachts | Holtrop and Mennen (1982) |
| `dsyhs` | `dsyhs` | The canoe body of a sailing yacht, upright | Keuning and Katgert, "A bare hull resistance prediction method derived from the results of the Delft Systematic Yacht Hull Series extended to higher speeds", 2008, Table 2 |
| `oortmerssen` | `oortmerssen` | Small ships: tugs, trawlers, coasters | Van Oortmerssen, "A power prediction method and its application to small ships", International Shipbuilding Progress 18, 1971, Table II |

**DSYHS.** RT = RF + RR + RAPP. RF uses ITTC-1957 at Rn = V × 0.7 LWL / ν, on the measured
wetted area, with no form factor. RR / (ρ g ∇) = a0 + (∇^(1/3) / LWL) × (a1 LCBfp / LWL + a2 Cp +
a3 ∇^(2/3) / Aw + a4 BWL / LWL + a5 LCBfp / LCFfp + a6 BWL / Tc + a7 Cm). The table has
rows at Fn 0.15 to 0.75. Between rows RR is linear. Below Fn 0.15, RR goes linearly to 0. Above
0.75, the 0.75 value is used with a note. A negative RR is set to 0 with a note.

- Select only the **canoe body** as the hull. Select the keel and the rudder as appendages.
  Their friction is RAPP = q × SAPP × (1+k2) × CF. The DSYHS keel and rudder residuary
  resistance and the heeled resistance are not in this step.
- A hull outside the DSYHS models gets a note: Cp 0.52 to 0.60, Cm 0.65 to 0.78, L/B 2.73
  to 5.00, B/Tc 2.46 to 19.38, L/∇^(1/3) 4.34 to 8.50, LCB 0.50 to 0.56 L from FP.
- The coefficients were read from three independent copies of Table 2 (two open-source VPP
  programs and a MATLAB VPP). They agree, except one copy has a3 = 0.8762 at Fn 0.55. The
  two other copies, which were read from the paper, give 0.8726. shipshape uses 0.8726.

**Van Oortmerssen.** RR / (ρ g ∇) = C1 e^(−m Fn⁻²/9) + e^(−m Fn⁻²) (C2 + C3 sin Fn⁻² +
C4 cos Fn⁻²), m = 0.14347 Cp^−2.1976. Each Ci is 10⁻³ × a sum of terms in lcb, lcb², Cp, Cp²,
L/B, (L/B)², Cwl, Cwl², B/T, (B/T)² and Cm, with Cwl = iE × L/B (iE in degrees). RF uses
ITTC-1957 at LWL. The roughness allowance 0.00035 on CF is in RA. The coefficients are those of
the open-source Hullform program (`oortme.c`), which match Table II of the paper.

- The paper uses L = (LPP + LWL) / 2. shipshape uses LWL.
- A hull outside the data gets a note: L 8 to 80 m, ∇ 5 to 3000 m³, L/B 3 to 6.2, B/T 1.9 to
  4.0, Cp 0.50 to 0.73, Cm 0.70 to 0.97, lcb −7 to +2.8 % L, iE 10 to 46°. A speed above
  Fn 0.5 gets a note.

### The 100 ft hull at 1.2 m, three methods

| V (kn) | Holtrop RT (kN) | DSYHS RT (kN) | Van Oortmerssen RT (kN) |
| --- | --- | --- | --- |
| 6 | 2.85 | 1.87 | 2.67 |
| 8 | 5.27 | 4.02 | 5.05 |
| 9 | 7.60 | 5.87 | 5.54 |
| 10 | 10.24 | 8.12 | 11.08 |

The 100 ft hull is a motor hull, so it is outside the DSYHS data (Cp 0.62, Cm 0.86) and
outside van Oortmerssen's B/T (4.95). The table shows the spread of the methods only. The
van Oortmerssen curve has a hollow near 9 kn: the sin and cos terms make it wave.

### V-08

The paper of Keuning and Katgert prints the model particulars and plots, but no numbers of a
worked example. So V-08 ("a published DSYHS example yacht within 2 %") is not run. The tests
check RR at a table row by hand, the interpolation, the range notes, and that the plugin gives
the Python values (`tests/test_resistance.py`, `tests/test_plugin_resistance.py`). If you have
measured data of a DSYHS model or a yacht, send it and it can be V-08.

## Limits

- The 1982 wave resistance formula is for Fn up to about 0.45. A row above that gets a
  note. The 1984 high-speed formula is not in this step.
- The hull is measured upright at one draft. A trim changes only TF and TA in the formulas.
- One 1+k2 for all appendages. The module has the typical values of the paper in `K2`.
- Viscosity: ITTC values at 15 °C; seawater for a density of 1.01 t/m³ or more, else fresh
  water.

## Tests

`tests/test_resistance.py`: V-06 (no CAD), the box barge with a box bulb and a box rudder
(AT, ABT, hB, SAPP, LCB in closed form), the Wigley hull (iE in closed form), and the
command on the 100 ft hull.
