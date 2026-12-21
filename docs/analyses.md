# Analyses and inputs

As of 17 Dec 2026 (plugin 0.8.0, Python package 0.8.0, SolidCraft 0.62 and 0.66).

This reference gives, for each analysis: what it calculates, its inputs, its outputs, the
method and the limits. For the order of the steps, see [workflows.md](workflows.md). The field
names in **bold** are the names on the plugin forms. The `--options` are the Python command
options.

Contents:

1. [Common inputs](#1-common-inputs)
2. [Hull setup and hull loft](#2-hull-setup-and-hull-loft)
3. [Upright hydrostatics](#3-upright-hydrostatics)
4. [Bonjean curves](#4-bonjean-curves)
5. [Range of waterlines](#5-range-of-waterlines)
6. [Free-floating equilibrium](#6-free-floating-equilibrium)
7. [GZ curve](#7-gz-curve)
8. [Stability criteria](#8-stability-criteria)
9. [Weather criterion](#9-weather-criterion)
10. [KN cross curves](#10-kn-cross-curves)
11. [Loading data](#11-loading-data)
12. [Tank calibration tables](#12-tank-calibration-tables)
13. [Loading conditions report](#13-loading-conditions-report)
14. [Lightship and KG estimate](#14-lightship-and-kg-estimate)
15. [Resistance and effective power](#15-resistance-and-effective-power)
16. [Assembly analysis](#16-assembly-analysis)
17. [Table of offsets and lines plan](#17-table-of-offsets-and-lines-plan)
18. [CFD export](#18-cfd-export)
19. [Drawings and drawing units](#19-drawings-and-drawing-units)
20. [Validation](#20-validation)
21. [Tables as CSV and JSON](#21-tables-as-csv-and-json)
22. [Damaged stability](#22-damaged-stability)
23. [Floodable length](#23-floodable-length)
24. [ISO 12217-1 and -2](#24-iso-12217-1-and--2)

## 1. Common inputs

Most analyses use these inputs.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Hull bodies | **Hull bodies** (1 to 8 bodies) | `--hull` | - | Necessary |
| Openings to the sea | - | `--openings` | - | None |
| Forward axis | **Forward is** | `--forward` | - | Plugin: auto. Python: `+X` |
| Up axis | **Up is** | `--up` | - | `+Z` |
| AP, centreplane and baseline point | **AP, baseline origin x, y, z** | `--origin X,Y,Z` | mm | 0, 0, 0 |
| Water density | **Water density** | `--density` | t/m³ | 1.025 (seawater). Python also takes `freshwater` |
| Length for MCT | **Lpp for MCT** | `--lpp` | Plugin: mm. Python: m | LWL |
| Note | **Show the results in a note** | - | - | On |

### Hull bodies

Each hull body must be a closed solid. Appendages are more hull bodies. In the plugin, an empty
**Hull bodies** selection takes the bodies of the assembly with the role `envelope` or
`appendage` (see [16. Assembly analysis](#16-assembly-analysis)). Hull bodies must not
overlap: an overlap counts twice. In Python, an opening body is cut out of the hull for the
analysis, then the cut is undone.

### Conventions

- Ship frame: x forward from AP, y to port, z up from the baseline.
- Heel is + to starboard. Trim is T_AP − T_FP, + by the stern.
- TCG and TCB are + to port.
- GZ is + when it turns the ship back to upright.
- KG for stability is KG + ΣFSM / Δ (the free-surface correction).
- Cb, Cp, Cm and Cwp use LWL and BWL at each draft.
- Results are in m, m², m³, m⁴, t, t/cm and t·m/cm. The plugin forms take drafts in mm.

![The ship frame: origin at AP on the centreplane at the baseline, x forward, y to port, z up. Trim is T_AP − T_FP. Heel is + to starboard.](img/ship-frame.svg)

### How the analyses measure the hull

Each analysis cuts the hull with a plane (`solid.split_body`) and measures the piece below the
plane. The waterplane values come from a thin prism on the cut face. This method is exact for
the B-rep (see [phase1.md](phase1.md)). A checkpoint undoes all the temporary geometry. The
design does not change.

![The cut method: the hull is cut at the waterline plane, the piece below gives the volume and B, and a thin prism on the cut face gives the waterplane area, F and the second moments.](img/cut-method.svg)

The plugin cuts the hull in two at the middle of its length first (or at **Reference station
from AP**). This prevents cuts that SolidCraft 0.62 refuses on the full hull. The plugin cannot
try a refused cut again. If a run stops with "solid.split_body failed", change the draft by a
few mm.

### Long jobs and limits

An entry that is "a long job" runs in the background. A plugin run is one undo step. A note
holds 4000 characters: a longer result shows the lines that fit. The reply of the entry has all
the rows. The reply also has `frame` (the ship frame that the run used) and `budget` (host
calls, time, fuel).

## 2. Hull setup and hull loft

**Plugin:** `hull-setup`, `hull-loft`. **Python:** `shipshape setup` (setup only).
**Spec:** HF-01 to HF-07, HF-09 to HF-12.

### Hull setup inputs

| Field | Unit | Default | Note |
| --- | --- | --- | --- |
| **LOA**, **LWL**, **LBP** | m | Necessary | LBP and LWL must not be more than LOA |
| **Maximum beam**, **BWL** | m | Necessary | BWL must not be more than the beam |
| **Depth to the sheer amidships** | m | Necessary | |
| **Design draft** | m | Necessary | Must be less than the depth |
| **Sheer height at AP**, **at FP** | m | The depth | Must be above the design draft |
| **Station spaces from AP to FP** | - | 10 | |
| **Half stations at the ends** | - | Off | |
| **Custom stations** | m from AP | Equal spaces | Spaces between values |
| **Waterline plane spacing**, **More waterline heights** | m | 0 (none) | |
| **Buttock plane spacing**, **More buttock distances** | m | 0 (none) | |
| **Starting section on each station** | - | none | none, round bilge, single chine, double chine |
| **Bilge radius**, **Chine height** | m | 0 (from the section size) | |
| **Deadrise amidships** | ° | 0 | 0 to 60 |
| **Transom width**, **Transom height** | m | 0 | Width must not be more than the beam |
| **Keel rise forward** | m | 0 | |
| **Stem rake** | ° | 0 | 0 to 80. Does not change the starting sections |
| **Target Cb**, **Cp**, **Cm**, **LCB** | -, m | None | Shown in the loft note. They drive no geometry |

Python: `--dims` is a JSON file with the keys `loa`, `lwl`, `lbp`, `beam`, `bwl`, `depth`,
`draft`, `sheer_ap`, `sheer_fp`, `transom_width`, `transom_height`, `keel_rise`, `stem_rake`,
`deadrise` and `targets` (`cb`, `cp`, `cm`, `lcb`). Other options: `--n`, `--half-ends`,
`--waterlines`, `--buttocks`, `--save`.

### Hull setup outputs

- Model parameters `ss_LOA` to `ss_deadrise`. A change of a parameter moves the planes and the
  boxes.
- Planes `SS_AP`, `SS_FP`, `SS_BL`, `SS_CL`, `SS_DWL`, stations `St00` to `StNN`, waterlines
  `WL<mm>`, buttocks `BL<mm>`.
- A construction box sketch `Box_<station>` on each station.
- Optional: a half section sketch `Sec_<station>` on each station.
- All in the timeline folder `Shipshape`.

### Hull loft inputs and outputs

| Field | Default | Note |
| --- | --- | --- |
| **Section sketches: their names start with** | `Sec_` | One closed section in each sketch |
| **Name of the hull body** | `Hull` | |
| **Mirror about the centreplane** | auto | auto, yes, no |
| **Sectional area curve and design waterline in the note** | On | |
| **Design draft** | From Hull setup | mm |

The output is the body, the features `SS_Loft` and `SS_Mirror` in the folder `Shipshape hull`,
and a note. The note gives the volume, the sectional area and half-breadth at each section,
∇, LCB, Cb, Cp and Cm (trapezoid rule, L = LBP) beside the targets.

Rails (HF-08): sketches whose name starts with `Rail_` guide the loft between the sections.
**Keel rail** makes the rail `Rail_Keel` through the keel point of each section.

**Limits:** Without rails, a loft can go some mm below the baseline where the keel line bends.
The note gives a warning (R-06). The keel rail reduces this to less than 0.2 mm. See [plugin/README.md](../plugin/README.md#hull-setup-and-hull-loft).

## 3. Upright hydrostatics

**Plugin:** `hydro-table`. **Python:** `shipshape hydro`, `hydrostatics.upright`.
**Spec:** HS-01 to HS-03, HS-07.

### Inputs

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Drafts | **First draft**, **Last draft**, **Drafts** (count) | `--drafts a:b:step` or `a,b,c` | Plugin: mm. Python: m | 500 to 2500 mm, 5 drafts |
| Midship station (for Am, Cm, Cp) | **Midship from AP** | `--midship` | Plugin: mm. Python: m | Plugin: middle of the hull. Python: middle of the waterline at each draft |
| Side view drawing | **Drawing: side view with waterlines**, **Side view from**, **Design displacement for the DWL** | - | t | Off, starboard, 0 (no DWL) |
| Curves drawing | **Drawing: hydrostatic curves** | - | - | Off |
| Table drawing | **Drawing: table** | - | - | Off |

Plus the [common inputs](#1-common-inputs).

**Important:** The plugin and Python use different midship stations by default. Give
**Midship from AP** to compare the two.

### Outputs

One row for each draft: draft, ∇, Δ, LCB, TCB, KB, Awp, LCF, TCF, IT, IL, BMt, BMl, KMt, KMl,
TPC, MCT, WSA, LWL, BWL, Am, Cb, Cp, Cm, Cwp, and notes. Python writes CSV or JSON (`--out`).

### Method

- ∇, LCB, TCB and KB: the submerged piece below the waterplane.
- Awp, LCF, IT and IL: the cut face, through a thin prism extruded from it.
- MCT = Δ·BMl / (100·L). BMl takes the place of GMl. L is `--lpp`, else LWL.
- WSA: the wetted faces, without the waterplane.
- LWL and BWL: the length and breadth of the waterplane at each draft (the extents of the cut
  face). Cb = ∇/(LWL·BWL·T) and Cwp = Awp/(LWL·BWL) use them. Thus a hull that is narrower
  above a draft than below it can have Cb above 1.

The plugin also checks the table and gives notes (the reply's `notes`, the design note, and a
short "Check:" line under the drawing title). See
[validity.md, "Hydrostatic table"](validity.md#hydrostatic-table-plugin).

## 4. Bonjean curves

**Plugin:** `bonjean`. **Python:** `shipshape bonjean`, `hydrostatics.bonjean`. **Spec:** HS-04.

| Input | Python option | Plugin field | Unit |
| --- | --- | --- | --- |
| Stations | `--stations a:b:step` or `a,b,c` | **Stations from AP to FP** (equal spaces), **Length between perpendiculars** | m from AP |
| Drafts | `--drafts` | **Number of drafts** (equal steps from the keel), **Highest draft**, **DWL draft** | m |

**Outputs:** the section area at each station and draft, and the sectional area curve. The
plugin also makes the drawing "Shipshape bonjean": the profile with the station lines and a
curve of area against draft at each station (the heights can have a larger scale than the
lengths), and the table of areas on a second sheet.

**Method:** Python cuts the B-rep at each station and measures prisms of the section face
(exact). The plugin clips the station outlines of the hull mesh (as `export-lines`) at each
draft and takes the area of each part. Its error is of the order of the chord tolerance times
the girth: within 0.2 % of Python on the Wigley hull at a chord of 0.1 mm.

## 5. Range of waterlines

**Python only:** `shipshape waterlines`, `waterlines.waterline_range`. **Spec:** HS-08.

| Input | Option | Unit | Default |
| --- | --- | --- | --- |
| Displacement range | `--displacement MIN MAX STEP` | t | Necessary |
| Centre of gravity | `--g LCG,TCG,KG` | m | None: even keel. With `--g`: free trim (TCG is not used) |
| Midship | `--midship` | m from AP | Half of LPP |
| Sketches | `--save file.sc`, `--no-labels` | - | No sketches |

**Outputs:** for each displacement: drafts at AP, midship and FP, trim, LWL, BWL, the ends of
the waterline and LCB. With `--save`: a profile sketch `SS_WL_<Δ>t` for each displacement and a
body plan sketch `SS_WL_body_plan`, in the folder `Shipshape waterlines`.

**Time:** 100 ft hull, 5 waterlines: about 50 s at even keel, 110 s with free trim.

## 6. Free-floating equilibrium

**Plugin:** part of `stab-gz`. **Python:** `shipshape equilibrium`, `stability.equilibrium`.
**Spec:** HS-05.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Displacement | **Displacement** or **Loading condition** | `--displacement` | t | Necessary |
| LCG | **LCG from AP** | first value of `--g` | m | Plugin: upright LCB (even keel) |
| TCG | **TCG** | second value of `--g` | m | 0 |
| KG | **KG above the baseline** | third value of `--g` | m | Necessary |
| Free surface moment | **Free surface moment** | from the loading data | t·m | 0 |
| Reference station | **Reference station from AP** | - | mm | Middle of the hull |

**Outputs:** Δ, ∇, draft at the reference station, drafts at AP and FP, trim (m and °), heel,
LCB, TCB, VCB, GMt at that attitude, and the number of evaluations.

**Method:** a Newton solver on three unknowns: waterplane level, trim and heel. The limits are
1e-8 of the target volume and 1e-3 mm for the levers between B and G. The start is the upright
draft from an Illinois (bracketed secant) search.

## 7. GZ curve

**Plugin:** `stab-gz`. **Python:** `shipshape gz`, `stability.gz_curve`. **Spec:** ST-01, ST-03.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Displacement and centre of gravity | as in [section 6](#6-free-floating-equilibrium) | `--displacement`, `--g` | t, m | Necessary |
| Heels | **Last heel**, **Heel step** | `--heels a:b:step` | ° | 0 to 80 in 5° steps |
| Free trim | **Free trim** | - | - | On |
| Downflooding points | **Downflooding points** (text: `name x y z; ...`) | `--point name=x,y,z` (one for each point) | m | None |

**Outputs:** for each heel: GZ, waterplane level, draft, trim, trim angle, LCB, TCB, VCB, and
the height of each named point above the water. Also the heel at which each point goes under
(φf is the smallest).

**Method:** at each heel the solver finds the level and the trim that give the displacement and
put B in line with G along the ship (free trim). GZ is the lever between B and G across the
ship. KG includes the free-surface correction.

![A heeled section with the same displacement as upright: K, G, B, M and Z. GZ is the lever between the weight through G and the buoyancy through B.](img/stability-geometry.svg)

## 8. Stability criteria

**Plugin:** `stab-gz`, field **Criteria**. **Python:** `shipshape condition --criteria`,
`criteria.assess`. **Spec:** ST-04 to ST-06.

| Set | Plugin | Python | Checks |
| --- | --- | --- | --- |
| IMO 2008 IS Code, Part A, 2.2 | `is2008-2.2` (default) | `is2008-2.2` (default) | 2.2.1.1 to 2.2.1.3 areas, 2.2.2 GZ at 30° or more, 2.2.3 angle of the largest GZ, 2.2.4 GM0 |
| Part A, 2.2 and 2.3 | `is2008-general` | `is2008-general` | The 2.2 checks and the [weather criterion](#9-weather-criterion) |
| None | `none` | - | No checks |
| A user set | `file` and **Criteria file name** (`criteria_file`, a file in the export folder) | `--criteria my-set.json` | Your checks |

A user set is a JSON file: `name`, `note` and a list `criteria`. Each criterion has `id`, `text`,
`kind`, `unit` and a lower limit `min`. The plugin takes the same file as Python (v0.9.0), in
`stab-gz`, the stability booklet (`loading-report`) and `baseline` (Save). A baseline keeps the
set itself, so a Python baseline with a criteria file can go into the plugin (Import, then
Compare). The plugin stops with the reason when the file is not JSON, a criterion has an unknown
kind or no `min`, `area` has no `to` or `gz_at` has no `at`. The last heel must reach the `to`
of each area (without `to_flooding`) and each `gz_at` angle. The kinds are:

| Kind | Value | Other keys |
| --- | --- | --- |
| `area` | Area under GZ (m·rad) | `from`, `to` (°), `to_flooding` |
| `gz_max_from` | Largest GZ (m) at `from` or more | `from`, `to_flooding` |
| `angle_of_max_gz` | Heel of the largest GZ (°) | - |
| `gm0` | Initial GM with the free-surface correction (m) | - |
| `gz_at` | GZ at a heel (m) | `at` |
| `weather_heel` | θ0 of Part A, 2.3 (°). Python only | `max` |
| `weather_area` | Area b of Part A, 2.3 (m·rad); the limit is area a. Python only | - |

Each check also has a `flag`:

| Flag | When | Result |
| --- | --- | --- |
| (empty) | A usual result | pass or FAIL |
| `edge` | The largest GZ of `gz_max_from` or `angle_of_max_gz` is at the last heel of the curve (not at φf). The true value can be larger, so the value is a lower limit | pass or FAIL, with "(last heel)". Set a larger last heel (to 180°) |
| `undefined` | `angle_of_max_gz` when GZ is not positive at any heel: the largest GZ is 1e-4 of the breadth (at least 1 µm) or less. The angle has no meaning (for example, a circular section with G at its centre) | FAIL, with "(n/a)", and no value |

**Report warnings.** `stab-gz` also gives a list `warnings`. The design note has them in full;
the drawing has the first sentence of the first three, under the title:

- the largest GZ is not positive, or it is at the last heel (from the flags above);
- KG is 0, which is frequently a default value and not the real KG;
- the baseline (z = 0 of the ship frame) is not at the lowest point of the hull, so KG, VCB
  and the drafts are not from the keel (for example, the model origin is on the axis of a
  cylinder). The warning gives the origin value that puts the baseline at the keel;
- the hull is shorter than 24 m: the IS Code is for ships of 24 m and over, and its absolute
  limits do not scale to a small craft (IS Code sets only, not a user set).

Example:

```json
{"id": "2.2.1.3", "kind": "area", "from": 30, "to": 40, "to_flooding": true, "min": 0.030}
```

**Outputs:** for each check: value, limit and pass or fail. The Python exit code is 1 when a
check fails. Between the calculated heels, GZ is a natural cubic spline.

![A schematic GZ curve with the areas and the points that the IS Code 2.2 checks use.](img/gz-criteria.svg)

## 9. Weather criterion

**Plugin:** `loading-item` (Windage item), `weather-inputs`, then `stab-gz` with `is2008-general`.
**Python:** `weather` in the loading file, `shipshape condition --criteria is2008-general`.
**Spec:** ST-04 (2.3).

| Input | Plugin field | Loading JSON key | Unit | Default |
| --- | --- | --- | --- | --- |
| Windage items (deckhouses, masts, sails, deck cargo) | **Loading item**, kind **Windage item**: **Name**, **Lateral area above the water**, **Centre of the area above the baseline** | `weather.windage`: `name`, `area`, `z` | m², m | None |
| Hull profile from the design | **Add the hull's profile from the design** | `weather.hull_windage` | - | On |
| Windage from the assembly (AS-10) | **Windage from the assembly** | `weather.windage_from_assembly` | - | Off |
| Deck edge immersion angle (θ0 limit) | **Find the deck edge from the design** | `weather.deck_edge` | - | On |
| Bilge keel and bar keel area | **Bilge keel and bar keel area** | `weather.bilge_keel_area` | m² | 0 |
| Sharp bilges (k = 0.7) | **Sharp bilges** | `weather.sharp_bilge` | - | Off |
| Roll period | **Roll period** (0: the 2.3.4 formula) | `weather.roll_period` | s | 0 |

The solver finds B, d, Lwl and Cb at the equilibrium draft, KG and GM from the loading, and φf
from the downflooding points. The GZ curve must go to 50° or more.

**Windage from the assembly** replaces the hull's profile. The windage area is the side
silhouette of the hull bodies and of the bodies with the role `envelope`, `weight`,
`mass-item`, `appendage` or `windage`, above the waterline at the equilibrium. The area below
the waterline gives the centre of the lateral resistance. A body behind a larger body does not
add area. The windage items are added to the silhouette, so do not type an item for a body that
is in the design. See [assembly.md](assembly.md#windage-from-the-assembly-as-10).

![The weather criterion: the steady wind lever lw1 gives θ0, the gust lever lw2 and the roll θ1 give the areas a and b.](img/weather-criterion.svg)

**Outputs:** lw1, lw2, θ0, θ1, θ2 and areas a and b, for wind to each side. The worse side
counts. With TCG = 0 the port side is the mirror of the starboard side. Else the plugin also
calculates GZ to port: the run takes about twice as long.

**Limits:** A warning comes when B/d, KG/d or the roll period is out of the range of the 2.3
tables (2.3.5). The 2.3.4 tables were typed from memory. Check them against the IS Code before
you use the results.

## 10. KN cross curves

**Plugin:** `kn-table`. **Python:** `shipshape kn`, `stability.kn_table`. **Spec:** ST-02.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Displacements | **First displacement**, **Last displacement**, **Displacements** | `--displacements a:b:step` | t | Plugin: 5 |
| Heels | **Last heel**, **Heel step** | `--heels` | ° | 0 to 80 in 5° steps |
| Drawings | **Drawing: KN chart**, **Drawing: table** | - | - | Off |

**Outputs:** KN at each displacement and heel, and the LCG used. G is on the baseline at the
upright LCB, with free trim. GZ for a KG is KN − KG·sin φ.

## 11. Loading data

**Plugin:** `loading-item`, `loading-data`,
`weather-inputs`. **Python:** a loading JSON file (`--loading`), `shipshape.loading`.
**Spec:** WT-01 to WT-06.

The plugin keeps one set in the design file. The format is the same JSON in both front ends.
Units: t, m, m³, t/m³. Positions are in the ship frame.

How the parts of the loading data refer to each other:

```mermaid
flowchart LR
    I["items<br/>(lightship, deadweight)"] --> C["conditions"]
    T["tanks<br/>(body or box)"] --> C
    C -->|"Δ, LCG, TCG, KG, FSM"| S["stab-gz, resistance,<br/>loading-report"]
    W["weather<br/>(windage items)"] --> S
    F["downflooding points"] --> S
    T --> TT["tank-table"]
```

```json
{
  "items": [
    {"name": "Lightship", "group": "lightship", "mass": 80.0, "lcg": 13.2, "tcg": 0.0, "vcg": 1.9},
    {"name": "Generator", "group": "lightship", "body": "GenSet"},
    {"name": "ROV", "group": "deadweight", "body": "ROV", "mass": 3.2}
  ],
  "tanks": [
    {"name": "FO 1P", "body": "FO1P", "density": 0.85},
    {"name": "FW", "box": {"x": [4.0, 6.0], "y": [-1.0, 1.0], "z": [0.0, 1.2]}, "density": 1.0}
  ],
  "conditions": [
    {"name": "Full load departure", "items": ["Lightship", "Generator", "ROV"],
     "fills": {"FO 1P": 98, "FW": {"volume": 0.25}}}
  ],
  "weather": {"windage": [{"name": "Wheelhouse", "area": 18.0, "z": 4.6}], "bilge_keel_area": 1.2}
}
```

| Part | Rules |
| --- | --- |
| Weight item | `group` is `lightship` or `deadweight`. Give `mass`, `lcg`, `tcg` and `vcg`, or a `body`. A body gives its mass and centre from its material. A typed `mass` replaces the material mass and keeps the body's centre. `weight_group` (optional) is the sub-assembly that replaces the item in a compare (section 16). `weight_group` battery (dialog: **Battery pack**) marks a battery pack, with optional `chemistry` and `energy_kwh` (docs/propulsion.md, EL4) |
| Tank | A closed `body`, or a `box` that cuts the inside of the hull. Leave out an axis of the box for no cut on that axis. Tanks are moulded: no plate thickness or structure is taken off |
| Fill | A % of the tank volume, or `{"volume": m³}`. The fill plane is level, with the ship upright |
| Free-surface moment | Density × the second moment of the fill plane about its own longitudinal axis (the largest value, as the IS Code takes for a tank that is not full). A full or empty tank has none |

Plugin text fields:

- **Items on board**: names with `,` between. Default: all.
- **Tank fills**: a tank name and a fill, with `;` between. For example: `FO 1P 98; FW 0.25 m3`.
- **Downflooding points**: `name x y z`, with `;` between. For example: `Vent 20 -2 3; Hatch 12 1.5 2.8`.
- **Remove it**: removes the entry of that name. The data must stay correct: remove a condition
  before the items that it names.
- **Loading data**, **Mode**: `merge` adds and changes entries. `replace` replaces all of the data.

An example is in [examples/hull-100ft/loading.json](../examples/hull-100ft/loading.json). Its
weights and tanks are assumed values, not data of a real vessel.

## 12. Tank calibration tables

**Plugin:** `tank-table`. **Python:** `shipshape tanks`, `loading.calibration`. **Spec:** WT-05.

| Input | Plugin field | Python option | Default |
| --- | --- | --- | --- |
| Tank | **Tank name** | `--tank` | All tanks |
| Steps from empty to full | **Steps from empty to full** (1 to 50) | `--steps` | 10 |
| Loading data | in the design | `--loading` | Necessary |

**Outputs:** for each step: sounding, ullage, volume, mass, LCG, TCG, VCG and FSM. The sounding
is the height above the lowest point of the tank, with the ship upright.

![A tank section: the sounding from the lowest point, the ullage to the top, the centre of the liquid and the free surface.](img/tank-sounding.svg)

## 13. Loading conditions report

**Plugin:** `loading-report`. **Python:** `shipshape condition` (one condition for each run).

| Input | Plugin field | Default |
| --- | --- | --- |
| Condition | **Loading condition** | All |
| Drawing | **Drawing: table** | Off |

| Stability booklet | **Stability booklet (PDF)**, **Criteria**, **Booklet: damage cases**, **Booklet file name** | Off |

**Outputs:** Δ, LCG, TCG, KG and FSM of each condition. A tank level comes from an Illinois
search on the tank volume. With the booklet: one drawing and one PDF of all the sheets
([booklet.md](booklet.md)).

## 14. Lightship and KG estimate

**Plugin:** `lightship-estimate`. **Python:** `shipshape lightship`, `lightship.estimate`.
See [lightship.md](lightship.md).

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Plating density | **Plating density** | `--material-density` | t/m³ | 7.85 (steel). Aluminium: 2.66 |
| Shell plating | **Shell plating thickness** | `--shell-mm` | mm | 7 |
| Deck plating | **Deck plating thickness** | `--deck-mm` | mm | 6 |
| Transom | **Transom thickness** | `--transom-mm` | mm | The shell thickness |
| Bulkheads | **Bulkhead thickness**, **Bulkheads** | `--bulkhead-mm`, `--bulkheads` | mm, m from AP | 5 mm, none |
| Inner decks | **Inner deck thickness**, **Inner decks** | `--inner-deck-mm`, `--inner-decks` | mm, m above the baseline | The deck thickness, none |
| Deckhouse | **Deckhouse bodies**, **Deckhouse plating thickness** | `--house`, `--house-mm` | mm | None, 4 mm |
| Framing | **Framing** | `--framing` | Plugin: %. Python: fraction | 40 % |
| Margin | **Margin** | `--margin` | Plugin: %. Python: fraction | 5 % |
| KG margin | **KG margin** | `--kg-margin` | Plugin: mm. Python: m | 0 |
| DWL draft for the deadweight | **DWL draft for the deadweight** | `--dwl` | Plugin: mm. Python: m | Not calculated |
| Other lightship items | the loading data | `--loading` | - | None |
| Write the estimate as items | **Put the estimate in the loading data as weight items** | `--write-loading` | - | Plugin: on |

**Method:** mass = face area × thickness × density, for each part of the structure. Framing is
a fraction of the plating mass. Margin is a fraction of the structure mass. The lightship is
the structure and the `lightship` items of the loading data.

**Outputs:** mass and centre of each part, the lightship mass, LCG, TCG, VCG and KG, the
floating position of the lightship, and the deadweight to the DWL. With the write option, the
loading data gets items named `Estimate: ...` and the condition `Lightship (estimate)`.

**Important:** The default thicknesses and percentages have no reference. Set them from your
scantlings.

## 15. Resistance and effective power

**Plugin:** `resistance`. **Python:** `shipshape resistance`, `resistance.holtrop_mennen`.
**Spec:** RP-01 to RP-04, RP-09, RP-10. See [resistance.md](resistance.md).

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Method | **Resistance method** | `--method` | - | holtrop. Also dsyhs (sailing yacht canoe body), oortmerssen (small ships) |
| Draft at even keel | **Draft, even keel** | `--draft` | Plugin: mm. Python: m | Plugin: 1000 mm |
| Loading condition (in place of the draft) | **Loading condition** | `--loading`, `--condition` | - | None |
| Speeds | **First speed**, **Last speed**, **Speeds** | `--speeds a:b:step` | kn | 2 to 12 kn, 11 speeds |
| Cruise and top speed | **Cruise speed**, **Top speed** | `--cruise-speed`, `--top-speed` | kn | 0 (none). Added to the speeds. The JSON gives their values under `marked`; the charts mark them with callouts (such as "Cruise 9 kn: 35.2 kW") |
| Stop at the hull speed | **Stop at the hull speed** | `--hull-speed` | - | Off. On: speeds above 1.34 √LWL (LWL in ft, about Fn 0.40) are left out, and the hull speed is the last speed |
| Stern shape (Cstern) | **Stern shape** | `--stern` | - | normal. Also u, v, pram |
| Appendages | **Appendage bodies** or **Appendage wetted area** | `--appendages` or `--sapp` | m² | None. With no hull bodies: the bodies with the role `appendage` |
| Appendage form factor 1+k2 | **Appendage form factor 1+k2** | `--k2` | - | 1.5 |
| iE from the formula | **Entrance angle iE from Holtrop's formula** | `--ie-formula` | - | Off (measured) |
| S from the formula | **Wetted area S from Holtrop's formula** | `--s-formula` | - | Off (measured) |
| Drawings | **Drawing: resistance and power charts**, **Drawing: table** | - | - | Off |

![Resistance parts and effective power of the 100 ft test hull at 1.2 m draft.](img/resistance-100ft.svg)

**Measured inputs:** L (LWL), B (BWL), ∇, LCB, Cm, Cwp, S, the transom area AT, the bulb area
ABT and its height hB, the half angle of entrance iE, and the appendage wetted area SAPP. At a
loading condition, the hull is measured upright at the mean draft. TF and TA come from the
equilibrium.

**With an assembly:** leave **Hull bodies** empty (Python: no `--hull`). The hull is then the
`envelope` bodies, and the appendages are the `appendage` bodies (only their area below the
waterline counts). **Appendage bodies** or **Appendage wetted area** replace them.

**Outputs:** for each speed: Fn, Rn, CF, RF, RAPP, RW, RB, RTR, RA, RT and PE. Python writes
CSV (the table) or JSON (the measured inputs, the inputs used and the table).

**Limits:**

- The method is for displacement hulls. A row above Fn 0.45 gets a note, with the speed of
  Fn 0.45 in knots. A row above Fn 0.5 gets a note: the hump is not in the method.
- A hull outside the Holtrop-Mennen limits table (Cp 0.55 to 0.85, L/B 3.9 to 9.5, B/T 2.1 to 4.0) or with
  1+k1 above 1.5 gets a note. A row with Rn below 1 × 10⁶ gets a note (laminar flow).
- An input that cannot give a result (∇ 0, Cb above 1) stops the run. See [validity.md](validity.md).
- The hull is measured upright. A trim changes only TF and TA.
- One 1+k2 for all appendages.
- Holtrop's correlation allowance is for ships. It is large for a small craft.
- A Cp of 0.95 or more (a box barge) stops the run.

### Propulsion, power and range

**Plugin:** `propulsion`. **Python:** `shipshape propulsion`, `propulsion.propulsion`.
**Spec:** RP-05 to RP-08. See [propulsion.md](propulsion.md). The resistance inputs are the
same as above.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Propeller diameter | **Propeller diameter** | `--D` | Plugin: mm. Python: m | Plugin: 900 mm. Python: necessary |
| Blades | **Blades** | `--Z` | - | 4 |
| Single or twin screw | **Propellers** | `--screws 1` or `2` | - | Single screw |
| Shaft centre above the baseline | **Shaft centre above the baseline** | `--hub` | Plugin: mm. Python: m | D/2 + 0.2 m |
| AE/A0 | **Blade area ratio AE/A0** | `--ear` | - | Keller at the design speed |
| P/D | **Pitch ratio P/D** | `--pd` | - | From the rpm, or the highest η0 |
| rpm at the design speed | **Propeller rpm at the design speed** | `--rpm` | rpm | Free |
| Design speed | **Design speed** | `--design-speed` | kn | The last speed |
| Keller K | **Keller K** | `--keller-k` | - | 0.2 single, 0.1 twin screw |
| Shaft, gearbox or drive efficiency | **Shaft efficiency**, **Gearbox or electric drive efficiency** | `--eta-s`, `--eta-g` | - | 0.99, 1.0 |
| Full-scale correction | **Full-scale correction of the propeller** | `--no-scale` (off) | - | On |
| Installed brake power | **Installed brake power of all engines or motors** | `--max-power` | kW | No check |
| Fuel | **Fuel on board** or **Fuel tanks** | `--fuel-mass` or `--fuel-tanks` | t | Tanks named FO... or ...fuel... in the condition |
| SFC, reserve, other loads, sea margin | **SFC**, **Fuel reserve**, **Other loads**, **Sea margin** | `--sfc`, `--reserve`, `--aux-kw`, `--margin` | g/kWh, %, kW, % | 210, 10, 0, 15 |
| Drawings | **Drawing: power and range charts**, **Drawing: table** | - | - | Off |

**Outputs:** the P/D and AE/A0 used, and for each speed: w, t, ηR, J, KT, KQ, η0, ηH, ηD, rpm,
thrust and torque of one propeller, PD, PS and PB of all propellers, the Keller AE/A0, and with
fuel: the fuel use, the endurance and the range.

**Limits:** B-series range (Z 2 to 7, AE/A0 0.30 to 1.05, P/D 0.5 to 1.4); fixed pitch, open
propellers; Holtrop's w and t are statistics of ships; one SFC for all loads. A speed that needs more than
the installed brake power gets a note. A run with no appendage wetted area gets a note.

### Planing hull resistance

**Plugin:** `planing`. **Python:** `shipshape planing`, `planing.savitsky`. See [planing.md](planing.md)
for the inputs, the method, the limits and the published check.

**Outputs:** for each speed, CV, the running trim τ, λ, the wetted keel and chine lengths, the
transom draft, Df, RT, PE and RT/Δ. Near the hump (Fn∇ 1 and more): the Blount-Fox factor M and
RT B-F = M × RT. The porpoising limit trim (Day and Haag, in Savitsky 1964) and a note when the
trim is above it. **Cruise speed** and **Top speed** (`--cruise-speed`, `--top-speed`) are added
to the speeds and marked on the resistance chart, as for `resistance`.

**Limits:** CV 0.6 to 13 (below 1.5: not planing yet), trim 2° to 15°, λ up to 4, deadrise 10° to
30°. Porpoising data: √(CLβ/2) 0.13 to 0.30, deadrise 0° to 20°. No steps, flaps or waves in this
version.

### CFD resistance with OpenFOAM

**Plugin:** `cfd` (**Step**: Make the OpenFOAM case, or Read the results). **Python:** `shipshape cfd-case`, `shipshape cfd-import`,
`cfd.case_files`, `cfd.read_results`. **Spec:** CF-01 to CF-11. See [cfd.md](cfd.md).

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Hull, draft or condition | as **Resistance** | as `resistance` | | |
| Speeds | **Speeds (kn)** (text, such as 8, 9, 10) | `--speeds` | kn | 9 |
| Case folder | **Case folder name** | `--out` (necessary) | | hull-openfoam |
| Base mesh | **Background cells per LWL** | `--cells` | - | 16 |
| Hull refinement | **Refinement level at the hull** | `--hull-level` | - | 4 |
| Prism layers | **Prism layers on the hull** | `--layers` | - | 3 |
| Iterations | **Iterations of each run** | `--iterations` | - | 2000 |
| Processors | **Processors for each run** | `--np` | - | 1 |
| Width | **Full width** | `--full` | - | Port half |
| Mesh study | **Mesh study** | `--mesh-study` | - | Off |

**Outputs:** `cfd-case`: the case folder (meshes, one run for each speed, `Allrun`) and a note.
`cfd-import`: RT, RP, RV, CT, CF (ITTC-1957), Fz, PE and the spread of RT for each run; the mesh
study (R, order, error, extrapolated CT); Holtrop at the same speeds when a hull is given; a note
and a drawing (chart and table).

**Method:** openfoam.org 13 `foamRun`, `incompressibleVoF`, LTS, k-ω SST, wall functions; hull fixed.

**Limits:**

- The hull is fixed (no sinkage and trim at speed).
- You run OpenFOAM yourself. The plugin reads `forces.dat` in each run folder, which `Allrun` writes.

## 16. Assembly analysis

**Plugin:** `assembly` (actions Role and Weights), `baseline` (actions Save to List, and Compare). **Python:**
`shipshape assembly`, `assembly.read`, `assembly.make_envelope`, `shipshape baseline`,
`shipshape compare`.
**Spec:** AS-01 to AS-11. See
[assembly.md](assembly.md).

**Assembly**, action **Role**, sets the role of one component:

| Input | Plugin field | Python | Default |
| --- | --- | --- | --- |
| Component | **Component (name)** | `--role component=role` | Necessary |
| Role | **Role** | the same | `weight`. "No role" takes the role of the parent |
| Mass of a `mass-item` | **Mass of a mass item** (kg, one placement) | the property `shipshape.mass_kg` | Necessary for that role |
| Centre of a `mass-item` | **Centre of a mass item** (mm, x,y,z, component axes) | the property `shipshape.cg_mm` | The centre of its bodies |

**Assembly**, action **Weights**, reads the assembly:

| Input | Plugin field | Python option | Default |
| --- | --- | --- | --- |
| Envelope from plates | **Make the envelope from these components** (names, separated by `;`) | `--envelope-from` | None: the bodies with the role `envelope` |
| Open deck | **Top of an open deck** (mm above the baseline) | `--cap` (m) | Closed deck |
| Keep the envelope | **Keep the envelope body in the design** | - (Python: `make_envelope`) | No |
| Ship frame, water density | **Forward is**, **Up is**, **Water density** | `--forward`, `--up`, `--density` | auto, +Z, 1.025 t/m³ |
| Floating position | **Find the floating position of the lightship** | `--no-afloat` to skip it | On |
| Write the weight groups | **Put the weight groups in the loading data** | `--loading`, `--write-loading` | Off |

Roles: `envelope`, `weight`, `mass-item`, `appendage`, `tank`, `opening`, `windage`, `ignore`.

**Outputs:** the hull bodies, a weight line for each body with mass, the weight groups (one for
each top-level sub-assembly) and the total, the floating position of the lightship, the
compartments of the envelope, and warnings. The run also gives the inertia of the lightship
(AS-07): the tensor about its centre in ship axes (t·m²), the radii of gyration kxx (roll), kyy
(pitch) and kzz (yaw), and a roll period from kxx and GMt with no added mass of the water.
**Drawing: table** makes the drawing "Shipshape assembly": the weight table by group, and the
same results under it. The plugin shows them in the note "Shipshape:
assembly weights". With the write option, the loading data gets items named `Assembly: ...`
and the condition `Lightship (assembly)`. The items of the lightship estimate go out of the
conditions, but stay in the item list.

**Limits:** A gap between two plates lets the outside air into a compartment. That compartment
is then not in the envelope. A body with no material gets 1.29 g/cm³ from SolidCraft: a warning
comes. The plugin does not keep the envelope unless you select it, so the other entries do not
see it.

### Baseline and compare

**Plugin:** `baseline` (action **Compare** for the compare). **Python:** `shipshape baseline`,
`shipshape compare`, `shipshape.compare`. **Spec:** AS-08, AS-09. See
[assembly.md](assembly.md#baseline-and-compare-as-08-as-09).

**Baseline (save, import, export)**:

| Input | Plugin field | Python option | Default |
| --- | --- | --- | --- |
| Baseline name | **Baseline name** | `--name` | Necessary |
| What to do | **Action**: Save, Import, Export, Remove, List | - (Python writes a file) | Save |
| Hull of the abstract design | **Hull bodies** | `--hull` | Plugin: the envelope. Python: necessary |
| Loading data | the design's loading data | `--loading` | Give lightship items a `weight_group` |
| Conditions | **Loading conditions** (names, separated by `;`) | `--conditions` | All |
| Criteria | **Criteria** (and **Criteria file name** with `file`) | `--criteria` | `is2008-2.2`. A criteria file in both (plugin: v0.9.0) |
| Heel angles | **Last heel**, **Heel step** | `--heels` | 0° to 80°, step 5° |
| Import | **Baseline JSON** | - | - |
| Export file | **File name for Export** | - | `baseline-<name>` |

**Baseline**, action **Compare**:

| Input | Plugin field | Python option | Default |
| --- | --- | --- | --- |
| Baseline | **Baseline name** | `--baseline` (a file) | Plugin: the only baseline |
| Hull of the assembly | **Make the envelope from these components**, **Top of an open deck** | `--role`, `--envelope-from`, `--cap` | The `envelope` and `appendage` bodies |
| Flag limits | **Flag: weight change**, **Flag: draft change** (mm), **Flag: GMt change** | `--limits mass=5,draft=0.05,gmt=10` | 5 %, 50 mm, 10 %. No reference: set your own |
| Report files | **Write the report to the export folder** | `--report`, `--out` | Off |
| Compare sheet | **Drawing: table** (drawing "Shipshape compare") | - | Off |

**Outputs:** the baseline (JSON; the plugin keeps it in the design and shows it in the note
"Shipshape: baseline"). The compare (JSON and a Markdown report; the plugin shows it in the note
"Shipshape: compare with baseline"): the weight groups
(modelled, not modelled, new), the lightship, each condition (displacement, KG with free
surface, draft, trim, heel, GMt, maximum GZ and its angle) and each criterion, with the change
and the flags.

**Method:** the compare takes the loading data of the baseline. In each condition that has
lightship items, the weight groups of the assembly replace the items of the same group. Then it
runs the same conditions, criteria and heel angles on the hull of the assembly.

**Limits:** the compare does not compare the hydrostatic tables. A hull change gives a note
only (volume and area).

## 17. Table of offsets and lines plan

**Plugin:** `export-lines`, `lines-drawing`. **Python:** `shipshape offsets`. **Spec:** EX-01
to EX-04.

| Input | Plugin field | Python option | Unit | Default |
| --- | --- | --- | --- | --- |
| Stations | **Stations from AP to FP** | `--stations` (spaces) | - | Plugin: 11. Python: 20 spaces |
| Length between perpendiculars | **Length between perpendiculars** | - | mm | The bow end of the hull |
| Waterline spacing | **Waterline spacing** | `--dz` | Plugin: mm. Python: m | Plugin: automatic. Python: 0.1 m |
| Highest waterline | - | `--top` | m | Necessary |
| Buttock spacing | **Buttock spacing** | - | mm | Automatic |
| DWL | **DWL draft** | - | mm | 0 (none) |
| Diagonals | **Diagonals** (heights at the centreline) | - | mm | `auto`: one at the DWL (or at half the depth). `none`: no diagonals |
| Diagonal angle | **Diagonal angle** | - | degrees down from the horizontal | 45 |
| Chord tolerance | **Chord tolerance** | - | mm | 0.25 |
| Sheet | **Sheet** (lines drawing) | - | - | A2 |

**Outputs:** `export-lines` writes `<name>.dxf` (layers `STATIONS`, `WATERLINES`, `BUTTOCKS`,
`DWL`, `GRID`, `PROFILE`, `DECK`, `DIAGONALS`, `TEXT`), one DXF for each station, and
`<name>-offsets.csv` (mm). `lines-drawing` makes the drawing "Shipshape lines", and the table
of offsets on a second sheet. Python writes the half-breadths as CSV.

The half-breadth plan shows the deck edge: at each section, the point that is farthest up and
out. A diagonal is the cut of the hull by a plane through the centreline, down and out at the
diagonal angle. The body plan shows it as a straight line on each side. The half-breadth plan
shows it developed (the distance in the plane, from the centreline) above its centreline.

**Limits:** The deck edge is the top outer corner of each section. A section with a bulwark or
a rounded gunwale can give a point that is not the deck edge that you expect.

## 18. CFD export

**Plugin:** `export-cfd`. **Spec:** EX-07 to EX-09.

| Field | Unit | Default |
| --- | --- | --- |
| **File name** | - | `hull` |
| **STL units** | - | m. Also mm |
| **Half hull** | - | Off. On: the port half, closed on the centreplane |
| **Chord tolerance** | mm | 1 |
| **Ship coordinates** | - | On |
| **Draft for the sidecar data**, **LCG from AP for the sidecar** | mm, m | None, LCB |
| **Also write an OpenFOAM case stub** | - | Off |
| **Write the files** | - | On. Off: only make and check the mesh |

**Outputs:** `<name>.stl` (binary, closed, normals out), `<name>.json` (sidecar
`shipshape-cfd/1`: triangle count, box, volume, area; at the draft: LWL, BWL, ∇, Δ, wetted
surface, LCB, KB), and optional `<name>-openfoam/`.

**Limits:** The plugin writes only in the approved `exports` folder. SolidCraft gives a plugin
at most 16 384 triangles for one body: the plugin then uses a larger tolerance and says so. The
OpenFOAM stub is not a complete case. For STEP, use File › Export in the app.

## 19. Drawings and drawing units

Each analysis entry has drawing boxes. A new run replaces the drawing of the same name.

| Drawing | Entry | Content |
| --- | --- | --- |
| Shipshape hydrostatics | `hydro-table` | Side view with waterlines, hydrostatic curves, table |
| Shipshape stability | `stab-gz` | GZ curve, GZ table, criteria table |
| Shipshape KN | `kn-table` | KN chart, table |
| Shipshape loading | `loading-report` | Table of conditions |
| Shipshape tanks | `tank-table` | Calibration tables |
| Shipshape lightship | `lightship-estimate` | Lightship table |
| Shipshape resistance | `resistance` | RT, RF, RW and PE charts, table |
| Shipshape bonjean | `bonjean` | Bonjean curves on the profile, table of section areas |
| Shipshape lines | `lines-drawing` | Lines plan, table of offsets |
| Shipshape arrangement | `arrangement-drawing` | Profile, plan, up to 4 sections, names of tanks and items, sub-assemblies |
| Shipshape assembly | `assembly` (Weights) | Weight table by group, floating position, radii of gyration |
| Shipshape compare | `baseline` (Compare) | Weight groups, conditions and criteria against the baseline, with flags |

`drawing-units` sets the units on the drawings:

| Field | Values |
| --- | --- |
| **Lengths, heights and centres** | m (default), ft |
| **Masses and displacement** | t (default), kg, LT |
| **Offsets and plate thickness** | mm (default), cm, m, in, ft |
| **Design units** | Same as Lengths (default), mm, cm, m, in, ft, Do not change: the SolidCraft design units |
| **Dialogs remember the inputs of the last run** | On (default): each dialog opens with the inputs of its last run in this design ([dialogs.md](dialogs.md#the-dialogs-remember-the-last-inputs)) |

With ft, the drawings show TPI and MCT per inch. The entry dialogs use the same units for their
numbers in m, t and m² ([dialogs.md](dialogs.md#units)). The calculations, the reply and the
notes stay in SI. See [phase4.md](phase4.md) and [plugin/README.md](../plugin/README.md#drawings).

## 20. Validation

| Gate | Command | What it checks | Report |
| --- | --- | --- | --- |
| Gate 1 (V-01, V-02) | `shipshape gate1` | Box barge and exact Wigley hull against closed forms | [gate1-report.md](gate1-report.md) |
| Gate 2 (V-03, V-04) | `shipshape gate2` | Box barge at trim and heel; the 100 ft hull by offsets and by a clipped mesh | [gate2-report.md](gate2-report.md) |
| Gate 3 | `pytest tests/test_plugin_hull.py` | Hull setup and hull loft in the plugin | [phase3.md](phase3.md) |
| V-06 | `pytest tests/test_resistance.py` | Holtrop-Mennen against the 1982 worked example | [resistance.md](resistance.md) |
| V-10 | `pytest tests/test_assembly.py` | Assembly of a box barge | [assembly.md](assembly.md) |
| V-11 | `pytest tests/test_compare.py` | A compare of the V-10 assembly with an equal baseline gives zero change | [assembly.md](assembly.md) |
| V-20 | `pytest tests/test_damage.py` | Box barge with flooded compartments: closed form and a direct calculation | [damage.md](damage.md) |
| V-21 | `pytest tests/test_damage.py -k v21` | Floodable length of the box barge: closed form and a direct calculation | [damage.md](damage.md) |

The plugin tests compare each plugin entry with the Python result.

## 21. Tables as CSV and JSON

**Plugin:** `export-tables`. **Python:** `--out file.csv` or `--out file.json` of each command.
**Spec:** EX-10.

**Inputs:** the analyses to export (blank: all that have run in the design), the format (CSV,
JSON or both) and the start of the file names.

**Outputs:** one JSON file for each analysis and one CSV file for each table, in the plugin's
export folder. The values are the values of the reply of the analysis, in SI units.

**Method:** each analysis entry keeps the tables of its last run in the design (a plugin file
`tables/<entry>.json`). `export-tables` reads them. It does not run the analyses again.

**Limits:** a new run of an analysis replaces its kept tables. Run the analysis again after a
change to the hull or the loading data, then export.

## 22. Damaged stability

**Plugin:** `loading-item` (Compartment), `damage-stability` (analysis **Damage case**). **Python:** `shipshape damage`. **Spec:** DS-01 to DS-05
(v0.5.0 plan, [stability-plan.md](stability-plan.md)).

| Input | Python | Default |
| --- | --- | --- |
| Loading condition | `--condition` | - |
| Compartments and damage cases | `compartments`, `damage_cases` in `--damage` or `--loading` | - |
| Damage case | `--case` (names or `all`) | - |
| Permeability μ | `permeability` of a compartment | 0.95 |
| Openings | `downflooding` in the loading file and in the damage file | None |
| Criteria | `--criteria` | `cfr42-damage` (46 CFR 42.20-12) |
| Heels | `--heels`, to the side of the list | 0° to 60°, 5° steps |

**Outputs:** the damaged floating position (drafts, trim, heel, GM), the GM of the damaged ship
held upright, the GZ curve to the side of the list, φe, φv, φf, the height of each opening
above the final waterline, and the result of each check.

**Method:** lost buoyancy (constant displacement). The hull is cut at the planes of each box
compartment. Each piece has a weight in the buoyancy sums: 1 − μ in a flooded box, −μ for a
compartment body. Then the intact solver finds the equilibrium and the GZ curve.

**Limits:** the contents of a tank in a flooded compartment stay on board. No intermediate
stages of flooding, cross-flooding or progressive flooding. See [damage.md](damage.md).

## 23. Floodable length

**Plugin:** `damage-stability` (analysis **Floodable length curve**). **Python:** `shipshape floodable`. **Spec:** DS-06.

| Input | Python | Default |
| --- | --- | --- |
| Condition | `--loading` and `--condition`, or `--displacement` and `--g` | - |
| Compartment centres | `--centres` (m) | 9 equal steps along the margin line |
| Permeability μ | `--permeability` (one curve for each value) | 0.95 |
| Margin | `--margin` (m below the deck edge) | 0.076 |

**Outputs:** for each μ, the floodable length at each centre, and whether the compartment
reached an end of the hull first. CSV: one column for each μ.

**Method:** the compartment is the full breadth and depth, x ± l/2. An Illinois search on
the least height of the margin line above the damaged waterline (lost buoyancy, free trim, no
heel) finds l to 0.01 m. See [damage.md](damage.md#floodable-length-step-d2-ds-06).

## 24. ISO 12217-1 and -2

**Plugin:** `iso-12217`. **Python:** `shipshape iso12217`. **Spec:** IS-01 and IS-03 (v0.5.0, steps I1 and I2). Editions:
ISO 12217-1:2015 (non-sailing boats, LH 6 m to 24 m) and ISO 12217-2:2013 (sailing monohulls,
`"part": 2`: STIX, φV, righting energy, wind stiffness).

| Input | Python | Default |
| --- | --- | --- |
| Option of Table 2, crew limit, sail area | `option`, `crew_limit`, `sail_area` in the `iso12217` entry | sail area 0 |
| Conditions | `conditions`: `maximum_load`, `offset_load` (no crew), `loaded_arrival`, `minimum_operating` | - |
| Crew area | `crew_area`: `x` (aft and forward limits), `breadth` (BC), `z` (crew VCG) | - |
| Openings | `openings`: point, area (mm²), `keep_shut`, `periphery`, `outboard`, `recess` | None |
| Windage | `windage` items and `hull_windage` | the hull's profile |
| Recesses | `recesses`: `sma` or `length` and `breadth`, and the freeboards | None |
| LH, BH | `length`, `beam` | the hull's extents |
| Part 2: sail area and its centre, kinds of openings | `sail_area`, `sail_centre_z`, opening `kind` (`hatch`, `cockpit`) | - |
| Heels | `--heels` | 0° to 70° (part 1), 0° to 180° (part 2), 5° steps |

**Outputs:** for each category that the option can give, the result of each check (clause,
value, limit), and the best category for which all the calculated checks pass. Also φO of LC1
and LC2, and for each condition GM, φD, φDA, φV, A_LV, h, the wind moment, φe, A1 and A2.

**Method:** Part 1: the calculation option of 5.2, 6.1.2 (Annex A), 6.1.3, 6.2 (simplified
method, B.3.2), 6.3, 6.4 and 6.5.2. Part 2: 6.2.2, 6.2.3, 6.3.2, 6.4, 6.5, 6.6 (STIX) and 6.8.3. The righting moments come from the GZ solver with free trim. See
[iso12217.md](iso12217.md).

**Limits:** monohulls. The tests that are not calculations (6.1.1, 6.8, 6.9 and others) are
listed as "not checked". The result is not a certificate.
