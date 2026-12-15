# The entry dialogs

This document tells how the dialogs of the `shipshape` plugin entries are set out, and how
their units work. SolidCraft 0.62 and 0.64 have all the dialog functions that this document
uses ([SolidCraft plugins.md](https://github.com/tangency-labs/solidcraft/blob/v0.62.0/docs/plugins.md#headings-folding-sections-units-and-help-links)).

## Sections

Each dialog has sections. Each section has a heading. Click a heading to fold the section.
SolidCraft opens all the sections each time that it opens the dialog. A folded field keeps its
value, and the plugin gets it.

The sections are in this order:

1. The hull and the water (**Hull bodies**, **Water density**).
2. The inputs of the analysis, in the order that you think of them. For example, in
   **Propulsion**: method, draft or loading condition, speeds, appendages, propeller, shaft
   and gearbox, fuel and range.
3. **Results**: the note, the drawings and the files.
4. **Hull axes and origin**: **Forward is**, **Up is**, **Origin** and the AP and baseline
   origin. You seldom change these ([extents.md](extents.md)).
5. **Units (from Drawing units)**: the unit choices (below).

Some fields show only when they apply. A hidden field is not sent, and the plugin uses its
default:

| Entry | Field | Shows when |
| --- | --- | --- |
| Hull setup | **Bilge radius** | **Starting section** is Round bilge |
| Hull setup | **Chine height** | **Starting section** is Single chine or Double chine |
| Hydrostatics | **Side view from**, **Design displacement for the DWL** | **Drawing: side view** is on |
| CFD | The case inputs (runs, mesh, files) | **Step** is Make the OpenFOAM case |
| CFD | **Design speed for the mesh study** | **Step** is Make the OpenFOAM case and **Mesh study** is on |
| CFD | The drawings | **Step** is Read the results of a case |
| Damage stability | **Displacement**, **KG**, **LCG**, permeability, centres, margin | **Analysis** is Floodable length curve |
| Damage stability | **Damage case**, heels, flooding points | **Analysis** is Damage case |
| Loading report | **Criteria**, **Booklet: damage cases**, file name, **Write the files** | **Booklet** is on |
| Bonjean curves | **Sheet**, **Table of areas** | **Make the drawing** is on |
| Baseline | **Loading conditions**, **Criteria**, heels | **Action** is Save |
| Baseline | **Baseline JSON** | **Action** is Import |
| Baseline | **File name for Export** | **Action** is Export |
| All with hull axes (not Hull setup) | **AP, baseline origin x, y, z** | **Origin** is Given here ([extents.md](extents.md)) |
| Drawing units | The hull, axes, origin, length, height and box | **Analysis extents** is The model's extents or Given here (origin: Given here) |
| Hydrostatics | **First draft**, **Last draft** in mm, or in % | **Give the drafts as** |
| Lines plan drawing, Export lines, Bonjean curves | LBP, spacings, DWL, highest draft in mm, or in % | **Give the lengths as** |

A field shows or hides only on a check box or a choice, never on a text field. The draft (in
**Resistance**, **Propulsion** and **CFD**) and the displacement and centres (in **Stability**
and **Planing**) always show: a **Loading condition** overrides them. The draft comes before
the loading condition. In v0.5.0 these fields showed only when the loading condition was
exactly empty, so a space, or a condition kept from an earlier run, hid the draft (fixed in
v0.5.1). `tests/test_plugin_dialogs.py` checks this rule.

Some fields are grey when they do not apply: the thrust line of **Planing** in the simple case,
and **Rail sketches start with** in **Hull loft** when **Keel rail** is off.

## Units

**Drawing units** sets the units for all of the design:

- **Lengths**, **Masses** and **Offsets and plate thickness**: the units on the Shipshape
  drawings, and the default unit choices of the dialogs (below).
- **Design units**: the length unit of SolidCraft for this design (the model, the SolidCraft
  dialogs, and the mm fields of the Shipshape dialogs). The default, **Same as Lengths**, sets
  m or ft. You can select mm, cm, m, in or ft, or **Do not change**. It is the same as
  Change Design Units in SolidCraft, and Undo removes it.

When the Drawing units dialog opens, it shows the settings that the design has now.

## The dialogs remember the last inputs

Each analysis, drawing and export entry keeps the inputs of its last run in the design (the
plugin file `inputs/<entry>.json`). The next time that you open its dialog, the fields show
these values. Each design has its own values.

- Numbers in m, t and m² are kept in these units, and the dialog shows them in the units of
  its unit choices. Thus a displacement of 50 t shows as 49.21 LT when Masses is LT.
- Hull bodies and other picks are not kept. Neither are actions (Remove, the baseline Action,
  the Replace mode, the JSON data) and the switches that write files.
- A run with no note and no drawing does not change the design (spec Q-01), so it keeps no
  inputs. Hull setup, Hull loft, Lines plan drawing and Arrangement drawing always keep them.
- The entries that edit the loading data (weight items, tanks, conditions, windage items,
  assembly roles, baselines) do not keep inputs.
- To stop this for a design, set **Dialogs remember the inputs of the last run** off in
  **Drawing units**. The dialogs then open with the defaults of the plugin.

A run from a script or an agent gets the kept values too, for each input that it leaves out.
To get the plugin defaults, give the inputs, or set the option off.

There are two kinds of number with a unit in the dialogs:

- **A length in mm** (drafts, Lpp, spacings, plate thicknesses, origin): SolidCraft shows it in
  the design's units (Design units in SolidCraft), and you can type a unit or arithmetic, for
  example `12 ft` or `3/8 in`. The plugin gets mm.
- **A number in m, t, m² or kW** (main dimensions, centres, masses, areas, powers): the number
  follows a unit choice in the **Units** section of the same dialog:

  | Choice | Values | Its default |
  | --- | --- | --- |
  | **Lengths** (`length_unit`) | m, cm, ft | **Lengths, heights and centres** of Drawing units |
  | **Masses** (`mass_unit`) | t, kg, LT | **Masses and displacement** of Drawing units |
  | **Areas** (`area_unit`) | m², cm², ft² | ft² when the lengths are in ft, cm² when they are in cm, else m² |
  | **Powers** (`power_unit`) | kW, W | W when **Forces and powers** of Drawing units is "N and W", else kW |

  The dialog shows the unit after each number. Run **Drawing units** once, and the dialogs
  use its units. You can change a unit choice for one run.

Text fields with distances (custom stations, more waterlines and buttocks, bulkheads, inner
decks, arrangement sections) follow **Lengths** too. The line under the field tells the unit.

These fields do not change: water and content density (t/m³), free surface moment (t·m),
speeds (kn), angles (°), percentages, and the mass of an assembly mass item (kg).

The calculations, the replies and the notes stay in SI. The lengths of the notes stay in m.

### Scripts and agents

A run from a script, the CLI or an agent gets the same unit choices. SolidCraft runs the dialog
hook before the entry, and the hook adds each unit choice that the run does not give. Thus in a
design whose drawing units are ft, `stab-gz` with `kg_m: 3` reads 3 ft. To give SI numbers in
such a design, give the units in the run: `"length_unit": "m", "mass_unit": "t", "area_unit": "m²"`.
In a design with SI drawing units (the default), nothing changes.

## How to change a dialog

`plugin/dialogs.py` writes the layout into `plugin/shipshape/plugin.json`:

- `LAYOUT` gives the sections of each entry and the fields in each section. "Results",
  "Hull axes and origin" and "Units" are added for the fields that they name.
- `VISIBLE_WHEN` and `ENABLED_WHEN` give the conditions.
- A number field in m, t or m² gets its unit choice. It must have no default, or the default 0.
- A new field that `LAYOUT` does not name stays after the field that is before it.

After you add or change a field, run:

```
python3 plugin/dialogs.py apply
```

It also writes `plugin/shipshape-src/src/dialog_units.json`, the table of the fields that follow
each unit choice. The plugin uses this table to change the numbers to SI (`src/dialog.rs`), so
build the plugin again. `tests/test_plugin_dialogs.py` fails when the files are not as `apply`
writes them.

SolidCraft refuses a `plugin.json` larger than 128 KiB. `apply` writes each field on one line to keep the file small (about 81 KiB now, 123 KiB with 2 spaces for each level) and the diffs short. After a merge conflict in `plugin.json`, take the other branch's file and run `apply`.
