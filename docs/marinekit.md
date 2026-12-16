# marinekit: the code that Shipshape shares

As of 16 Dec 2026 (Shipshape 0.7.0, in work).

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

The plugin keeps its `crate::frame`, `crate::host` (and so on) paths: `lib.rs` re-exports the
marinekit modules. The Python names `shipshape.units`, `shipshape.frame` and `shipshape.cad`
are the same module objects as the marinekit ones.

## How to change shared code

1. Change it in marinekit, with its tests, in a marinekit PR.
2. After the marinekit PR merges and a new tag is made, move the pins in Shipshape in a normal
   PR: `plugin/shipshape-src/Cargo.toml` (`marinekit-host`) and `pyproject.toml` (`marinekit`).
3. Run the full Shipshape suite and the plugin test cases.

To work on both at once, point the pins at a local clone for the time of the work (Cargo
`path = "../marinekit/crates/marinekit-host"`, `pip install -e ../marinekit[host]`), but never
commit a path pin.

## Planned for Shipshape 0.8.0

`extents`, `tables`, `dialog`, `sheets`, `plots`, `cfd`, the waterplane cut, equilibrium and
GZ core, criteria, loading, damage core, booklet, compare and the Python `assembly` move to
marinekit. See the Subshape specification.
