# Plugin entries in v0.9.0: merged entries

SolidCraft permits 32 entries in a plugin. Shipshape 0.8.0 used all 32. Shipshape 0.9.0 merges
entries that work on the same data, so that it has 26 entries and 6 free slots for new commands.
This is the last large change to the entry dialogs before Shipshape 1.0.

## Old and new entries

| Entry before v0.9.0 | Entry from v0.9.0 | Field to add |
| --- | --- | --- |
| `weight-item` | `loading-item` | `"kind": "weight"` (the default) |
| `tank` | `loading-item` | `"kind": "tank"` |
| `condition` | `loading-item` | `"kind": "condition"` |
| `windage-item` | `loading-item` | `"kind": "windage"` |
| `compartment` | `loading-item` | `"kind": "compartment"` |
| `assembly-weights` | `assembly` | `"action": "weights"` (the default) |
| `assembly-role` | `assembly` | `"action": "role"` |
| `baseline-compare` | `baseline` | `"action": "compare"` |
| `cfd-case`, `cfd-import` (before v0.5.0) | `cfd` | `"step": "case"` or `"step": "import"` |

All other fields keep their names, units and meanings. For example, the compare still takes the
baseline name in `baseline`, and a tank still takes `density_t_m3` and the box fields.

## What stays the same

- **Saved designs.** The loading data (items, tanks, conditions, windage items, compartments and
  damage cases), the roles of the components, the baselines and the kept tables are the same data
  as before. The merged entries read and change the data that 0.8.0 and earlier saved. The test
  `tests/test_plugin_saved.py` opens a design that Shipshape 0.8.0 saved and runs the merged
  entries on it.
- **Kept inputs.** When a design has no kept inputs of `assembly` or `baseline` yet, their dialogs
  open with the kept inputs of `assembly-weights` or `baseline-compare`.
- **Table export.** The tables of the merged entries keep the names of the former entries:
  `assembly-weights`, `baseline-compare` (and `cfd-import`). The file names of `export-tables` do
  not change, and **Analyses** takes the same names.
- **Python.** The Python commands (`shipshape assembly`, `shipshape baseline`, `shipshape compare`,
  and the loading JSON file) do not change.

## What you must change

- **Scripts and agents** that run the plugin: use the new entry name, and add the field `kind` or
  `action` from the table. SolidCraft has no aliases for entry names, so a run of an old entry
  name fails with "no entry". SolidCraft also does not send a field that the dialog hides, so
  give `kind` or `action` in each run (only `"kind": "weight"` and `"action": "weights"` are
  defaults).
- **Toolbar buttons** of the old entries: put the new entry on the toolbar.

## The dialogs

- **Loading item**: **What to add, change or remove** (weight item, tank, loading condition,
  windage item or compartment) is the first field. The dialog then shows only the fields of that
  kind. **Name**, **Remove it** and **Body** are shared. **Battery** shows for a weight item (a
  battery pack) and for a compartment (a battery space).
- **Assembly**: **Action** "Weights" (the weight groups, the hull and the floating position) or
  "Role" (the role of one component).
- **Baseline**: **Action** "Save", "Import", "Export", "Remove", "List" or "Compare".

## Dialog hook for kept inputs (fix)

Before v0.9.0, nine entries kept their inputs but had no dialog hook, so their dialogs did not
open with the kept inputs: `hull-loft`, `cfd`, `iso-12217`, `loading-report`, `export-lines`,
`bonjean`, `lines-drawing`, `tank-table`, and the former `assembly-weights` and
`baseline-compare`. From v0.9.0 each entry that keeps its inputs has the hook
(`plugin/dialogs.py` reads the list in `src/dialog.rs`). Scripts that leave out an input of these
entries now get the input of the last run, as for the other analyses. Drawing units can turn
this off (**Dialogs remember the inputs**).
