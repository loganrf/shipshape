# marinekit: the code that Shipshape shares

As of 17 Dec 2026 (Shipshape 0.8.0, marinekit v0.4.2).

[marinekit](https://github.com/loganrf/marinekit) holds the code that Shipshape (surface craft)
and [Subshape](https://github.com/loganrf/subshape) (submerged craft) share. See its
`docs/layout.md` for the two layers and their rules.

## What Shipshape takes from marinekit

| Shipshape name | Now in marinekit | Layer |
|---|---|---|
| Plugin modules `frame`, `host`, `mesh`, `units`, `note`, `draw`, `fonts`, `pdf`, `assembly`, the function `invalid` | Rust crate `marinekit-host` | 2 |
| The WIT bindings (world `marine-plugin`) | Rust crate `marinekit-host` | 2 |
| `shipshape.units`, `shipshape.frame` | `marinekit.units`, `marinekit.frame` | 1 |
| `shipshape.cad` | `marinekit.cad` | 2 |
| Plugin modules `cfd`, the files of the `exports` grant (`export::write`, `export::stem`, `export::GRANT`) (0.8.0) | `marinekit_host::cfd`, `marinekit_host::files` | 2 |
| Plugin modules `extents`, `tables`, `dialog` (0.8.0) | `marinekit_host::extents`, `::tables`, `::dialog`; the Shipshape modules keep the Shipshape names (box names, analysis entries, dialog table) | 2 |
| Plugin module `note` (0.8.0) | The note kit (`fit`, `show_at`, `result`) is `marinekit_host::note`; the Shipshape note titles and texts are in the Shipshape `note` module | 2 |
| `shipshape.cfd` (0.8.0) | `marinekit.cfd` | 1 |
| `plugin/hosts.py`, `plugin/workshop.py`, `plugin/build.sh`, `plugin/package.sh` (0.8.0) | `marinekit.tools.hosts`, `.workshop`, `.package`; the files in `plugin/` call them, with the same commands | tools |
| Plugin modules `stab`; the cores of `hydro` (`Hull`, `Sums`, `upright`, `row`), `criteria` (`Spline`, `check_set`), `damage` and `loading` (0.8.0, step 2) | `marinekit_host::stab`, `::hydro`, `::criteria`, `::damage`, `::loading`; the Shipshape modules keep the hydrostatic table notes, the IS Code 2.2 set and the weather checks, the 46 CFR 42.20-12 criteria, the `iso12217` key and the note texts | 2 |
| `shipshape.loading`, `shipshape.assembly` (0.8.0, step 2) | `marinekit.loading`, `marinekit.assembly` (the same module objects) | 2 |
| The cores of `shipshape.hydrostatics` (the hull and the cut helpers), `shipshape.stability` (equilibrium, GZ, deck edge), `shipshape.damage` (compartments, flooded hull, floodable length) and `shipshape.criteria` (spline, checks, engine) (0.8.0, step 2) | `marinekit.hydrostatics`, `.stability`, `.damage`, `.criteria`; the Shipshape modules import the moved names, so old imports work. They keep the upright table and Bonjean, the KN table and the condition stability, the 46 CFR set and the damage stability of a condition, the IS Code sets and the weather kinds | 2 (criteria: 1) |
| The booklet PDF writer and `wrap`, `compare`, the stability and loading drawings (`plots::stab`, `plots::loading`, `plots::on`), the tank tables drawing (`sheets::tank_tables`, `sheets::tank_text`) (0.8.0, step 3) | `marinekit_host::booklet`, `::compare`, `::plots`, `::sheets`; the Shipshape modules keep the drawing names and the booklet's contents | 2 |
| The records, weight groups and report of `shipshape.compare` (0.8.0, step 3) | `marinekit.compare`; `save_baseline` and `compare` (they run the conditions with a criteria set) stay | 2 |
| `.github/workflows/release.yml` jobs (0.8.0) | marinekit `.github/workflows/plugin-release.yml` (a reusable workflow); `release.yml` keeps the triggers | tools |

The plugin keeps its `crate::frame`, `crate::host` (and so on) paths: `lib.rs` re-exports the
marinekit modules. The Python names `shipshape.units`, `shipshape.frame` and `shipshape.cad`
are the same module objects as the marinekit ones.

## How to change shared code

1. Change it in marinekit, with its tests, in a marinekit PR.
2. After the marinekit PR merges and a new tag is made, move the pins in Shipshape in a normal
   PR: `plugin/shipshape-src/Cargo.toml` (`marinekit-host`, `marinekit-core`), `pyproject.toml`
   (`marinekit`) and the ref of the reusable workflow in `.github/workflows/release.yml`.
3. Run the full Shipshape suite and the plugin test cases.

To work on both at once, point the pins at a local clone for the time of the work (Cargo
`path = "../marinekit/crates/marinekit-host"`, `pip install -e ../marinekit[host]`), but never
commit a path pin.

No supported SolidCraft version needs a Cargo feature now. Until Shipshape 0.8.0, the feature
`host-0-65` of the plugin turned on the same feature of `marinekit-host` (the whole-hull inclined
cut of `stab`, which is now the only cut).

`tests/test_marinekit.py` checks that the old Shipshape names are the marinekit objects.
