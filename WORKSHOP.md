# Shipshape

**Human Note: This is AI slop, full stop. I started this project to assist with my other personal projects, but do not take it as a polished product or trust it implicitly for any use-case.**

**Provenance:** an AI model (Claude, from Anthropic, through Claude Code) wrote almost all of the
code, tests and documents in this repository (86 of the 89 commits to 16 Dec 2026). Logan gave the
requirements and the decisions, and reviewed and merged the pull requests. Do not use the results
for design approval, class, flag or safety decisions without an independent check.

Shipshape does naval architecture on the exact B-rep of a hull body in SolidCraft. It measures
the solid itself: no offsets table and no second hull model.

![Shipshape: a hull, its lines plan, GZ curve and hydrostatic curves](docs/img/workshop-cover.png)

## What it does

Each item is a command under **Plugins › Shipshape**.

- **Hull form:** Hull setup and Hull loft make a starting hull from dimensions and section
  sketches. Hydrostatics gives the upright hydrostatic table and curves (displacement, KB, BM,
  LCB, LCF, TPC, MCT, form coefficients), and Bonjean curves.
- **Weights and loading:** weight items, tanks, compartments, windage items, loading conditions,
  a lightship and KG estimate, and weights from the roles of an assembly.
- **Stability:** GZ curve and IMO 2008 IS Code Part A 2.2 criteria with free trim, the weather
  criterion, KN cross curves, damaged stability and floodable length, and ISO 12217 for small
  craft.
- **Resistance and power:** calm-water resistance and effective power (Holtrop and Mennen, DSYHS,
  van Oortmerssen), planing hulls (Savitsky), propulsion, power and range, and an OpenFOAM case
  with the import of its results.
- **Drawings and files:** lines plan, arrangement drawing, tank calibration tables, loading
  conditions report, and DXF, offsets CSV, STL, CSV and JSON exports.
- **Units:** Drawing units sets the units of length, mass, force and power for the dialogs and
  the sheets (for example m, cm, ft, t, kg, kW and W), for ships and for small USVs and ROVs.

## Pictures

![Lines plan](docs/img/sheet-lines-plan.png)

![Stability: GZ curve and IS Code criteria](docs/img/sheet-stability.png)

![Hydrostatic curves](docs/img/sheet-hydrostatics.png)

![Resistance and effective power](docs/img/sheet-resistance.png)

![Loading conditions](docs/img/sheet-loading.png)

![Tank calibration tables](docs/img/sheet-tank-tables.png)

![Arrangement drawing](docs/img/sheet-arrangement.png)

![Hull setup and Hull loft](docs/img/hull-setup-loft.png)

## SolidCraft versions

The Workshop package is for the newest SolidCraft version that Shipshape supports. Each
[GitHub release](https://github.com/loganrf/shipshape/releases) also has one package for each
supported SolidCraft version (`shipshape-plugin-<version>-solidcraft-<major.minor>.zip`). If your
SolidCraft is older, install the package for your version from the release. The supported versions
are in the [README](https://github.com/loganrf/shipshape#readme).

## What it asks for

- One folder, **exports**, with read and write access. The plugin writes its DXF, CSV, JSON, STL
  and OpenFOAM files there, and reads the OpenFOAM results back from there.
- No network access, no settings, no other plugins.
- The commands that it calls act on the open design only.

## Limits

The results support design work. They are not from approved software. Do an independent check
before you submit results to class or to an Administration.

## Help and source

- How to do each task: [docs/workflows.md](https://github.com/loganrf/shipshape/blob/main/docs/workflows.md).
- Inputs, outputs, method and limits of each analysis:
  [docs/analyses.md](https://github.com/loganrf/shipshape/blob/main/docs/analyses.md).
- Problems: [GitHub issues](https://github.com/loganrf/shipshape/issues).
- Licence: MIT.
