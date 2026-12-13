# Phase 3: the Rust plugin

Phase 3 ports the Python solvers to a SolidCraft plugin (id `shipshape`, in `plugin/`). The work
is in steps, one pull request each. Each step adds entries and tests that compare the plugin
with the Python code on the validation bodies.

| Step | Entries (spec plugin architecture) | Status |
| --- | --- | --- |
| 1 | `hydro-table`: upright hydrostatics (HS-01 to HS-03, HS-07) | Done 13 Dec 2026 |
| 2 | `stab.gz`: equilibrium (HS-05), GZ, KN, criteria | Next |
| 3 | `weights.edit`: items, tanks and loading conditions, kept in the design | |
| 4 | `export.lines`, `export.cfd`, and the results drawing | |
| 5 | `hull.setup`, `hull.loft`; Gate 3 | |

Gate 3: CI is green, and a design file opens without the plugin.

## Step 1 results

The plugin's `hydro-table` and `shipshape.hydrostatics.upright` agree to 1 part in a million
(all 25 columns) on the box barge (V-01), the Wigley hull (V-02) and the 100 ft hull, when they
use the same midship station. The plugin finds the frame of the 100 ft hull (forward +Y) by
itself. On the 100 ft hull, 3 drafts use fewer than 60 host calls.

Rules from the spike (docs/plugin-spike.md) that the plugin follows:

- Analysis entries are `edit` entries that go back to a checkpoint, and long jobs.
- No retries after a failed command: the plugin cuts the hull at midship first.
- The results go in a note on the design, because the app does not show the reply.
- Drawings use a drawing symbol, not a sheet sketch.
