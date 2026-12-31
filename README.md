# shipshape

**Human Note: This is AI slop, full stop. I started this project to assist with my other personal projects, but do not take it as a polished product or trust it implicitly for any use-case.**

**Provenance:** an AI model (Claude, from Anthropic, through Claude Code) wrote almost all of the
code, tests and documents in this repository (86 of the 89 commits to 16 Dec 2026). Logan gave the
requirements and the decisions, and reviewed and merged the pull requests. Do not use the results
for design approval, class, flag or safety decisions without an independent check.

shipshape does naval architecture on the exact B-rep of a SolidCraft design. It is the Python
prototype (phases 1 and 2) of the SolidCraft marine architecture plugin. The specification is the
"SolidCraft marine architecture plugin: specification and feasibility" document.

**Supported SolidCraft versions:** 0.68, 0.75 and 0.79 (Shipshape 0.8.0). Shipshape supports at least
one SolidCraft version from each of the last 3 weeks, and at most 3 versions at a time. Each
release has one plugin package for each version. See
[docs/solidcraft-versions.md](docs/solidcraft-versions.md).

**Start here:** [docs/workflows.md](docs/workflows.md) gives the steps for each task.
[docs/analyses.md](docs/analyses.md) gives the inputs, outputs, method and limits of each
analysis. [docs/README.md](docs/README.md) lists all the documents.

v0.8.0: more common code is in marinekit (v0.4.2): the extents, tables, dialog units, CFD case
writer and the build and release tools (step 1); the floating core, that is the hydrostatics,
equilibrium, GZ, criteria engine, damage and loading (step 2); and the booklet PDF, the compare
and the stability, loading and tank drawings (step 3). Old imports and commands still work. A
failed cut analysis now puts the model back. SolidCraft 0.66 replaces 0.65.

v0.7.0: the plugin host layer, the units and the frame are in the shared
[marinekit](https://github.com/loganrf/marinekit) repository, which Shipshape and
Subshape use. See [docs/marinekit.md](docs/marinekit.md). Propulsion can be battery-electric:
range and endurance from a battery, thrusters from a data sheet (built-in Blue Robotics T200),
planing hulls (Savitsky) and battery sizing for a range or speed, and battery items in the
loading, damage and booklet. See [docs/propulsion.md](docs/propulsion.md).

v0.6.0: the repository has the listing for the [SolidCraft Workshop](https://workshop.solidcraft.io)
(`solidcraft-workshop.json`), and each release has `shipshape-<version>.zip`, the package for the
newest supported SolidCraft, which SolidCraft's update check also uses. See [docs/workshop.md](docs/workshop.md).

v0.5.2: the analyses take AP, the centreplane and the baseline from the model's extents by
default, Drawing units can set other extents and show them as a construction box, and drafts
and lines plan lengths can be a percent of the hull. See [docs/extents.md](docs/extents.md).

Phase 6 status: steps A1 (assembly analysis in Python) and A2 (the plugin entries `assembly-role`
and `assembly-weights`) are done; V-10 passes. Step A3 (baseline and compare, in Python and in
the plugin entries `baseline` and `baseline-compare`) is done; V-11 passes. Step A4 (the
windage from the side silhouette of the assembly, the inertia and radii of gyration of the
lightship, and the appendage bodies in the resistance) is done. Step A5 (the drawings: the weight
table by group, the compare sheet, and the sub-assemblies in the arrangement drawing) is done. See
[docs/assembly.md](docs/assembly.md).

Phase 5 status: steps R1 (resistance in Python), R2 (the plugin entry `resistance`) and R3
(propulsion, power and range, in Python and the plugin entry `propulsion`) and R4 (DSYHS for
sailing yachts and van Oortmerssen for small ships, `--method`) and R5 (an OpenFOAM case and the
import of its results, plugin entry `cfd`) are done; V-06 and V-07 pass. See
[docs/resistance.md](docs/resistance.md), [docs/propulsion.md](docs/propulsion.md) and [docs/cfd.md](docs/cfd.md).

Phase 4 status: the plugin makes the lines plan sheet, the arrangement drawing and the tank
calibration tables. See [docs/phase4.md](docs/phase4.md).

Phase 3 status: Gate 3 passes. The Rust plugin is in `plugin/`. See [docs/phase3.md](docs/phase3.md) and
[plugin/README.md](plugin/README.md).

Phase 2 status: Gate 2 passes. See [docs/gate2-report.md](docs/gate2-report.md) and
[docs/phase2.md](docs/phase2.md).

Phase 1 status: Gate 1 passes. See [docs/gate1-report.md](docs/gate1-report.md) and
[docs/phase1.md](docs/phase1.md). The plugin spike ([docs/plugin-spike.md](docs/plugin-spike.md))
and the IS Code check ([docs/is-code-check.md](docs/is-code-check.md)) answer the open items
Q-01 to Q-08. The 100 ft hull ([docs/hull-100ft.md](docs/hull-100ft.md)) answers Q-07.

## What it does

| Spec item | Function | Status |
| --- | --- | --- |
| HF-01 to HF-06, HF-11 | `hullform.setup`: parameters, AP/FP, baseline, centreplane, DWL, station, waterline and buttock planes, construction boxes, one timeline folder | Done |
| HF-02, HF-04 | `hullform.update`: a parameter change moves the planes and boxes with no re-run | Done |
| HS-01 to HS-03, HS-07 | `hydrostatics.upright`: the upright hydrostatic table | Done |
| HS-04 | `hydrostatics.bonjean`, plugin entry `bonjean`: Bonjean curves, the sectional area curve and the Bonjean sheet | Done |
| Q-07 | `shipshape hydro` on the 100 ft hull, checked against a clipped mesh | Pass |
| V-01, V-02 | `shipshape gate1`: box barge and Wigley hull against closed forms | Pass |
| HS-05 | `stability.equilibrium`: free-floating draft, trim and heel | Done |
| ST-01 to ST-03 | `stability.gz_curve`, `kn_table`, `deck_edge`: GZ with free trim, KN, immersion angles | Done |
| ST-04 to ST-06 | `criteria.assess`: IS Code Part A, 2.2, or a set from a JSON file | Done |
| HS-06 | `Hull.openings`, `--openings`: bodies open to the sea (a moon pool) are cut out for the analysis; appendages are more `--hull` bodies | Done |
| ST-04 (2.3) | `weather`: IS Code Part A, 2.3, the weather criterion; set `is2008-general` (2.2 and 2.3) | Done |
| WT-01 to WT-06 | `loading`: items, tanks, calibration tables, loading conditions | Done |
| EX-04 | `offsets.offsets`: table of offsets; `station_hydrostatics`: Simpson integration | Done |
| V-03, V-04 | `shipshape gate2`: box barge at trim and heel; the 100 ft hull by offsets and a mesh | Pass |
| HS-08 | `waterlines.waterline_range`, `draw`: a displacement range, its range of waterlines, and sketches of them | Done |
| RP-01 to RP-03 | `resistance.measure`, `holtrop_mennen`, `shipshape resistance`: calm-water resistance and effective power (Holtrop-Mennen 1982, ITTC-1957), with iE, AT, ABT and hB measured on the B-rep. See [docs/resistance.md](docs/resistance.md) | Done (phase 5, steps R1 and R2: also at a loading condition, and in the plugin) |
| RP-05 to RP-08 | `propulsion.holtrop_factors`, `kt_kq`, `keller`, `propulsion`, `shipshape propulsion`: w, t, ηR (Holtrop-Mennen 1982, single and twin screw), Wageningen B-series propeller, Keller AE/A0, PD, PS, PB, fuel use and range from the fuel tanks. See [docs/propulsion.md](docs/propulsion.md) | Done (phase 5, step R3: Python and the plugin entry `propulsion`) |
| RP-09, RP-10 | `resistance.dsyhs`, `resistance.oortmerssen`, `--method dsyhs\|oortmerssen`: the Delft yacht series (canoe body, upright) and van Oortmerssen (small ships). See [docs/resistance.md](docs/resistance.md#step-r4-sailing-yachts-and-small-ships-rp-09-rp-10) | Done (phase 5, step R4: Python and the plugin) |
| Planing | `planing.savitsky`, `planing.measure`, `shipshape planing`: planing hull resistance by Savitsky (1964), simple and general case, with the chine beam and deadrise measured on the hull. See [docs/planing.md](docs/planing.md) | Done (v0.5.0: Python and the plugin entry `planing`) |
| CF-01 to CF-11 | `cfd.case_files`, `cfd.read_results`, `shipshape cfd-case`, `shipshape cfd-import`: an OpenFOAM resistance case (openfoam.org 13, `incompressibleVoF`; meshes, one run for each speed, mesh study) and the import of its forces. See [docs/cfd.md](docs/cfd.md) | Done (phase 5, step R5: Python and the plugin entry `cfd`, steps case and import; before v0.5.0 two entries) |
| AS-01 to AS-06, AS-11 | `assembly.read`, `make_envelope`, `shipshape assembly`: the hull and the lightship weight list from the components and materials of an assembly; an envelope made from plates. See [docs/assembly.md](docs/assembly.md) | Done (phase 6, steps A1 and A2: Python and plugin; V-10 passes) |
| AS-07, AS-10 | `Assembly.inertia`, `weather.silhouette`: the inertia tensor, the radii of gyration and a roll period of the lightship; the windage area of the weather criterion from the side silhouette of the assembly (`windage_from_assembly`); the `appendage` bodies give SAPP in the resistance | Done (phase 6, step A4: Python and plugin) |
| AS-08, AS-09 | `compare.save_baseline`, `compare.compare`, `shipshape baseline`, `shipshape compare`: keep the inputs and results of the abstract design, then compare an assembly with them (weight groups, conditions, criteria, flags) | Done (phase 6, step A3: Python and the plugin entries `baseline`, `baseline-compare`; V-11 passes) |
| DS-01 to DS-05 | `damage.damage_stability`, `shipshape damage`: compartments (box or body, permeability), damage cases, damaged equilibrium and GZ by lost buoyancy, damage criteria (46 CFR 42.20-12, or a set from a JSON file). See [docs/damage.md](docs/damage.md) | Done (v0.5.0, steps D1 and D3: Python and the plugin entries `compartment`, `damage-stability`; V-20 passes) |
| DS-06 | `damage.margin_line`, `floodable_length`, `shipshape floodable`: the margin line and the floodable length curve for one or more permeabilities | Done (v0.5.0, steps D2 and D3: Python and the plugin entry `damage-stability`; V-21 passes) |
| IS-01 | `iso12217.assess_part1`, `shipshape iso12217`, plugin `iso-12217`: ISO 12217-1:2015 by calculation (non-sailing boats, 6 m to 24 m): Annex A downflooding height, φDA, the simplified offset-load test, wind and roll (A1, A2), righting limits, wind heel, recess size; the design category that the calculated tests give. See [docs/iso12217.md](docs/iso12217.md) | Done (v0.5.0, step I1); plugin entry `iso-12217` |
| IS-03 | `iso12217.assess_part2`, `stix`: ISO 12217-2:2013 by calculation (sailing monohulls, options 1, 2, 5, 6): Annex A, φD, recess size, righting energy, φV, STIX, wind stiffness | Done (v0.5.0, step I2); plugin entry `iso-12217` |
| SB-01 | Plugin `loading-report` with **Stability booklet (PDF)**: one drawing and one PDF with the cover, hydrostatics, KN table, tank tables, the conditions with GZ and criteria, and the damage cases. See [docs/booklet.md](docs/booklet.md) | Done (v0.5.0, step B1: plugin only) |
| Phase 2, next step 4 | `lightship.estimate`, `shipshape lightship`: an early lightship weight and KG estimate from the plating areas of the hull | Done |

The analysis cuts the hull at the waterplane with `solid.split_body` and measures the submerged
piece. The waterplane centroid and second moments come from a prism that is extruded from the
cut face. This method is exact (see [docs/phase1.md](docs/phase1.md)). A checkpoint undoes all temporary
geometry, so the analysis does not change the design.

## Install

```bash
python -m venv .venv
```

```bash
. .venv/bin/activate
```

```bash
pip install -e '.[test]'
```

The `solidcraft` package downloads its headless `solidcraft-cli` (about 150 MB) one time, on
first use. If SolidCraft of the same minor version or newer is installed, the package uses that
installation. Shipshape supports SolidCraft 0.68, 0.75 and 0.79: see
[docs/solidcraft-versions.md](docs/solidcraft-versions.md). To use one of them, add it to the
install command, for example `pip install -e '.[test]' 'solidcraft==0.75.*'`.

## Install the plugin in SolidCraft

There are two plugins: the spike in `spike/` (id `shipshape-spike`), and the phase 3 plugin in
`plugin/` (id `shipshape`, see [plugin/README.md](plugin/README.md)). Both install with the same
steps; use `plugin/package.sh` and `plugin/dist/shipshape.zip` for the phase 3 plugin. You need SolidCraft 0.68.0 or newer (the manifest's
`min_host_version`). A release has one `shipshape` package for each supported SolidCraft version
(0.68, 0.75 and 0.79): install the package for your version
([docs/solidcraft-versions.md](docs/solidcraft-versions.md)). These steps were tested on 12 Dec 2026 with the headless `solidcraft-cli`
0.62.0 on Linux. The app screens are from SolidCraft's plugin guide; they were not tested here.

### 1. Get the `solidcraft` command

The commands below use `solidcraft`. This command comes from the `solidcraft` Python package, which
`pip install -e '.[test]'` installs into the repository's virtual environment (see [Install](#install)).
It is on your PATH only while that environment is active. If your shell says
`command not found: solidcraft`, use one of these three methods:

1. **Activate the environment** (recommended). In the repository folder:

   ```bash
   . .venv/bin/activate
   ```

   Do this again in each new terminal. If there is no `.venv` folder, do the steps in
   [Install](#install) first.

2. **Use the CLI of the SolidCraft app.** The app has `solidcraft-cli` in its bundle. Add its folder
   to your PATH. On macOS with zsh, add this line to `~/.zshrc`, then open a new terminal:

   ```bash
   export PATH="/Applications/SolidCraft.app/Contents/MacOS:$PATH"
   ```

   If the app is in `~/Applications`, use `$HOME/Applications/SolidCraft.app/Contents/MacOS`. On
   Linux, the deb, rpm and Arch packages put `solidcraft-cli` in `/usr/bin`. On Windows, it is in
   `%ProgramFiles%\SolidCraft` or `%LOCALAPPDATA%\Programs\SolidCraft`. With this method the
   command is `solidcraft-cli`: type `solidcraft-cli` where the steps below say `solidcraft`.

3. **Install a copy of the CLI.** With the environment active:

   ```bash
   solidcraft install-cli
   ```

   This copies `solidcraft-cli` to `~/.local/bin` (Windows: `%LOCALAPPDATA%\Programs\solidcraft`).
   It does not change your PATH. If that folder is not on your PATH, the command prints the line to
   add to your shell profile, for example `export PATH="$HOME/.local/bin:$PATH"` in `~/.zshrc`.
   Here too the command is `solidcraft-cli`.

To make sure that it works:

```bash
solidcraft --version
```

All three methods use the same plugins folder as the SolidCraft app. A plugin that you install
from the command line is also in the app.

### 2. Install the build tools

Install Rust from <https://rustup.rs>. Then add the WebAssembly target and `wasm-tools`:

```bash
rustup target add wasm32-unknown-unknown
```

```bash
cargo install --locked wasm-tools
```

### 3. Build and package the plugin

```bash
spike/package.sh
```

This builds the component (`spike/build.sh`) and writes `spike/dist/shipshape-spike.zip`. The zip
holds one folder, `shipshape-spike/`, with `plugin.json` and `shipshape-spike.wasm`. The `tests/`
folder stays out of the zip.

### 4. Check the package

```bash
solidcraft plugin check spike/dist/shipshape-spike.zip
```

The check runs no plugin code. It must say `no problems` and list three entries: `waterplane`,
`waterplane-job` and `splits`. If it lists a problem, it also tells you how to fix it. Do not
install a package that has problems.

### 5a. Install in the SolidCraft app

1. Open **File › Plugins…** (or **Preferences › Plugins**).
2. Click **Install plugin…** and select `spike/dist/shipshape-spike.zip`.
3. Read the confirmation screen: name, version, summary, permissions and limits. The spike asks for
   no command groups and no folders. It asks for 1,000,000,000 fuel and 32 MiB of memory. Both are
   below the default limits (100,000,000,000 fuel and 128 MiB), so the screen shows no limit warning.
4. Click **Install**. Installation runs no plugin code. The entries are available immediately; you
   do not have to restart SolidCraft.
5. The entries are in the **Plugins** group on the **Model** tab and in the **Plugins** menu, as
   "Shipshape spike". Select a closed hull body in the entry's dialog.

To install a new build, do steps 3 to 5 again. SolidCraft asks for approval again, because the
approval is for one exact package. To remove the plugin, click **Remove** on its card in
**Preferences › Plugins**.

### 5b. Install from the command line (headless, CI, or a script)

First do a dry run. It installs nothing and gives two hashes, `approval` (the manifest and the
component) and `archive` (the whole zip):

```bash
solidcraft exec plugin.install '{"path":"spike/dist/shipshape-spike.zip","dry_run":true}'
```

Read the reply: `permissions`, `limits` and `entries`. Then install with the two hashes from that
reply and the approvals you give. The spike needs no command groups:

```bash
solidcraft --keep-plugin-approvals exec plugin.install '{"path":"spike/dist/shipshape-spike.zip","approval":"<approval>","archive":"<archive>","approve":{"command_groups":[]}}'
```

- `--keep-plugin-approvals` stores the approval in the same place as the desktop app. Without it,
  the approval is for that one run only.
- Without `approve`, the plugin is installed with no grants.
- To install a new build over the old one, add `"replace": true`.
- To keep a CI or test install apart from your own plugins, add `--plugins-dir DIR` to each
  command.

The plugins are in SolidCraft's data folder: `~/.local/share/solidcraft/plugins` on Linux,
`~/Library/Application Support/SolidCraft/plugins` on macOS, `%LOCALAPPDATA%\SolidCraft\plugins`
on Windows. Make sure that the plugin is there and that its approval is current:

```bash
solidcraft --keep-plugin-approvals exec plugin.grants
```

The reply must show `"id": "shipshape-spike"` with `"status": "current"`. `changed` means that the
package changed after its approval: install it again.

Each entry has its own ribbon icon. The icons are 64 x 64 SVG files in
`spike/shipshape-spike/icons/`. The entry's `input_schema` names its icon with
`"x-solidcraft-icon": "icons/<name>.svg"`, and `package.sh` puts the `icons` folder in the zip.
SolidCraft reads the icon rules from these files:

- The `<svg>` element has `viewBox="0 0 64 64"`.
- Paths use only the `M`, `L`, `C` and `Z` commands (not `H` or `V`).
- Colours are the app's icon role colours, so that the app can change them for the theme: ink
  `#34465b` for outlines, passive faces `#e2e8ef`, `#b8c3cf`, `#8e9faf`, and active blues
  `#b9ddf8`, `#328bd3`, `#236ead`. White `#ffffff` erases the artwork below it.

| Entry | Icon |
| --- | --- |
| `waterplane` | A hull section with one waterline |
| `waterplane-job` | A hull section with a waterline and a clock (a long job) |
| `splits` | A hull section with many cut lines |

`plugin check` gives a warning, not an error, for an icon that breaks a rule. The entry then
shows the generic plugin icon. After you change an icon, package and install again with
`replace: true`.

### 6. Run an entry

In the app, use the entry's dialog (step 5a). From Python, an installed entry is an MCP tool named
`<plugin id>.<entry>`. Open the headless session with the same approvals:

```python
import solidcraft as sc

s = sc.headless(design="design.sc", extra_args=["--keep-plugin-approvals"])
r = s.tool("shipshape-spike.waterplane", hull=[{"type": "body", "name": "Hull"}],
           first_mm=500, last_mm=1500, count=3)
print(r["result"]["rows"][0])
```

An entry is also an engine command, `<plugin id>.<entry>`, with `approval` (from the dry run, or
from `plugin.tools`) and `params`. In 0.62.0 a new session finds installed plugins only after a
`plugin.list` (or a tool listing), so call `plugin.list` first. `execute` does not fill in the
defaults, so give every field. In a command script for `solidcraft run`:

```json
[{"command": "plugin.list", "params": {}},
 {"command": "shipshape-spike.waterplane",
  "params": {"approval": "<approval>",
             "params": {"hull": [{"type": "body", "name": "Hull"}], "first_mm": 500, "last_mm": 1500,
                        "count": 3, "finish": "restore"}}}]
```

```bash
solidcraft --keep-plugin-approvals run script.json --in design.sc --results
```

The run cuts the hull, measures it and goes back to a checkpoint, so the bodies do not change.
In the app, the results show in a note above the hull ("Shipshape spike: ..."). A new run
replaces the note. Give `"note": false` to get no note. Give `"drawing": true` to also get the
drawing "Shipshape results": a side view with the waterlines and the DWL, a table and a plot.
See [spike/README.md](spike/README.md#results-drawing).
On a 20 m x 6 m barge at a 500 mm draft, the first row gives `volume_mm3` 6.0e10 and `bmt_mm`
6000, which agree with the closed form.

To run the package folder without an install (for a test), use `plugin.inspect` and `plugin.run`
(see `tests/test_plugin_spike.py`), or run its test cases:

```bash
solidcraft plugin test spike/shipshape-spike --require-cases
```

### Problems

| Message | Cause | What to do |
| --- | --- | --- |
| `command not found: solidcraft` | The virtual environment is not active, or `solidcraft-cli` is not on your PATH | See step 1 |
| `unknown command shipshape-spike.waterplane` | The session has not found the installed plugins yet, or the plugin is not installed in the plugins folder that the session uses | Call `plugin.list` first (step 6). Check `--plugins-dir` and `plugin.grants` |
| `pick one hull body` | The `hull` field is not a body selection | Give `[{"type": "body", "name": "<body>"}]` |
| `give the first draft` | `execute` does not fill in the defaults of the input schema | Give every field, or call it as an MCP tool, which fills them in |
| A refusal that names a missing grant | The package changed after its approval, or `approve` was left out | Install again with `replace: true` and `approve` |
| `two proto edges overlap along less than their definitions can split` | SolidCraft 0.62 refused a cut. Versions before 12 Dec 2026 cut the whole hull, and some cuts near the keel fail | Package and install the plugin again (it now cuts the hull in two first). If a cut still fails, change the draft by a few mm |
| `exhausted` (host calls) | More than 256 host calls in one run | Use `waterplane-job`, or fewer drafts (about 9 host calls for each draft) |

## Use

Make the upright hydrostatic table of a hull body. Drafts are in m. Write the table as CSV or JSON:

```bash
shipshape hydro design.sc --hull Hull --drafts 0.2:2.0:0.1 --out hydrostatics.csv
```

If the model axes are not the ship axes, give the map. For example, for a model with +Y forward
and the AP-baseline point at model (0, -500, 0) mm:

```bash
shipshape hydro design.sc --hull Hull --drafts 0.2:2.0:0.1 --forward +Y --up +Z --origin 0,-500,0
```

Make the Bonjean curves at stations (m from AP) and drafts (m):

```bash
shipshape bonjean design.sc --hull Hull --stations 0:30:3 --drafts 0.5,1.0,1.5 --out bonjean.csv
```

Set up the parameters, planes and construction boxes from a JSON file of principal dimensions
(m, degrees), then save the design:

```bash
shipshape setup new.sc --dims dims.json --n 10 --half-ends --waterlines 0.5,1,1.5,2 --buttocks 0.5,1,2 --save hull.sc
```

An appendage, such as a skeg or a rudder, is one more hull body: give it in `--hull`. An opening to
the sea, such as a moon pool or a sea chest, is a body that fills the opening. Give it in
`--openings` (HS-06). Each analysis cuts it out of the hull and then undoes the cut, so the design
does not change:

```bash
shipshape hydro design.sc --hull Hull Skeg --openings MoonPool --drafts 0.5:1.5:0.25 --out hydro.csv
```

Find the floating position for a displacement (t) and a centre of gravity LCG,TCG,KG (m, ship
frame), and make a GZ curve with free trim. `--point` gives the heel at which a point goes under:

```bash
shipshape equilibrium design.sc --hull Hull --displacement 113.4 --g 13.9,0,1.6
```

```bash
shipshape gz design.sc --hull Hull --displacement 113.4 --g 13.9,0,1.6 --heels 0:80:5 --point vent=20,-2.5,2.8 --out gz.csv
```

Find the range of waterlines for a displacement range (HS-08). Give the minimum, the maximum and
the step (t). With no `--g`, the ship floats at even keel. With `--g LCG,TCG,KG`, it trims freely
(TCG is not used). The table gives the drafts at AP, midship and FP, the trim, LWL, BWL, the ends
of the waterline and the LCB. `--save` also sketches the range on the design and saves it: one
profile sketch on the centreplane for each displacement (`SS_WL_<Δ>t`), and one body plan
sketch at midship (`SS_WL_body_plan`). The sketches are in the `Shipshape waterlines` folder.

```bash
shipshape waterlines design.sc --hull Hull --displacement 60 140 20 --g 15,0,1.6 --out waterlines.csv --save waterlines.sc
```

On the 100 ft hull, 5 waterlines take about 50 s at even keel and 110 s with free trim.

Make KN cross curves, a table of offsets, and tank calibration tables:

```bash
shipshape kn design.sc --hull Hull --displacements 60:160:20 --out kn.csv
```

```bash
shipshape offsets design.sc --hull Hull --stations 20 --dz 0.05 --top 2.0 --out offsets.csv
```

```bash
shipshape tanks design.sc --hull Hull --loading loading.json --out tanks.csv
```

Check a loading condition against IMO 2008 IS Code Part A, 2.2 (or `--criteria my-set.json`).
The loading file holds the items, tanks, conditions and downflooding points; see the docstring
of `shipshape.loading` for its format. The exit code is 1 when a criterion fails:

```bash
shipshape condition design.sc --hull Hull --loading loading.json --condition "Full load departure" --out result.json
```

To also check Part A, 2.3 (the weather criterion), use `--criteria is2008-general`. This set has
the checks of 2.2 and 2.3, the general criteria of Part A, chapter 2. Give the windage of the
deckhouses, masts and deck cargo in the loading file. The hull's own profile area comes from the
design:

```json
"weather": {"windage": [{"name": "Wheelhouse", "area": 18.0, "z": 4.6}], "bilge_keel_area": 1.2}
```

```bash
shipshape condition design.sc --hull Hull --loading loading.json --condition "Full load departure" --criteria is2008-general
```

The result gives lw1, lw2, θ0, θ1, θ2 and areas a and b for wind to each side. The worse side
counts. It gives a warning when B/d, KG/d or the roll period is outside the range of the tables
(2.3.5). The 100 ft hull has B/d = 5.6, so its roll angle θ1 must come from another method that
the Administration accepts. See `shipshape.weather` for the method.

Run Gate 1 and write the report:

```bash
shipshape gate1 --out docs/gate1-report.md
```

Run Gate 2 (about 3 minutes) and write the report:

```bash
shipshape gate2 --out docs/gate2-report.md
```

From Python:

```python
from shipshape import Cad, Hull, upright

with Cad.headless("design.sc") as cad:
    for row in upright(cad, Hull(bodies=["Hull"]), [0.5, 1.0, 1.5]):
        print(row.draft, row.volume, row.kb, row.bmt, row.notes)
```

To work in the open SolidCraft app instead of a headless one, use `Cad.connect(address, token)`.

## Conventions

- Ship frame: x forward from AP, y to port, z up from the baseline. `AxisMap` maps it to the model axes.
- SolidCraft lengths are in mm. Results are in m, m², m³, m⁴, t, t/cm and t·m/cm.
- Default density is 1.025 t/m³ (seawater). Use `--density freshwater` or a number.
- Cb, Cp, Cm and Cwp use LWL and BWL at each draft. Cm uses the section at midship
  (default: the middle of the waterline; set `--midship`).
- MCT uses BMl in place of GMl. The length is LBP when you give `--lpp`, else LWL.
- Heel is positive to starboard; trim is T_AP − T_FP, positive by the stern. GZ is positive when
  it turns the ship back to upright.
- GZ uses KG corrected for free surface: KG + ΣFSM / Δ.

## Limits

The results support design work. They are not from approved software. An independent check is
necessary before you submit results to class (spec R-09).

## Tests

```bash
python -m pytest -q
```

The tests start a headless SolidCraft. Set `SHIPSHAPE_SKIP_CAD=1` to skip the tests that need it.
The plugin spike tests are skipped until you build the spike (`spike/build.sh`).
CI runs the tests and the Gate 1 and Gate 2 reports on each push, and each week against the latest SolidCraft.
A pushed tag `v<plugin version>` makes a GitHub release with the plugin package (see [plugin/README.md](plugin/README.md), Releases).

## Layout

| File | Purpose |
| --- | --- |
| `src/shipshape/cad.py` | The one adapter to SolidCraft commands (spec R-01) |
| `src/shipshape/frame.py` | Ship frame and axis map |
| `src/shipshape/hullform.py` | Hull form setup |
| `src/shipshape/hydrostatics.py` | Upright hydrostatics and Bonjean curves |
| `src/shipshape/testbodies.py` | Box barge and exact Wigley hull, with closed forms |
| `src/shipshape/step.py` | Small STEP writer for exact test bodies |
| `src/shipshape/stability.py` | Equilibrium, GZ, KN, immersion angles, a condition end to end |
| `src/shipshape/loading.py` | Items, tanks, fills, calibration tables, loading conditions |
| `src/shipshape/criteria.py` | Criteria sets and checks |
| `src/shipshape/offsets.py` | Table of offsets and station integration |
| `src/shipshape/waterlines.py` | A displacement range, its range of waterlines, and sketches of them (HS-08) |
| `src/shipshape/validation.py` | Gate 1 and Gate 2 reports |
| `src/shipshape/cli.py` | Command line |
| `spike/` | The plugin spike: a Rust command plugin for SolidCraft 0.62 (see [spike/README.md](spike/README.md)); `spike/package.sh` makes the zip to install; `spike/shipshape-spike/icons/` has the entry icons |
| `tests/data/hull-100ft.sc` | The 100 ft test hull (11-station loft, DWL 1200 mm; +Y forward) |
| `src/shipshape/meshcheck.py` | Hydrostatics from a clipped triangle mesh, the independent check for the real hull |
