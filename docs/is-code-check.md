# Q-08: ST-04 against the 2008 IS Code

Checked on 12 Dec 2026 against IMO resolution MSC.267(85), adopted 4 December 2008, the
International Code on Intact Stability, 2008 (2008 IS Code). The source is a 93-page copy of the
resolution that the project owner supplied. The clause numbers below are from its Annex.

Result: the six values in ST-04 agree with Part A, 2.2. ST-04 must change at two points before
phase 2 uses the criteria set:

1. **The 30° to 40° area.** Part A, 2.2.1 stops this area at the downflooding angle φf when φf is
   less than 40°. ST-04 applies the φf limit only to the 0° to 40° area.
2. **The weather criterion.** Part A, chapter 2 (General criteria) has two mandatory parts: 2.2
   (the righting lever curve) and 2.3 (severe wind and rolling). ST-04 calls its set "the IMO 2008
   IS Code general criteria", but it has 2.2 only, and ST-05 puts the weather criterion in a later
   phase. Until the plugin has 2.3, its report must name the set "Part A, 2.2" and must not say that
   the ship meets the IS Code general criteria.

## Part A, 2.2: clause by clause

| Clause | IS Code requirement | ST-04 | Result |
| --- | --- | --- | --- |
| 2.2.1 | Area under GZ from 0° to 30° ≥ 0.055 m·rad | Same | Agrees |
| 2.2.1 | Area from 0° to 40°, or to φf if φf < 40°, ≥ 0.09 m·rad | Same (0.090) | Agrees |
| 2.2.1 | Area from 30° to 40°, or from 30° to φf if φf < 40°, ≥ 0.03 m·rad | 30° to 40° ≥ 0.030 m·rad, no φf limit | Change ST-04 |
| 2.2.2 | GZ ≥ 0.2 m at an angle of heel of 30° or more | Same (0.20 m) | Agrees |
| 2.2.3 | Maximum GZ at an angle of heel of 25° or more. If this is not practicable, the Administration can approve equivalent criteria | 25° or more | Agrees. The plugin can show the alternative as a user set (ST-05) |
| 2.2.4 | Initial metacentric height GM0 ≥ 0.15 m | Same | Agrees |
| 2.3 | Severe wind and rolling (weather) criterion | Not in ST-04; ST-05 puts it in a later phase | Gap |

## Conditions on the criteria (Part A, 1.1 and 2.1)

- 1.1.1: chapter 2 applies to cargo and passenger ships of 24 m in length and over. The 100 ft
  (30.48 m) test hull is in this range.
- 2.1.1: apply all criteria to all the loading conditions of Part B, 3.3 and 3.4.
- 2.1.2: include free surface effects (Part B, 3.1) in all loading conditions. Thus GM0 and the
  GZ curve that the criteria use are values after the free surface correction.
- 3.1: passenger ships must also meet 2.3, and the heel from passengers that crowd to one side
  must not be more than 10°.

## What 2.3 needs

The Python prototype has 2.3 since 12 Dec 2026 (`shipshape.weather`, set `is2008-general`). Its
tables 2.3.4-1 to 2.3.4-4 were typed from the known values of the code, because the copy of
MSC.267(85) is not in the project files: check them against the copy before you rely on them.

- Wind heeling levers, constant at all angles: lw1 = P·A·Z / (1000·g·Δ) m, with P = 504 Pa and
  g = 9.81 m/s², and lw2 = 1.5·lw1. A is the projected lateral area above the waterline (m²). Z is
  the height from the centre of A to the centre of the underwater lateral area, or approximately to
  half the mean draught (m).
- The steady heel φ0 under lw1 must not be more than 16° or 80 % of the deck edge immersion angle,
  whichever is less.
- Roll angle φ1 = 109·k·X1·X2·√(r·s) degrees, with r = 0.73 + 0.6·OG/d and OG = KG − d.
  X1 (from B/d), X2 (from Cb), k (from the bilge keel area Ak) and s (from the roll period T) come
  from tables 2.3.4-1 to 2.3.4-4, with linear interpolation. If T is not known,
  T = 2·C·B / √GM s, with C = 0.373 + 0.023·(B/d) − 0.043·(Lwl/100).
- φ2 is the least of φf, 50° and φc (the second intercept of lw2 and the GZ curve). Area b must
  be equal to or more than area a (figure 2.3.1).
- The tables are for B/d < 3.5, −0.3 < KG/d − 1 < 0.5 and T < 20 s (2.3.5). Outside these
  limits, φ1 comes from model tests (MSC.1/Circ.1200), or the Administration accepts another method.

New inputs for the plugin: the lateral windage area and its centroid, the bilge keel or bar keel
area, and the deck edge immersion angle (ST-03 finds this angle).

## Other criteria sets that can apply to the test hull (Part B)

Part B gives recommendations, not mandatory criteria. Two of its sets can apply to a 100 ft
utility and survey hull. The designer must say which set applies (ST-05):

- 2.4, offshore supply vessels of 24 m to 100 m: Part A, 2.2 applies. When the vessel's form
  makes 2.2 impracticable, the equivalent criteria of 2.4.5 apply.
- 2.5, special purpose ships (as the SPS Code defines them) of 500 gross tonnage and more: Part A,
  2.2 applies, and ships of less than 100 m can use the criteria of 2.4.5.
