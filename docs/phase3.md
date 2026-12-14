# Phase 3: the Rust plugin

Phase 3 ports the Python solvers to a SolidCraft plugin (id `shipshape`, in `plugin/`). The work
is in steps, one pull request each. Each step adds entries and tests that compare the plugin
with the Python code on the validation bodies.

| Step | Entries (spec plugin architecture) | Status |
| --- | --- | --- |
| 1 | `hydro-table`: upright hydrostatics (HS-01 to HS-03, HS-07) | Done 13 Dec 2026 |
| 2 | `stab-gz`, `kn-table`: equilibrium (HS-05), GZ (ST-01), KN (ST-02), downflooding (ST-03), IS Code 2.2 (ST-04) | Done 13 Dec 2026 |
| 3 | `weights.edit`: items, tanks and loading conditions, kept in the design (entries `weight-item`, `tank`, `condition`, `loading-data`, `loading-report`) | 3a done (PR 15); 3b: weather criterion (IS Code 2.3) |
| 4 | `export.lines`, `export.cfd` (the results drawing is done) | Done 13 Dec 2026: `export-cfd` (4a), `export-lines` (4b) |
| 5 | `hull.setup`, `hull.loft`; Gate 3 | Done 13 Dec 2026: `hull-setup`, `hull-loft`; Gate 3 passes |

Gate 3: CI is green, and a design file opens without the plugin.

## Step 1 results

The plugin's `hydro-table` and `shipshape.hydrostatics.upright` agree to 1 part in a million
(all 25 columns) on the box barge (V-01), the Wigley hull (V-02) and the 100 ft hull, when they
use the same midship station. The plugin finds the frame of the 100 ft hull (forward +Y) by
itself. On the 100 ft hull, 3 drafts use fewer than 60 host calls.

## Step 2 results

`stab-gz` and `kn-table` port `shipshape.stability` (the Newton and Broyden solver, the
Illinois draft search, the downflooding angles) and the IS Code 2.2 set of `shipshape.criteria`.

- Box barge: the equilibrium agrees with the closed form (V-03) and with Python to 1e-6 m. The
  GZ curve, the point heights, the flooding angles and the six IS Code 2.2 checks agree with
  Python to 1e-6. KN agrees with Python and with the wall-sided formula.
- 100 ft hull at 113.42 t, KG 1.6 m: GZ and trim to 80° agree with Python to 1e-5 m, and GMt
  too. The run uses 515 host calls and takes about 140 s in the headless app (17 heels).

Not in step 2:

- The weather criterion (IS Code 2.3). Step 3b added it.
- Loading conditions from weight items and tanks. Step 3a added them.

## Step 3a results

The spec's `weights.edit` is five entries, because the app's form cannot show a list of
objects. The loading data is the same JSON as `shipshape.loading` reads from a file. The plugin
keeps it in the design (SolidCraft plugin storage, `storage@0.1`), so it goes with the file.

- `weight-item`, `tank`, `condition`: add, change or remove one entry by name.
- `loading-data`: paste or replace all the data (JSON), and set the downflooding points.
- `loading-report`: Δ, LCG, TCG, KG, FSM and KG fluid of each condition, with a note and a
  drawing ("Shipshape loading").
- `stab-gz` has a new field, **Loading condition**. With a name, the condition gives Δ, G and
  FSM, and the downflooding points of the data are added to the form's points.

Results on the box barge with a 4 × 2 × 1.5 m tank body and a box tank cut from the hull:
Δ, LCG, TCG, KG, FSM and KG fluid of each condition agree with `Loading.evaluate` to 1e-6. The
box tank at 40 % has the closed-form FSM (ρ·l·b³/12). `stab-gz` from a condition agrees with
`condition_stability` (equilibrium, GZ, flooding angle) to 1e-6. Tests:
`tests/test_plugin_loading.py`.

Not in 3a: the weather criterion (IS Code 2.3). It comes next, as step 3b. The data already
keeps the `weather` inputs, as in Python.

## Step 3b results

`stab-gz` has the criteria set `is2008-general` (IS Code 2.2 and 2.3), as in Python. The ports:

- `weather.rs`: the 2.3.4 tables, θ1, lw1 and lw2, θ0, θe, θc, θ2 and the areas a and b
  (`shipshape.weather`).
- The hull's windage profile above and below the waterline, from `inspect.classify_points` on
  the centreplane (`weather.windage`).
- The deck edge points at 11 stations (`stability.deck_edge`). The θ0 limit is 16° or 80 % of
  the deck edge immersion angle.
- The wind to each side: with TCG = 0, mirrored points; else a second GZ curve to port.

Two new entries write the `weather` inputs to the loading data. **Windage item**
(`windage-item`) adds, changes or removes one windage item (name, area, centre height).
**Weather criterion settings** (`weather-inputs`) sets the hull's profile on or off, the deck
edge on or off, bilge keel area, sharp bilges and the roll period. (First the windage items
were one text field. Logan found it unclear in the app, because the form does not show a
field's description. So they became their own entry, 13 Dec 2026.) The criteria need the GZ curve to 50°.

Results: on the box barge (TCG 0 and TCG ≠ 0) the 2.3 results of both sides and all checks
agree with `condition_stability` to 1e-5. On the 100 ft hull at 113.42 t with a 12 m² house,
they agree to 1e-6. That run uses 458 host calls and takes about 140 s headless (Python: 94 s).

The 2.3.4 tables are the same as in Python. Logan has still to check them against a copy of
the IS Code (docs/is-code-check.md).

## Step 4a results

`export-cfd` writes the hull for CFD (EX-07 to EX-09). Findings on SolidCraft 0.62:

- A plugin writes files with the `files` interface, in a folder that the user approves at
  Install (manifest `runtime.permissions.files`, grant `exports`). The entry must be an `edit`
  entry. A write with no approved folder stops the run.
- `file.export_stl` and `file.export_step` with a path fail from a plugin ("outside the folders
  this agent may use (none)"), also with the `file` command group approved. So the plugin makes
  the STL from `model.mesh`. STEP stays with File > Export in the app (EX-06).
- `model.mesh` gives at most 16384 triangles for one body, and a refused call stops the run. The
  plugin starts coarse and makes the chord tolerance smaller in steps that it predicts to be
  safe (at most 3 calls for one body).

Results: the box barge and the Wigley half hull give closed meshes with outward normals and the
correct volume. The 100 ft hull gives 10266 triangles at a chord of 3.1 mm (asked: 1 mm), closed,
with the volume within 0.05 %, in 9 host calls. The sidecar data at a draft agrees with
`upright`. Tests: `tests/test_plugin_export.py` (they install the package in a scratch data
folder, with a scratch export folder).

CI now also runs `tests/test_plugin_loading.py` and `tests/test_plugin_export.py` in the plugin
job. Before, the loading tests did not run in CI, because only the plugin job builds the
component.

## Step 4b results

`export-lines` writes the lines plan DXF with layers, one DXF for each station at 1:1 and the
table of offsets as CSV (EX-01 to EX-04). The plugin writes the DXF itself (R12, ASCII), so it
does not need `file.export_view_dxf` and its post-processor (Q-04).

- The Wigley hull: the half-breadths of the table and the DWL curve of the DXF agree with the
  closed form within 2 chord tolerances.
- The 100 ft hull: the half-breadths agree with `offsets.offsets` (`inspect.classify_points`)
  within 2 chord tolerances (chord 0.54 mm).
- The manifest now asks for 20 000 000 000 fuel and 128 MiB of memory: the 100 ft hull uses
  1.6e9 fuel to read 68 000 triangles. Both are below the app's default ceilings.

EX-10 (analysis tables as CSV and JSON files) is not done: the analysis entries put their tables
in notes and drawings. EX-05 (arrangement views) is for the drawings phase.

## Step 5 results

`hull-setup` is a port of `shipshape.hullform` (HF-01 to HF-06, HF-11). It makes the same
parameters, planes and construction boxes as the Python code, in both test frames. New in the
plugin:

- HF-07: starting sections (round bilge, single chine, double chine) in the sketches
  `Sec_<station>`.
- HF-12: a second run changes the plane list in one undo step. A station is the same station
  when its offset expression is the same, so the designer's sections stay in their places when
  the number of spaces changes.
- HF-09: `hull-loft` (`solid.loft` through the `Sec_` sketches, `solid.mirror` with join for a
  half hull). The Python code has no loft.
- HF-10: the sectional area curve and the design waterline from station cuts, and a warning
  for a hull below the baseline.

Results: the setup of 11 stations with starting sections uses 163 host calls and 0.5 s. The loft
with its curves uses 66 host calls and 6 s. For a single-chine section the sectional area agrees
with the closed form to 1e-6. A loft of three drawn rectangles gives the box volume exactly.
Tests: `tests/test_plugin_hull.py`.

HF-08 (guide curves as loft rails) was added in 0.4.0: rail sketches `Rail_*` and the keel rail.
Without a rail, the starting hull with a keel rise goes 1 to 2 mm below the baseline between the
sections (R-06), and the loft note gives the warning. With the keel rail, it goes less than
0.2 mm below.

One correction in this step: `loading-data` with "replace" now keeps the hull setup data.

## Gate 3

Gate 3 passes (13 Dec 2026): CI is green, and a design file opens without the plugin.

The test `test_gate3_design_opens_without_the_plugin` makes a design with the plugin only: the
parameters, the planes, the sketches, a lofted hull, loading data, three notes and a hydrostatics
drawing. A SolidCraft that has no plugin installed then opens the file:

- no feature has an error, and the hull has the same volume;
- the notes and the drawing are there, and the plugin's data is still in the file
  (`plugins/shipshape/data.json`);
- a change of `ss_LBP` from 29 m to 35 m moves the stations, and the loft follows (HF-02).

The reason is the design rule of phase 3 (spec Q-02): the plugin makes only normal SolidCraft
features, and its own data is JSON in the file. Nothing in the design needs the plugin to
rebuild.

## Results drawings (before step 3)

Logan asked for the GZ curve as a chart, and for a check box for each chart (13 Dec 2026). So
the results drawing moved before step 3. Each entry has drawing check boxes: Hydrostatics (side
view with waterlines and DWL, hydrostatic curves, table), Stability (GZ curve, GZ table,
criteria table) and KN (KN chart, table). The Stability form's downflooding points are now one
text field, because the app's form cannot show a list of objects.

Rules from the spike (docs/plugin-spike.md) that the plugin follows:

- Analysis entries are `edit` entries that go back to a checkpoint, and long jobs.
- No retries after a failed command: the plugin cuts the hull at midship first.
- The results go in a note on the design, because the app does not show the reply.
- Drawings use a drawing symbol, not a sheet sketch.
