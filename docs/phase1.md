# Phase 1 (Python prototype): status and findings

As of 12 Dec 2026. SolidCraft 0.62.0, headless `solidcraft-cli` on Linux x86_64.

Gate 1 passes: V-01 (box barge) and V-02 (Wigley hull) agree with the closed forms to better
than 1e-8 %. The pass limits are 0.1 % to 0.2 % and 1 mm. All eight open items have
answers. The 100 ft hull ([hull-100ft.md](hull-100ft.md)) answers Q-07 and found two faults, now
fixed: the kernel refuses waterplane cuts at low drafts, and the LCF was up to 12 mm off. The plugin spike
([plugin-spike.md](plugin-spike.md)) answers Q-01, Q-02, Q-03 and Q-06. The IS Code check
([is-code-check.md](is-code-check.md)) answers Q-08 and finds two changes for ST-04.

## Done in this phase

| Spec item | Result | Evidence |
| --- | --- | --- |
| HF-01 | `Principal` checks the dimensions and writes them as `ss_*` parameters | `tests/test_hullform.py` |
| HF-02, HF-04 | Stations use `ss_LBP * i / N`. A parameter change moves planes and boxes with no re-run | `test_setup_and_update` |
| HF-03 | N equal spaces, optional half stations (`St00_5`), or a custom list | `test_station_names` |
| HF-05 | Waterline (`WL00500`) and buttock (`BL01000`) planes, and `SS_DWL` from `ss_T` | `test_setup_and_update` |
| HF-06 | A box on each station: baseline, centreline, DWL line, sheer point; 0 degrees of freedom | `test_setup_and_update` |
| HF-11 | All features in the `Shipshape` timeline folder | `test_setup_and_update` |
| HS-01, HS-02, HS-03, HS-07 | Upright table: ∇, Δ, LCB, TCB, KB, Awp, LCF, TCF, IT, IL, BMt, BMl, KMt, KMl, TPC, MCT, wetted surface, Cb, Cp, Cm, Cwp | `tests/test_gate1.py` |
| HS-04 | Bonjean curves, including a transom face on a station | `test_bonjean_*` |
| V-01, V-02 | Pass | [gate1-report.md](gate1-report.md) |
| Performance | 30-draft table on the Wigley hull: 18.8 s (target < 60 s) | [gate1-report.md](gate1-report.md) |

### Deviations from the spec

- HF-06: the box width is the maximum half-beam at every station. The spec asks for a beam
  curve. A beam curve needs more input from the designer; it comes with HF-07.
- HF-11 and HF-12: a second `setup` is refused. `update` changes the dimensions. A re-run that
  changes N or the plane list comes with the plugin (one undo step).
- The waterplane second moments use an exact prism method, not the thin-slab approximation that
  the spec expected. See Q-05.

## Answers to the open items

| Item | Answer | Status |
| --- | --- | --- |
| Q-01 | Yes, in Python and in a plugin. `edit.checkpoint` and `edit.restore_checkpoint` undo all temporary splits and prisms. A restore uses up its checkpoint unless `keep: true`; SolidCraft keeps the last 16. In a plugin `edit` entry, the design and its revision token do not change, and the run adds no undo step. A failed run changes nothing. See [plugin-spike.md](plugin-spike.md). | Answered |
| Q-02 | No host-recorded plugin features in 0.62: a run makes ordinary geometry that does not run again when the design changes. `evaluate@0.2` is for importers only. The plugin keeps its own records with `storage@0.1`; `plugin.edit` (`forms@0.1`) opens the entry's form with stored values in the app, and headless calls get `interactive_required` (tested). | Answered |
| Q-03 | Yes. 60 splits used 6 ms of the 5000 ms guest deadline in 7.7 s of wall time. The limit that applies is host calls: 256 per run by default, also the default ceiling. A full upright table uses about 10 calls per draft, so analysis entries must be long jobs (`"job": true`, at least 1,048,576 calls). | Answered |
| Q-04 | `file.export_view_dxf` writes only the layers `VISIBLE`, `HIDDEN` and `SKETCH` (and `0`). EX-02 needs a post-processor that moves lines to STATIONS, WATERLINES and so on. The camera is a value, `{target, distance, yaw, pitch}`, so a computed camera works (tested headless). One export takes at most 6 section planes. | Answered |
| Q-05 | The prism method is exact, not an approximation. For a prism of thickness t, the in-plane terms of the mass covariance ½ tr(I) 1 − I are ρ·t times the area second moments. The thickness has no effect. Error on the Wigley hull: 1e-8 % for BMt and BMl. | Answered |
| Q-06 | Tables yes, charts no, from the 0.62 source and guide (not seen in the app). The WIT has a `chart` widget (line, bar, scatter), but the 0.62 host draws a placeholder for it. Live screens (`screen@0.1`) draw pictures on a face of the model, not in a panel. | Answered from the source |
| Q-07 | In 0.62.0, a waterplane exactly through chine edges and through a transom edge gives exact results with no retry. A plane on a flat bottom is refused ("the whole body is on one side of it"); the solver refuses drafts outside the hull before it cuts. The R-03 retry (plane moved 0.01 mm) cuts a correct sliver. On the 100 ft hull, the kernel refuses most cuts from 1 mm to 180 mm, also with the plane moved; a cut in two first (now a second R-03 retry) makes them work. A waterplane that touches the transom at one point works but takes 6.9 s. The hull has no chine edges. See [hull-100ft.md](hull-100ft.md). | Answered |
| Q-08 | The six values in ST-04 agree with MSC.267(85), Part A, 2.2. Two changes: the 30° to 40° area also stops at φf when φf < 40°; and Part A, 2.3 (weather criterion) is mandatory, so a set with 2.2 only is "Part A, 2.2", not "the general criteria". See [is-code-check.md](is-code-check.md). | Answered |

## Other findings

- The `solidcraft` package runs a headless SolidCraft on Linux with no app. It downloads the CLI
  (151 MB) from the GitHub release one time. CI can run all tests on real SolidCraft geometry.
- A split takes about 70 ms on the Wigley hull and 0.6 s to 1.5 s on the 100 ft hull. A full row of
  the table takes 4 s to 5 s on the 100 ft hull: 30 drafts take 128 s (see [hull-100ft.md](hull-100ft.md)).
- The centroid that `model.faces` gives is not exact (up to 12 mm on the 100 ft hull). The solver now
  takes the waterplane centroid from the prism's centre of mass. Symmetric test bodies cannot show
  this fault, so `tests/test_hull100.py` checks the real hull against a clipped mesh (`src/shipshape/meshcheck.py`).
- `inspect.measure` and `component.properties` integrate on the exact surfaces. Mass properties
  use the default material (1.29 g/cm³); the solver uses only ratios, so the material has no effect.
- A small STEP writer (`step.py`) makes exact NURBS test bodies. The Wigley hull is bi-quadratic, so a
  3 x 3 Bézier net holds it exactly. Its volume in SolidCraft agrees with 4/9·L·B·T to about 1e-12.

## Next steps

1. Station integration from offsets, as the last fallback and the V-04 cross-check.
2. Change ST-04 and ST-05 in the spec for the Q-08 findings, before phase 2 uses the criteria.
3. Phase 2 (after Gate 1, now passed): weights, tanks, equilibrium (HS-05), GZ, KN and criteria.
   Heeled waterplanes cut the hull at new angles: run them on the 100 ft hull early, because the
   kernel can refuse cuts there too.
