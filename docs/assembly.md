# Analysis of an assembly (phase 6)

As of 13 Dec 2026. Phase 6 steps A1 (Python) and A2 (plugin entries `assembly-role` and
`assembly-weights`) are done. The plan is in the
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

In the plugin: **Assembly role** for each component, then **Weights from assembly**. In the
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

## Plugin

The plugin host allows the commands that A2 uses (`component.list`, `component.metadata`,
`component.metadata.set`, `solid.box`, `solid.combine`, `solid.remove`, `body.rename`).
`tests/test_plugin_assembly.py` compares the plugin with Python on the V-10 barge and on the
envelope from plates: the weight groups agree to 1e-9, and the floating position to 0.2 mm.

## Validation: V-10

`tests/test_assembly.py`: a 20 x 6 x 3 m box barge as an assembly. It has a box envelope
(BOM type `reference`), 10 mm steel plates with a bulkhead, and a 1.5 t mass item placed two
times.

| Check | Limit | Result |
| --- | --- | --- |
| Lightship mass and centre against a hand calculation | 0.1 % | Pass |
| Equilibrium draft against the closed form of a box | 1 mm | Pass |
| The same with the envelope made from the plates (command line) | 1 mm | Pass |

## Not done yet

- A leak check that finds the position of a gap. A1 lists the compartments only.
- A tolerance that closes small gaps (the `offset` option of `solid.combine`).
- Baseline and compare (step A3), windage and inertia (step A4).
- A test on a curved hull of plates.
