# Phase 4: drawings

Phase 4 of the specification is "Lines sheets, arrangement views, tank tables". The plugin has
three new entries. Each one makes a drawing in the design. A new run replaces the drawing of
the same name.

| Entry | Drawing | Requirements |
| --- | --- | --- |
| `lines-drawing` | "Shipshape lines": the lines plan, and the table of offsets on a second sheet | EX-01, EX-04 |
| `arrangement-drawing` | "Shipshape arrangement": profile, plan and sections | EX-05 |
| `tank-table` | "Shipshape tanks": the calibration table of each tank | WT-05 |

The tests are in `tests/test_plugin_drawings.py`. Each entry also has a plugin test case.

## Lines plan sheet

The sheet shows the same lines plan as the DXF of `export-lines`: the profile with buttocks,
the half-breadth plan with waterlines, and the body plan (forward stations on the right, aft
stations on the left). It also shows the grid, the DWL, AP, FP and the station numbers.

- The curves are the same data as the DXF export, so the sheet and the DXF agree.
- The scale is the largest scale of the list (1:1, 1:2, 1:2.5, 1:5, 1:10, 1:15, 1:20, 1:25,
  1:30, 1:40, 1:50, 1:75, 1:100, 1:150, 1:200, ...) at which the plan fits the sheet and does
  not touch the title block. The list has the ISO 5455 scales and the intermediate scales that
  ISO 5455 permits.
- The body plan is on the right of the profile, or under the half-breadth plan at its aft end.
  The entry uses the layout that gives the larger scale.
- The plan is in the middle of the sheet, or as near to the middle as it can be and stay clear
  of the title block. The 100 ft hull is at 1:75 on A2 and at 1:100 on A3.
- Grid lines are thin lines, the DWL is a centre line, and the hull curves are visible lines.
- The second sheet has two tables: half-breadths at each station and waterline, and heights
  at each station and buttock (m). The text height is the largest standard height (2 mm to
  5 mm) at which both tables fit. Clear the box "Table of offsets on a second sheet" for the
  plan only.

The curves are polylines of mesh cuts (see `export-lines`): the chord tolerance is 1 mm.
On the 100 ft hull the entry uses 59 host calls and about 6 s.

## Arrangement drawing

The drawing uses SolidCraft's own drawing views of all the bodies in the design:

- the profile, seen from starboard, with the bow on the right;
- the plan, seen from above, with the port side up;
- a transverse section at each position that you give (4 at most), looking forward. With no
  position, there is one section at the middle of the hull. The word `none` gives no sections.

Hidden lines show the bodies inside the hull (tank bodies, machinery). A drawing symbol adds
the baseline, the centreline, the DWL, the AP and FP marks, and the names:

- a tank that is a body: its name at the centre of the body;
- a tank that is a box in the hull: a dashed rectangle and its name, in the profile and plan;
- a weight item: a cross at its centre of gravity and its name.

A name does not go on top of another name, a cross or a section letter. When its place is
taken, the name moves up or down to the nearest free place, and a thin leader line connects it
to its cross or tank. This is necessary on the centreline of the plan, where many weight items
have their centres.

## Title block

All drawings of the plugin use the built-in ISO title block of SolidCraft. The plugin writes
the document type (for example "Lines plan" or "General arrangement") in the title block. It
clears the cells of the part template that do not apply to a ship drawing: material, mass
and general tolerances. The title is the name of the design.

The views are normal SolidCraft views. You can add dimensions and notes to them in the Drawing
workspace, and they follow the model.

Limits:

- A box tank is not a body. Thus it does not show in the section views.
- The scale is one scale for all views, from the same list as the lines plan. The views are in
  the middle of the sheet, or as near to it as they can be. The 100 ft hull is at 1:75 on A2.

On the 100 ft hull with four tanks and three weight items the entry uses 12 host calls and
less than 1 s.

## Tank calibration tables

`tank-table` makes the calibration table of one tank or of all tanks (WT-05). The method is the
same as `shipshape.loading.calibration`: the tank is cut at equal steps of the sounding, from
empty to full. Each row has the sounding, the ullage, the volume, the fill in percent, the
mass, LCG, TCG, VCG and the free-surface moment.

- The sounding is the height of the fill plane above the lowest point of the tank. The ship is
  upright, with no trim.
- The results go in a note and on a drawing. The tables go down the left half of an A3 sheet,
  then down the right half above the title block, as many as fit. A sheet with 3 tables or
  less puts them in 3 panels, with a larger text.
- A note holds 4000 characters. If all the rows do not fit, the note shows one row of each 2
  (or 3, ...) and says so. The drawing has all the rows.

Checks: for a box tank the rows agree with the closed form (volume, VCG, TCG and
FSM = ρ·l·b³/12), and all rows agree with the Python code to 1e-6. On the 100 ft hull, four
tanks at 8 steps use 276 host calls and about 18 s.

## One correction in this phase

A result that is longer than 4000 characters made the run fail, because SolidCraft refuses the
note. This applied to all entries (for example `hydro-table` with 57 drafts). Now the note
shows the lines that fit, and its last line says how many lines are not shown.

## Added in 0.4.0

- The deck edge in the half-breadth plan, and diagonals (body plan and developed).
- Bonjean curves on a sheet (entry `bonjean`).
- The tables of the analyses as CSV and JSON files (entry `export-tables`, EX-10).
