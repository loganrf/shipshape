# Validity checks of the resistance and propulsion inputs

As of 14 Dec 2026. The resistance methods are regressions on ship data. Before this change, a
run outside that data gave a smooth curve and few notes. An example: a 0.58 m drone hull with
two small thrusters, Holtrop-Mennen at 2 to 12 kn. The run gave these problems, and only the
first had a note:

1. All speeds were above Fn 0.45, the top of the 1982 data. The curve had no hump.
2. 1+k1 was approximately 2.5 to 3.3 (ships: approximately 1.1 to 1.5), because T/L was 0.17.
3. The header showed ∇ 0.00 m³ and the table showed 0.00 kN: the numbers were too small for
   the format.
4. Rn was approximately 5 × 10⁵ at 1 m/s. The flow can be laminar, and ITTC-1957 is for
   turbulent flow.
5. The run had no appendage drag. The thruster bodies were approximately equal to the hull drag.
6. The effective power at 12 kn was more than the electrical power of the thrusters.

The checks below find these problems. The Python package and the plugin give the same notes
(`plugin/shipshape-src/src/resistance.rs` has a unit test with the Python strings).

## Errors: the run stops

All three methods (`holtrop`, `dsyhs`, `oortmerssen`) stop with a message when:

| Input | Rule |
| --- | --- |
| L, B, T, ∇ | Above 0. Message: "volume is 0 m³: it must be above 0; check the draft and the hull bodies" |
| S (when given) | Above 0 |
| Cm, Cwp, Cb | Above 0 and not above 1 |
| TF, TA | Not below 0 |
| AT, ABT, SAPP | Not below 0 |

`propulsion` stops when the installed power is 0 or less.

## Notes: the run continues

### Holtrop-Mennen, the hull form (on each row)

| Check | Limit | Source |
| --- | --- | --- |
| Cp | 0.55 to 0.85 | Holtrop and Mennen (1982), Table 1, all ship types |
| L/B | 3.9 to 9.5 | Same |
| B/T | 2.1 to 4.0 | Same |
| 1+k1 | Not above 1.5 | Usual ship values. The note gives T/L, the usual cause |

The limits are the envelope of the ship types in Table 1 of the 1982 paper (tankers and bulk
carriers to container ships and destroyers). A hull inside the envelope can still be outside
the data for its type.

### Holtrop-Mennen, the speed (on each row)

| Check | Note |
| --- | --- |
| Fn above 0.45 | The old note, and a new note with the speed of Fn 0.45 in knots at this LWL |
| Fn above 0.5 | The hump, trim and sinkage are not in the method. Use `planing` for a planing form, else a tow test or CFD (`cfd-case`) |

### All methods

| Check | Note |
| --- | --- |
| Rn below 1 × 10⁶ | The flow can be laminar on a large part of the hull, and ITTC-1957 is for turbulent flow |

The 1 × 10⁶ limit is an engineering choice: a smooth flat plate in calm water can stay laminar
to Rn approximately 5 × 10⁵ to 3 × 10⁶. Below 1 × 10⁶, a large laminar part is probable.

### Propulsion

| Check | Note |
| --- | --- |
| SAPP is 0 | RT has no drag of shafts, struts, rudders or thruster bodies. Give the appendages |
| PB above the installed power | At each speed: "the ship cannot make V kn". Python: `--max-power` (kW). Plugin: **Installed brake power of all engines or motors** (`max_power_kw`) |

## Small craft: the units

In the plugin, the note and the drawing of `resistance` use N and W when RT is below 1 kN at
all speeds, else kN and kW. The note and the drawing of `propulsion` use W when PB is below
1 kW at all speeds. The note gives ∇ with 4 significant digits and the mass in kg, and S, AT,
ABT and SAPP with 3 or 4 significant digits. The JSON results do not change: they are always
kN and kW.

## Not checked

- The thrust of a thruster against the weight of the craft (too much thrust can trim the craft
  bow-up). The `propulsion` entry has B-series propellers only, with no thruster data.
- Ventilation of a propeller or thruster near the surface. `propulsion` has a note only when
  the propeller tip comes above the waterline at AP.

Tests: `tests/test_validity.py` (Python) and `cargo test --lib` in `plugin/shipshape-src`.
