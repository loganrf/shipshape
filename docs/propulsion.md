# Propulsion, power and range (phase 5, step R3)

Step R3 goes from the effective power PE of `shipshape resistance` to the power at the engine
or the motor, and to the fuel use and the range. It is in Python (`shipshape.propulsion`,
`shipshape propulsion`) and in the plugin (entry `propulsion`).

| Spec | Function | Source |
| --- | --- | --- |
| RP-05 | `holtrop_factors`: w, t, ηR | Holtrop and Mennen, "An approximate power prediction method", International Shipbuilding Progress 29, 1982 |
| RP-06, RP-07 | `kt_kq`, `scale_correction`, `keller`, `propulsion` | Wageningen B-series: Oosterveld and van Oossanen (1975), the polynomials of Table A1 in DTIC report ADA455497; Keller's AE/A0; the 1982 paper for the full-scale correction |
| RP-08 | `Fuel`, `propulsion(..., fuel=)` | Fuel use = (PB × (1 + sea margin) + other loads) × SFC |

## Use

```
shipshape propulsion tests/data/hull-100ft.sc --hull Hull --forward +Y \
    --loading examples/hull-100ft/loading.json --condition "Full load departure" \
    --speeds 6:11:1 --D 0.9 --hub 0.55 --screws 2 --rpm 300 --design-speed 9 --eta-g 0.92 --out p.json
```

The resistance options are the same as for `shipshape resistance`, also `--method` and
`--hull-speed` (stop at the hull speed 1.34 √LWL ft; plugin: **Stop at the hull speed**).
With `--hull-speed`, a design speed above the hull speed uses the hull speed row (with a note).
`--cruise-speed` and `--top-speed` add those speeds. The JSON gives PE, PD, PB, rpm, fuel and range
at them under `marked`. The plugin marks PB and PE on the power chart and the range on the range chart. The propeller options:

- `--D` the diameter (m), `--Z` the number of blades (default 4), `--screws 1` or `2`.
- `--hub` the height of the shaft centre above the baseline (m). The default is D/2 + 0.2 m.
  The shaft immersion h (for Keller) is the draft at AP minus this height.
- `--ear` AE/A0. If you do not give it, Keller's formula at the design speed gives it, with
  K = 0.2 (single screw) or 0.1 (twin screw) (`--keller-k`). The result is kept in the
  B-series range 0.30 to 1.05.
- The pitch is fixed. Give `--pd`, or give `--rpm` at the design speed and the P/D comes from
  the thrust, or give neither and the P/D with the highest η0 at the design speed is used.
  `--design-speed` is the fastest speed if you do not give it.
- `--eta-s` (default 0.99) and `--eta-g` (default 1.0: no gearbox) give PS = PD / ηS and
  PB = PS / ηG. For a diesel-electric drive, put the motor and converter efficiency in `--eta-g`.
- `--max-power` (kW, all engines or motors) gives a note at each speed where PB is above it.
  A run with SAPP 0 gets a note (no appendage drag). See [validity.md](validity.md).
- `--no-scale` uses the model-scale B-series values (Rn = 2·10⁶).
- Fuel: with `--condition`, the fuel is the mass in the tanks of the condition whose names
  start with "FO" or have "fuel" in them (`--fuel-tanks` gives other names). `--fuel-mass`
  gives the mass directly. `--sfc` (g/kWh, default 210), `--reserve` (% kept, default 10),
  `--aux-kw` (other loads on the same fuel), `--margin` (% sea margin on PB, default 15).

The reply has one row for each speed: w, t, ηR, J, KT, KQ, η0, ηH, ηD, rpm, thrust and torque
of one propeller, PD, PS and PB of all propellers, the Keller AE/A0 at that speed, and, with
fuel, the fuel use (kg/h), the endurance (h) and the range (nm).

## Method

For each speed: the thrust of one propeller is T = RT / ((1 − t) × number of propellers), and
the advance speed is VA = V (1 − w). The J at which KT(J) = T / (ρ VA² D²) × J² gives KT,
KQ, η0 = J KT / (2π KQ) and n = VA / (J D). Then ηD = η0 × ηH × ηR, ηH = (1 − t) / (1 − w),
and PD = PE / ηD.

- Single screw: the 1982 formulas for a conventional stern (they use CV = (1+k1) CF + CA, the
  stern shape Cstern, S and the draft at AP). Twin screw: the 1982 twin screw formulas.
  w changes with speed through CV.
- ηR for twin screw uses P/D, and for single screw it uses AE/A0. AE/A0 by Keller needs the
  thrust, which needs t. `propulsion` repeats these steps until they agree.
- The full-scale correction (1982 paper, from ITTC-1978): ΔCD = (2 + 4 t/c) [0.003605 −
  (1.89 + 1.62 log(c/kp))^−2.5], with c and t/c at 0.75 R of the B-series and kp = 30 µm.
  KT ship = KT − 0.3 ΔCD (P/D) (c Z / D), KQ ship = KQ − 0.25 ΔCD (c Z / D).

## V-06: the worked example of the 1982 paper

The ship of the example (see [resistance.md](resistance.md)), single screw, D 8 m, Z 4,
0.2 m clear of the keel (shaft centre 4.2 m above the keel), at the paper's n = 1.6594 Hz.

| Value | Paper | shipshape | Difference |
| --- | --- | --- | --- |
| AE/A0 (Keller) | 0.7392 (from its thrust) | 0.7390 | −0.03 % |
| w | 0.2584 | 0.2580 | −0.14 % |
| t | 0.1747 | 0.1747 | 0.00 % |
| ηR | 0.9931 | 0.9931 | 0.00 % |
| Thrust, kN | 2172.75 | 2171.23 | −0.07 % |
| η0 | 0.6461 | 0.6490 | +0.45 % |
| PS, kW | 32 621 | 32 470 | −0.46 % |

Gate V-06 passes for propulsion: all values are within 1 %. The P/D at this n is 1.038.
Without the full-scale correction η0 is 0.6437 (−0.37 %). The paper does not print its P/D,
so the small η0 difference cannot be put on one cause. The paper's values come from an OCR
copy; the AE/A0 of the paper is not printed, but Keller with the printed thrust gives 0.7392,
and that value gives the printed ηR.

Tests: `tests/test_propulsion.py` (V-06, V-07 the B-series values, the pitch choices, twin screw
and the range).

## The 100 ft hull

"Full load departure" of `examples/hull-100ft/loading.json` (ASSUMED data), twin screw,
D 0.9 m, Z 4, shaft centre 0.55 m above the baseline, 300 rpm at 9 kn, ηS 0.99, ηG 0.92
(electric drive). The fuel is FO P + FO S = 8.11 t.

| V (kn) | RT (kN) | PE (kW) | w | t | J | η0 | ηD | rpm | PB (kW) | Range (nm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | 5.09 | 20.95 | 0.102 | 0.108 | 0.964 | 0.694 | 0.663 | 255.5 | 34.69 | 6968 |
| 9 | 7.44 | 34.45 | 0.102 | 0.108 | 0.924 | 0.679 | 0.648 | 300.0 | 58.33 | 4662 |
| 10 | 10.04 | 51.65 | 0.102 | 0.108 | 0.899 | 0.669 | 0.639 | 342.6 | 88.81 | 3402 |

The P/D is 1.364. Keller gives an AE/A0 below 0.30 at 9 kn, so the smallest B-series AE/A0
(0.30) is used, with a note. The range has no hotel load: add it with `--aux-kw`.

The diameter, the rpm and the efficiencies are examples. They are not data of the design.

## Plugin

The entry "Propulsion, power and range" (`propulsion`) has the fields of the resistance entry,
the propeller fields and the fuel fields. Blank fields mean the same defaults as the command.
The fuel tanks field takes names with commas. It writes a note ("Shipshape: propulsion") and,
with the check boxes, the drawing "Shipshape propulsion": the power chart (PE, PD, PB), the
range chart (with fuel) and the table.

`tests/test_plugin_propulsion.py` compares the plugin with Python on the 100 ft hull (three
propeller set-ups, all values within 1e-6) and at "Full load departure" with the fuel tanks.
`plugin/shipshape/tests/propulsion-100ft.json` is the `solidcraft plugin test` case.

## Limits

- The B-series data: Z 2 to 7, AE/A0 0.30 to 1.05, P/D 0.5 to 1.4. Values outside get a note.
- The 1982 w and t formulas are statistics of model tests of ships. Small craft with a wide
  flat stern (B/T above about 4) are at the edge of the data.
- Only a fixed pitch propeller in open water behind the hull. No ducts, no controllable pitch,
  no shaft angle effect.
- Keller is a simple cavitation check. It is not a cavitation analysis.
- The range uses one SFC for all loads. It does not change with the engine load.
