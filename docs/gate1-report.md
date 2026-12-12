# Gate 1 validation report

SolidCraft 0.62.0, headless. Result: **PASS**.

Box barge 20 m x 6 m x 3 m at drafts 0.25, 0.5, 1, 1.5, 2, 2.75 m. Wigley hull L = 30 m, B = 3 m, T = 1.875 m, wall-sided to D = 3 m, at drafts 0.2, 0.5, 1, 1.5, 1.875, 2.5 m (1.875 m is the edge between two faces).

| Test | Value | Pass limit | Worst error | Result |
| --- | --- | --- | --- | --- |
| V-01 | volume | 0.1 % | 1.72e-14 % | pass |
| V-01 | kb | 1 mm | 1.11e-13 mm | pass |
| V-01 | bmt | 1 mm | 3.20e-11 mm | pass |
| V-01 | bml | 1 mm | 3.55e-10 mm | pass |
| V-02 | volume | 0.1 % | 4.78e-11 % | pass |
| V-02 | kb | 0.2 % | 6.21e-12 % | pass |
| V-02 | bmt | 0.2 % | 9.36e-09 % | pass |
| V-02 | bml | 0.2 % | 6.44e-09 % | pass |
| V-02 | wetted surface (quadrature) | none set | 3.20e-11 % | info |
| Performance | 30-draft upright table, Wigley | < 60 s | 18.8 s | pass |
| Q-01 (Python) | design unchanged after analysis | same bodies | same | pass |

Run times: box table 0.43 s for 6 drafts; Wigley table 3.85 s for 6 drafts.

## Wigley upright table

| draft | volume | kb | bmt | bml | awp | lcf | wsa | cb | cp | cm | cwp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.2 | 1.23449 | 0.132719 | 0.20589 | 441.705 | 12.1173 | 15 | 17.5771 | 0.339593 | 0.666667 | 0.50939 | 0.666667 |
| 0.5 | 7.28889 | 0.329268 | 0.418068 | 171.22 | 27.7333 | 15 | 42.1076 | 0.350427 | 0.666667 | 0.525641 | 0.666667 |
| 1 | 26.3111 | 0.648649 | 0.561315 | 80.2703 | 46.9333 | 15 | 78.6572 | 0.373737 | 0.666667 | 0.560606 | 0.666667 |
| 1.5 | 52.8 | 0.954545 | 0.517054 | 49.0909 | 57.6 | 15 | 111.064 | 0.407407 | 0.666667 | 0.611111 | 0.666667 |
| 1.875 | 75 | 1.17187 | 0.411429 | 36 | 60 | 15 | 133.912 | 0.444444 | 0.666667 | 0.666667 | 0.666667 |
| 2.5 | 112.5 | 1.51042 | 0.274286 | 24 | 60 | 15 | 171.66 | 0.5 | 0.666667 | 0.75 | 0.666667 |

Units: m, m³, m², m⁴. The reproduce command is `shipshape gate1`.
