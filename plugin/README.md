# The Shipshape plugin (phase 3)

The SolidCraft plugin with the id `shipshape`. Its solvers are ports of the Python prototype in
`src/shipshape`, and they call the same SolidCraft commands. The tests in
`tests/test_plugin.py`, `tests/test_plugin_loading.py` and `tests/test_plugin_export.py` compare its results with the Python results.

| Path | What it is |
| --- | --- |
| `shipshape/` | The package folder: `plugin.json`, the icons and the test cases. `build.sh` writes `shipshape.wasm` here. |
| `shipshape-src/` | The Rust crate that builds the component |
| `shipshape-src/wit/deps/` | The WIT files from SolidCraft's source at tag `v0.62.0`, unchanged (as in `spike/`) |
| `build.sh`, `package.sh` | Build the component; make `dist/shipshape.zip` for Install |

## Entries

| Entry | What it does |
| --- | --- |
| `hydro-table` (Hydrostatics) | The upright hydrostatic table at drafts in equal steps: the same keys as `shipshape.hydrostatics.Row` (∇, Δ, LCB, TCB, KB, Awp, LCF, TCF, IT, IL, BMt, BMl, KMt, KMl, TPC, MCT, WSA, LWL, BWL, Am, Cb, Cp, Cm, Cwp). A long job. |
| `stab-gz` (Stability (GZ and criteria)) | For one loading: the free-floating equilibrium with GMt, the GZ curve with free trim, the heel at which each downflooding point goes under, and the IMO 2008 IS Code, Part A, 2.2 checks, and the 2.3 weather criterion if you select it. A long job. |
| `weight-item` (Weight item) | Adds, changes or removes one weight item: a mass and its centre, or a body whose material gives them. |
| `tank` (Tank) | Adds, changes or removes one tank: a closed body, or the hull's inside cut by a box. |
| `condition` (Loading condition) | Adds, changes or removes one loading condition: the items on board and the tank fills. |
| `loading-data` (Loading data) | Shows all the loading data in a note. It can also add or replace the data from JSON, and set the downflooding points. |
| `windage-item` (Windage item) | Adds, changes or removes one windage item of the weather criterion: a deckhouse, mast, sail or deck cargo. |
| `weather-inputs` (Weather criterion settings) | Sets the other inputs of the IS Code 2.3 weather criterion in the loading data. |
| `loading-report` (Loading conditions report) | Δ, LCG, TCG, KG and FSM of each loading condition, in a note and a drawing. A long job. |
| `export-cfd` (CFD export (STL)) | Writes the hull as a closed binary STL, with a sidecar JSON and, if you select it, an OpenFOAM case stub. A long job. |
| `export-lines` (Lines plan export (DXF, offsets)) | Writes the lines plan as DXF with layers, one DXF for each station at 1:1, and the table of offsets as CSV. A long job. |
| `kn-table` (KN cross curves) | KN at displacements in equal steps and at each heel. G is on the baseline at the upright LCB. A long job. |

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
- **Last heel**, **Heel step** (°): default 0° to 80° in 5° steps. The criteria need 40° or more.
- **Free trim**: on by default, as in the Python code.
- **Criteria**: IS Code 2.2, IS Code 2.2 and 2.3 (weather), or none. 2.3 needs the GZ curve to
  50°. It takes its inputs from the loading data (see **Windage item** and **Weather criterion settings**). With TCG = 0
  the wind to port is the mirror of the wind to starboard; else the plugin also finds the GZ
  curve to port, so the run takes about twice as long. The worse side counts.
- **Downflooding points**: one line of text, `name x y z` for each point, with `;` between
  points. x is from AP, y to port, z above the baseline, all in m. For example:
  `Vent 20 -2 3; Hatch 12 1.5 2.8`. The smallest heel at which one goes under is φf for the
  criteria. (The app's form cannot show a list of objects, so this field is text.)
- **Drawing: GZ curve**: GZ against heel, with the GM line (its slope at 0°, to 1 rad), φf and
  the angle of the largest GZ. **Drawing: GZ table**, **Drawing: criteria table**.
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

- **Weight item**: **Name**, **Group** (lightship or deadweight), **Body** (optional), **Mass**
  (t), **LCG from AP**, **TCG** (+ to port), **VCG above the baseline** (m). Without a body, give all four numbers.
  With a body, a typed mass replaces the mass from its material.
- **Tank**: **Name**, **Tank body** or a box (**Box x from/to**, **y from/to**, **z from/to**,
  in m of the ship frame; leave out an axis for no cut), **Content density** (t/m³).
- **Loading condition**: **Name**, **Items on board** (names with `,` between), **Tank fills**: a tank
  name and a fill in % or m³, with `;` between. For example: `FO 1P 98; FW 0.25 m3`.
- **Remove it**: takes the entry of that name out. The data must still be correct: remove a
  condition before the items it names.
- **Loading data**: **Loading data (JSON)** (blank: only show the data), **Mode** (add, or replace all),
  **Downflooding points** (the same text as in Stability).

`loading-report` takes the hull and frame fields, and **Loading condition** (blank: all). A tank
level comes from the Illinois search on the tank volume, as in Python. The FSM of a tank is ρ·i
of its free surface at that level.

- **Windage item**: **Name** (for example Wheelhouse, Mast, Sail), **Lateral area above the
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

### CFD export

The plugin writes files only in one folder: the folder that you approve for it at Install (the
folder grant `exports`). Install the package again after this change, and give the folder. If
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
  `WATERLINES`, `BUTTOCKS`, `DWL`, `GRID`, `PROFILE` (the centreplane outline) and `TEXT`
  (station numbers, AP, FP, waterline and buttock labels).
- `<name>-stations/stNN.dxf`: one closed section for each station at 1:1, with both sides, for
  frame cutting and lofting (EX-03). x is the half-breadth (port +), y is the height.
- `<name>-offsets.csv`: the table of offsets in mm (EX-04): the half-breadth at each station
  and waterline, and the keel, buttock and sheer heights at each station. A blank cell: the
  line does not meet the section.

Fields: **Stations from AP to FP** (default 11: St 0 to St 10, in equal spaces), **Length
between perpendiculars** (blank: the bow end of the hull; AP is the frame origin), **Waterline
spacing** and **Buttock spacing** (0: a round step from the hull size), **DWL draft**, **Chord
tolerance** (default 0.25 mm) and **Write the files**.

Method: the plugin cuts the hull at each station and meshes each part (`model.mesh`). A station
section is the outline of a cut face, so its points are on the station plane and on the hull
surface. Waterlines and buttocks are the cuts of the meshes with a plane. Between points, a
curve is a polyline: its largest error is the chord tolerance in the note. On the 100 ft hull
the chord is 0.54 mm, with 68 000 triangles in 53 host calls and about 6 s.

Not in the plan yet: the deck edge in the half-breadth plan, and diagonals.

### Drawings

Each entry has its own drawing: "Shipshape hydrostatics", "Shipshape stability",
"Shipshape KN" and "Shipshape loading", on one A3 sheet. A drawing box on the form adds that chart or table. A new run
replaces the drawing of the same name. The charts and tables are one drawing symbol in paper
mm, because a sheet sketch needs the app's Drawing workspace (docs/plugin-spike.md). A drawing
symbol takes at most 64 texts, so long tables show every n-th row; the reply has all rows.

The reply also has `frame` (the ship frame used) and `budget` (host calls, guest time, fuel).

### Differences from the Python code

- No R-03 retries: in SolidCraft 0.62 a failed command fails the whole run
  (docs/plugin-spike.md rule 8). The plugin always cuts the hull at midship first. On the
  100 ft hull this takes all the waterplane cuts that the kernel refuses on the whole hull.
- One midship station for all drafts (see above).
- `stab-gz` and `kn-table` cut the hull in two at the reference station first, then cut each
  half with the inclined waterplane.
- The deck edge points come from a cut at each of 11 stations, with no retries. On the 100 ft
  hull all the cuts work.

## Build, test and install

```bash
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-tools
plugin/package.sh                      # makes plugin/dist/shipshape.zip
source .venv/bin/activate
solidcraft plugin check plugin/shipshape
solidcraft plugin test plugin/shipshape
python -m pytest -q tests/test_plugin.py tests/test_plugin_loading.py tests/test_plugin_export.py
```

Install `plugin/dist/shipshape.zip` as the README describes for the spike (step 4), with the
id `shipshape`. The plugin asks for one folder with write access (`exports`), for the files of
CFD export: give the folder at Install. From the command line, approve it in `plugin.install`:
`"approve": {"folders": [{"name": "exports", "path": "/abs/folder", "read": false, "write": true}]}`. CI also attaches the zip to each run (the `shipshape-plugin` artifact).
