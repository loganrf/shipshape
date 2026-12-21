# Analysis of an assembly (phase 6)

As of 14 Dec 2026. Phase 6 steps A1 (Python) and A2 (plugin entries `assembly-role` and
`assembly-weights`) are done. Step A3 (baseline and compare: Python, and the plugin entries
`baseline` and `baseline-compare`) is done. Step A4 (windage from the assembly, the inertia of
the lightship, and the appendages in the resistance) is done. Step A5 (the drawings) is done.
In v0.9.0 the plugin entries became `assembly` (actions **Weights** and **Role**) and `baseline`
(action **Compare**); see [entries-0.9.md](entries-0.9.md). The plan is in the
scope document "Shipshape: analysis of SolidCraft assemblies (scope)".

A detailed design is an assembly: components (sub-assemblies) that hold bodies, and each
body has a physical material. `shipshape.assembly` reads the assembly and gives the other
analyses two things:

- the hull: the `envelope` and `appendage` bodies, with the `opening` bodies (HS-06);
- the lightship: a weight line for each body that has mass, grouped by top-level
  sub-assembly.

The analyses themselves do not change.

## Roles

A role is the component property `shipshape.role`. Set it in SolidCraft with Part
Properties, or with `component.metadata.set`. A component with no role takes the role of
its parent. A list (`envelope,weight`) gives a body more than one role.

| Role | Buoyancy | Mass |
| --- | --- | --- |
| `envelope` | Yes | No |
| `weight` | No | Yes, from the material of the body |
| `mass-item` | No | Yes, from the property `shipshape.mass_kg`, one value for each placement |
| `appendage` | Yes | Yes, from the material |
| `tank` | No | No (the contents come from the loading condition) |
| `opening` | Removes volume | No |
| `windage` | No | No |
| `ignore` | No | No |

A `mass-item` has its centre at `shipshape.cg_mm` (x,y,z in mm, in the axes of the
component). If this property is not set, the centre is the centre of the component's bodies.

The weight groups are the top-level sub-assemblies. A body of the design itself is in a
group with the name of the design.

## Warnings

Shipshape gives a warning for:

- a closed body with no role (it is used as `weight`);
- an open body with no role (it is not used);
- a body with the material `Default` (SolidCraft gives 1.29 g/cm³ to a body with no material);
- an open body with the role `weight` (SolidCraft gives no mass for an open body);
- a `mass-item` with no `shipshape.mass_kg`.

A role that is not in the table stops the run.

## Envelope from plates (AS-11)

A hull of plates and frames has no closed hull body. `make_envelope` makes one:

1. A box round the plates (200 mm margin) is cut by the plates. This gives the outside air
   and one piece for each closed compartment.
2. The outside piece touches the sides or the bottom of the box.
3. A second box, cut by the outside piece, is the envelope.

The envelope goes to the outer face of the shell, thus the displacement includes the shell.
The result also lists the compartments, with volume and centre.

For an open deck, give `cap` (m above the baseline). The cap must be at the top of the side
plates or below it. If the cap is above the top of a side plate, the outside air goes over the
plate into the hull and the compartment is lost.

**A gap between two plates lets the outside air into a compartment.** That compartment is then
not in the envelope. In the test, a 30 mm gap at the bow end of one side plate removed the
forward compartment. Look at the list of compartments after each run. If a compartment is
missing, look for a gap at the joints of its plates.

## SolidCraft facts

Found with SolidCraft 0.62.0, headless, 13 Dec 2026:

- `inspect.measure` gives the material, the mass and the centre (world axes) of each body,
  also for a body in a moved component.
- A second placement of a component has body names with the occurrence path:
  `Battery (Electronics:2)`, `Lidar (Electronics:2/Sensors:1)`.
- `assembly.mass_properties` counts components with the BOM type `reference`.
  `component.properties` and `assembly.bom` do not. Shipshape uses `inspect.measure` and the
  roles, not the BOM type.
- `component.physical_override` does not change the mass in any of these commands. Thus a
  bought part uses `shipshape.mass_kg`.
- `solid.boundary_fill` cannot fill the inside of a hollow body, so the envelope uses two
  cuts.

## Use

In the plugin: **Assembly**, action **Role**, for each component, then **Assembly**, action **Weights**. In the
other entries, leave **Hull bodies** empty to use the envelope.

In Python:

```bash
shipshape assembly design.sc --out assembly.json
```

```bash
shipshape assembly design.sc --envelope-from "Hull structure" --cap 1.2 --out assembly.json
```

```bash
shipshape assembly design.sc --loading loading.json --write-loading new.json
```

`--role "Component=role"` sets a role in place of the property. `--write-loading` writes the
weight groups as lightship items (`Assembly: <group>`), takes the items of the lightship
estimate out of each condition, and adds the condition "Lightship (assembly)". The run also
gives the floating position of the lightship (draft, trim, heel, GMt), unless `--no-afloat`.

## Inertia of the lightship (AS-07)

The assembly also gives the inertia of the lightship:

- the inertia tensor about the centre of the lightship, in ship axes (t·m²);
- the radii of gyration kxx (roll), kyy (pitch) and kzz (yaw): k = √(I / m);
- a roll period T = 2π·kxx / √(g·GMt), when the lightship floats with a positive GMt.

Each body with a material gives its own tensor (SolidCraft `component.properties`). Shipshape
moves it to the centre of the lightship (parallel axis). A `mass-item` gives the tensor of its
bodies, scaled to the mass that you typed. A `mass-item` with no body volume is a point mass:
a warning gives its name. Its own inertia is then zero.

The roll period has no added mass of the water. The real period is longer. The weather
criterion does not use this period: it uses the 2.3.4 formula, or the **Roll period** that you
type.

In the plugin, **Assembly** (action **Weights**) shows the radii of gyration and the roll period in its
note. In Python, `shipshape assembly` prints them and writes `inertia` in the JSON.

## Windage from the assembly (AS-10)

The weather criterion (IS Code 2.3) needs the lateral windage area above the waterline, its
centre height, and the centre height of the area below the waterline. Set **Windage from the
assembly** in **Weather criterion settings** (loading JSON: `"weather":
{"windage_from_assembly": true}`). The criterion then uses the side silhouette of the design in
place of the hull's profile.

![Windage from the assembly: the side silhouette, split at the waterline.](img/assembly-windage.svg)

1. The bodies are the hull bodies and the bodies with the role `envelope`, `weight`,
   `mass-item`, `appendage` or `windage`. A `windage` body has no mass, so use this role for a
   sail, an awning or a screen that you model only for its area.
2. SolidCraft `inspect.silhouette` gives the side view of these bodies as pixels, 1024 rows
   high.
3. Shipshape splits each pixel column at the waterline of the equilibrium (with its trim), and
   adds the area and the moment above and below.

A body behind a larger body does not add area. The windage items that you type are added to the
silhouette: do not type an item for a body that is in the design.

The error is about half a pixel at each edge. On the test barge (8.7 m high, a pixel of about
8.5 mm), the area is within 0.5 % of the hand value.

## Appendages in the resistance

`shipshape resistance` with no `--hull`, and the plugin `resistance` with no **Hull bodies**,
use the assembly:

- the hull is the `envelope` bodies;
- the appendages are the `appendage` bodies. Their wetted area below the waterline is SAPP.

`--appendages`, `--sapp`, **Appendage bodies** or **Appendage wetted area** replace the
`appendage` bodies. All appendages use one form factor 1+k2.

## Drawings (step A5)

Three drawings show the assembly. The drawing units (**Drawing units**) apply to the masses
and lengths.

| Drawing | Entry and field | Contents |
| --- | --- | --- |
| Shipshape assembly | **Assembly** (action **Weights**), **Drawing: table** | The weight table: one row for each weight group and the lightship (number of bodies and items, mass, % of the lightship, LCG, TCG, VCG). Under it: the floating position, the radii of gyration and the roll period, the envelope, and the warnings |
| Shipshape compare | **Baseline** (action **Compare**), **Drawing: table** | The weight groups (baseline, assembly, change, flag), the loading conditions (8 quantities for each condition), the criteria (value and result, baseline and assembly), and the notes |
| Shipshape arrangement | **Arrangement drawing**, **Sub-assemblies** (on by default) | A thin box round the bodies of each weight group, with its name and mass, and a circled cross at its centre of gravity, in the profile and the plan |

In the arrangement, a weight group replaces the lightship items of the same group (the
`Assembly: ...` and `Estimate: ...` items): their crosses are not drawn. A design with no roles
has no sub-assemblies. A weight group with no body (a `mass-item` with no body) shows only its
name and centre.

## Baseline and compare (AS-08, AS-09)

Use the compare to see how far the detailed assembly is from the abstract design.

1. Make the abstract design: a hull body and loading data with an estimate of the lightship.
   Give each lightship item a `weight_group` with the name of the top-level sub-assembly that
   will replace it. An item with no `weight_group` uses its name, without the prefix
   `Estimate: ` or `Assembly: `.
2. Keep a baseline. It holds the inputs (the loading data and the criteria) and the result of
   each condition (displacement, draft, trim, heel, GMt, KG, maximum GZ and its angle, and
   each criterion).
3. Make the assembly. Then compare the assembly with the baseline.

In the plugin:

1. Run **Baseline (save, import, export)** with the action **Save**. Give a name and the hull
   bodies of the abstract design. The entry runs each loading condition (or the ones that you
   give) and keeps the result in the design, as the file `baselines/<name>.json`.
2. Make the assembly and give the roles (**Assembly**, action **Role**).
3. Run **Baseline**, action **Compare**. The result is in the note "Shipshape: compare with
   baseline". Select **Write the report to the export folder** to also get
   `compare-<name>.md` and `compare-<name>.json`.

In Python:

```bash
shipshape baseline design.sc --hull Hull --loading loading.json --name Concept --out baseline.json
shipshape compare design.sc --baseline baseline.json --report compare.md --out compare.json
```

The baseline JSON is the same in the plugin and in Python. To use a Python baseline in the
plugin, paste its JSON in **Baseline JSON** and use the action **Import**. To use a plugin
baseline in Python, use the action **Export**: the entry writes `baseline-<name>.json` in the
export folder.

The compare runs the conditions of the baseline again on the hull of the assembly. In each
condition, a weight group of the assembly replaces the baseline items of that group. The
deadweight items and the tank fills do not change.

- A baseline group with no sub-assembly of that name is "not modelled". Its baseline value
  stays in the conditions. Thus you can compare before the assembly is complete.
- A sub-assembly with no baseline group is "new". It is added to the lightship.
- When the volume or the area of the hull changes, a note tells you.

The report has three tables: weight groups, conditions and criteria. A change larger than a
limit gets a flag:

| Quantity | Default limit | Option |
| --- | --- | --- |
| Mass of a weight group, and of the lightship | 5 % of the baseline lightship mass | `--limits mass=5` |
| Draft | 0.05 m | `--limits draft=0.05` |
| GMt | 10 % of the baseline GMt | `--limits gmt=10` |
| A criterion that passed and now fails | Always a flag | - |

The default limits have no reference. Set your own limits. `shipshape compare` gives exit code 1
when there is a flag. In the plugin, the draft limit is in mm.

The plugin compares with the built-in criteria (`is2008-2.2` and `is2008-general`) or a user set.
A baseline keeps a user set itself, so a Python baseline with a criteria file can go into the
plugin (v0.9.0).

A baseline runs the GZ curve of each condition. On the 100 ft hull, one condition takes about
2 minutes. Give only the conditions that you need.

## Plugin

The plugin host allows the commands that A2 uses (`component.list`, `component.metadata`,
`component.metadata.set`, `solid.box`, `solid.combine`, `solid.remove`, `body.rename`).
`tests/test_plugin_assembly.py` compares the plugin with Python on the V-10 barge and on the
envelope from plates: the weight groups agree to 1e-9, and the floating position to 0.2 mm.

Step A3 adds `storage.delete_blob` to the allowed commands. The baselines are plugin files in
the design (`storage` interface, `put-blob` and `get-blob`). A plugin file name takes only
letters, digits, `-` and `_`: the plugin writes any other character of a baseline name as `.`
and two hex digits (`Concept 2` is `baselines/Concept.202.json`).
`tests/test_plugin_compare.py` compares the plugin with Python: the baseline (groups to 1e-9,
draft, trim and GMt to 0.2 mm, the same criteria results), the flags, and the files.

Step A4 adds `inspect.silhouette` to the allowed commands. `tests/test_plugin_assembly_a4.py`
compares the plugin with Python: the inertia and the radii of gyration (1e-9), the weather
criterion with the windage from the assembly (1e-5), and the resistance with the `appendage`
bodies.

## Validation: V-10

`tests/test_assembly.py`: a 20 x 6 x 3 m box barge as an assembly. It has a box envelope
(BOM type `reference`), 10 mm steel plates with a bulkhead, and a 1.5 t mass item placed two
times.

| Check | Limit | Result |
| --- | --- | --- |
| Lightship mass and centre against a hand calculation | 0.1 % | Pass |
| Equilibrium draft against the closed form of a box | 1 mm | Pass |
| The same with the envelope made from the plates (command line) | 1 mm | Pass |

## Validation: V-11

`tests/test_compare.py` (Python) and `tests/test_plugin_compare.py` (plugin): a baseline of the
abstract box barge, with lightship items equal to the weight groups of the V-10 assembly. The
compare of the assembly with that baseline gives zero change (1e-6) and no flag. The baseline is also written to JSON and read again first. Other
tests check a group that is not modelled, the flags (mass, draft, GMt and a GM0 criterion that
fails), a hull change, and the command line.

## Validation: A4

`tests/test_assembly.py` and `tests/test_assembly_a4.py`: the V-10 barge with a deckhouse
(`mass-item`, 6 t), a mast (`windage`, no mass) and a steel rudder below the hull
(`appendage`).

| Check | Limit | Result |
| --- | --- | --- |
| Inertia tensor and kxx against a hand calculation | 1e-3 | Pass |
| Silhouette area above and below the waterline against the boxes, level and at 0.4 m trim | 0.5 % | Pass |
| Centre height of the silhouette above the waterline | 0.02 m | Pass |
| lw1 = P·A·Z / (1000·g·Δ) from the silhouette | 1e-6 | Pass |
| SAPP of the rudder on a Wigley hull against the area of the box | 0.1 % | Pass |

## Not done yet

- A leak check that finds the position of a gap. A1 lists the compartments only.
- A tolerance that closes small gaps (the `offset` option of `solid.combine`).
- Added mass in the roll period.
- A test on a curved hull of plates.
