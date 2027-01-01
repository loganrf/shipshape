# Workflows

As of 31 Dec 2026 (plugin 0.8.0, Python package 0.8.0, SolidCraft 0.68, 0.75 and 0.79).

This guide tells you which steps to do, in which order, for each usual task. For the inputs,
the outputs and the method of each analysis, see [analyses.md](analyses.md). For the install
steps, see the [README](../README.md#install) and [plugin/README.md](../plugin/README.md).

**Important:** The results support design work. They do not come from approved software. Do an
independent check before you submit results to class or to an Administration (spec R-09).

The usual order of the work:

```mermaid
flowchart TD
    A["2. Set the ship frame"] --> B{"3. Get a hull body"}
    B -->|"3a"| B1["Hull setup → edit sections → Hull loft"]
    B -->|"3b"| B2["Model the hull yourself"]
    B -->|"3c"| B3["Assembly roles → Weights from assembly"]
    B1 --> C["4. Check the hull form<br/>(Hydrostatics)"]
    B2 --> C
    B3 --> C
    B3 -.->|"3d"| B4["Compare with the<br/>abstract design"]
    C --> D["5. Weight and loading data<br/>(lightship, items, tanks, conditions)"]
    D --> E["6. Intact stability<br/>(GZ and criteria)"]
    C --> F["7. Resistance and<br/>effective power"]
    D --> F
    E --> G["8. Drawings and export files"]
    F --> G
```

The images of plugin sheets in this guide come from runs of the plugin on the 100 ft test hull
with the example loading data. [img/make_captures.py](img/make_captures.py) makes them again.

## 1. Select the tool

Shipshape has two front ends. They use the same methods and the same SolidCraft commands. The
tests compare the results of the two.

| Front end | Use it when | How you run it |
| --- | --- | --- |
| The plugin (`shipshape`) | You work in the SolidCraft app. You want notes and drawings in the design. | Plugins group on the Model tab, or the Plugins menu. One entry for each task. |
| The Python package (`shipshape`) | You want a script, a batch of runs, CSV or JSON files, CI, or a function that the plugin does not have. | The `shipshape` command, or `import shipshape`. |

```mermaid
flowchart LR
    U1["SolidCraft app"] --> P["Plugin shipshape<br/>(Rust, WebAssembly)"]
    U2["Script, terminal or CI"] --> Y["Python package shipshape"]
    P -->|"host commands"| S["SolidCraft engine<br/>(the B-rep of the design)"]
    Y -->|"the same commands, headless or connected"| S
    P --> O1["Notes, drawings, loading data<br/>in the design"]
    Y --> O2["CSV, JSON, reports"]
```

Some functions are in one front end only:

| Only in the plugin | Only in Python |
| --- | --- |
| Hull loft, drawings, CFD export (STL), lines export (DXF), loading data in the design, drawing units | Bonjean curves, range of waterlines (HS-08), user criteria sets from a JSON file, openings to the sea (HS-06), Gate 1 and Gate 2 reports |

## 2. Set the ship frame

All the analyses use the ship frame: x forward from AP, y to port, z up from the baseline.
SolidCraft lengths are in mm. Results are in m and t.

![The ship frame: origin at AP on the centreplane at the baseline, x forward, y to port, z up.](img/ship-frame.svg)

1. Find the model axis that points forward, and the model axis that points up.
2. Find the model point (mm) of AP on the centreplane at the baseline.
3. Give these three values to each run:
   - Plugin: **Forward is**, **Up is**, **AP, baseline origin x, y, z**. **Forward is: Auto**
     takes the longer horizontal side of the hull, with the bow at the + end.
   - Python: `--forward`, `--up`, `--origin X,Y,Z`. The default is `+X`, `+Z`, `0,0,0`.

A hull that **Hull setup** makes has its AP at the model origin, forward on +X and up on +Z.
The 100 ft test hull (`tests/data/hull-100ft.sc`) has forward on +Y: give `--forward +Y`.

![The 100 ft test hull, seen from below.](img/hull-100ft-iso.png)

## 3. Get a hull body

The analyses need one or more **closed** bodies that are the hull. Use one of these three
workflows.

### 3a. New hull from principal dimensions (plugin)

1. Run **Hull setup**. Give LOA, LWL, LBP, maximum beam, BWL, depth and design draft. Give the
   number of station spaces and the waterline and buttock spacing.
2. Optional: set **Starting section on each station** to round bilge, single chine or double
   chine. The plugin then draws one half section on each station.
3. Change the section sketches `Sec_<station>` until the shape is correct.
4. Run **Hull loft**. It lofts the sections and mirrors the half hull. The result is the body
   `Hull`.
5. Read the note of Hull loft. Compare Cb, Cp, Cm and LCB with your targets. Look for the
   warning "below the baseline".
6. Change a section curve to change the hull. The loft follows. Run **Hull loft** again only
   after you add or remove a section sketch.
7. To change the dimensions or the stations, run **Hull setup** again. It keeps the stations
   that are at the same position, and their sketches.

![A hull from Hull setup (24 m LOA, round bilge starting sections, 10 stations) and Hull loft, seen from below. The sections are not changed.](img/hull-setup-loft.png)

In Python, `shipshape setup` makes the parameters, the planes and the boxes (step 1). It does
not draw sections and it does not loft.

### 3b. Hull that you model yourself

1. Model a closed solid body for the hull. The body must go to the deck or the sheer.
2. Model each appendage (skeg, rudder, keel) as a separate closed body, or join it to the hull.
3. In Python, model each opening to the sea (moon pool, sea chest) as a body that fills the
   opening. Give it with `--openings`. The plugin does not have this function.
4. Set the ship frame (section 2).

### 3c. Hull from an assembly of plates and frames (phase 6)

1. Give each top-level component a role. In the plugin, run **Assembly**, action **Role**, for each
   component. In Python, use the component property `shipshape.role` or
   `--role component=role`. See [assembly.md](assembly.md#roles).
2. For a bought part with simple geometry, use the role `mass-item`. Give its mass (kg, one
   placement) and, if necessary, its centre (mm, x,y,z in the component's axes).
3. If no closed hull body exists, give the components of the shell plates: **Make the envelope
   from these components** in the plugin, `--envelope-from` in Python. For an open deck, give
   the top of the deck at the top of the side plates or below it.
4. Run **Assembly**, action **Weights** (plugin) or `shipshape assembly design.sc --out assembly.json`
   (Python).
5. Read the list of compartments. If a compartment is missing, find the gap in its plates and
   close it.
6. Put the weight groups in the loading data as the lightship: **Put the weight groups in the
   loading data** (plugin) or `--write-loading` (Python).
7. In the plugin, leave **Hull bodies** empty in the other entries: they then use the bodies
   with the role `envelope` or `appendage`. For a hull of plates, select **Keep the envelope
   body in the design** in step 4, and give the component of the envelope the role `envelope`
   (or select the body `Envelope` as the hull).
8. Read the radii of gyration (kxx, kyy, kzz) and the roll period in the result. The roll
   period has no added mass of the water: the real period is longer.
9. For the weather criterion, set **Windage from the assembly** in **Weather criterion
   settings** (loading JSON: `"windage_from_assembly": true`). The windage area is then the
   side silhouette of the assembly. Give the role `windage` to a body that has area but no
   mass (a sail or a screen). Do not also type windage items for these bodies.
10. For the resistance, leave **Hull bodies** empty (Python: no `--hull`). The `appendage`
    bodies give the appendage wetted area.
11. For drawings, select **Drawing: table** in **Assembly**, action **Weights** (the weight table by
    group) and in **Baseline**, action **Compare** (the compare sheet). **Arrangement drawing** shows
    each sub-assembly with a box, its name and its centre of gravity.

```mermaid
flowchart LR
    R["Assembly role<br/>for each component"] --> W["Weights from assembly"]
    E["Shell plate components<br/>(envelope from)"] --> W
    W --> L["Weight groups<br/>→ lightship in the loading data"]
    W --> V["Envelope body<br/>→ hull for the analyses"]
    W --> K["Compartments<br/>(check for gaps)"]
    W --> I["Radii of gyration<br/>and roll period"]
    V --> WX["Side silhouette<br/>→ windage (IS Code 2.3)"]
    V --> RS["Appendage bodies<br/>→ resistance SAPP"]
```

### 3d. Compare the assembly with the abstract design (phase 6)

1. In the loading data, give each lightship item a `weight_group` with the name of its future
   top-level sub-assembly. An item named `Estimate: <group>` needs none.
2. Before you make the assembly, keep a baseline of the abstract design. In the plugin, run
   **Baseline (save, import, export)** with a name and the hull body. In Python, run
   `shipshape baseline design.sc --hull Hull --loading loading.json --name Concept --out baseline.json`.
3. Make the assembly (section 3c, steps 1 to 3).
4. In the plugin, run **Baseline**, action **Compare**. In Python, run
   `shipshape compare design.sc --baseline baseline.json --report compare.md`.
5. Read the flags. A group that is "not modelled" keeps its baseline value. Set your own flag
   limits: the defaults have no reference.

## 4. Check the hull form

Do this before the stability and resistance work.

1. Run **Hydrostatics** (`shipshape hydro`) from a light draft to above the design draft.
2. Compare ∇, LCB, KB and Cb at the design draft with your design values.
3. Optional: set **Drawing: side view with waterlines** and **Design displacement for the DWL**
   to see the waterlines on the hull.
4. Optional (Python): run `shipshape bonjean` for the section areas, and `shipshape waterlines`
   for the range of waterlines of a displacement range.
5. If a run fails in a cut, change the draft by a few mm. See
   [the README problems table](../README.md#problems).

![Hydrostatics sheet of the 100 ft hull: side view with waterlines, curves and table.](img/sheet-hydrostatics.png)

## 5. Make the weight and loading data

The plugin keeps one set of loading data in the design file. Python reads the same data from a
JSON file (format: [analyses.md](analyses.md#11-loading-data)). Use **Loading data** to move data
between the two: it shows the JSON, and it can add or replace data from JSON.

1. Estimate the lightship, if you have no weight list yet: run **Lightship and KG estimate**
   (`shipshape lightship`). Set the plate thicknesses, the bulkhead positions and the deck
   heights from your scantlings. The defaults are not data of your vessel.
2. Add the other weights with **Loading item**, kind **Weight item**: machinery, outfit, crew, stores, cargo. Put each
   in the group `lightship` or `deadweight`. An item that names a body gets its mass and centre
   from the material of the body.
3. Add each tank with **Loading item**, kind **Tank**: a closed body, or a box that cuts the inside of the hull. Give
   the density of the contents.
4. Make each loading condition with **Loading item**, kind **Loading condition**: the items on board and the tank
   fills (% or m³).
5. Give the downflooding points: **Loading data**, field **Downflooding points**.
6. For the weather criterion, add each deckhouse, mast, sail or deck cargo with **Windage
   item**. Then set **Weather criterion settings**. For a design with assembly roles, use
   **Windage from the assembly** in place of the windage items (section 3c, step 9).
7. Run **Loading conditions report** to see Δ, LCG, TCG, KG and FSM of each condition.
8. Run **Tank calibration tables** to see the sounding, volume and FSM of each tank.

![Loading conditions report sheet of the 100 ft hull with the example loading data.](img/sheet-loading.png)

![Tank calibration tables sheet (first sheet) of the 100 ft hull.](img/sheet-tank-tables.png)

## 6. Check intact stability

1. Run **Stability (GZ and criteria)** (`shipshape condition`). Select a loading condition.
   Or give the displacement, KG, LCG, TCG and FSM.
2. Select the criteria: IS Code 2.2, or 2.2 and 2.3 (weather). For a user set, use Python with
   `--criteria my-set.json`.
3. Keep the last heel at 40° or more (50° or more for 2.3).
4. Read the result of each check. In Python, the exit code is 1 when a check fails.
5. Optional: run **Loading conditions report** with **Stability booklet (PDF)** for one PDF with
   all the conditions, the hydrostatics and the KN table ([booklet.md](booklet.md)).
6. Do steps 1 to 4 again for each loading condition.

![Stability sheet of the 100 ft hull, condition "Full load departure": GZ curve and the IS Code 2.2 checks.](img/sheet-stability.png)

For the meaning of GZ and of each check, see [analyses.md, section 7](analyses.md#7-gz-curve)
and [section 8](analyses.md#8-stability-criteria).

### 6a. Check damaged stability (v0.5.0)

1. Run **Loading item**, kind **Compartment**, for each compartment, with its damage cases (Python: add
   `compartments` and `damage_cases` to the loading file, or write them in a file of their
   own). Add the openings that are not weathertight as downflooding points.
2. Run **Damaged stability and floodable length**, analysis **Damage case**, once for each
   case (Python: `shipshape damage` with the condition and `--case all`).
3. Read the result of each check (46 CFR 42.20-12, or your set with `--criteria`).
4. Do steps 2 and 3 again for each loading condition.
5. For the bulkhead positions, run the analysis **Floodable length curve** (`shipshape
   floodable`). A
   compartment must not be longer than the floodable length at its centre.

See [analyses.md, section 22](analyses.md#22-damaged-stability) and [damage.md](damage.md).

### 6b. Assess a small craft to ISO 12217 (v0.5.0)

For a non-sailing boat of 6 m to 24 m hull length (Part 1), or a sailing monohull of 6 m and
more (Part 2, `"part": 2`: also the sail area and its centre).

1. Make the four loading conditions: maximum load, maximum load with no crew (tanks at 50 %
   when a tank is wider than 0.35 BH), loaded arrival and minimum operating.
2. Add an `iso12217` entry to the loading file: the option of Table 2, the crew limit, the
   condition names, the crew area, the openings with their areas, the windage items and the
   recesses.
3. Run `shipshape iso12217`, or the plugin entry `iso-12217` (put the `iso12217` object in its
   JSON field). Read the checks of each category and the category given.
4. Do the tests that are not calculations (the result lists them) in the usual way.

See [analyses.md, section 24](analyses.md#24-iso-12217-1) and [iso12217.md](iso12217.md).

## 7. Estimate resistance and effective power

1. Run **Resistance and effective power** (`shipshape resistance`).
2. Give a draft at even keel, or a loading condition. With a condition, the solver finds the
   drafts at AP and FP.
3. Give the speed range, the stern shape and the appendages. For an assembly, leave the hull
   empty: the `appendage` bodies are then the appendages (section 3c, step 10).
4. Read the notes in the result. The method is for displacement hulls. A speed above Fn 0.45
   gets a note. A heel above 0.5° at a loading condition gets a note.
5. For a small craft, use RA with care. Holtrop's correlation allowance is for ships. See
   [resistance.md](resistance.md#the-100-ft-hull-at-the-dwl).

For the propeller, the engine power and the range, run **Propulsion, power and range**
(`shipshape propulsion`, see [propulsion.md](propulsion.md)).

For a planing hull (CV = V / √(g b) above 1.5), run **Planing hull resistance (Savitsky)**
(`shipshape planing`, see [planing.md](planing.md)). Give the deadrise and the chine beam, or pick
the hull to measure them at the LCG.

To check the resistance with CFD (OpenFOAM, see [cfd.md](cfd.md)):

1. Install openfoam.org 13 ([cfd.md, section 1](cfd.md#1-install-openfoam)).
2. Run **OpenFOAM resistance**, step **Make the OpenFOAM case** (`shipshape cfd-case`) with the draft or the loading
   condition and the speeds. It writes a case folder in the plugin's export folder.
3. In that folder, run `./Allrun` with OpenFOAM. A run takes from minutes to hours.
4. Run **OpenFOAM resistance**, step **Read the results** (`shipshape cfd-import`) with the folder name and the hull. The drawing
   shows the CFD points and the Holtrop curve.

![Resistance sheet of the 100 ft hull at 1.2 m draft.](img/sheet-resistance.png)

## 8. Make drawings and export files

1. Run **Drawing units** first if you want ft, kg, LT, cm or in on the drawings. The entry
   dialogs then use these units too ([dialogs.md](dialogs.md#units)). The reply and the notes
   stay in SI.
2. Run the drawing entries: **Lines plan drawing**, **Arrangement drawing**, and the drawing
   boxes of Hydrostatics, Stability, KN, Loading report, Tank tables, Lightship and Resistance.
   A new run replaces the drawing of the same name.
3. For files, approve a folder for the plugin at Install (folder grant `exports`). Then run
   **Lines plan export** (DXF and offsets CSV) or **CFD export** (STL, sidecar JSON, OpenFOAM
   stub).
4. For STEP, or for an STL finer than 16 384 triangles, use File › Export in the app.

![Lines plan sheet of the 100 ft hull.](img/sheet-lines-plan.png)

![Arrangement drawing of the 100 ft hull at 1.2 m draft.](img/sheet-arrangement.png)

## 9. Check the tool itself

Use this workflow after a SolidCraft update, or before you trust a new kind of hull.

1. Run `python -m pytest -q`. The tests need a headless SolidCraft.
2. Run `shipshape gate1` (box barge and Wigley hull against closed forms).
3. Run `shipshape gate2` (box barge at trim and heel; the 100 ft hull by offsets and a mesh).
4. Compare the reports with [gate1-report.md](gate1-report.md) and
   [gate2-report.md](gate2-report.md).

CI does steps 1 to 3 on each push and each week against the latest SolidCraft.

## Workflow map

| Task | Plugin entry | Python command |
| --- | --- | --- |
| Set up a hull form | `hull-setup` | `shipshape setup` |
| Loft the hull | `hull-loft` | - |
| Hydrostatic table | `hydro-table` | `shipshape hydro` |
| Bonjean curves | `bonjean` | `shipshape bonjean` |
| Range of waterlines | - | `shipshape waterlines` |
| Free-floating position | `stab-gz` (equilibrium part) | `shipshape equilibrium` |
| GZ curve and criteria | `stab-gz` | `shipshape gz`, `shipshape condition` |
| KN cross curves | `kn-table` | `shipshape kn` |
| Compartments and damage cases | `loading-item` (Compartment) | `compartments`, `damage_cases` in the loading JSON file |
| Damaged stability | `damage-stability` (Damage case) | `shipshape damage` |
| Floodable length | `damage-stability` (Floodable length curve) | `shipshape floodable` |
| ISO 12217-1 and -2 (small craft, STIX) | `iso-12217` | `shipshape iso12217` |
| Weight items, tanks, conditions | `loading-item`, `loading-data` | the loading JSON file |
| Weather criterion inputs | `loading-item` (Windage item), `weather-inputs` | `weather` in the loading JSON file |
| Loading report | `loading-report` | `shipshape condition` (one at a time) |
| Stability booklet (PDF) | `loading-report` (Stability booklet) | - |
| Tank calibration tables | `tank-table` | `shipshape tanks` |
| Lightship and KG estimate | `lightship-estimate` | `shipshape lightship` |
| Resistance | `resistance` | `shipshape resistance` |
| Assembly roles | `assembly` (Role) | `--role`, or the component property |
| Assembly weights and envelope | `assembly` (Weights) | `shipshape assembly` |
| Baseline and compare | `baseline` (Compare) | `shipshape baseline`, `shipshape compare` |
| Table of offsets | `export-lines`, `lines-drawing` | `shipshape offsets` |
| Lines plan | `lines-drawing`, `export-lines` | - |
| Arrangement drawing | `arrangement-drawing` | - |
| CFD hull (STL) | `export-cfd` | - |
| Drawing units | `drawing-units` | - |
| Analysis tables as CSV or JSON | `export-tables` | `--out file.csv` or `--out file.json` of the command |
| Validation reports | - | `shipshape gate1`, `shipshape gate2` |
