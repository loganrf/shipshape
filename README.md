# shipshape

shipshape does naval architecture on the exact B-rep of a SolidCraft design. It is the Python
prototype (phase 1) of the SolidCraft marine architecture plugin. The specification is the
"SolidCraft marine architecture plugin: specification and feasibility" document.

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
| HS-04 | `hydrostatics.bonjean`: Bonjean curves and the sectional area curve | Done |
| Q-07 | `shipshape hydro` on the 100 ft hull, checked against a clipped mesh | Pass |
| V-01, V-02 | `shipshape gate1`: box barge and Wigley hull against closed forms | Pass |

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
first use. If SolidCraft 0.62 or newer is installed, the package uses that installation.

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

Run Gate 1 and write the report:

```bash
shipshape gate1 --out docs/gate1-report.md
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

## Limits

The results support design work. They are not from approved software. An independent check is
necessary before you submit results to class (spec R-09).

## Tests

```bash
python -m pytest -q
```

The tests start a headless SolidCraft. Set `SHIPSHAPE_SKIP_CAD=1` to skip the tests that need it.
The plugin spike tests are skipped until you build the spike (`spike/build.sh`).
CI runs the tests and the Gate 1 report on each push, and each week against the latest SolidCraft.

## Layout

| File | Purpose |
| --- | --- |
| `src/shipshape/cad.py` | The one adapter to SolidCraft commands (spec R-01) |
| `src/shipshape/frame.py` | Ship frame and axis map |
| `src/shipshape/hullform.py` | Hull form setup |
| `src/shipshape/hydrostatics.py` | Upright hydrostatics and Bonjean curves |
| `src/shipshape/testbodies.py` | Box barge and exact Wigley hull, with closed forms |
| `src/shipshape/step.py` | Small STEP writer for exact test bodies |
| `src/shipshape/validation.py` | Gate 1 report |
| `src/shipshape/cli.py` | Command line |
| `spike/` | The plugin spike: a Rust command plugin for SolidCraft 0.62 (see [spike/README.md](spike/README.md)) |
| `tests/data/hull-100ft.sc` | The 100 ft test hull (11-station loft, DWL 1200 mm; +Y forward) |
| `tests/meshcheck.py` | Hydrostatics from a clipped triangle mesh, the independent check for the real hull |
