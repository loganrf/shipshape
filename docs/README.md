# Shipshape documents

> **AI-written project.** Read the note at the top of the [main README](../README.md) before you use the results.

Start with these two guides:

| Document | Read it to |
| --- | --- |
| [workflows.md](workflows.md) | Find the steps for a task, in order: hull, hydrostatics, loading, stability, resistance, drawings, export, validation |
| [analyses.md](analyses.md) | Find the inputs, outputs, method and limits of each analysis, with the plugin field names and the Python options |

Install and set-up: [README](../README.md#install) (Python and the spike plugin) and
[plugin/README.md](../plugin/README.md) (the `shipshape` plugin).

Details and history of each phase:

| Document | Content |
| --- | --- |
| [phase1.md](phase1.md), [gate1-report.md](gate1-report.md) | Phase 1: hull setup, upright hydrostatics, the exact cut method, Gate 1 |
| [phase2.md](phase2.md), [gate2-report.md](gate2-report.md) | Phase 2: equilibrium, GZ, KN, criteria, weights and tanks, Gate 2 |
| [is-code-check.md](is-code-check.md) | The IS Code criteria check |
| [hull-100ft.md](hull-100ft.md) | The 100 ft test hull and its mesh check |
| [solidcraft-versions.md](solidcraft-versions.md) | The supported SolidCraft versions, one plugin package for each, and the weekly steps |
| [workshop.md](workshop.md) | The SolidCraft Workshop listing: its rules, how Shipshape meets them, and the steps to list and update it |
| [marinekit.md](marinekit.md) | The code shared with Subshape in the marinekit repository (Shipshape 0.8.0, marinekit v0.4.2) and how to change it |
| [plugin-spike.md](plugin-spike.md) | The plugin spike and the rules of the SolidCraft plugin host |
| [phase3.md](phase3.md) | Phase 3: the Rust plugin, Gate 3 |
| [phase4.md](phase4.md) | Phase 4: drawing sheets |
| [lightship.md](lightship.md) | Lightship and KG estimate |
| [resistance.md](resistance.md) | Phase 5: resistance (Holtrop-Mennen, DSYHS, van Oortmerssen), V-06, V-08 |
| [validity.md](validity.md) | The validity checks of the resistance and propulsion inputs: errors, notes, small-craft units |
| [propulsion.md](propulsion.md) | Phase 5, step R3: propulsion (B-series, Holtrop w, t, ηR), power and range, V-06 |
| [planing.md](planing.md) | v0.5.0: planing hull resistance (Savitsky 1964), the published check |
| [cfd.md](cfd.md) | Phase 5, step R5: OpenFOAM resistance case and import, install notes, V-09 |
| [assembly.md](assembly.md) | Phase 6: analysis of an assembly, envelope from plates, V-10 |
| [booklet.md](booklet.md) | v0.5.0, step B1: the stability booklet (one drawing, one PDF), how the plugin writes the PDF, check |
| [stability-plan.md](stability-plan.md) | v0.5.0 plan: damaged stability, floodable length, ISO 12217, stability booklet |
| [iso12217.md](iso12217.md) | v0.5.0, steps I1 and I2: ISO 12217-1:2015 and ISO 12217-2:2013 (STIX) tests by calculation, inputs, method, check |
| [damage.md](damage.md) | v0.5.0, steps D1 and D2: damaged stability by lost buoyancy, damage criteria, floodable length, V-20, V-21 |
| [extents.md](extents.md) | The analysis extents (AP, centreplane, baseline from the model by default), the extents box, drafts and lines plan lengths in percent |
| [dialogs.md](dialogs.md) | The entry dialogs: sections, fields that show when they apply, units from Drawing units, last inputs kept in the design |
| [entries-0.9.md](entries-0.9.md) | v0.9.0: the merged plugin entries (`loading-item`, `assembly`, `baseline`), what stays the same and what scripts must change |
| [multihull.md](multihull.md) | v0.9.0: catamarans and trimarans: what works, resistance of equal demihulls, the catamaran test hull |

Pictures: the diagrams and sheet images are in [img/](img/).
[img/make_diagrams.py](img/make_diagrams.py) makes the diagrams (matplotlib).
[img/make_captures.py](img/make_captures.py) makes the sheet images with a headless SolidCraft
and the built plugin. Run both from the repository root after a change to an entry or a sheet.
