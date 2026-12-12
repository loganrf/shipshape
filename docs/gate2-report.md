# Gate 2 validation report

SolidCraft 0.62.0, headless. Result: **PASS**.

V-03: the 20 m x 6 m x 3 m box barge in six conditions of trim and heel, against the closed form for a wall-sided box. V-04: the 100 ft hull at the DWL (1.2 m). The independent check is a clipped triangle mesh of the hull (`shipshape.meshcheck`), not a separate program: no other hydrostatics program was available.

| Test | Value | Pass limit | Error | Result |
| --- | --- | --- | --- | --- |
| V-03 | draft | 1 mm | 7.17e-06 mm | pass |
| V-03 | trim angle | 0.05° | 1.24e-08° | pass |
| V-03 | heel | 0.05° | 1.24e-07° | pass |
| V-01 | GZ, wall-sided, 0° to 25° | 2 mm | 1.08e-11 mm | pass |
| V-04 | ∇, station integration (Simpson) | 0.5 % | 0.219 % | pass |
| V-04 | GM (KG 1.6 m), station integration | 2 % | 0.412 % | pass |
| V-04 | ∇, clipped mesh | 0.5 % | 0.013 % | pass |
| V-04 | GM (KG 1.6 m), clipped mesh | 2 % | 0.016 % | pass |
| ST-01 | GZ 0° to 80°, against the clipped mesh | 2 mm (none set) | 0.15 mm | pass |
| Performance | GZ curve, 17 angles, free trim | < 120 s for 16 | 78.9 s (74.3 s for 16) | pass |

Offsets for V-04: 21 stations x 25 waterlines, 76 s.

## 100 ft hull at the DWL

| Method | ∇ (m³) | LCB (m) | KB (m) | KMt (m) | GM, KG 1.6 m (m) |
| --- | --- | --- | --- | --- | --- |
| B-rep (`upright`) | 110.658 | 13.898 | 0.7290 | 3.5164 | 1.9164 |
| Station integration | 110.415 | 13.890 | 0.7297 | 3.5243 | 1.9243 |
| Clipped mesh | 110.643 | 13.899 | 0.7289 | 3.5160 | 1.9160 |

## GZ curve, 100 ft hull, Δ at the DWL, LCG 13.9 m, KG 1.6 m, free trim

| Heel (°) | GZ (m) | Draft at x_ref (m) | Trim (m) |
| --- | --- | --- | --- |
| 0 | -0.0000 | 1.2001 | -0.0011 |
| 5 | 0.1668 | 1.1989 | -0.0023 |
| 10 | 0.3279 | 1.1931 | -0.0137 |
| 15 | 0.4754 | 1.1777 | -0.0420 |
| 20 | 0.6058 | 1.1472 | -0.0891 |
| 25 | 0.7210 | 1.0956 | -0.1552 |
| 30 | 0.8292 | 1.0149 | -0.2398 |
| 35 | 0.9336 | 0.8982 | -0.3455 |
| 40 | 0.9933 | 0.7585 | -0.4874 |
| 45 | 1.0078 | 0.5960 | -0.6549 |
| 50 | 0.9879 | 0.4024 | -0.8522 |
| 55 | 0.9421 | 0.1633 | -1.0925 |
| 60 | 0.8762 | -0.1450 | -1.3964 |
| 65 | 0.7942 | -0.5656 | -1.7978 |
| 70 | 0.6989 | -1.1842 | -2.3663 |
| 75 | 0.5930 | -2.1995 | -3.2713 |
| 80 | 0.4789 | -4.2064 | -5.0224 |

The reproduce command is `shipshape gate2`.
