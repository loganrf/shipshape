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
| `stab-gz` (Stability (GZ and criteria)) | For one loading: the free-floating equilibrium with GMt, the GZ curve with free trim, the heel at which each downflooding point goes under, and the IMO 2008 IS Code, Part A, 2.2 checks. A long job. |
| `kn-table` (KN cross curves) | KN at displacements in equal steps and at each heel. G is on the baseline at the upright LCB. A long job. |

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

### Stability fields

The hull and frame fields are the same as for Hydrostatics.

- **Displacement** (t) and **KG** (m above the baseline): needed.
- **LCG from AP** (m): blank gives the upright LCB, so the ship floats at even keel.
- **TCG** (m, + to port), **Free surface moment** (t·m): KG_fluid = KG + FSM / Δ.
- **Last heel**, **Heel step** (°): default 0° to 80° in 5° steps. The criteria need 40° or more.
- **Free trim**: on by default, as in the Python code.
- **Criteria**: IS Code 2.2, or none.
- **Downflooding points**: name, x from AP, y to port, z above the baseline (m). The smallest
  heel at which one goes under is φf for the criteria.
- **Reference station from AP** (mm): where the levels and the draft are measured, and where
  the plugin cuts the hull in two. Blank: the middle of the hull's length (as Python).

The reply has `equilibrium` (keys of `stability.Floating`), `curve` (the points have the keys of
`stability.GzPoint`; also `flooding` and `flooding_angle`) and `assessment` (the keys of
`criteria.Assessment`). The note shows the equilibrium, the GZ table and each check.

`kn-table` takes **First displacement**, **Last displacement** and **Displacements** (t), and
the heel fields. The reply has `displacements`, `heels`, `kn` (one row for each displacement)
and `lcg`.

The reply also has `frame` (the ship frame used) and `budget` (host calls, guest time, fuel).

### Differences from the Python code

- No R-03 retries: in SolidCraft 0.62 a failed command fails the whole run
  (docs/plugin-spike.md rule 8). The plugin always cuts the hull at midship first. On the
  100 ft hull this takes all the waterplane cuts that the kernel refuses on the whole hull.
- One midship station for all drafts (see above).
- `stab-gz` and `kn-table` cut the hull in two at the reference station first, then cut each
  half with the inclined waterplane.
- `stab-gz` does not have the weather criterion (IS Code 2.3) yet, and it takes Δ and G as
  numbers, not a loading condition (docs/phase3.md).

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
