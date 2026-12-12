# Q-07 on the 100 ft hull

As of 12 Dec 2026. SolidCraft 0.62.0, headless `solidcraft-cli` on Linux x86_64.

The design is [tests/data/hull-100ft.sc](../tests/data/hull-100ft.sc) ("Hull - displacement
monohull"). It is a loft through 11 station sketches, St00 at the transom (Y = 0) to St10 at the bow
(Y = 30 480 mm). Its parameter `DWL` is 1200 mm. Model axes: forward +Y, up +Z, port −X.

The body has 4 faces: a flat transom (its lowest point is 1050 mm above the baseline), a flat deck at
3048 mm, a 200 mm flat at the bow, and one spline face for the bottom and the sides. The hull has no
chine edges. The body goes 2.12 mm below the baseline (spec R-06).

```bash
shipshape hydro tests/data/hull-100ft.sc --hull Hull --forward +Y --drafts 0.1:3.0:0.1
```

## Results

Seawater, 1.025 t/m³. LCB and LCF are from the transom (Y = 0). Midship is the middle of the
waterline, and MCT uses LWL. Units: m, m², m³, t, t/cm and t·m/cm.

| T | ∇ | Δ | LCB | KB | Awp | LCF | BMt | BMl | KMt | KMl | TPC | MCT | WSA | LWL | BWL | Cb | Cp | Cm | Cwp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.1 | 2.188 | 2.242 | 15.803 | 0.061 | 34.369 | 15.662 | 10.556 | 186.846 | 10.617 | 186.907 | 0.352 | 0.299 | 34.506 | 13.996 | 3.410 | 0.458 | 0.738 | 0.621 | 0.720 |
| 0.6 | 37.658 | 38.599 | 14.924 | 0.369 | 99.944 | 14.255 | 5.168 | 87.556 | 5.537 | 87.925 | 1.024 | 1.399 | 104.696 | 24.158 | 5.612 | 0.463 | 0.606 | 0.764 | 0.737 |
| 1.0 | 84.088 | 86.191 | 14.209 | 0.612 | 129.415 | 13.063 | 3.475 | 73.133 | 4.086 | 73.745 | 1.326 | 2.224 | 145.187 | 28.338 | 5.928 | 0.501 | 0.598 | 0.838 | 0.770 |
| 1.1 | 97.258 | 99.689 | 14.037 | 0.671 | 133.289 | 12.881 | 3.122 | 68.676 | 3.793 | 69.347 | 1.366 | 2.372 | 153.555 | 28.860 | 5.940 | 0.516 | 0.606 | 0.851 | 0.778 |
| **1.2 (DWL)** | **110.658** | **113.424** | **13.898** | **0.729** | **134.549** | **12.899** | **2.787** | **61.847** | **3.516** | **62.576** | **1.379** | **2.417** | **160.115** | **29.024** | **5.944** | **0.535** | **0.620** | **0.862** | **0.780** |
| 1.5 | 151.375 | 155.159 | 13.643 | 0.896 | 136.862 | 13.001 | 2.096 | 47.168 | 2.992 | 48.065 | 1.403 | 2.486 | 179.436 | 29.440 | 5.970 | 0.574 | 0.650 | 0.883 | 0.779 |
| 2.0 | 221.238 | 226.769 | 13.469 | 1.166 | 143.720 | 13.206 | 1.582 | 35.748 | 2.749 | 36.914 | 1.473 | 2.706 | 212.761 | 29.955 | 6.083 | 0.607 | 0.679 | 0.894 | 0.789 |
| 2.5 | 296.519 | 303.932 | 13.449 | 1.443 | 158.785 | 13.587 | 1.463 | 32.234 | 2.906 | 33.677 | 1.628 | 3.232 | 249.896 | 30.316 | 6.308 | 0.620 | 0.702 | 0.883 | 0.830 |
| 3.0 | 381.146 | 390.675 | 13.526 | 1.734 | 180.452 | 13.987 | 1.556 | 30.916 | 3.290 | 32.650 | 1.850 | 3.963 | 291.428 | 30.480 | 6.663 | 0.626 | 0.729 | 0.858 | 0.889 |

## Findings

1. **At low drafts the CAD kernel refuses the waterplane cut.** Between 1 mm and 180 mm, most cuts
   fail with "split_intersecting_proto_edges: two proto edges overlap along less than their
   definitions can split". Of the drafts tested, the cuts at 5 mm, 80 mm and from 200 mm up work.
   The R-03 retry (the plane moved by 0.01 mm) does not help, and a move of 10 mm does not help.
   A cut with a box and an intersect with a box fail in the same way. All failures are where the
   bottom is almost flat near the keel, where the loft also goes below the baseline (R-06). We did
   not find the cause.
2. **A cut in two first makes these drafts work.** When the hull is first cut in two on the
   centreplane, each half cuts at all tested drafts except 60 mm. When it is first cut in two at
   midship, each half cuts at all tested drafts except 1 mm and 100 mm. Both ways give the same
   volumes. The solver now does this as a second R-03 retry: the centreplane first, then a
   transverse plane. The new faces between the halves are inside the hull, so the solver removes
   them from the wetted surface. A note in the row tells when the solver used this retry. Each
   try uses its own checkpoint and releases it, because SolidCraft keeps only the last 16
   checkpoints. All the drafts that we tested from 0.01 m to 3.0 m now work.
3. **Transom.** At 1.05 m the waterplane touches the transom at one point. The cut works, and the
   row agrees with the mesh check, but this split takes 6.9 s, not 0.6 s. Above 1.05 m the
   waterplane crosses the transom face, and all cuts work at the usual time.
4. **Chines.** This hull has no chine edges, so this hull does not test them. The simple bodies in
   `tests/test_split_edges.py` test cuts through chine edges.
5. **The `model.faces` centroid is not exact.** On this hull it is up to 12 mm from the exact value
   (8.2 mm at 1.2 m, 11.9 mm at 2.0 m). The face area is exact. The solver used this centroid for
   the LCF. It now uses the centre of mass of the prism that it extrudes from the face, moved back by
   half the prism's thickness. This changed the LCF by −9 mm to +12 mm and changed no other
   column. Gate 1 could not find this, because the box and the Wigley hull are symmetric fore and
   aft. The plugin spike still uses the `model.faces` centroid.

## Check against a mesh

`src/shipshape/meshcheck.py` gives an independent check that does not use `solid.split_body`. It reads the
hull as triangles (`model.mesh`) at chord tolerances of 2 mm and 4 mm. A finer mesh is more than
the 16 384-triangle limit. It clips the triangles at the waterplane and integrates with the
divergence theorem. The fields are zero on the waterplane, so only the wetted triangles count. The
mesh is inside the curved hull, and its error falls about linearly with the tolerance, so a
Richardson step removes that term.

| Drafts | ∇ | LCB | KB | Awp | LCF | It | Il | WSA |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.2 m (DWL) | 0.013 % | 0.009 % | 0.005 % | 0.008 % | 0.002 % | 0.023 % | 0.009 % | 0.006 % |
| 0.2 m to 3.0 m, largest | 0.13 % | 0.015 % | 0.11 % | 0.06 % | 0.019 % | 0.13 % | 0.14 % | 0.05 % |
| 0.1 m (cut in two) | 0.41 % | 0.05 % | 0.19 % | 0.11 % | 0.03 % | 0.10 % | 0.36 % | 0.11 % |

The differences get larger at low drafts, because the waterline region becomes thin against a
2 mm mesh. Below 0.06 m the mesh cannot check the results to better than about 3 %. There the B-rep
values are between the 2 mm mesh value and the extrapolated value. `tests/test_hull100.py` runs this
check at 0.1 m, 1.05 m and 1.2 m.

## Time

30 drafts from 0.1 m to 3.0 m take 128 s headless: 4.3 s per draft. The 0.1 m draft needs the cut
in two. One draft uses about 10 CAD calls. The time for each draft, for six drafts from 0.4 m to 2.4 m:

| Command | Calls per draft | Seconds per draft |
| --- | --- | --- |
| `solid.split_body` (the waterplane and midship) | 2.0 | 2.92 |
| `solid.extrude` (the waterplane prism) | 1.0 | 1.59 |
| `inspect.measure` | 2.2 | 0.50 |
| `model.faces` | 3.0 | 0.23 |
| `component.properties` | 1.0 | 0.12 |
| Total | 10.3 | 5.36 |

- A split takes 0.6 s to 1.5 s on this hull, against about 70 ms on the Wigley hull. The spec
  (R-04) uses 0.6 s.
- The prism extrude takes 1.6 s, because its face is bounded by a long spline.
- The midship cut costs one split for one value (Am, and so Cm and Cp). Phase 3 can calculate it
  only at the drafts that need it.

The plugin spike on this hull (no midship cut), each case in a fresh session:

| Case | Host calls (used of limit) | Guest ms | Wall time (s) |
| --- | --- | --- | --- |
| `waterplane`, 15 drafts from 0.2 m | 95 of 256 | 4 | 37.0 |
| `waterplane-job`, 29 drafts from 0.2 m | 179 of 1 048 576 | 10 | 76.3 |

Its volumes agree with the Python table to 2e-16. Its fuel is 0.64 million per draft.
