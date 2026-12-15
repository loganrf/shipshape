# Analysis extents and percent inputs

This document tells where the plugin puts AP, the centreplane and the baseline, and how you
give drafts and lines plan lengths as a percent of the hull (v0.5.2).

## The origin of the ship frame

Each analysis measures x from AP (+ forward), y from the centreplane (+ to port) and z from the
baseline (+ up). The field **Origin (AP, centreplane, baseline)** in the section **Hull axes
and origin** of each dialog sets where these are:

| Choice | AP | Centreplane | Baseline |
| --- | --- | --- | --- |
| **From Analysis extents** (default) | The extents that **Drawing units** saved. If there are none: the AP and baseline of **Hull setup**. If there is no hull setup: the model's extents. | | |
| **The model's extents** | The aft end of the hull's bounding box | The middle of its beam | Its lowest point (the keel) |
| **Given here** | **AP, baseline origin x, y, z**: a model point in mm | | |

Before v0.5.2, the default origin was the model origin (0, 0, 0). If the model was not at the
origin, the analyses measured drafts, LCB and KG from that point, and the lines plan put the
stations only forward of x = 0 and the waterlines only above z = 0. Now the default is the
model's extents.

Changed behaviour: in an older design where AP or the keel is not at the model origin, the
values from AP and the baseline move. To keep the old values, set the extents to **Given
here** with origin 0, 0, 0 in **Drawing units**. A script that gives `origin_x_mm`,
`origin_y_mm` or `origin_z_mm` must also give `origin_from: "given"`, because the dialog fills
in the default `design` and hides (drops) the origin fields.

## Set the extents and show them

Open **Drawing units and analysis extents**. In the section **Analysis extents**, set
**Analysis extents**:

- **Do not change** (default): the saved extents stay.
- **The model's extents**: AP, the centreplane and the baseline from the bounding box of the
  hull bodies.
- **Given here**: AP, the centreplane and the baseline at the model point that you give.

You can also give the **Length AP to FP** and the **Height above the baseline** of the box. 0
takes the bow end and the top of the hull.

When **Show the extents box** is on, the plugin draws the box as construction lines: four
sketches, `SS_Extents_Side_stbd`, `SS_Extents_Side_port`, `SS_Extents_Bottom` and
`SS_Extents_Top`, in the timeline folder **Shipshape extents**. Each run replaces them. Set the
switch off to remove them. A note, "Shipshape: analysis extents", gives the origin and the
size of the box.

The box goes from AP to FP, from the baseline to the top and across the full beam.

## Percent inputs

A percent is a percent of the analysis box:

- A height (a draft, a waterline): 0 % is the baseline and 100 % is the top of the box. With
  the model's extents, 0 % is the keel and 100 % is the top of the hull.
- A length along the hull (LBP): a percent of the box length, AP to FP.
- A breadth (a buttock spacing): a percent of the half-breadth.

| Entry | Choice | Percent fields |
| --- | --- | --- |
| Hydrostatics | **Give the drafts as**: % of the hull height | **First draft**, **Last draft** |
| Lines plan drawing, Export lines | **Give the lengths as**: % of the analysis extents | **LBP**, **Waterline spacing**, **Buttock spacing**, **DWL draft** |
| Bonjean curves | **Give the lengths as**: % of the analysis extents | **LBP**, **Highest draft**, **DWL draft** |

The mm fields show only for lengths, and the % fields only for percent. In percent, 0 stays
"automatic" or "none", as in mm.

The hydrostatic table needs a waterplane. Thus a draft must be more than 0 % and less than
100 %. The reply gives `draft_pct` for each row, and the note gives the percent of each draft.

The command line takes percent drafts too: `shipshape hydro design.sc --hull Hull --drafts
10%:90%:10%`. There, the percent is of the hull bodies' height (the keel to the top).

## Limits

- The forward and up axes must be model axes to draw the box (as for Hull setup).
- Single drafts (Resistance, Propulsion, Stability and the others) are in mm or m. Give them
  from the baseline of the extents.
