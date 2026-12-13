# Lightship and KG estimate

As of 13 Dec 2026. This is next step 4 of [phase2.md](phase2.md), and the early KG estimate
that the review of the stability work asked for.

The estimate is for early design. It gives a first lightship weight and KG before a weight
list from drawings is available. It does not replace that weight list or an inclining test.

## Method

The structure comes from the hull itself. SolidCraft gives the area and the centre of each
face of the hull body. The plate thickness and the density of the material give the mass:

    mass = area x thickness x density

| Part | Area and centre |
| --- | --- |
| Deck plating | The flat faces of the hull that look up |
| Transom plating | The flat faces that look aft, at the aft end of the hull |
| Shell plating | All the other faces of the hull |
| Bulkheads | The section of the hull at each bulkhead position (m from AP) |
| Inner decks | The section of the hull at each inner deck height (m above the baseline) |
| Deckhouse plating | All the faces of the deckhouse bodies, but not a flat face that looks down |
| Framing | A fraction of the plating mass, at the centre of the plating |
| Margin | A fraction of the structure mass, at the centre of the structure |

"Framing" is all the structure that is not plating: stiffeners, frames, floors and girders.

Machinery, outfit and all other weights are weight items in the loading data (WT-01), in the
group `lightship`. The lightship is the structure estimate and these items:

- mass, LCG, TCG and VCG;
- KG, which is the VCG and the KG margin;
- the floating position of the lightship (draft, trim, heel and GMt), from the equilibrium
  solver (HS-05);
- at the DWL draft: the displacement, KMt, and the deadweight that is left.

No regression formula from other ships is in the method. The only data are the geometry, your
thicknesses and your allowances.

The specification puts structure and scantlings out of scope. Thus the code does not calculate
a thickness or check one against a rule: the thicknesses are your inputs.

## Inputs and defaults

| Input | Default |
| --- | --- |
| Plating density | 7.85 t/m³ (steel). Aluminium is 2.66 t/m³. |
| Shell, deck, bulkhead and deckhouse thickness | 7 mm, 6 mm, 5 mm and 4 mm |
| Transom and inner deck thickness | The same as the shell and the deck |
| Framing | 40 % of the plating mass |
| Margin | 5 % of the structure mass |
| KG margin | 0 |

**The defaults are not data of your vessel.** They are usual values for a small steel vessel,
set by the author of the code without a reference. The framing fraction has the largest
effect: for the 100 ft hull, a change from 40 % to 50 % adds 3.5 t. Set the thicknesses from
your scantlings, and check the framing fraction against a vessel that you know.

## Use

From the command line:

```bash
shipshape lightship tests/data/hull-100ft.sc --hull Hull --forward +Y --lpp 29 \
    --bulkheads 3,8,13,19,25 --inner-decks 1.0 --kg-margin 0.1 --dwl 1.2 \
    --loading examples/hull-100ft/items.json \
    --out examples/hull-100ft/lightship.json --write-loading examples/hull-100ft/loading.json
```

`--write-loading` writes the loading data with the estimate in it:

- one weight item for each part of the estimate (the names start with `Estimate: `);
- these items in each loading condition, because the structure is always on board;
- the condition `Lightship (estimate)` with all the lightship items and no tank fills.

A new estimate replaces the items of the estimate before it.

In the plugin, the entry **Lightship and KG estimate** (`lightship-estimate`) does the same.
It reads the lightship items from the loading data of the design, and the box "Put the
estimate in the loading data as weight items" writes the estimate back. The results go in a
note and in the drawing "Shipshape lightship".

In Python: `shipshape.lightship.estimate`, `lightship` and `with_estimate`.

## Checks

- Box barge (`tests/test_lightship.py`): the areas, the masses and the centres of the shell,
  the deck, the transom, two bulkheads, an inner deck and a deckhouse agree with the closed
  forms. The lightship afloat agrees with T = Δ / (ρ L B) and GMt = T/2 + B²/(12 T) − KG.
- The areas of the shell, the deck and the transom together are the surface area of the hull
  body: each face is in the estimate one time.
- The plugin agrees with the Python code to 1e-9 on the box barge
  (`tests/test_plugin_lightship.py`). On the 100 ft hull the two agree to 0.1 mm in the draft.

## Limits

- One thickness for all the shell. The method cannot tell the bottom from the sides, because
  the shell of a lofted hull is one face.
- A deck is a flat face that looks up. A deck with camber, or with sheer in one curved face,
  counts as shell: give the shell and the deck the same thickness, or use a flat deck.
- The centre of a face comes from `model.faces`. It is up to 12 mm from the exact centre
  (docs/hull-100ft.md, finding 5). This has no effect at the accuracy of the estimate.
- A hull of two or more bodies that touch: the faces where they touch count as plating.
- Bulkheads and inner decks are full sections of the hull, with no openings.
- No welds, no brackets and no local structure, other than in the framing fraction.
- In the plugin the estimate with the floating position takes about 35 s on the 100 ft hull
  (145 host calls). Clear the box "Find the floating position of the lightship" for a run of
  about 5 s.

## Example: the 100 ft hull

The example is in `examples/hull-100ft/`. **The weights, the thicknesses and the tanks are
assumed values for a worked example. They are not the data of a real vessel.** Replace them
with your data.

- `items.json`: the assumed machinery and outfit items, four tanks and two loading conditions.
- `lightship.json`: the result of the command above.
- `loading.json`: the loading data with the estimate, for `shipshape condition` and for the
  plugin entry **Loading data**.

Assumed structure: steel, the default thicknesses, five bulkheads at 3, 8, 13, 19 and 25 m
from the transom, and one inner deck at 1.0 m above the baseline.

| Part | Area (m²) | t (mm) | Mass (t) | LCG (m) | VCG (m) |
| --- | --- | --- | --- | --- | --- |
| Shell plating | 286.36 | 7 | 15.74 | 14.31 | 1.22 |
| Deck plating | 182.69 | 6 | 8.60 | 14.01 | 3.05 |
| Transom plating | 9.20 | 7 | 0.51 | 0.00 | 2.13 |
| Bulkheads | 70.31 | 5 | 2.76 | 13.08 | 1.76 |
| Inner deck | 129.41 | 6 | 6.09 | 13.07 | 1.00 |
| Framing (40 %) | | | 13.48 | 13.70 | 1.70 |
| Margin (5 %) | | | 2.36 | 13.70 | 1.70 |
| **Structure** | | | **49.54** | **13.70** | **1.70** |
| Machinery and outfit items (assumed) | | | 43.50 | 13.63 | 2.12 |
| **Lightship** | | | **93.04** | **13.67** | **1.90** |

LCG is from the transom. With a KG margin of 0.1 m, the lightship KG is 2.00 m.

The lightship floats at a mean draft of 1.04 m, with a trim of 0.19 m by the stern and a GMt
of 1.96 m (with the KG margin). At the DWL draft of 1.2 m the displacement is 113.42 t, so
the deadweight is 20.4 t.

Assumed tanks, as boxes in the hull below the inner deck: two fuel oil wing tanks of 4.87 m³
each, one fresh water tank of 4.58 m³, and a forward ballast tank of 3.90 m³ (not used in
these conditions). Assumed deadweight: an ROV system of 3 t, and 2 t of crew, stores and
spares.

| Condition | Δ (t) | LCG (m) | KG (m) | FSM (t·m) | T AP (m) | T FP (m) | Trim (m) | GMt, fluid (m) | IS Code 2.2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lightship (estimate) | 93.04 | 13.67 | 1.90 | 0.00 | 1.13 | 0.95 | 0.19 | 2.06 | Pass |
| Full load departure (fuel 98 %, water 100 %) | 110.72 | 13.70 | 1.81 | 4.19 | 1.23 | 1.12 | 0.11 | 1.72 | Pass |
| 10 % arrival | 99.33 | 13.60 | 1.94 | 3.09 | 1.18 | 0.99 | 0.19 | 1.84 | Pass |

The trim is by the stern. The conditions do not use the KG margin. The table is the result
of `shipshape condition` with the criteria set `is2008-2.2`. It does not include the weather
criterion (2.3), because the example has no windage data. In the full load departure the
maximum GZ is 0.85 m at 42°.

These results show that the method and the tools work together. They do not show that a
vessel on this hull is stable: the weights are assumed.

To make the results again:

```bash
shipshape condition tests/data/hull-100ft.sc --hull Hull --forward +Y --lpp 29 \
    --loading examples/hull-100ft/loading.json --condition "Full load departure"
```
