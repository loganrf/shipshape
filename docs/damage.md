# Damaged stability and floodable length (v0.5.0, steps D1 to D3)

As of 14 Dec 2026. This is steps D1 to D3 of the plan in [stability-plan.md](stability-plan.md):
compartments, damage cases, the damaged equilibrium, the damaged GZ curve and the damage
criteria (DS-01 to DS-05), and the margin line and floodable length (DS-06), in Python (D1,
D2) and in the plugin (D3).

## Plugin (step D3)

| Entry | Does |
| --- | --- |
| `loading-item` (kind **Compartment**; before v0.9.0 the entry `compartment`) | Adds, changes or removes a compartment in the loading data, and puts it in damage cases |
| `damage-stability` | Analysis **Damage case**: as `shipshape damage` for one case. Analysis **Floodable length curve**: as `shipshape floodable` for one permeability |

SolidCraft allows 32 entries in a plugin, so the damage cases are a field of the compartment (`loading-item`) and
the floodable length is an analysis of `damage-stability`. The fields are in
[plugin/README.md](../plugin/README.md#damage-fields-v050). The plugin margin line uses the
deck edge at 11 stations (Python: 21).

Check: `pytest tests/test_plugin_damage.py` (box barge). The plugin and Python agree to
1 × 10⁻⁶ m in the drafts, GM and GZ, and to 1 × 10⁻⁵ ° in φe, φv and φf, for a side
compartment and for a box with a compartment body. The floodable lengths agree to 0.01 m.

The damage entries make a note, not a drawing sheet. Step B1 (the stability booklet) adds the
damage sheets.

## What it does

`shipshape.damage` gives, for a loading condition and a damage case:

- the floating position after flooding: draft, drafts at AP and FP, trim, heel and GM;
- the GM of the damaged ship held upright;
- the damaged GZ curve with free trim, to the side of the list;
- the height of each downflooding point above the final waterline;
- the result of each damage criterion.

```bash
shipshape damage tests/data/hull-100ft.sc --hull Hull --forward +Y \
    --loading examples/hull-100ft/loading.json --damage examples/hull-100ft/damage.json \
    --condition "Full load departure" --case all --out damage.json
```

Options: `--case` (one or more names, or `all`), `--criteria` (`cfr42-damage`, or a JSON
file), `--heels` (default `0:60:5`, to the side of the list). The exit code is 1 when a check
fails.

## Inputs

The compartments and the damage cases are in the loading file, or in a file of their own
(`--damage`):

```json
{
  "compartments": [
    {"name": "Engine room", "box": {"x": [8.0, 14.0]}, "permeability": 0.85},
    {"name": "Void 3S", "box": {"x": [14.0, 19.0], "y": [-3.5, -1.5], "z": [0.0, 2.0]}},
    {"name": "Fore peak", "body": "ForePeak", "permeability": 0.95}
  ],
  "damage_cases": [
    {"name": "Engine room", "compartments": ["Engine room"]}
  ],
  "downflooding": {"ER vent P": [12.5, 2.0, 4.0]}
}
```

| Field | Meaning |
| --- | --- |
| `box` | The hull's inside between ship planes, m. Leave out an axis for no cut on it. Same as a tank box |
| `body` | A closed body inside the hull. Do not give a hull body |
| `permeability` | μ, the part of the volume that the sea can fill. Default 0.95 |
| `damage_cases` | Each case floods its compartments together |
| `downflooding` | Openings for the damage cases, added to the loading's `downflooding` points. Give only openings that are not weathertight |

A compartment with `"battery": true` is a battery space (EL4; plugin: **Battery space**). When a
damage case floods it, the reply has `battery`: for each space its name, `top_height` (m, the top
of the box at the middle of the box, above the damaged waterline; none for a body), `below` and a
note, for example "battery space Batt is flooded; the top of the space is 0.512 m below the damaged
waterline". The note is also in the CLI output and the plugin note. Shipshape does not apply a
battery rule: compare the result with the rule of your class society.

Typical permeabilities: 0.95 for accommodation and voids, 0.85 for machinery, 0.60 for
stores. Use the values of your rule.

## Method

Lost buoyancy (constant displacement). The displacement and the centre of gravity of the
condition do not change. KG includes the free-surface correction of the tanks.

A flooded compartment gives no buoyancy below the waterplane. The buoyant volume is the hull
below the waterplane minus μ times the compartment below the waterplane. The waterplane area
and its second moments are the intact values minus μ times the part of the compartment. So
the free surface of the flood water is in GM and GZ.

The solver is the intact solver (HS-05, ST-01). Before the first cut, the hull is cut at the
planes of each box compartment. Each piece has a weight in the sums of volume, centroid and
waterplane moments: 1 − μ for a piece in a flooded box, −μ for a compartment body, and 1 for
the other pieces.

The GZ curve goes to the side of the list (starboard when there is no list). It starts at 0°,
so it includes the equilibrium heel φe. The results give the heels as φ' (positive to the
side of the list) and GZ' (positive when it turns the ship back to upright).

| Angle | Meaning |
| --- | --- |
| φe | Equilibrium heel after flooding |
| φv | The first angle after φe where GZ' is zero |
| φf | The first angle where a downflooding point goes under |

Limits:

- The contents of a tank in a flooded compartment stay on board.
- Structure inside a compartment is in μ only.
- Intermediate stages of flooding, cross-flooding and progressive flooding through pipes are
  not calculated.
- The deck edge comes from the section boxes (ST-03): a hull with tumblehome gives a point
  outboard of the true deck edge.

## Damage criteria

The built-in set is `cfr42-damage`: 46 CFR 42.20-12, "Conditions of equilibrium" after
flooding (United States load lines). The text was read on 14 Dec 2026 at ecfr.gov.

| Paragraph | Check | Kind | Limit |
| --- | --- | --- | --- |
| (a) | Downflooding points above the final waterline | `openings_clear` | More than 0 m |
| (c) | Angle of heel φe | `heel` | 15°, or 17° when no deck edge point is under water |
| (d) | GM of the damaged ship held upright | `gm_upright` | More than 0 m |
| (e) | Range of positive GZ beyond φe | `range` | 20° |
| (e) | Maximum GZ in the range | `gz_max_range` | 0.1 m |
| (e) | Area under the GZ curve in the range | `area_range` | 0.0175 m·rad |

The range ends at the smaller of φv and φf. The maximum GZ and the area are from φe to the
smaller of φe + 20°, φv and φf. Paragraphs (b) (progressive flooding) and (f) (intermediate
stages) are not checked.

A user set is a JSON file with the same form. For example, a `heel` check with `"max": 25`
and `"max_deck_dry": 30`, and the (e) checks with your limits.

## V-20: the damaged box barge

`pytest tests/test_damage.py`. The box barge is 20 m × 6 m × 3 m, at 1.5 m draft (∇ 180 m³),
G at (10, 0, 2.0) m.

A compartment at the middle with the full breadth (x from 8 m to 12 m) has a closed form:
T₁ = T L / (L − μ l), KB₁ = T₁ / 2, BM₁ = (L − μ l) B³ / (12 ∇), no trim and no heel.

| μ | T₁ | GM₁ | shipshape |
| --- | --- | --- | --- |
| 1.0 | 1.8750 m | 0.5375 m | Equal to 1 × 10⁻⁶ m (draft), 1 × 10⁻⁵ m (GM) |
| 0.5 | 1.6667 m | 0.6333 m | Equal to 1 × 10⁻⁶ m (draft), 1 × 10⁻⁵ m (GM) |

For the other cases, the reference is a direct calculation of the box with a plane
waterline: exact integrals over rectangles (Gauss-Legendre) and a root solver, with no CAD.
The limits are those of V-03: draft 1 mm, trim and heel 0.05°. All cases are equal to
1 × 10⁻⁵ m in draft and trim and 1 × 10⁻⁴ ° in heel.

| Case | Compartment | μ |
| --- | --- | --- |
| End | x 0 to 2 m, full breadth | 1.0 |
| End, μ 0.6 | x 0 to 3 m, full breadth | 0.6 |
| Side | x 8 to 12 m, y 0 to 3 m (port) | 1.0 |
| Corner | x 17 to 20 m, y −3 to −1.5 m | 0.95 |
| Body | A box body, x 14 to 18 m, y −2 to 2 m | 0.9 |
| Two compartments | x 8 to 12 m and x 0 to 1.5 m | 1.0 |

Gate V-20 passes.

## The 100 ft hull

The compartments in [examples/hull-100ft/damage.json](../examples/hull-100ft/damage.json)
are ASSUMED, for a test only: bulkheads at 3 m, 8 m, 14 m and 26 m from the transom. The
condition is "Full load departure" (Δ 110.7 t; intact T AP 1.227 m, T FP 1.116 m). SolidCraft
0.64, headless. The four cases take 18 min (about 4.5 min for each case).

| Case | μ | T AP, m | T FP, m | Heel | GM, m | Max GZ in range, m | Area in range, m·rad | 46 CFR 42.20-12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lazarette (x 0 to 3 m) | 0.95 | 1.404 | 0.981 | 0.00° | 1.548 | 0.512 | 0.093 | Pass |
| Engine room (x 8 to 14 m) | 0.85 | 1.637 | 1.219 | 0.00° | 1.178 | 0.446 | 0.076 | Pass |
| Fore peak (x 26 m to the bow) | 0.95 | 1.206 | 1.164 | 0.00° | 1.727 | 0.536 | 0.100 | Pass |
| Void 3S (x 14 to 19 m, starboard, to 2 m) | 0.95 | 1.232 | 1.230 | 4.40° to starboard | 1.447 | 0.479 | 0.084 | Pass |

In all cases GZ is still positive at 60°, so the range is more than the 55.6° to 60° that the
results give. The lowest downflooding point is the aft door (2.03 m above the final waterline
in the engine room case).

## Floodable length (step D2, DS-06)

```bash
shipshape floodable tests/data/hull-100ft.sc --hull Hull --forward +Y \
    --loading examples/hull-100ft/loading.json --condition "Full load departure" \
    --centres 4:28:4 --permeability 0.95 0.85 --out floodable.csv
```

Options: `--loading` and `--condition`, or `--displacement` and `--g`; `--centres` (m,
default 9 equal steps along the margin line); `--permeability` (one curve for each value);
`--margin` (m below the deck edge, default 0.076).

**Margin line:** 76 mm below the bulkhead deck at the side. The deck edge comes from
`deck_edge` (ST-03) at 21 stations. Between the stations, the line is straight.

**Floodable length:** at each centre x, the compartment is x ± l/2 (cut at the ends of the
hull), with the full breadth and depth and the permeability μ. The clearance c(l) is the
least height of the margin line above the damaged waterline (free trim, no heel; TCG is not
used). c falls as l grows. An Illinois search finds the l where c = 0, to 0.01 m. When the
compartment reaches an end of the hull and c is still more than 0, the result is the length
to that end (`limited` in the JSON output). A compartment that sinks the ship counts as c < 0.

Limits: the bulkhead deck is the top of the hull (the deck edge of ST-03). A deck with a
step needs its own margin line (`margin=` in Python). The permissible length (floodable
length times a factor of subdivision) is not calculated.

### V-21: floodable length of the box barge

`pytest tests/test_damage.py -k v21`. The barge at 1.5 m draft, G at (10, 0, 2.0) m. The
margin line is at Dm = 3.000 − 0.076 = 2.924 m. At the middle, the closed form is
l = L (1 − T / Dm) / μ. Off the middle, the reference is the direct calculation of V-20 and a
bisection on l.

| Centre x, m | μ | Reference, m | shipshape, m | Tries |
| --- | --- | --- | --- | --- |
| 10 | 1.00 | 9.7401 | 9.7398 | 7 |
| 10 | 0.95 | 10.2527 | 10.2529 | 8 |
| 7 | 0.95 | 6.3374 | 6.3376 | 7 |
| 14 | 0.85 | 6.0863 | 6.0881 | 9 |

The limit is 0.02 m. Gate V-21 passes.

### The 100 ft hull

Condition "Full load departure" (Δ 110.7 t), μ 0.95, margin line 76 mm below the deck
edge. SolidCraft 0.64, headless: 43 min for the 7 centres (about 50 equilibrium solutions,
each with new cuts of the hull).

| Centre x, m | Floodable length, m |
| --- | --- |
| 4 | 8.00 (to the transom) |
| 8 | 10.88 |
| 12 | 15.81 |
| 16 | 13.07 |
| 20 | 9.33 |
| 24 | 9.97 |
| 28 | 4.96 (to the bow) |

Of the ASSUMED compartments in damage.json, the engine room (6 m, centre x 11 m) and the
fore peak (4.5 m, centre x 28.2 m) are shorter than the floodable length near their centres.
