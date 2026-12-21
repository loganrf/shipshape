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

## Battery (EL1)

With `--battery-kwh` (plugin: **Power source for the range** = Battery), the range and the
endurance come from a battery, not from fuel. The calculation is `marinekit.energy` (Python) and
`marinekit_core::energy` (plugin), in the shared repository
[marinekit](https://github.com/loganrf/marinekit/blob/main/docs/energy.md). PE, PD and PB do not
change.

```
shipshape propulsion design.sc --hull Hull --draft 0.3 --speeds 1:8:0.5 --D 0.25 --rpm 1200 \
    --battery-kwh 10 --chemistry lfp --pack-v 48 --motor-rated 4 \
    --motor-eta "10:0.80, 25:0.88, 50:0.92, 100:0.92" --hotel 0.1 --out p.json
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--battery-kwh` | | Nominal energy of all packs (kWh). Turns on the battery path |
| `--chemistry` | `lfp` | `lfp`, `nmc` or `lead`. Sets the defaults of `--dod`, `--c-rate`, `--peukert`, `--rated-hours` |
| `--pack-v` | 48 | Pack voltage (V), for the current |
| `--dod`, `--soh`, `--temp-factor`, `--battery-reserve` | chemistry, 100, 1.0, 10 | Usable depth of discharge (%), state of health (%), cold factor, energy kept back (%) |
| `--c-rate`, `--peukert`, `--rated-hours`, `--eta-bus` | chemistry, 0.98 | Discharge limit (1/h), Peukert exponent, rated hours, BMS and cable efficiency |
| `--motor-rated` | | Rated power of all motors (kW). Necessary for efficiency pairs |
| `--motor-eta` | 0.92 | Motor efficiency: a constant or `load %:eta` pairs |
| `--ctrl-eta` | 0.97 | Motor controller efficiency |
| `--hotel` | 0 | Other loads on the battery (kW) |
| `--margin` | 15 | Sea margin on PB (the same option as for fuel) |

Do not give fuel and a battery together. With a battery, keep `--eta-g` for a gearbox only (1.0
with no gearbox): the motor and the controller are in `--motor-eta` and `--ctrl-eta`. A note
tells you if ηG is below 0.9 with a battery.

At each speed:

```
P_batt = PB (1 + margin) / (eta_motor(load) eta_ctrl) / eta_bus + P_hotel / eta_bus
t      = f H min(I_r / I, (I_r / I)^k),   f = DoD SoH k_T (1 - reserve)
range  = t V,   energy per nm = P_batt / V
```

The JSON gets `power_source` ("battery"), `battery` and `drive` (the inputs as used, with the
chemistry defaults that were used in `battery.defaults`), `best_range` (the speed of the smallest
energy per nm, with a parabola fit) and `energy` (one row for each speed: motor load, motor
efficiency, P_batt, current, C-rate, endurance, range, energy per nm, notes; and `marked`). The
points of `result` get `endurance_h` and `range_nm`; `fuel_kg_h` stays empty.

The plugin adds P batt to the power chart and the best-range speed to the range chart. With a
battery, the table shows V, η0, ηD, rpm, PB, P batt, I, range and energy per nm (a drawing has at
most 64 texts, so w, t, J and PD are only in the note and the reply). The note has a battery block.

Notes: the battery's continuous discharge limit, the motor rated power, the motor efficiency held
outside the pairs, the best-range speed at the end of the speed range, lead-acid above DoD 50 %,
a hotel load above half of the battery power, and ηG below 0.9.

V-11 (`tests/test_propulsion.py::test_v11_hull100_battery`): the 100 ft hull at 1.2 m with a
2000 kWh, 800 V battery and 150 kW of motors. The best-range speed is below the hull speed and
goes up when the hotel load goes from 15 kW to 40 kW. Above the best-range speed the range falls
with speed.

## Thrusters from a data sheet (EL2)

Small craft (USV, ROV, AUV) often use thrusters with a motor, controller and propeller in one unit.
The maker gives bollard data: electrical power, thrust and often rpm. Give that table in place of a
propeller:

```
shipshape propulsion usv.sc --hull Hull --forward +X --draft 0.12 --speeds 1:5:0.5 \
    --thruster t200-16v.csv --thruster-count 2 --thruster-vmax 7 \
    --battery-kwh 1 --pack-v 16 --out usv.json
```

- `--thruster`: CSV with a header. Give `power_w` or `power_kw`, `thrust_n`, `thrust_kgf` or
  `thrust_kn`, and optional `rpm`. Other columns are not used. Rows with no forward thrust are not used.
- `--thruster-count`: equal thrusters that push forward. `--thruster-vmax` (kn): advance speed of
  zero thrust at full power. `--thruster-wake w,t`: wake fraction and thrust deduction (default 0,0).
- `--thruster-z` and `--thruster-d` (m): shaft centre above the keel and propeller diameter of
  the thrusters, for the checks of the thrust and the ventilation (below).
- `--thruster-speed-table`: a CSV with `speed_kn`, power and thrust at speed. Then it is used in
  place of the bollard model.
- Do not give `--D` or fuel. The power is electrical, so the battery takes it with no motor or
  controller loss, and the sea margin (`--margin`) goes on the thrust, not on the power.

The model is in marinekit (`docs/thruster.md` there): T = T0(P)(1 − VA/Vmax(P)). It uses the
bollard power at the same rpm, so the power at speed is on the safe side. The reply has `drive`
`thruster`, `thruster`, `points` (thrust and power_w of one thruster, pb_kw of all, rpm, load_pct)
and, with a battery, `battery`, `energy` and `best_range` as for EL1.

Check: a 2 m Wigley hull with two Blue Robotics T200 at 16 V (`tests/data/t200-16v.csv`) needs
13 W per thruster at 2 kn and 219 W at 4 kn, and cannot make 5 kn.

## Thrust and ventilation checks (v0.9.0)

Each `propulsion` run with a propeller, and each thruster run with `--thruster-z` and
`--thruster-d` (plugin: **Shaft centre above the baseline** and **Propeller diameter of a
thruster**, give the two together), has `drive_check` in the reply:

- `thrust_n`: the largest thrust of all propellers (the largest thrust of the points) or of all
  thrusters (the largest bollard thrust of the table × count). `thrust_weight`: that thrust / Δ·g.
- `trim_deg`: the bow-up trim from that thrust, T·(zG − z) / (Δ·g·GMl), with GMl = KB + BMl − zG
  from the hydrostatics at the mean draft. zG is `--vcg` (plugin: VCG, Savitsky only) or, with no
  VCG, the mean draft (`g_from` `waterline`). This is a static, small-angle estimate. It is not
  calculated for `--method savitsky`: Savitsky has the thrust moment in the planing equilibrium.
- `tip_immersion` (m) and `tip_immersion_d` (/D): the waterline at AP − shaft centre − D/2.

Notes: a trim above 2° ("… trims the craft … bow-up"), and a tip immersion from 0 to 0.25 D ("… it
can ventilate …"). The two limits are engineering choices (`TRIM_LIMIT`, `TIP_LIMIT` in
`shipshape.propulsion`), not limits from a standard. A propeller tip above the waterline has the
older note. The checks use the static draft at AP; squat, trim at speed and waves change the
immersion.

Checks: `tests/test_propulsion.py` (the formulas by hand, and a 2 m USV with two T200 thrusters:
shaft 70 mm above the keel, D 76 mm, tip immersion 0.16 D gives the ventilation note) and
`tests/test_plugin_propulsion.py` (the plugin gives the numbers and notes of the CLI).

## Planing hulls (EL3)

`--method savitsky` takes the Savitsky (1964) rows of `shipshape planing` in place of a
displacement-hull method. The displacement and LCG come from the condition, or from the hull at
`--draft` (LCG = LCB). The chine beam and deadrise are measured at the LCG (or give `--beam` and
`--deadrise`). `--vcg`, `--simple`, `--f` and `--epsilon` are as for `shipshape planing`.

Savitsky gives no w, t or ηR, so the propeller uses w = t = 0 and ηR = 1 (as for an outboard or a
stern drive). Give `--wake w,t` for other values; `--wake` also replaces Holtrop's w and t for the
other methods. A speed with no Savitsky result has no power, with a note. The thruster path
works with Savitsky rows too. The shaft immersion check uses the static draft at AP.

## Battery sizing (EL3)

`--target-range` (nm) at `--target-speed` (kn) gives the battery energy, mass and volume, and
then runs as with `--battery-kwh` set to that energy:

```
shipshape propulsion hull.sc --hull Hull --forward +Y --loading loading.json \
    --condition "Full load departure" --speeds 6:10:1 --D 0.9 --hub 0.55 --screws 2 \
    --target-range 300 --target-speed 8 --pack-v 800 --motor-rated 150 --hotel 10 \
    --battery-lcg 12 --battery-vcg 1.0 --out sized.json
```

- The model is marinekit `size_battery` (closed form from the endurance; the C-rate can set the size).
- `--specific-energy` (Wh/kg) and `--energy-density` (Wh/L) default to the chemistry presets.
  The volume is a check only: Shipshape does not check that the battery fits in a space.
- With `--condition`, the battery goes into the condition as the item "Battery (sized)" (group
  lightship, weight group battery) at `--battery-lcg`, `--battery-tcg`, `--battery-vcg`, in a copy
  of the loading data (the file does not change). The run repeats until the mass changes by less
  than 1 %, at most 5 repeats. With `--draft` there is one pass and a note.
- The reply has `sizing`: the result, each repeat (energy, mass, PB, mean draft) and the notes.

Check V-13: the 100 ft hull, 300 nm at 8 kn, LFP at 800 V, hotel 10 kW: 2950 kWh, 24.6 t, the
mass settles in 4 runs, and the final run gives 300 nm at 8 kn.

## Battery craft: loading, damage and booklet (EL4)

A battery pack is a weight item with `"weight_group": "battery"` (plugin: **Weight item**, set
**Battery pack**). It stays in its group (lightship or deadweight). Two optional fields are for
the booklet only: `chemistry` (`lfp`, `nmc`, `lead`, `other`) and `energy_kwh`.

```json
{"name": "Packs", "group": "lightship", "weight_group": "battery", "mass": 12.0,
 "lcg": 12.0, "tcg": 0.0, "vcg": 1.0, "chemistry": "lfp", "energy_kwh": 1800}
```

- Propulsion: with `--condition` and `--specific-energy` and no `--battery-kwh` (plugin: battery
  energy blank), the battery energy is the mass of the condition's battery items × the specific
  energy. The reply has `battery_note`, for example "battery energy from the battery items:
  12 t × 150 Wh/kg = 1800 kWh". An item with a body and no typed mass stops the run.
- Arrival note: a condition with "arrival" in its name, with battery items and no fuel tanks
  (FO..., or "fuel" in the name), gets the note "battery craft: the arrival condition has the
  same battery mass as departure" (`shipshape condition`, `loading-report`). ISO 12217 adds the
  same note to the warnings for its loaded arrival condition.
- Damage: a compartment with `"battery": true` (plugin: **Battery space**) is a battery space. See
  [damage.md](damage.md).
- Booklet: the cover lists the battery items, and the text of **Booklet: battery standards**. See
  [booklet.md](booklet.md).

## Reply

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
