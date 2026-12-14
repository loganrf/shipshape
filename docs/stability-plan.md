# Damage, ISO 12217 and the stability booklet: plan (v0.5.0)

As of 14 Dec 2026. This plan closes the stability gaps between Shipshape and the Rhino
plugins Orca3D and Notilus HydroStab (see the compare document "Shipshape vs Rhino naval
architecture plugins"). Planing resistance (Savitsky) is also in v0.5.0, but it is not in
this plan.

## Scope

| Item | What | In v0.5.0 |
| --- | --- | --- |
| DS-01 | Compartments: a box of ship planes or a closed body, with a permeability μ | Yes |
| DS-02 | Damage cases: one or more compartments that are open to the sea | Yes |
| DS-03 | Damaged equilibrium by the lost-buoyancy method (constant displacement): draft, trim, heel, GM | Yes |
| DS-04 | Damaged GZ curve with free trim, and the immersion angle of the openings | Yes |
| DS-05 | Damage criteria: a built-in set and user sets (JSON), as for the intact criteria | Yes |
| DS-06 | Margin line and floodable length curve, with a permeability | Yes |
| DS-07 | Plugin entries and sheets for DS-01 to DS-06 | Yes |
| IS-01 | ISO 12217-1 (non-sailing boats, 6 m and more): the calculation tests | Yes |
| IS-02 | ISO 12217-3 (boats less than 6 m): the calculation tests | No: no copy of the text (Logan, 14 Dec 2026) |
| IS-03 | ISO 12217-2 (sailing boats): STIX, AVS, knockdown recovery | Yes |
| SB-01 | Stability booklet: one PDF with the particulars, the hydrostatics, the KN table, the tank tables, each condition and the damage cases | Yes |
| - | Intermediate stages of flooding, cross-flooding, probabilistic damage (SOLAS s-factor) | No |
| - | Physical tests of ISO 12217 (flotation test, the offset-load test on the water) | No. Shipshape gives the calculation option only |

## Method

### Damaged stability (lost buoyancy)

The displacement and the centre of gravity do not change. A flooded compartment does not
give buoyancy below the waterplane: the buoyant volume is the hull below the waterplane
minus μ times the compartment below the waterplane. The same is true for the waterplane: the
waterplane area and its moments are the intact values minus μ times the compartment's part.
This method includes the free surface of the flood water.

The solver is the intact solver (HS-05, ST-01). Each piece of the hull has a weight in the
sums of volume, centroid and waterplane moments:

- A box compartment: the solver cuts the hull at the planes of the box. Each piece inside
  the box has the weight 1 − μ. All other pieces have the weight 1.
- A body compartment (a closed body inside the hull): its pieces below the waterplane have
  the weight −μ.

Limits: the contents of a tank in a flooded compartment stay on board. Structure inside a
compartment is in μ only.

### Floodable length

The margin line is 76 mm below the bulkhead deck at the side (the deck edge, ST-03). For a
compartment centre x and a permeability μ, the floodable length is the longest compartment
(full breadth, to the deck) that lets the ship float with the waterplane at or below the
margin line. The curve is found at stations along the hull. The solver finds the length with
a bracket on the clearance of the margin line.

### ISO 12217

Logan gave copies on 14 Dec 2026. The copies are not in the repository (copyright).

- ISO 12217-1:2015 (non-sailing boats, 6 m and more): the full text. Step I1 uses it.
- ISO 12217-2:2013 (sailing boats, 6 m and more): the full text. Step I2 uses it. (The
  2022 copy is a preview only.)
- ISO 12217-3: no full text. Part 3 is not in v0.5.0.

Values typed from memory are not accepted (lesson from the IS Code 2.3.4 tables).
Shipshape does the calculation option of each test. The user gives the inputs that are not
in the design: design category, option (Table 2), crew limit, the loading conditions
(minimum operating, loaded arrival, maximum load), openings with their areas, the windage
area and the crew positions.

Step I1 (Part 1, 2015) does these tests by calculation:

| Clause | Test | Shipshape input |
| --- | --- | --- |
| 5.2 | Sailing or non-sailing (sail area against mass) | Sail area, mass |
| 6.1.2, Annex A | Required downflooding height (the full method) and the measured height at maximum load | Openings, loading condition |
| 6.1.3, Annex C | Downflooding angle φDA against Table 3 | Openings and their areas, the GZ curve |
| 6.2, Annex B | Offset-load test by calculation (simplified and full method), Tables 4 and 5 | Crew limit, crew area |
| 6.3, Annex E | Resistance to waves and wind (categories A and B): wind heeling moment, roll angle, areas A1 and A2, righting moment and lever limits | Windage area, the GZ curve |
| 6.4 | Heel due to wind (categories C and D) | Windage area, the GZ curve |
| 6.5.2 | Recess size: loss of GM by free surface (simplified methods) | Recess bodies |

Not in I1: the flotation tests (6.8, Annexes F and G, physical tests), detection and
removal of water (6.9), the safety signs and the owner's manual. The result lists them as
"not checked".

Check for I1: the standard has no worked example with numbers. The check is a hand
calculation from the clauses for a box barge and for the 100 ft hull's GZ curve, in a test
that gives each step.

### Stability booklet

The booklet is one PDF. Each part is a sheet that Shipshape makes now, or a new sheet:
cover and particulars, hydrostatic table, KN table, tank tables, one sheet per loading
condition (weights, equilibrium, GZ curve, criteria), damage cases, and instructions to the
master. Step B1 starts with a probe: can the SolidCraft drawing export write a PDF with
more than one sheet? If not, the plugin writes one PDF from the sheet images.

## Steps

Status: D1, D2 and D3 are done ([damage.md](damage.md), V-20 and V-21 pass). I1 and I2 are done in
Python and in the plugin entry `iso-12217` ([iso12217.md](iso12217.md)). To make the entry slot,
the entries `cfd-case` and `cfd-import` became one entry `cfd` with a step field (Logan, 14 Dec
2026). The plugin has 32 of 32 entries. B1 is done as an option of `loading-report`
([booklet.md](booklet.md)). The probe: `drawing.export` writes a PDF of all sheets, but a plugin
cannot give it a path, so the plugin writes the PDF itself from the SVG of each sheet.

SolidCraft allows 32 entries in a plugin. After D3 the plugin has 31. So steps I1, I2 and B1
must share one new entry, or be fields of entries that are there. The plan: one entry
`iso-12217` for I1 and I2 (the boat type selects Part 1 or Part 2), and the booklet (B1) as an
option of `loading-report`.

Each step is one pull request. Each step has a check against a closed form or a published
example. A check that does not pass stops the step.

| Step | Content | Check |
| --- | --- | --- |
| D1 | Python: compartments, damage cases, damaged equilibrium and GZ, damage criteria (`shipshape.damage`, `shipshape damage`) | V-20: box barge with a bilged compartment, closed form (sinkage, trim, heel, GM) |
| D2 | Python: margin line and floodable length (`shipshape floodable`) | V-21: box barge floodable length, closed form |
| D3 | Plugin entries `compartment` (with the damage cases) and `damage-stability` (with the floodable length) | Plugin results equal the Python results to 1 mm and 0.01° |
| I1 | ISO 12217-1:2015 calculation tests (Python and plugin) | A hand calculation from the clauses (the standard has no worked example) |
| I2 | ISO 12217-2:2013: STIX, AVS, knockdown (Python and plugin) | A hand calculation from the clauses |
| B1 | Stability booklet PDF (an option of `loading-report`) | The 100 ft hull booklet: each page is there; the values agree with the single sheets |

### V-20: damaged box barge

The box barge is 20 m × 6 m × 3 m (tests/conftest.py). Upright at the draft T, a
compartment of length l with the full breadth, at the middle, with μ:

- new draft T₁ = T L / (L − μ l)
- KB₁ = T₁ / 2
- BM₁ = (L − μ l) B³ / (12 L B T)

A compartment at one end gives trim. A compartment on one side (y from 0 to B/2) gives heel.
For these two cases, the reference is a direct calculation of the box with a linear
waterplane (exact volumes, no CAD). The limits are 1 mm in draft and 0.05° in trim and heel,
as V-03.

### Damage criteria (built in)

`cfr42-damage`: 46 CFR 42.20-12 (United States load lines, conditions of equilibrium after
flooding). Public text, read on 14 Dec 2026 at ecfr.gov:

| Paragraph | Check | Limit |
| --- | --- | --- |
| (a) | Final waterline below the openings that can let progressive flooding occur | No opening under |
| (c) | Angle of heel | 15°, or 17° if no part of the deck is under water |
| (d) | GM upright, damaged | More than 0 |
| (e) | Range of positive GZ beyond the equilibrium | 20° |
| (e) | Maximum GZ in that range | 0.1 m |
| (e) | Area under the GZ curve in that range | 0.0175 m·rad |

A user set (JSON) can give other limits, for example MARPOL Annex I, regulation 28, or a
flag state rule.

## Open questions

- Q-20: Closed 14 Dec 2026: Logan gave ISO 12217-1:2015 and ISO 12217-2:2013. Part 3 is
  not in v0.5.0.
- Q-21: Closed 14 Dec 2026: Logan confirmed 46 CFR 42.20-12 as the default damage set.
