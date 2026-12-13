# Phase 3: the Rust plugin

Phase 3 ports the Python solvers to a SolidCraft plugin (id `shipshape`, in `plugin/`). The work
is in steps, one pull request each. Each step adds entries and tests that compare the plugin
with the Python code on the validation bodies.

| Step | Entries (spec plugin architecture) | Status |
| --- | --- | --- |
| 1 | `hydro-table`: upright hydrostatics (HS-01 to HS-03, HS-07) | Done 13 Dec 2026 |
| 2 | `stab-gz`, `kn-table`: equilibrium (HS-05), GZ (ST-01), KN (ST-02), downflooding (ST-03), IS Code 2.2 (ST-04) | Done 13 Dec 2026 |
| 3 | `weights.edit`: items, tanks and loading conditions, kept in the design | Next |
| 4 | `export.lines`, `export.cfd` (the results drawing is done) | |
| 5 | `hull.setup`, `hull.loft`; Gate 3 | |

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

- The weather criterion (IS Code 2.3). It needs the windage of the design and the deck edge
  points. It can come with step 3, where the loading conditions are kept.
- Loading conditions from weight items and tanks. For now, give Δ, LCG, TCG, KG and the free
  surface moment. Step 3 adds them.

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
