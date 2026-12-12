# Phase 1 (Python prototype): status and findings

As of 12 Dec 2026. SolidCraft 0.62.0, headless `solidcraft-cli` on Linux x86_64.

Gate 1 passes: V-01 (box barge) and V-02 (Wigley hull) agree with the closed forms to better
than 1e-8 %. The pass limits are 0.1 % to 0.2 % and 1 mm. Four of the eight open items (Q-04,
Q-05, Q-07, and Q-01 for the Python path) have answers. Q-01 for plugins, Q-02, Q-03 and Q-06
need a plugin spike. Q-08 needs the IS Code source document.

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
| Q-01 | Python path: `edit.checkpoint` and `edit.restore_checkpoint` undo all temporary splits and prisms. A test proves that the design is unchanged. A restore uses up its checkpoint unless `keep: true`; SolidCraft keeps the last 16. The plugin path (`edit` entry) is not tested: `plugin.run` is one undo step and "errors discard all edits", but a plugin's own rollback needs a plugin. | Open for plugins |
| Q-02 | Not tested. Needs the plugin guide and a test plugin. `plugin.edit` opens the entry's form through `ui.start`; scripts and MCP get `interactive_required`. | Open |
| Q-03 | Not tested. Needs a plugin. Data for the estimate: on the Wigley hull one draft costs about 0.6 s of native CAD time (split about 70 ms, prism extrude about 160 ms, a second split at midship, measurements). | Open |
| Q-04 | `file.export_view_dxf` writes only the layers `VISIBLE`, `HIDDEN` and `SKETCH` (and `0`). EX-02 needs a post-processor that moves lines to STATIONS, WATERLINES and so on. The camera is a value, `{target, distance, yaw, pitch}`, so a computed camera works (tested headless). One export takes at most 6 section planes. | Answered |
| Q-05 | The prism method is exact, not an approximation. For a prism of thickness t, the in-plane terms of the mass covariance ½ tr(I) 1 − I are ρ·t times the area second moments. The thickness has no effect. Error on the Wigley hull: 1e-8 % for BMt and BMl. | Answered |
| Q-06 | Not tested; needs the app. Lead: SolidCraft has live-screen plugins (`screen@0.1`, `plugin.screen`, `plugin.screen_run`) that draw frames on a face of a body in the app. That can be a way to show curves of form. | Open |
| Q-07 | In 0.62.0, a waterplane exactly through chine edges and through a transom edge gives exact results with no retry. A plane on a flat bottom is refused ("the whole body is on one side of it"); the solver refuses drafts outside the hull before it cuts. The R-03 retry (plane moved 0.01 mm) cuts a correct sliver. Not yet checked on the 100 ft lofted hull. | Answered for simple bodies |
| Q-08 | Not checked. The network of this session blocks `imo.org`. Someone must compare ST-04 with MSC.267(85), Part A, 2.2, before phase 2 uses the criteria. | Open |

## Other findings

- The `solidcraft` package runs a headless SolidCraft on Linux with no app. It downloads the CLI
  (151 MB) from the GitHub release one time. CI can run all tests on real SolidCraft geometry.
- Split and measure are much faster headless than in the 12 Dec spike in the app: about 70 ms
  per split on the Wigley hull, against 0.40 s on the 100 ft hull. Check the real hull before you
  plan with these numbers.
- `inspect.measure` and `component.properties` integrate on the exact surfaces. Mass properties
  use the default material (1.29 g/cm³); the solver uses only ratios, so the material has no effect.
- A small STEP writer (`step.py`) makes exact NURBS test bodies. The Wigley hull is bi-quadratic, so a
  3 x 3 Bézier net holds it exactly. Its volume in SolidCraft agrees with 4/9·L·B·T to about 1e-12.

## Next steps

1. Run `shipshape hydro` on the 100 ft test hull (11-station loft). Record the time per draft
   and check Q-07 at its chines and transom. This needs the design file, or `Cad.connect` to the app.
2. Station integration from offsets, as the fallback and the V-04 cross-check.
3. A plugin spike in Rust: one `edit` entry that splits, measures and rolls back, to close Q-01,
   Q-02, Q-03 and Q-06. It needs the plugin guide and the `craft:plugin@0.2.0` WIT files.
4. Confirm the IS Code values (Q-08) from the source document.
5. Phase 2 (after Gate 1, now passed): weights, tanks, equilibrium (HS-05), GZ, KN and criteria.
