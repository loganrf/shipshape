# Damaged stability (v0.5.0, step D1)

As of 14 Dec 2026. This is step D1 of the plan in [stability-plan.md](stability-plan.md):
compartments, damage cases, the damaged equilibrium, the damaged GZ curve and the damage
criteria, in Python (DS-01 to DS-05). The plugin entries are step D3.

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
