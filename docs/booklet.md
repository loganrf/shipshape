# Stability booklet (v0.5.0, step B1)

As of 14 Dec 2026. Plan: [stability-plan.md](stability-plan.md). Spec: SB-01.

The plugin makes a stability booklet: one drawing with a sheet for each part, and one PDF file
of all the sheets in the plugin's export folder.

**Limit:** the booklet supports design work. It is not approved by an administration, and it
is not from approved software (spec R-09). Before you use it on a ship, an approved booklet must
replace it.

## Usage

1. Make the loading conditions (**Weight item**, **Tank**, **Loading condition**, or
   **Loading data** from JSON). For damage cases, make the compartments and the cases
   (**Compartment**).
2. Run **Loading conditions report** (`loading-report`) and set **Stability booklet (PDF)**.
3. Select the **Criteria** (IS Code 2.2, or 2.2 and 2.3) and, if necessary, **Booklet: damage
   cases**.
4. Give the **Booklet file name** (default `stability-booklet`). The plugin writes
   `<name>.pdf` in the export folder that you approved at install. Set **Write the files** off
   to make only the drawing.

The run is a long job: it calculates the stability of each condition, the hydrostatic table,
the KN table, the tank tables and the damage cases.

## Contents

| Sheet | Content | Entry that makes the same sheet |
| --- | --- | --- |
| 1 | Cover: particulars, a table of the conditions (Δ, T, trim, KG with free surface, GMt, criteria), a table of the damage cases, the contents and the instructions to the master | - |
| 2 | Hydrostatic table and curves: 12 drafts from 0.6 × the smallest draft of the conditions to 1.15 × the largest | `hydro-table` |
| 3 | KN cross curves and table: 5 displacements from 0.8 × the smallest to 1.1 × the largest, heels 0° to 80° | `kn-table` |
| 4 and on | Tank calibration tables (10 steps), when there are tanks | `tank-table` |
| next | The loading conditions and the weights | `loading-report` |
| one for each condition | GZ curve, GZ table and the criteria | `stab-gz` |
| last | Damage cases (at most 3 on the sheet; the cover lists all), at the condition with the largest displacement | `damage-stability` |

The cover table and each sheet use the units of **Drawing units**.

Battery craft (EL4): when the loading data has battery items (weight group battery), the cover
has a table "Battery items" (name, mass, LCG, VCG, chemistry, energy). **Booklet: battery
standards** is a text that goes on the cover as given, for example "ABS Rules, Part 4, Chapter 8".
Shipshape does not check the installation against it. The reply has `battery` and `standards`.

## How the PDF is made

A plugin cannot give `drawing.export` a file path: the command has no folder grant. A plugin
can get each sheet as SVG text. The SVG of a SolidCraft sheet is paths only (the text is glyph
outlines), and one command result can be at most 1 MiB. Thus the booklet keeps the text of its
notes and tables in their own symbols. Before the export of a sheet, the plugin removes these
symbols from the sheet. It puts them back after the export. `plugin/shipshape-src/src/pdf.rs` changes each sheet into a PDF page of vector paths:

- The path commands M, L, Q, A and Z become the PDF operators m, l, c and h (a quadratic
  becomes a cubic; an arc becomes cubics of 90° or less).
- Fill and stroke colour, stroke width and dash pattern are kept. Round caps and joins.
- Each glyph (an outer contour and the contours in it) is a form XObject, drawn at each place
  where it is used. The streams use integer units of 0.01 mm and are compressed. With this,
  A plugin can write at most 1 MiB in one file.
- The text of the notes and tables is PDF text in Helvetica (Symbol for Greek letters and
  math signs), at the same place, height and alignment as on the sheet. You can search and
  select this text. Text in the title block stays as outlines.

The 8-page barge booklet is 80 kB. The booklet of the 100 ft hull (`examples/hull-100ft`, 3
conditions, 4 damage cases) is 9 pages and 98 kB. It took 37 minutes in the test container
(with other tests running at the same time); the damage cases use most of this time.

## Check (step B1)

`tests/test_plugin_booklet.py` makes the booklet of the barge (2 conditions, tanks, 1 damage
case):

- The PDF is there, is less than 1 MiB and has one page for each part (8).
- The numbers of the cover (Δ, T, GMt, the criteria) are equal to those of `stab-gz` run alone
  for each condition, and the damage case to `damage-stability` run alone.
- The booklet is one drawing, and the model has no new bodies.

The plugin test case `report-booklet-barge.json` makes the booklet with no file
(**Write the files** off). `src/pdf.rs` has a unit test of the path and glyph conversion
(`cargo test --lib pdf`).

100 ft hull: see the table below.

## Limits

- The instructions to the master are general. Add the instructions for the ship.
- The damage cases use one condition (the largest displacement).
- No Python command makes the booklet.
