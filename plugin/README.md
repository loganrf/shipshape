# The Shipshape plugin (phases 3 and 4)

> **AI-written project.** Read the note at the top of the [main README](../README.md) before you use the results.

The SolidCraft plugin with the id `shipshape`. Its solvers are ports of the Python prototype in
`src/shipshape`, and they call the same SolidCraft commands. The tests in
`tests/test_plugin.py`, `tests/test_plugin_loading.py` and `tests/test_plugin_export.py` compare its results with the Python results.

| Path | What it is |
| --- | --- |
| `shipshape/` | The package folder: `plugin.json`, the icons and the test cases. `build.sh` writes `shipshape.wasm` here. |
| `shipshape-src/` | The Rust crate that builds the component |
| (WIT files) | Since v0.7.0 the WIT files and their bindings are in the `marinekit-host` crate of [marinekit](https://github.com/loganrf/marinekit) (`crates/marinekit-host/wit/`), from SolidCraft's source at tag `v0.62.0`, unchanged. See [docs/marinekit.md](../docs/marinekit.md). |
| `hosts.json`, `hosts.py` | The supported SolidCraft versions ([docs/solidcraft-versions.md](../docs/solidcraft-versions.md)) |
| `dialogs.py` | Writes the dialog layout (sections, conditions, unit choices) into `plugin.json` ([docs/dialogs.md](../docs/dialogs.md)) |
| `build.sh`, `package.sh` | Build the component; make `dist/shipshape.zip` for Install, or one zip for each SolidCraft version (`package.sh --all`) |

## Entries

| Entry | What it does |
| --- | --- |
| `hull-setup` (Hull setup (dimensions, stations)) | Writes the principal dimensions as model parameters, and makes the station, waterline and buttock planes with a construction box on each station. Optionally draws a starting section on each station. A second run changes the dimensions and the plane list. A long job. |
| `hull-loft` (Hull loft (from the section sketches)) | Lofts the hull through the section sketches and mirrors a half hull. The note gives the sectional area curve and the design waterline. A long job. |
| `hydro-table` (Hydrostatics) | The upright hydrostatic table at drafts in equal steps: the same keys as `shipshape.hydrostatics.Row` (∇, Δ, LCB, TCB, KB, Awp, LCF, TCF, IT, IL, BMt, BMl, KMt, KMl, TPC, MCT, WSA, LWL, BWL, Am, Cb, Cp, Cm, Cwp). A long job. |
| `stab-gz` (Stability (GZ and criteria)) | For one loading: the free-floating equilibrium with GMt, the GZ curve with free trim, the heel at which each downflooding point goes under, and the IMO 2008 IS Code, Part A, 2.2 checks, and the 2.3 weather criterion if you select it. A long job. |
| `loading-item` (Loading item (weight, tank, condition, windage, compartment)) | Adds, changes or removes one item of the loading data. **What to add, change or remove**: a weight item (a mass and its centre, or a body whose material gives them), a tank (a closed body, or the hull's inside cut by a box), a loading condition (the items on board and the tank fills), a windage item of the weather criterion (a deckhouse, mast, sail or deck cargo), or a compartment that can flood (a closed body, or the hull's inside cut by a box, with a permeability; **Damage cases with this compartment** puts it in the damage cases that you name, and new names make new cases; see [docs/damage.md](../docs/damage.md)). Before v0.9.0 these were 5 entries: `weight-item`, `tank`, `condition`, `windage-item` and `compartment` ([docs/entries-0.9.md](../docs/entries-0.9.md)). |
| `damage-stability` (Damaged stability and floodable length) | **Analysis: damage case**: for one damage case (or one compartment) at a loading condition, the damaged equilibrium by lost buoyancy, the GM held upright, the GZ curve to the side of the list and the 46 CFR 42.20-12 checks. **Analysis: floodable length curve**: the floodable length at compartment centres, for one permeability. A note. A long job. |
| `iso-12217` (ISO 12217 stability (small craft)) | ISO 12217-1:2015 (non-sailing boats) or ISO 12217-2:2013 (sailing monohulls, STIX) by calculation, as `shipshape iso12217`. **ISO 12217 inputs (JSON)**: the `iso12217` object (blank: the inputs kept in the design; `loading-data` also takes them). The result has the checks of each category and the design category given. A note. A long job. See [docs/iso12217.md](../docs/iso12217.md). |
| `loading-data` (Loading data) | Shows all the loading data in a note. It can also add or replace the data from JSON, and set the downflooding points. |
| `weather-inputs` (Weather criterion settings) | Sets the other inputs of the IS Code 2.3 weather criterion in the loading data. **Windage from the assembly** uses the side silhouette of the assembly as the windage area. |
| `drawing-units` (Drawing units) | Sets the units of the numbers on the Shipshape drawings: m or ft, t, kg or LT, and mm, cm, m, in or ft for offsets and plate thickness. The design keeps them. The entry dialogs use the same units for their numbers in m, t and m², and it sets the SolidCraft design units to match (**Design units**; [docs/dialogs.md](../docs/dialogs.md)). |
| `lightship-estimate` (Lightship and KG estimate) | An early estimate of the structure weight from the plating areas of the hull, and the lightship with the lightship weight items: mass, LCG, KG, the floating position and the deadweight to the DWL. It can put the estimate in the loading data. A long job. |
| `loading-report` (Loading conditions report) | Δ, LCG, TCG, KG and FSM of each loading condition, in a note and a drawing. **Stability booklet (PDF)** also makes the stability booklet: one drawing and one PDF in the export folder (see [docs/booklet.md](../docs/booklet.md)). A long job. |
| `export-cfd` (CFD export (STL)) | Writes the hull as a closed binary STL, with a sidecar JSON and, if you select it, an OpenFOAM case stub. A long job. |
| `export-lines` (Lines plan export (DXF, offsets)) | Writes the lines plan as DXF with layers, one DXF for each station at 1:1, and the table of offsets as CSV. A long job. |
| `export-tables` (Tables export (CSV, JSON)) | Writes the tables of the last run of each analysis entry as CSV files (one for each table) and JSON files (one for each entry) in the export folder (EX-10). |
| `bonjean` (Bonjean curves) | The section area below each draft at each station (HS-04), and the drawing "Shipshape bonjean": the curves on the profile and the table of areas. A long job. |
| `lines-drawing` (Lines plan drawing) | Makes the drawing "Shipshape lines": the lines plan on a sheet at a standard scale, and the table of offsets on a second sheet. A long job. |
| `arrangement-drawing` (Arrangement drawing (profile, plan, sections)) | Makes the drawing "Shipshape arrangement": profile, plan and transverse sections of all the bodies, with the names of the tanks and the weight items, and a box for each sub-assembly of an assembly. A long job. |
| `tank-table` (Tank calibration tables) | The calibration table of one tank or of all tanks: sounding, ullage, volume, mass, LCG, TCG, VCG and FSM, in a note and a drawing. A long job. |
| `resistance` (Resistance and effective power) | Calm-water resistance and effective power at speeds in equal steps, by Holtrop-Mennen (1982), the Delft yacht series (DSYHS) or van Oortmerssen, with the inputs measured on the hull: at a draft or a loading condition. With no hull bodies, the `appendage` bodies of the assembly give the appendage area. A note, and a drawing with the charts and the table. See [docs/resistance.md](../docs/resistance.md). A long job. |
| `propulsion` (Propulsion, power and range) | The resistance (as `resistance`), then a B-series propeller (single or twin screw) with Holtrop's w, t and ηR: J, η0, rpm, thrust, torque, PD, PS and PB at each speed, a Keller check, and the fuel use and range from the fuel tanks of the condition. A note, and a drawing with the power and range charts and the table. See [docs/propulsion.md](../docs/propulsion.md). A long job. |
| `planing` (Planing hull resistance (Savitsky)) | Savitsky (1964) for a planing hull: the running trim, wetted lengths, RT and PE at each speed, from a loading condition or a given weight and G. The chine beam and the deadrise are measured at the LCG unless the form gives them. A note, and a drawing with the resistance and trim charts and the table. See [docs/planing.md](../docs/planing.md). |
| `cfd` (OpenFOAM resistance (case and results)) | **Step** "Make the OpenFOAM case": an OpenFOAM case (openfoam.org 13, `incompressibleVoF`) of the hull at the draft or the loading condition: the meshes, one run for each speed, an optional mesh study, and `Allrun`. In a folder of the export folder. A note. **Step** "Read the results": reads the forces of the runs of a case folder: RT, CT, PE, the mesh study, and Holtrop at the same speeds; a note, and a drawing with the chart and the table. Before v0.5.0 these were two entries, `cfd-case` and `cfd-import`. See [docs/cfd.md](../docs/cfd.md). A long job. |
| `assembly` (Assembly (roles and weights)) | **Action** "Weights": the lightship weight groups of an assembly (one for each top-level sub-assembly), the hull from the roles or an envelope made from plates, the floating position of the lightship, the radii of gyration and a roll period, and the compartments. It can put the groups in the loading data, and make the drawing "Shipshape assembly" (the weight table by group). An empty **Hull bodies** selection in any other entry takes the bodies with the role `envelope` or `appendage`. **Action** "Role": sets the role of one component of an assembly (the property `shipshape.role`), and the mass and centre of a mass item. Before v0.9.0 these were 2 entries, `assembly-weights` and `assembly-role`. See [docs/assembly.md](../docs/assembly.md). A long job. |
| `baseline` (Baseline (save, import, export, compare)) | Saves the inputs and results of the design (each loading condition: equilibrium, GZ, criteria) as a named baseline in the design. Also imports a baseline JSON, exports one to the export folder, removes one, or lists them. **Action** "Compare" runs the conditions of a baseline again on the assembly, with its weight groups in place of the baseline groups, and shows the changes and the flags. It can write the report (Markdown and JSON) to the export folder, and make the drawing "Shipshape compare" (before v0.9.0, the entry `baseline-compare`). See [docs/assembly.md](../docs/assembly.md#baseline-and-compare-as-08-as-09). A long job. |
| `kn-table` (KN cross curves) | KN at displacements in equal steps and at each heel. G is on the baseline at the upright LCB. A long job. |

### Hull setup and hull loft

The work flow is: **Hull setup**, then draw or change the sections, then **Hull loft**, then the
analysis entries on the body `Hull`.

**Hull setup** (HF-01 to HF-07, HF-11, HF-12) is a port of `shipshape.hullform`:

- Each dimension is a model parameter (`ss_LOA`, `ss_LWL`, `ss_LBP`, `ss_B`, `ss_BWL`, `ss_D`,
  `ss_T`, `ss_sheer_AP`, `ss_sheer_FP`, `ss_transom_B`, `ss_transom_H`, `ss_keel_rise`,
  `ss_stem_rake`, `ss_deadrise`). You can change a parameter in SolidCraft: the planes and the
  boxes follow, and the plugin does not have to run.
- Planes: `SS_AP`, `SS_FP`, `SS_BL` (baseline), `SS_CL` (centreplane), `SS_DWL`, the stations
  `St00` to `StNN` at `ss_LBP * i / N` (and `St00_5`... for half stations at the ends), the
  waterlines `WL01000` (height in mm) and the buttocks `BL01000`. A custom station list is in m
  from AP.
- On each station, the sketch `Box_<station>` has a construction box: the centreline, the
  baseline, the DWL line, the sheer point, half the beam wide and as high as the sheer there.
- All of it is in the timeline folder `Shipshape`.
- **Starting section on each station** draws one closed half section (port side) in the sketch
  `Sec_<station>`: a round bilge (one control-point spline), a single chine or a double chine.
  The curves are normal sketch curves with number positions, for you to change. The plan form
  is full from 0.35 to 0.55 LBP. It goes to the transom width at AP and to a small flat at FP.
  The stem rake and LOA do not change the starting sections.
- The targets (Cb, Cp, Cm, LCB) drive no geometry. The hull loft note shows them.

A second run of Hull setup (HF-12) is one undo step. It sets the parameters again and compares
the plane lists:

- A station keeps its plane, its box and its section sketch when the new list has a station at
  the same place. It gets its new number: with 10 to 20 spaces, `St05` becomes `St10`.
- New stations, waterlines and buttocks get planes and boxes, in the folder.
- A plane that is not in the new list is deleted, if only its box uses it. If a section or
  another feature uses it, the run stops and changes nothing.
- Starting sections go only on stations that have no `Sec_` sketch. A second run does not
  change sketch curves.
- The frame is the one of the first run.

**Hull loft** (HF-09, HF-10) lofts a solid through all sketches whose names start with `Sec_`
(or another start that you give), in their order along the hull. Each sketch must have one
closed section. If the loft has one side on the centreplane, the plugin mirrors it and joins
the two sides. The features are `SS_Loft` and `SS_Mirror`, in the folder `Shipshape hull`. The
loft is a normal SolidCraft feature: when you change a section curve, the hull follows, and the
plugin does not have to run. Run Hull loft again only after you add or remove a section sketch:
it then sets the section list of `SS_Loft` and keeps the features after it.

The note gives the volume, and at the design draft the sectional area and the half-breadth at
each section, with ∇, LCB, Cb, Cp and Cm (trapezoid rule, L = LBP) beside the targets. It names
the sections where the curvature of a curve changes sign. It gives a warning if the hull goes
below the baseline: a loft can go some millimetres past its sections where the keel line bends
(spec R-06).

Loft rails (HF-08): each sketch whose name starts with **Rail sketches start with** (default
`Rail_`) is a guide rail of the loft. A rail goes from the first section to the last and
through the outline of each section; the loft follows it between the sections. **Keel rail**
makes (or changes) the sketch `Rail_Keel` on the centreplane: a spline through the keel point
of each section, on a monotone curve, so that the keel does not dip below the baseline where it
starts to rise. On the starting hull with a keel rise, the hull then stays within 0.2 mm of the
baseline (1.3 mm below it without the rail).

### Hydrostatics fields

- **Hull bodies**: one or more closed bodies.
- **First draft**, **Last draft**, **Drafts**: drafts in equal steps, in mm above the baseline.
- **Water density**: t/m³, default 1.025.
- **Forward is**, **Up is**: the model axes of the ship's x and z. "Auto" takes the longer
  horizontal side of the hull's bounding box, with the bow at the + end.
- **AP, baseline origin x, y, z**: the model point of AP, the centreplane and the baseline.
- **Midship from AP**: the station for Am (and so Cm and Cp). Blank: the middle of the hull's
  length. The Python code takes the middle of the waterline at each draft, so give this value
  to compare the two.
- **Lpp for MCT**: blank: LWL.
- **Show the results in a note**: a table in a note above the hull. A new run replaces it.
- **Drawing: side view with waterlines**, **Side view from**, **Design displacement for the
  DWL**: a side view of the hull, from starboard (bow on the right) or port, with a line at each
  draft (at most 8) and the DWL for the design displacement (0: no DWL).
- **Drawing: hydrostatic curves**: Δ, KB, BMt, BMl, LCB, LCF, TPC and MCT against draft. Each
  curve is a part of its largest value, so that all fit on one scale; the label gives that value.
- **Drawing: table**: the table in the drawing.

### Stability fields

The hull and frame fields are the same as for Hydrostatics.

- **Displacement** (t) and **KG** (m above the baseline): needed.
- **LCG from AP** (m): blank gives the upright LCB, so the ship floats at even keel.
- **TCG** (m, + to port), **Free surface moment** (t·m): KG_fluid = KG + FSM / Δ.
- **Last heel**, **Heel step** (°): default 0° to 80° in 5° steps, last heel to 180°. The
  criteria need 40° or more. When the largest GZ is at the last heel, the report says so: set a
  larger last heel to find the true maximum.
- **Free trim**: on by default, as in the Python code.
- **Criteria**: IS Code 2.2, IS Code 2.2 and 2.3 (weather), or none. 2.3 needs the GZ curve to
  50°. It takes its inputs from the loading data (see **Loading item**, **Windage item**, and **Weather criterion settings**). With TCG = 0
  the wind to port is the mirror of the wind to starboard; else the plugin also finds the GZ
  curve to port, so the run takes about twice as long. The worse side counts.
- **Downflooding points**: one line of text, `name x y z` for each point, with `;` between
  points. x is from AP, y to port, z above the baseline, all in m. For example:
  `Vent 20 -2 3; Hatch 12 1.5 2.8`. The smallest heel at which one goes under is φf for the
  criteria. (The app's form cannot show a list of objects, so this field is text.)
- **Drawing: GZ curve**: GZ against heel, with the GM line (its slope at 0°, to 1 rad), φf and
  the angle of the largest GZ. **Drawing: GZ table**, **Drawing: criteria table**. The note and
  the drawing show warnings for KG = 0, a baseline that is not at the keel, a hull shorter than
  24 m, and checks of the largest GZ that are not defined or are at the last heel
  (docs/analyses.md, section 8).
- **Reference station from AP** (mm): where the levels and the draft are measured, and where
  the plugin cuts the hull in two. Blank: the middle of the hull's length (as Python).

The reply has `equilibrium` (keys of `stability.Floating`), `curve` (the points have the keys of
`stability.GzPoint`; also `flooding` and `flooding_angle`) and `assessment` (the keys of
`criteria.Assessment`). The note shows the equilibrium, the GZ table and each check.

`kn-table` takes **First displacement**, **Last displacement** and **Displacements** (t), and
the heel fields. The reply has `displacements`, `heels`, `kn` (one row for each displacement)
and `lcg`. **Drawing: KN chart** draws KN against displacement, one curve for each heel (KN
against heel for one displacement). **Drawing: table** puts the table in the drawing.

### Loading data

The plugin keeps one set of loading data in the design file. It is the JSON of
`shipshape.loading` (items, tanks, conditions, downflooding, weather). Each edit entry checks
the data before it saves it, and writes the data in the note "Shipshape: loading data".
The entry **Loading item** edits one item: **What to add, change or remove** selects the kind,
and the dialog then shows the fields of that kind.

- **Weight item** (Loading item): **Name**, **Group** (lightship or deadweight), **Body** (optional), **Mass**
  (t), **LCG from AP**, **TCG** (+ to port), **VCG above the baseline** (m). Without a body, give all four numbers.
  With a body, a typed mass replaces the mass from its material.
- **Tank** (Loading item): **Name**, **Body** or a box (**Box x from/to**, **y from/to**, **z from/to**,
  in m of the ship frame; leave out an axis for no cut), **Content density** (t/m³).
- **Loading condition** (Loading item): **Name**, **Items on board** (names with `,` between), **Tank fills**: a tank
  name and a fill in % or m³, with `;` between. For example: `FO 1P 98; FW 0.25 m3`.
- **Remove it**: takes the entry of that name out. The data must still be correct: remove a
  condition before the items it names.
- **Loading data**: **Loading data (JSON)** (blank: only show the data), **Mode** (add, or replace all),
  **Downflooding points** (the same text as in Stability).

`loading-report` takes the hull and frame fields, and **Loading condition** (blank: all). For the
booklet: **Stability booklet (PDF)**, **Criteria**, **Booklet: damage cases**, **Booklet file name**
and **Write the files**. A tank
level comes from the Illinois search on the tank volume, as in Python. The FSM of a tank is ρ·i
of its free surface at that level.

- **Windage item** (Loading item): **Name** (for example Wheelhouse, Mast, Sail), **Lateral area above the
  water** (m², the side area seen from abeam), **Centre of the area above the baseline** (m).
  Run it once for each deckhouse, mast, sail or deck cargo. A name that is there changes that
  item; **Remove it** takes it out.
- **Weather criterion settings**: **Add the hull's profile from the design**: on by default;
  off: give all the windage as items, and Z is then measured to half the mean draught.
  **Find the deck edge from the design**: on by default; it gives the deck edge immersion
  angle for the θ0 limit (80 % of it, or 16°). **Bilge keel and bar keel area** (m²),
  **Sharp bilges** (k = 0.7), **Roll period** (s; 0: the formula of 2.3.4). This entry keeps
  the windage items.
- The plugin finds the other 2.3 inputs itself: B, d, Lwl and Cb from the hull at the
  equilibrium draft, KG and GM from the loading, and φf from the downflooding points.

In **Stability**, a **Loading condition** name gives Δ, LCG, TCG, KG and FSM from the data. The
typed numbers are then not used.

### Damage fields (v0.5.0)

SolidCraft allows 32 entries in a plugin. So the damage cases are a field of the compartments
(`loading-item`), and the floodable length is an analysis of `damage-stability`.

- **Compartment** (Loading item): **Name**, **Body** (or a box: **Box x from** to **Box z to**, m),
  **Permeability μ** (default 0.95), **Damage cases with this compartment**: names with `,`
  between. Blank: no change. `-`: in no case. A case with no compartments left is removed.
- **Damaged stability**, analysis **Damage case**: **Loading condition**, **Damage case** (the
  name of a case, or of one compartment), **Last heel** (default 60°) and **Heel step**, to the
  side of the list. The downflooding points of the loading data and of the form are the
  openings.
- **Damaged stability**, analysis **Floodable length curve**: a **Loading condition** (or
  displacement, LCG and KG), **Permeability μ**, **Compartment centres** (m from AP, with `,`
  between; blank: 9 equal steps along the margin line) and **Margin line below the deck edge**
  (default 76 mm). The margin line uses the deck edge at 11 stations. Each centre needs about 7
  to 10 equilibrium solutions. On the 100 ft hull the Python run takes about 6 min for each
  centre; the plugin makes the same host calls.

### Lightship and KG estimate

See [docs/lightship.md](../docs/lightship.md) for the method, the limits and an example.

`lightship-estimate` fields: **Hull bodies**, **Plating density** (steel 7.85, aluminium
2.66 t/m³), the thickness of the **shell**, **deck**, **transom**, **bulkheads**, **inner
decks** and **deckhouse** plating (mm), **Bulkheads** (m from AP, with spaces between),
**Inner decks** (m above the baseline), **Deckhouse bodies**, **Framing** (% of the plating
mass), **Margin** (% of the structure mass), **KG margin**, **DWL draft for the deadweight**,
**Find the floating position of the lightship**, and **Put the estimate in the loading data
as weight items**.

With the last box, the loading data gets one weight item for each part of the estimate. Their
names start with `Estimate: `. A new run replaces them. The loading data also gets the
condition `Lightship (estimate)` with all the lightship items. Use it in **Stability (GZ and
criteria)**.

The defaults (7 mm shell, 6 mm deck, 5 mm bulkheads, 40 % framing, 5 % margin) are usual values
for a small steel vessel. They are not data of your vessel: set them from your scantlings.

### CFD export

The plugin writes files only in one folder: the folder that you approve for it at Install (the
folder grant `exports`, read and write; `cfd` (step Read the results) reads the forces there). Install the package again after this change, and give the folder. If
the plugin has no folder, the entry stops with "permission denied: files.write:exports".

- **File name (no extension)**: default `hull`. The entry writes `hull.stl` and `hull.json`.
- **STL units**: metres (default) or millimetres.
- **Half hull**: the port half (y ≥ 0), closed on the centreplane.
- **Chord tolerance**: default 1 mm. SolidCraft gives a plugin at most 16384 triangles for one
  body. When the tolerance needs more, the plugin uses the smallest tolerance that is safe, and
  the note and the sidecar give it (100 ft hull: 3.1 mm for the full hull). For a finer mesh,
  use File > Export > STL in the app.
- **Ship coordinates**: on (default): x forward from AP, y to port, z up from the baseline.
  Off: the model's axes.
- **Draft for the sidecar data**: with a draft, the sidecar has LWL, BWL, ∇, Δ, the wetted
  surface, LCB and KB at that draft, upright and at even keel (EX-08). **LCG from AP**: blank
  gives LCB.
- **Also write an OpenFOAM case stub**: the folder `<name>-openfoam` with
  `constant/triSurface/<name>.stl` (metres, ship coordinates), `system/blockMeshDict` (a box
  domain from the hull size), a `system/snappyHexMeshDict` skeleton and a `README.txt` (EX-09).
  It is not a complete case.
- **Write the files**: off: the entry only makes the mesh and checks it.

The entry checks that the mesh is closed and that the normals point out. The sidecar
(`shipshape-cfd/1`) records this, with the triangle count, the box, the volume and the area.

STEP (EX-06): use File > Export > STEP in the app. SolidCraft 0.62 does not let a plugin call
`file.export_step` or `file.export_stl` with a path, so the plugin makes its STL from
`model.mesh`.

### Lines plan export

`export-lines` writes these files in the plugin's export folder (see CFD export):

- `<name>.dxf`: the lines plan in mm at 1:1 (EX-01). It has the profile with the buttocks, the
  half-breadth plan with the waterlines (port side) and the body plan (forward stations on the
  right, aft stations on the left). Each line family is on its own layer (EX-02): `STATIONS`,
  `WATERLINES`, `BUTTOCKS`, `DWL`, `GRID`, `PROFILE` (the centreplane outline), `DECK` (the
  deck edge in the half-breadth plan), `DIAGONALS` (in the body plan, and developed above the
  centreline of the half-breadth plan) and `TEXT` (station numbers, AP, FP, waterline and
  buttock labels).
- `<name>-stations/stNN.dxf`: one closed section for each station at 1:1, with both sides, for
  frame cutting and lofting (EX-03). x is the half-breadth (port +), y is the height.
- `<name>-offsets.csv`: the table of offsets in mm (EX-04): the half-breadth at each station
  and waterline, and the keel, buttock and sheer heights at each station. A blank cell: the
  line does not meet the section.

Fields: **Stations from AP to FP** (default 11: St 0 to St 10, in equal spaces), **Length
between perpendiculars** (blank: the bow end of the hull; AP is the frame origin), **Waterline
spacing** and **Buttock spacing** (0: a round step from the hull size), **DWL draft**,
**Diagonals** (heights in mm at the centreline; `auto`: one at the DWL; `none`), **Diagonal
angle** (default 45° down from the horizontal), **Chord
tolerance** (default 0.25 mm) and **Write the files**.

Method: the plugin cuts the hull at each station and meshes each part (`model.mesh`). A station
section is the outline of a cut face, so its points are on the station plane and on the hull
surface. Waterlines and buttocks are the cuts of the meshes with a plane. Between points, a
curve is a polyline: its largest error is the chord tolerance in the note. On the 100 ft hull
the chord is 0.54 mm, with 68 000 triangles in 53 host calls and about 6 s.

Not in the plan yet: the deck edge in the half-breadth plan, and diagonals.

### Tables export

Each analysis entry (`hydro-table`, `stab-gz`, `kn-table`, `resistance`, `loading-report`,
`tank-table`, `lightship-estimate`, `assembly` (weights), `baseline` (compare) and the later
analyses) keeps the tables of its last run in the design. A run with no note and no drawing
does not change the design, so it keeps no tables. `export-tables` writes them in the
plugin's export folder (see CFD export):

- `<name>-<entry>.json`: all tables of the entry, each with its name, columns and rows.
- `<name>-<entry>-<table>.csv`: one table, with a head line of column names.

The tables of a merged entry keep the name of the former entry, so the files stay the same:
`assembly-weights` (action Weights of `assembly`), `baseline-compare` (action Compare of `baseline`) and
`cfd-import` (step Read the results of `cfd`).

A table is a list of rows in the reply of the entry (for example the rows of `hydro-table`),
the lists of one length side by side (for example the heels), or a matrix (for example KN: a
row for each displacement and a column for each heel). The table `values` has the single
values of the reply. The values are in SI units, as in the reply (m, t, kN, kW, degrees), not
in the drawing units.

Fields: **Analyses** (names of entries, blank for all that have run), **Format** (CSV and
JSON, CSV only or JSON only), **File name start** (default `shipshape`) and **Write the files**.

### Drawings

Each entry has its own drawing: "Shipshape hydrostatics", "Shipshape stability",
"Shipshape KN" and "Shipshape loading", on one A3 sheet. A drawing box on the form adds that chart or table. A new run
replaces the drawing of the same name. The charts and tables are one drawing symbol in paper
mm, because a sheet sketch needs the app's Drawing workspace (docs/plugin-spike.md). A drawing
symbol takes at most 64 texts, so long tables show every n-th row; the reply has all rows.
A table uses the largest standard text height (2 mm to 3.5 mm) at which all its rows fit in
its part of the sheet. In "Shipshape hydrostatics", the side view is across the top of the
sheet, at the largest scale that fits.

The reply also has `frame` (the ship frame used) and `budget` (host calls, guest time, fuel).

### Drawing units

`drawing-units` sets the units of the drawing reports. The design keeps them, and each drawing
that a later run makes uses them. Run the drawing entries again to change drawings that exist.

| Field | Values | Used for |
| --- | --- | --- |
| **Lengths, heights and centres** | m (default), cm, ft | drafts, KB, BM, KM, LCB, LCF, GZ, KN, centres of gravity, soundings; areas (m², cm², ft²) and volumes (m³, cm³, ft³) |
| **Masses and displacement** | t (default), kg, LT (long ton, 1016.047 kg) | Δ, masses, FSM (mass × length), densities (mass/volume) |
| **Offsets and plate thickness** | mm (default), cm, m, in, ft | the table of offsets, the waterline and buttock names of the lines plan, plate thicknesses |
| **Forces and powers** | auto (default: kN and kW, N and W for a small craft), kN and kW, N and W | resistance, propulsion, planing and CFD: tables, charts and notes |

Use cm and "N and W" for a small craft (USV, ROV or a model). With cm, densities stay per m³
(for example 1025 kg/m³), TPC is mass per cm, and MCT is mass·cm per cm of trim (kg·cm/cm: 100
times the value in kg·m/cm).

With ft, the drawings show TPI (mass per inch) in place of TPC (mass per cm), and MCT per inch
(mass·ft/in) in place of MCT per cm. The calculations, the reply and the notes stay in SI.
`loading-data` with "replace" keeps the units.

### Drawing sheets (phase 4)

See [docs/phase4.md](../docs/phase4.md) for the method and the limits.

`lines-drawing` fields: **Hull bodies**, **Sheet** (A3, A2 or A1; default A2), **Stations
from AP to FP**, **Length between perpendiculars**, **Waterline spacing**, **Buttock
spacing**, **DWL draft** and **Table of offsets on a second sheet**. The fields for the
curves are the same as in `export-lines`. The scale is the largest scale that fits
the sheet (ISO 5455 scales and intermediate scales such as 1:75 and 1:150). The plan is in the
middle of the sheet.

`arrangement-drawing` fields: **Hull bodies**, **Sheet**, **Sections** (m from AP, with spaces
between; blank gives one section at the middle; `none` gives no sections; 4 at most), **DWL
draft**, **Lpp for the FP mark**, **Show hidden lines**, **Names of the tanks and the
weight items** and **Sub-assemblies**. The drawing shows all the bodies of the design, not only the hull bodies. A
tank that is a box in the hull shows as a dashed rectangle in the profile and the plan, but
not in the sections.

`tank-table` fields: **Hull bodies**, **Tank name** (blank: all tanks), **Steps from empty to
full** (1 to 50; default 10), **Show the results in a note** and **Drawing: tank tables**.
The sounding is the height above the lowest point of the tank, with the ship upright.

A note holds 4000 characters. A longer result does not fail the run: the note shows the lines
that fit and says how many lines are not shown.

### Differences from the Python code

- No R-03 retries: in SolidCraft 0.62 a failed command fails the whole run
  (docs/plugin-spike.md rule 8). The plugin always cuts the hull at midship first. On the
  100 ft hull this takes all the waterplane cuts that the kernel refuses on the whole hull.
- One midship station for all drafts (see above).
- `stab-gz`, `kn-table` and `damage-stability` cut the whole hull with the inclined waterplane.
  (Until Shipshape 0.8.0, the package for SolidCraft 0.62 cut the hull in two at the reference
  station first.)
- The deck edge points come from a cut at each of 11 stations, with no retries. On the 100 ft
  hull all the cuts work.

## Build, test and install

```bash
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-tools
plugin/package.sh                      # makes plugin/dist/shipshape.zip
plugin/package.sh 0.64.0               # makes plugin/dist/shipshape-solidcraft-0.64.zip
source .venv/bin/activate
solidcraft plugin check plugin/shipshape
solidcraft plugin test plugin/shipshape
python -m pytest -q tests/test_plugin.py tests/test_plugin_loading.py tests/test_plugin_export.py tests/test_plugin_hull.py tests/test_plugin_drawings.py tests/test_plugin_lightship.py
```

Install `plugin/dist/shipshape.zip` as the README describes for the spike (step 4), with the
id `shipshape`. The plugin asks for one folder with write access (`exports`), for the files of
CFD export: give the folder at Install. From the command line, approve it in `plugin.install`:
`"approve": {"folders": [{"name": "exports", "path": "/abs/folder", "read": true, "write": true}]}`. CI also attaches a zip for each supported SolidCraft version to each run (the
`shipshape-plugin-solidcraft-<major.minor>` artifacts).

## Releases

The workflow `.github/workflows/release.yml` builds one package for each SolidCraft version in
`plugin/hosts.json`. For each, it runs the plugin's test cases and `solidcraft plugin check` on
that SolidCraft version. It makes a GitHub release with two files for each version:
`shipshape-plugin-<version>-solidcraft-<major.minor>.zip` (the file for Install) and its SHA-256
sum. From 0.6.0, the release also has `shipshape-<version>.zip` and its sum: the package of the
newest version in `hosts.json`, with the name that the SolidCraft Workshop and SolidCraft's update
check take ([docs/workshop.md](../docs/workshop.md)). Releases before 0.4.1 have one file,
`shipshape-plugin-<version>.zip`. The supported
versions and the weekly steps are in [docs/solidcraft-versions.md](../docs/solidcraft-versions.md).

To make a release:

1. Set `version` in `plugin/shipshape/plugin.json`, `pyproject.toml`,
   `src/shipshape/__init__.py` and `plugin/shipshape-src/Cargo.toml` (`tests/test_hosts.py`
   checks that they agree). Then run `python3 plugin/workshop.py apply`, which sets the same
   version in `solidcraft-workshop.json` (`tests/test_workshop.py` checks it). Merge that change.
2. Push the tag `v<version>` on that commit, for example `git tag v0.1.0 && git push origin v0.1.0`.
   Or, on GitHub, open Actions, select the `release` workflow, click Run workflow and give the
   tag: the workflow then makes the tag.

The workflow stops if the tag does not agree with the version in `plugin.json`. A run with no
tag only builds: each package is the workflow artifact
`shipshape-plugin-<version>-solidcraft-<major.minor>`. A second
run for the same tag replaces the files of the release.
