# Phase 2 (stability): status and findings

As of 12 Dec 2026. SolidCraft 0.62.0, headless `solidcraft-cli` on Linux x86_64.

Gate 2 passes. V-03 (box barge at trim and heel) agrees with the closed form to 1e-5 mm and
1e-7°. V-04 (the 100 ft hull at the DWL) passes for station integration from offsets and for a
clipped mesh. See [gate2-report.md](gate2-report.md).

## Done in this phase

| Spec item | Result | Evidence |
| --- | --- | --- |
| HS-05 | `stability.equilibrium`: draft, trim and heel for Δ, LCG, TCG and KG, with GMt at that attitude | `tests/test_stability.py` (V-03) |
| ST-01 | `stability.gz_curve`: GZ from 0° to 80° with free trim | V-01 wall-sided GZ; the 100 ft hull against a clipped mesh |
| ST-02 | `stability.kn_table`: KN cross curves, G at the upright LCB | `test_kn_box` |
| ST-03 | Immersion angle of named points (downflooding, deck edge); `stability.deck_edge` finds deck-edge points | `test_immersion_angles` |
| ST-04 | `criteria.IS_CODE_2_2`: the Part A, 2.2 set, with the Q-08 changes | `tests/test_loading.py` |
| ST-05 | A criteria set can come from a JSON file | `criteria.load_set` |
| ST-06 | Each check has its value, limit, margin, pass or fail and the condition | `criteria.Check` |
| WT-01, WT-02 | Items with typed values, or linked to a body for mass and centre; a typed mass overrides | `test_condition_arithmetic` |
| WT-03 | A tank is a body, or the hull's inside cut by a box of ship planes | `test_tank_cut_from_hull` |
| WT-04, WT-05 | Fill-plane solve, content centre, FSM; calibration tables | `test_calibration_box_tank` |
| WT-06 | Named loading conditions in a JSON file | `loading.Loading` |
| EX-04 | `offsets.offsets`: table of offsets from `inspect.classify_points` | `test_v04_station_integration` |
| V-03, V-04 | Pass | [gate2-report.md](gate2-report.md) |
| Performance | GZ curve of 17 angles on the 100 ft hull: 79 s (target: 16 angles in < 2 min) | [gate2-report.md](gate2-report.md) |

The command line has new commands: `equilibrium`, `gz`, `kn`, `tanks`, `condition`, `offsets`
and `gate2`. See the README.

## Method

- **Attitude.** The waterplane has a level, a trim angle θ and a heel angle φ. In the ship frame,
  the earth's up direction is u = (sin θ, cos θ sin φ, cos θ cos φ). The level is the height of
  the waterplane above the point (x_ref, 0, 0) along u. x_ref is the middle of the hull's length.
  The level changes smoothly at all heels. The draft on the centreplane does not: at 80° it is
  −4.2 m on the 100 ft hull.
- **Cuts.** Each evaluation cuts the hull with the inclined plane (`solid.split_body` with
  `{origin, normal}`) and measures the pieces below it. The R-03 retries of phase 1 apply. A
  piece is below the plane when its centroid is below the plane.
- **Solver.** Newton's method with a finite-difference Jacobian at the start and Broyden updates
  after. Each heel of a GZ curve starts from a straight-line guess through the last two heels and
  from the last Jacobian. A curve needs about 5 cuts for each heel. The limits are 1e-8 of the
  volume and 1e-3 mm for the levers.
- **GZ.** GZ = (B − G) · h. h is horizontal, at right angles to the ship's x axis, to the low side.
  The trim is free: the solver puts B and G on the same vertical in the longitudinal direction.
- **Free surface.** KG_fluid = KG + ΣFSM / Δ. Thus GZ = GZ_solid − (ΣFSM / Δ) sin φ. The FSM is
  the fill plane's transverse second moment (the prism method of phase 1) times the content
  density, with the ship upright. A full or empty tank has no FSM.
- **Immersion angles.** Between the solved heels, the level and the trim are cubic splines of the
  heel. A point's height above the water is then exact at each heel, and bisection finds the
  angle where it is zero.
- **Criteria.** Between the solved heels, GZ is a natural cubic spline. Areas are exact
  integrals of the spline.
- **Station integration.** Half-breadths come from a bisection with `inspect.classify_points`,
  256 points for each call, to 0.05 mm. Simpson's rule in z and in x gives the hydrostatics.

## Findings

1. **Heeled cuts work on the 100 ft hull.** All cuts from 0° to 80° worked with no retry. The
   kernel refusals of phase 1 (Q-07) were only at waterplanes that were almost parallel to the
   flat bottom.
2. **The GZ curve agrees with the mesh check.** The largest difference from a clipped mesh is
   0.15 mm from 0° to 80°. The volume agrees within 0.05 % at each heel.
3. **Use the level, not the draft, as the unknown.** A first solver used the centreplane draft,
   with steps of at most 20 mm. At 80° heel it did not converge in 30 cuts, because the draft
   moves 2 m between 75° and 80°. With the level (and steps of at most 200 mm), each heel needs
   4 to 7 cuts.
4. **Station integration is slow and less accurate.** `inspect.classify_points` takes about 5 ms
   for each point. The 525-point table for V-04 takes 76 s. With 20 stations, ∇ is 0.22 % low and
   GM is 0.4 % high. The error comes from the stations near the transom, where the section
   changes quickly. Use it as a cross-check, not as the main method.
5. **The 100 ft hull is stable at the DWL with KG = 1.6 m.** GM is 1.92 m. The largest GZ is
   1.01 m at 45°. This KG is a test value, not a weight estimate.

### Deviations from the spec

- V-04 asks for "one independent hydrostatics tool". No other hydrostatics program was
  available. The independent check is a clipped triangle mesh (`shipshape.meshcheck`), which does
  not use `solid.split_body`.
- ST-04: the set `is2008-2.2` is named "IMO 2008 IS Code, Part A, 2.2". The set `is2008-general`
  adds Part A, 2.3 (the weather criterion, 12 Dec 2026), so it is the general criteria of Part A,
  chapter 2. The 2.3 tables were typed from the known values of the 2008 IS Code: check them
  against the copy of MSC.267(85) that Q-08 used.
- KN (ST-02) uses free trim, with G at the upright, even-keel LCB for each displacement.
- Tanks are moulded: plate thickness and structure inside the tank are not taken off. The fill
  plane is level with the ship upright; the contents do not move with heel. The FSM correction
  stands in for that.
- HS-06 (12 Dec 2026): appendages are more hull bodies (a skeg or a rudder body adds its volume).
  An opening to the sea, such as a moon pool or a sea chest, is a body in `Hull.openings`. Each
  analysis cuts the openings out of the hull bodies first (`solid.combine`, cut) and undoes the
  cut at the end. This is the lost-buoyancy method: the water in the opening is part of the sea.
  The windage profile, the offsets and the deck edge use the hull without the cut, because an
  opening inside the hull does not change its outside shape.

## Next steps

1. Done (12 Dec 2026): HS-08, a displacement range and the range of waterlines that it gives
   (`shipshape.waterlines`, `shipshape waterlines`).
2. Done (12 Dec 2026): Part A, 2.3, the weather criterion (`shipshape.weather`, set `is2008-general`).
3. Done (12 Dec 2026): HS-06, openings to the sea (`Hull.openings`, `--openings`).
4. Done (13 Dec 2026): an early lightship weight and KG estimate (`shipshape.lightship`,
   `shipshape lightship`, plugin entry `lightship-estimate`), and an example with a tank arrangement
   for the 100 ft hull. See [lightship.md](lightship.md). The example uses assumed weights and
   thicknesses: it is not the weight estimate of a real vessel.
5. Phase 3 (after Gate 2, now passed; started 13 Dec 2026, see [phase3.md](phase3.md)): port the solvers to the Rust plugin. Analysis entries
   must be long jobs (Q-03): a GZ curve of 17 angles uses about 100 cuts and 300 host calls.

## HS-08: the range of waterlines

`waterlines.waterline_range` finds the waterline for each displacement from a minimum to a
maximum in equal steps. The maximum is always in the range, also when the range is not a whole
number of steps.

- Even keel (no LCG): `stability.upright_draft` at a trim of 0.
- Free trim (an LCG and a VCG): the HS-05 Newton solver with two unknowns, the level and the
  trim, at a heel of 0. Each displacement starts from the trim and the Jacobian of the one before.
  The VCG is necessary because G's height changes the lever at a trim.
- LWL and BWL: each waterplane face is extruded 1 mm, and the prism's box is measured. LWL is in
  the waterplane: the length along x divided by cos θ, less the 1 mm prism's lean.
- `waterlines.draw` adds one profile sketch on the centreplane for each displacement, and one
  body plan sketch at midship. In the body plan, each line spans the section at that draft (from
  `offsets.offsets`), not the BWL.

Checks (`tests/test_waterlines.py`, `tests/test_hull100.py`):

- Box barge, even keel: drafts, LWL and BWL to 1e-6 m.
- Box barge, free trim with LCG 10.4 m: draft, trim and LCB agree with the closed-form equilibrium
  to 1e-6 m; LWL is L / cos θ to 1e-6 m.
- 100 ft hull, even keel: volume, LWL and BWL agree with `hydrostatics.upright` at the same draft.
