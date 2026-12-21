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
| Cp | 0.55 to 0.85 | Envelope of the "limits of the method" table, see below |
| L/B | 3.9 to 9.5 | Same |
| B/T | 2.1 to 4.0 | Same |
| 1+k1 | Not above 1.5 | Usual ship values. The note gives T/L, the usual cause |

The limits are the envelope of all the ship types of this table:

| Ship type | Fn max | Cp | L/B | B/T |
| --- | --- | --- | --- | --- |
| Tankers, bulk carriers | 0.24 | 0.73 to 0.85 | 5.1 to 7.1 | 2.4 to 3.2 |
| Trawlers, coasters, tugs | 0.38 | 0.55 to 0.65 | 3.9 to 6.3 | 2.1 to 3.0 |
| Container ships, destroyers | 0.45 | 0.55 to 0.67 | 6.0 to 9.5 | 3.0 to 4.0 |
| Cargo liners | 0.30 | 0.56 to 0.75 | 5.3 to 8.0 | 2.4 to 4.0 |
| Ro-ro ships, car ferries | 0.35 | 0.55 to 0.67 | 5.3 to 8.0 | 3.2 to 4.0 |

**Source status: partly verified.** The table is attributed to Holtrop and Mennen, but it is
not in the copy of the 1982 paper (International Shipbuilding Progress 29, pp. 166 to 170)
that we read. The values come from two reproductions that agree with each other, and neither
gives the original source:

- Jurnal Teknik Perkapalan 12 (4), October 2024, Tables 2.1 and 2.2 (Cp and L/B, B/T ranges;
  tanker, trawler and cargo liner rows read):
  <https://ejournal3.undip.ac.id/index.php/naval/article/download/48540/33142>
- The "Limits of the method" table of an open-source Holtrop-Mennen calculator:
  <https://github.com/Playtozon/holtrop-mennen-calculator>

Check the table against the original paper before a release. A hull inside the envelope can
still be outside the data for its ship type.

The Fn 0.5 note has a direct source. The re-analysis paper (Holtrop 1984, printed with the
1982 paper in the same copy) says that for high-speed craft "at Froude numbers above 0.5 the
power predictions were often wrong".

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
| Bow-up trim from the largest thrust above 2° (v0.9.0) | "at full thrust (… N, … of the weight) the thrust line … m below G trims the craft …° bow-up". Thrusters: give the shaft height and diameter. See [propulsion.md](propulsion.md#thrust-and-ventilation-checks-v090) |
| Propeller tip less than 0.25 D below the waterline at AP (v0.9.0) | "the propeller tip is only … m (… D) below the waterline at AP: it can ventilate …", with the shaft height that gives 0.25 D |

## Small craft: the units

In the plugin, the note and the drawing of `resistance`, `planing` and `cfd` use N and W when RT
is below 1 kN at all speeds, else kN and kW. The note and the drawing of `propulsion` use W when
PB is below 1 kW at all speeds. This is the "auto" setting of **Forces and powers** in Drawing
units: "kN and kW" or "N and W" there sets the units for all speeds. The note gives ∇ with 4 significant digits and the mass in kg, and S, AT,
ABT and SAPP with 3 or 4 significant digits. The JSON results do not change: they are always
kN and kW.

## Hydrostatic table (plugin)

As of 14 Dec 2026. A review of the `hydro-table` drawing of the same 0.6 m drone hull (depth
0.25 m, approximately 25 kg) found these problems:

1. The Δ, Volume, TPC and MCT columns showed 0.00 or 0.000 (mass in t) or integers (mass in
   kg): the fixed decimal places were for ships.
2. The first draft was 0.001 m. There, BMt was 19.36 m and Cb 0.045. These values have no
   practical use, and they set the scale of the hydrostatic curves.
3. Awp was largest at approximately 0.15 m and smaller at 0.20 m, the design waterline. With
   a draft step of 0.05 m, the table did not show where the waterplane is widest.
4. Cwp was 1.000 at 0.20 m only.

The plugin now does this:

| Check | Result |
| --- | --- |
| Decimal places | Each column of the table, the design note and the curve labels shows its largest value with 3 significant figures and its smallest value (not 0) with 2, to 6 decimal places. Ship tables do not change |
| A draft below 5 % of the hull depth above the keel | Note with the draft to start at. The curves do not show these drafts |
| Awp smaller at a deeper draft than at a shallower one (by more than 0.5 %) | Note with the draft of the widest waterplane and the draft step. The side view title says when the DWL is above that draft |
| Cwp above 0.99 at a draft, and below 0.95 at another | Note: correct only if the hull is rectangular in plan view at that draft. A box (Cwp 1 at all drafts) has no note |
| DWL (side view) | The title gives the freeboard from the DWL to the top of the hull |

The 5 % limit is an engineering choice: at the keel, BMt goes to infinity as the draft goes
to 0. The review started the table at approximately 0.02 m (8 % of the depth) with a 0.01 m
step. Cwp is Awp/(LWL·BWL), where LWL and BWL are the extents of the waterplane. The Wigley
hull gives Cwp 2/3 at each draft, the exact value (`tests/test_plugin_hydro_checks.py`). Thus
for the drone hull, examine the hull bodies at 0.20 m: a rectangular waterplane there is
correct only if the hull has wall sides and square ends at that draft.

The Python package (`shipshape hydro`) writes the full numbers to CSV or JSON. It does not
give these notes.

## Not checked

- Ventilation at speed, in waves or in a turn: the tip immersion check uses the static draft at
  AP, with no squat, trim at speed or wave.
- The trim from the thrust of a planing hull in the propulsion run (Savitsky has the thrust moment).

Tests: `tests/test_validity.py` (Python) and `cargo test --lib` in `plugin/shipshape-src`.
