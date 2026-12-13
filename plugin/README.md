# The Shipshape plugin (phase 3)

The SolidCraft plugin with the id `shipshape`. Its solvers are ports of the Python prototype in
`src/shipshape`, and they call the same SolidCraft commands. The tests in
`tests/test_plugin.py` compare its results with the Python results.

| Path | What it is |
| --- | --- |
| `shipshape/` | The package folder: `plugin.json`, the icons and the test cases. `build.sh` writes `shipshape.wasm` here. |
| `shipshape-src/` | The Rust crate that builds the component |
| `shipshape-src/wit/deps/` | The WIT files from SolidCraft's source at tag `v0.62.0`, unchanged (as in `spike/`) |
| `build.sh`, `package.sh` | Build the component; make `dist/shipshape.zip` for Install |

## Entries

| Entry | What it does |
| --- | --- |
| `hydro-table` (Hydrostatics) | The upright hydrostatic table at drafts in equal steps: the same keys as `shipshape.hydrostatics.Row` (∇, Δ, LCB, TCB, KB, Awp, LCF, TCF, IT, IL, BMt, BMl, KMt, KMl, TPC, MCT, WSA, LWL, BWL, Am, Cb, Cp, Cm, Cwp). A long job. |

### Hydrostatics fields

- **Hull bodies**: one or more closed bodies.
- **First draft**, **Last draft**, **Drafts**: drafts in equal steps, in mm above the baseline.
- **Water density**: t/m³, default 1.025.
- **Forward is**, **Up is**: the model axes of the ship's x and z. "Auto" takes the longer
  horizontal side of the hull's bounding box, with the bow at the + end.
- **AP, baseline origin x, y, z**: the model point of AP, the centreplane and the baseline.
- **Midship from AP**: the station for Am (and so Cm and Cp). Blank: the middle of the hull's
  length. The Python code takes the middle of the waterline at each draft, so give this value
  to compare the two.
- **Lpp for MCT**: blank: LWL.
- **Show the results in a note**: a table in a note above the hull. A new run replaces it.

The reply also has `frame` (the ship frame used) and `budget` (host calls, guest time, fuel).

### Differences from the Python code

- No R-03 retries: in SolidCraft 0.62 a failed command fails the whole run
  (docs/plugin-spike.md rule 8). The plugin always cuts the hull at midship first. On the
  100 ft hull this takes all the waterplane cuts that the kernel refuses on the whole hull.
- One midship station for all drafts (see above).

## Build, test and install

```bash
rustup target add wasm32-unknown-unknown
cargo install --locked wasm-tools
plugin/package.sh                      # makes plugin/dist/shipshape.zip
source .venv/bin/activate
solidcraft plugin check plugin/shipshape
solidcraft plugin test plugin/shipshape
python -m pytest -q tests/test_plugin.py
```

Install `plugin/dist/shipshape.zip` as the README describes for the spike (step 4), with the
id `shipshape`. CI also attaches the zip to each run (the `shipshape-plugin` artifact).
