# Plugin spike: Q-01, Q-02, Q-03 and Q-06

As of 12 Dec 2026. SolidCraft 0.62.0, headless `solidcraft-cli` on Linux x86_64. The WIT files
are `craft:plugin@0.2.0` and `craft:host@0.1.0` from SolidCraft's public source at tag `v0.62.0`
(`crates/craft-plugin/wit/plugin.wit` and `crates/craft-plugin/wit-host/plugin.wit`).

The spike is a Rust command plugin in [`spike/`](../spike/README.md). Its `edit` entries cut a
hull body at waterplanes, measure the submerged piece and the waterplane (the same method as
`shipshape.hydrostatics.upright`), and go back to a checkpoint at the end of the run.

## Answers

| Item | Answer | Evidence |
| --- | --- | --- |
| Q-01 | **Yes.** An `edit` entry calls `edit.checkpoint` at the start and `edit.restore_checkpoint` at the end. After the run, the bodies and the `document.revision` token are the same as before, and the run adds no undo step: Undo then undoes the step before the run. A run that ends with an error also leaves the design unchanged. | `tests/test_plugin_spike.py`, cases in `spike/shipshape-spike/tests` |
| Q-02 | **No host-recorded plugin features in 0.62.** A plugin run makes ordinary geometry; SolidCraft does not keep it as a feature that runs again when the design changes. `evaluate@0.2` is for importers only. The 0.62 tools for plugin-owned operations are: `storage@0.1` (the plugin's own records in the design), `forms@0.1` with `plugin.edit` (the app opens the entry's form with stored values; headless gets `interactive_required`), `design@0.1` (a revision token and `design.changed` listeners) and `expected_design` (refuse an edit on a changed design). | `test_form_is_app_only`; `docs/plugins.md` of 0.62.0 |
| Q-03 | **Yes.** Native CAD time is outside the guest deadline. 60 splits used 6 ms of the 5000 ms guest deadline in 7.7 s of wall time. The limit that applies is the number of host calls: 256 per run by default, and 256 is also the default ceiling. 100 splits stopped with `exhausted` (now `splits` is a job, so 30 waterplanes show this). A `job: true` entry has at least 1,048,576 host calls and a 10-minute guest deadline. | Timing below; `waterplane-30-over-host-calls.json` |
| Q-06 | **Tables yes, charts no** (from the 0.62 source and guide, not seen in the app). Panels draw groups, tabs, splits, forms, buttons, toolbars, lists, tables, text, progress and empty states. The WIT has a `chart` widget (line, bar, scatter) and series colour roles, but the 0.62 host draws a placeholder for charts and trees. The preview v2 controls have no chart. | `crates/craft-plugin/wit/plugin.wit`, `docs/plugins.md` (Docked panels) |

## Timing (Q-03)

The 3 m Wigley hull of Gate 1 (L = 30 m). Each case runs in a fresh headless session. The plugin
entry requests 256 host calls and a 5000 ms deadline. `spike/timing.py` makes this table.

| Case | Host calls (used of limit) | Guest ms (used of deadline) | Wall time (s) |
| --- | --- | --- | --- |
| Plugin `splits`, 60 splits | 185 of 256 | 6 of 5000 | 7.66 |
| Plugin `waterplane`, 30 drafts | 185 of 256 | 9 of 5000 | 12.70 |
| Plugin `waterplane`, 30 drafts (same run again) | 185 of 256 | 5 of 5000 | 0.38 |
| Plugin `waterplane-job`, 30 drafts | 185 of 1048576 | 8 of 600000 | 12.55 |
| Python `upright`, 30 drafts (with the midship cut) | 304 (no limit) | none | 18.10 |

- The plugin's results agree with the closed forms of the Wigley hull to 1.3e-10 (volume, BMt and
  BMl), the same as the Python prototype.
- SolidCraft keeps the results of its CAD operations. The same run again in one session takes
  0.38 s, not 12.70 s. Time only first runs.
- Fuel: about 0.7 million per draft (34 million for 50 drafts), almost all of it to read JSON
  replies. The spec's "10 million fuel" is enough for about 14 drafts only.

## Rules for phase 3 (the Rust plugin)

1. An analysis entry is an `edit` entry that goes back to its checkpoint at the end. A `read`
   entry cannot split: SolidCraft refuses edit commands in it.
2. The full upright table uses about 10 host calls per draft (304 for 30 drafts). Declare analysis
   entries `"job": true`, or the user must raise **Max plugin host calls**.
3. Request fuel in `runtime.limits`: about 1 million per draft, with a margin.
4. A failed run changes nothing, so the plugin can stop on the first error with no cleanup.
5. `plugin.run` with `path` and the `approval` from `plugin.inspect` runs a package folder with no
   install. `solidcraft-cli plugin test` runs JSON cases against the real host. CI can use both.
6. For curves of form (Q-06) in 0.62: show the values in a panel table, write an image file to a
   granted folder, or wait for a SolidCraft release that draws the chart widget.
7. Do not use the `model.faces` centroid: it is not exact (up to 12 mm on the 100 ft hull). Take
   the waterplane centroid from the prism's centre of mass (`component.properties`). The spike
   does this since 12 Dec 2026; before, it gave a BMl 0.05 % low when the waterplane had two faces.
8. In 0.62, a failed host command fails the whole run, also when the plugin gets the
   `command-failed` error and goes on (checked 12 Dec 2026 with a split of a body that does not
   exist, and then a correct run). So the plugin cannot retry a refused cut (R-03) after the
   fact, as the Python prototype does. Use a cut that the kernel takes first time. On the 100 ft
   hull, 4 of the 60 `splits` drafts (all below 0.3 m) fail on the whole hull. With the hull cut in
   two at midship first (a vertical plane across the length), all 60 pass in 246 host calls, and
   only 1 cut on a 5 mm grid from 0 to 0.4 m (82.5 mm) fails. The spike now does this. Cutting
   on the centreplane or in quarters first, or a box `intersect` in place of the split, fail more.
   Report the host behaviour to SolidCraft: the WIT says that `commands.run` returns the error.
9. On the 100 ft hull a draft takes 2.6 s in the plugin and 4 s to 5 s with the midship cut.
   A 30-draft table takes one to two minutes, so it must be a job that reports progress.
10. The app does not show the reply of an entry (checked 12 Dec 2026: "Many splits" ran with no
   error and showed nothing). Show results in the design: the spike writes a note (`note.add`,
   or `note.update` on its own earlier note) and one log line. The log takes 1024 bytes at most.
   Phase 3 can use a panel for tables (rule 6).
11. A plugin can make a drawing (checked 13 Dec 2026): `drawing.create`, `drawing.view.base` with
   `{direction, up}`, then `drawing.symbol.define` and `drawing.symbol.place` for all other lines
   and texts (up to 1000 pieces and 64 texts, one call). Do not use a sheet sketch
   (`drawing.sketch.create`): headless it works, but in the app it needs the Drawing workspace,
   and the run fails in the Model workspace. `drawing.center_line.add` takes only points on the
   model. There are no free tables (`drawing.table.add` makes parts lists and revision tables
   only): use a text for each column. Model commands still work while the drawing is open.
12. Find the length axis from the hull. Up to 12 Dec 2026 the spike took x as the length, so on
   the 100 ft hull (length along y) BMt and BMl changed places. Now the longer side of the
   bounding box is the length, and the case `waterplane-barge-y` checks a barge along y
   (BMt = B²/12T, BMl = L²/12T). The Python code uses `AxisMap` and did not have this error.

## Not tested

- The dialog, the panels and the drawing of a selection field need the app. Headless runs test
  only the manifest (`plugin check`) and the entries.
- The results note: headless tests read it with `note.list`, but `snapshot` does not draw notes.
  Where the app draws it, and how it shows a 60-line table, needs the app.
- The spike on the 100 ft hull is timed in [hull-100ft.md](hull-100ft.md), not by `spike/timing.py`.
