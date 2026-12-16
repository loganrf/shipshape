# marinekit: the code that Shipshape shares

As of 16 Dec 2026 (Shipshape 0.8.0, in work).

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

## Planned for Shipshape 0.8.0, steps 2 and 3

The waterplane cut, equilibrium and
GZ core, criteria, loading, damage core, booklet, compare and the Python `assembly` move to
marinekit. See the Subshape specification.
