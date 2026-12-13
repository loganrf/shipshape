# Plugin spike

A Rust command plugin for SolidCraft 0.62 that answers Q-01, Q-02, Q-03 and Q-06 of the spec.
The results are in [docs/plugin-spike.md](../docs/plugin-spike.md).

| Path | Purpose |
| --- | --- |
| `shipshape-spike/plugin.json` | The manifest: three `edit` entries and their input schemas |
| `shipshape-spike/tests/` | Cases for `solidcraft-cli plugin test`, on a 20 m x 6 m x 3 m barge |
| `shipshape-spike-src/` | The Rust crate that builds the component |
| `shipshape-spike-src/wit/deps/` | The WIT files from SolidCraft's source at tag `v0.62.0` (commit `dd93d97`, MIT or Apache-2.0), unchanged |
| `timing.py` | The Q-03 timing table, each case in a fresh session |

## Entries

| Entry | What it does |
| --- | --- |
| `waterplane` | At each draft: cut the hull, measure the submerged piece, extrude the waterplane into a prism and read its inertia. Go back to the checkpoint at the end. Returns volume, centre of buoyancy, KB, Awp, LCF, IT, IL, BMt and BMl in mm. The hull's length can be along x or y. |
| `waterplane-job` | The same, as a long job (`"job": true`) |
| `splits` | N splits, each measured and undone. A long job. |

Each run first cuts the hull in two at midship, across its length, and then cuts both halves at
each draft. SolidCraft 0.62 refuses some whole-hull cuts near the keel of a lofted hull, and a
refused command fails the whole run. See rule 8 in [docs/plugin-spike.md](../docs/plugin-spike.md).

`finish` controls the end of a run: `restore` (default) goes back to the checkpoint; `keep` keeps
the temporary bodies of the last draft; `fail` returns an error. The last two are for the tests.
Each reply has `budget`: host calls, guest time and fuel that the run used.

### Where to see the results

The app does not show the reply of an entry. So each run also does these steps:

- It puts a note above the hull, at the top of its bounding box. The note starts with
  "Shipshape spike" and holds a table: draft and volume (m³) for `splits`, and draft, volume,
  BMt and BMl (m) for `waterplane`. A new run replaces this note. It does not add a second note.
- It writes one line to the plugin log: the first line of the note and the host calls.

The note is the only change to the design, and it is one undo step. Set `note` to `false` (clear
"Show the results in a note" in the dialog) to get no note. Then the run changes nothing.
A preview shows the note too, and the app removes it with the rest of the preview.
The note and the log line use 2 host calls (3 for a new note).

### Results drawing

Select "Make a results drawing" (`drawing: true`) to get the drawing "Shipshape results". A new
run deletes the old drawing and makes a new one. A preview makes no drawing. The A3 sheet has:

- A side view of the hull, from starboard (bow on the right) or from port (bow on the left).
  Set "Side view from" (`side`). The length of the hull is along its longer horizontal axis, and
  the bow is at the + end of that axis.
- A line on the view at each waterline, with its displacement and draft. With more than 10
  drafts (for example 60 splits), the lines are at round displacements (50 t, 100 t, ...).
  With 10 drafts or fewer, the lines are at the drafts of the run.
- The design waterline (DWL) for "Design displacement" (`displacement_t`, t), if it is more than
  0. The draft comes from the curve, with linear interpolation between the drafts of the run.
  Use many drafts for an accurate DWL.
- A table: displacement and draft for each line. For the Waterplanes entries, also volume, KB,
  BMt and BMl.
- A plot of draft against displacement, with a tick at each line and the DWL.

Displacement is volume x "Water density" (`density`, t/m³, default 1.025). Drafts and KB are
from z = 0 of the model (the baseline), as in the Python tables. The drawing uses about 7 host calls: the lines and texts are one drawing
symbol. 60 splits with the note and the drawing need more than 256 calls, so "Many splits" is a
long job (`"job": true`). The case `waterplane-30-over-host-calls` shows the 256-call limit.

## Build

Install Rust, the WebAssembly target and `wasm-tools`:

```bash
rustup target add wasm32-unknown-unknown
```

```bash
cargo install --locked wasm-tools
```

Build the component:

```bash
spike/build.sh
```

Build and package it as `spike/dist/shipshape-spike.zip` for Install:

```bash
spike/package.sh
```

To install the package in the SolidCraft app or from the command line, see
[Install the plugin in SolidCraft](../README.md#install-the-plugin-in-solidcraft) in the main README.

## Check and test

```bash
solidcraft plugin check spike/shipshape-spike
```

```bash
solidcraft plugin test spike/shipshape-spike --require-cases
```

`python -m pytest tests/test_plugin_spike.py` runs both, and also runs the plugin on the Wigley
hull. The tests are skipped when the component is not built.
