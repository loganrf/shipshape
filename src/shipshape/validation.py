"""Gate 1 of the spec's validation plan as a report: V-01 (box barge) and V-02 (Wigley hull)
against closed forms, plus the upright-table performance target (30 drafts in < 60 s)."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import numpy as np

from .cad import Cad
from .hydrostatics import Hull, upright
from .testbodies import Box, Wigley

BOX = Box(L=20000, B=6000, D=3000)
WIGLEY = Wigley(L=30000, B=3000, T=1875, D=3000)
BOX_DRAFTS = [0.25, 0.5, 1.0, 1.5, 2.0, 2.75]
WIGLEY_DRAFTS = [0.2, 0.5, 1.0, 1.5, 1.875, 2.5]


def _check(name, rows, body, key, kind, limit):
    """Worst error over the drafts: ``kind`` 'rel' (fraction) or 'abs' (m)."""
    worst = 0.0
    for r in rows:
        ex = body.exact(r.draft * 1000)[key]
        got = getattr(r, key)
        err = abs(got - ex) / abs(ex) if kind == "rel" else abs(got - ex)
        worst = max(worst, err)
    return name, key, kind, limit, worst, worst <= limit


def gate1_report() -> tuple[str, bool]:
    lines: list[str] = []
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        with Cad.headless(allow_paths=[tmp]) as cad:
            cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
            cad.insert_step(WIGLEY.write_step(Path(tmp) / "wigley.step"))
            version = cad.s.server_version
            t = time.perf_counter()
            box_rows = upright(cad, Hull(bodies=["Barge"]), BOX_DRAFTS)
            t_box = time.perf_counter() - t
            t = time.perf_counter()
            w_rows = upright(cad, Hull(bodies=["Wigley"]), WIGLEY_DRAFTS)
            t_w = time.perf_counter() - t
            # Performance target: a table of 30 drafts.
            drafts30 = list(np.round(np.linspace(0.1, 2.9, 30), 4))
            t = time.perf_counter()
            upright(cad, Hull(bodies=["Wigley"]), drafts30)
            t30 = time.perf_counter() - t
            unchanged = sorted(cad.measure()) == ["Barge", "Wigley"]

    checks += [
        _check("V-01", box_rows, BOX, "volume", "rel", 1e-3),
        _check("V-01", box_rows, BOX, "kb", "abs", 1e-3),
        _check("V-01", box_rows, BOX, "bmt", "abs", 1e-3),
        _check("V-01", box_rows, BOX, "bml", "abs", 1e-3),
        _check("V-02", w_rows, WIGLEY, "volume", "rel", 1e-3),
        _check("V-02", w_rows, WIGLEY, "kb", "rel", 2e-3),
        _check("V-02", w_rows, WIGLEY, "bmt", "rel", 2e-3),
        _check("V-02", w_rows, WIGLEY, "bml", "rel", 2e-3),
    ]
    wsa_worst = max(abs(r.wsa - WIGLEY.wetted_surface(r.draft * 1000)) / WIGLEY.wetted_surface(r.draft * 1000) for r in w_rows)
    perf_ok = t30 < 60
    ok = all(c[-1] for c in checks) and perf_ok and unchanged

    lines.append(f"# Gate 1 validation report\n\nSolidCraft {version}, headless. Result: **{'PASS' if ok else 'FAIL'}**.\n")
    lines.append("Box barge 20 m x 6 m x 3 m at drafts " + ", ".join(f"{d:g}" for d in BOX_DRAFTS) + " m. "
                 "Wigley hull L = 30 m, B = 3 m, T = 1.875 m, wall-sided to D = 3 m, at drafts "
                 + ", ".join(f"{d:g}" for d in WIGLEY_DRAFTS) + " m (1.875 m is the edge between two faces).\n")
    lines.append("| Test | Value | Pass limit | Worst error | Result |\n| --- | --- | --- | --- | --- |")
    for name, key, kind, limit, worst, passed in checks:
        lim = f"{limit * 100:g} %" if kind == "rel" else f"{limit * 1000:g} mm"
        err = f"{worst * 100:.2e} %" if kind == "rel" else f"{worst * 1000:.2e} mm"
        lines.append(f"| {name} | {key} | {lim} | {err} | {'pass' if passed else 'FAIL'} |")
    lines.append(f"| V-02 | wetted surface (quadrature) | none set | {wsa_worst * 100:.2e} % | info |")
    lines.append(f"| Performance | 30-draft upright table, Wigley | < 60 s | {t30:.1f} s | {'pass' if perf_ok else 'FAIL'} |")
    lines.append(f"| Q-01 (Python) | design unchanged after analysis | same bodies | {'same' if unchanged else 'changed'} | {'pass' if unchanged else 'FAIL'} |")
    lines.append(f"\nRun times: box table {t_box:.2f} s for {len(BOX_DRAFTS)} drafts; Wigley table {t_w:.2f} s for {len(WIGLEY_DRAFTS)} drafts.\n")
    lines.append("## Wigley upright table\n")
    cols = ["draft", "volume", "kb", "bmt", "bml", "awp", "lcf", "wsa", "cb", "cp", "cm", "cwp"]
    lines.append("| " + " | ".join(cols) + " |\n| " + " | ".join("---" for _ in cols) + " |")
    for r in w_rows:
        lines.append("| " + " | ".join(f"{getattr(r, c):.6g}" for c in cols) + " |")
    lines.append("\nUnits: m, m³, m², m⁴. The reproduce command is `shipshape gate1`.\n")
    return "\n".join(lines), ok


# -- Gate 2 ------------------------------------------------------------------------------------

#: V-03 cases: volume (m³) and G (m, ship frame).
V03_CASES = [
    (180.0, (10.0, 0.0, 2.0)), (180.0, (10.4, 0.0, 2.0)), (180.0, (9.5, 0.0, 1.0)),
    (180.0, (10.0, 0.1, 2.0)), (180.0, (10.4, -0.08, 2.0)), (90.0, (9.8, 0.05, 1.2)),
]


def gate2_report(hull100: str | Path) -> tuple[str, bool]:
    """Gate 2 of the spec's validation plan: V-03 (box barge at trim and heel) and V-04 (the
    100 ft hull: station integration from offsets, and a clipped mesh as the independent check),
    with the wall-sided GZ (V-01) and the GZ performance target (16 angles in < 2 min)."""
    from .frame import AxisMap
    from .meshcheck import hydro, richardson, submerged
    from .offsets import offsets, station_grid, station_hydrostatics
    from .stability import earth_axes, equilibrium, gz_curve, up_vector

    hull100 = Path(hull100)
    rows: list[tuple] = []  # test, value, limit, worst, pass
    lines: list[str] = []
    with tempfile.TemporaryDirectory():
        with Cad.headless() as cad:
            version = cad.s.server_version
            cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
            barge = Hull(bodies=["Barge"])
            worst_T = worst_trim = worst_heel = 0.0
            for vol, G in V03_CASES:
                f = equilibrium(cad, barge, vol * 1.025, *G)
                ex = BOX.equilibrium(vol, G)
                worst_T = max(worst_T, abs(f.draft - ex["draft"]))
                worst_trim = max(worst_trim, abs(f.trim_angle - ex["trim_angle"]))
                worst_heel = max(worst_heel, abs(f.heel - ex["heel"]))
            rows += [("V-03", "draft", "1 mm", f"{worst_T * 1000:.2e} mm", worst_T <= 1e-3),
                     ("V-03", "trim angle", "0.05°", f"{worst_trim:.2e}°", worst_trim <= 0.05),
                     ("V-03", "heel", "0.05°", f"{worst_heel:.2e}°", worst_heel <= 0.05)]
            heels = [0, 5, 10, 15, 20, 25]
            c = gz_curve(cad, barge, 180.0 * 1.025, 10.0, 0.0, 2.0, heels)
            worst_gz = max(abs(p.gz - BOX.gz_wall_sided(1500, 2.0, p.heel)) for p in c.points)
            rows.append(("V-01", "GZ, wall-sided, 0° to 25°", "2 mm", f"{worst_gz * 1000:.2e} mm", worst_gz <= 2e-3))
        hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))
        with Cad.headless(design=hull100, allow_paths=[hull100.parent]) as cad:
            (r,) = upright(cad, hull, [1.2])
            t = time.perf_counter()
            xs, zs = station_grid(cad, hull, 20, 50.0, 1200.0)
            st = station_hydrostatics(offsets(cad, hull, xs, zs), 1200.0)
            t_off = time.perf_counter() - t
            meshes = []
            for tol in (2.0, 4.0):
                m = cad.call("model.mesh", body="Hull", tolerance=tol)
                meshes.append((np.array(m["positions"], dtype=float), np.array(m["triangles"])))
            mesh = richardson(hydro(*meshes[0], 1200.0), hydro(*meshes[1], 1200.0))
            kg = 1.6
            gm, gm_s = r.kmt - kg, st.kmt - kg
            gm_m = mesh["kb"] + mesh["it"] / mesh["volume"] - kg
            e_v = abs(st.volume - r.volume) / r.volume
            e_gm = abs(gm_s - gm) / gm
            e_vm = abs(mesh["volume"] - r.volume) / r.volume
            e_gmm = abs(gm_m - gm) / gm
            rows += [("V-04", "∇, station integration (Simpson)", "0.5 %", f"{e_v * 100:.3f} %", e_v <= 5e-3),
                     ("V-04", "GM (KG 1.6 m), station integration", "2 %", f"{e_gm * 100:.3f} %", e_gm <= 2e-2),
                     ("V-04", "∇, clipped mesh", "0.5 %", f"{e_vm * 100:.3f} %", e_vm <= 5e-3),
                     ("V-04", "GM (KG 1.6 m), clipped mesh", "2 %", f"{e_gmm * 100:.3f} %", e_gmm <= 2e-2)]
            G = np.array([13.9, 0.0, kg])
            heels = list(range(0, 85, 5))
            c = gz_curve(cad, hull, r.displacement, *G, heels)
            fr = hull.frame
            worst = 0.0
            for p in c.points:
                u = up_vector(p.trim_angle, p.heel)
                origin = fr.to_model((np.array([c.x_ref, 0.0, 0.0]) + p.level * u) * 1000)
                (v1, b1), (v2, b2) = (submerged(P, T, origin, fr.dir_to_model(u)) for P, T in meshes)
                B = fr.to_ship(2 * b1 - b2) / 1000
                _, h = earth_axes(u)
                worst = max(worst, abs(float((B - G) @ h) - p.gz))
            rows.append(("ST-01", "GZ 0° to 80°, against the clipped mesh", "2 mm (none set)", f"{worst * 1000:.2f} mm", worst <= 2e-3))
            per16 = c.seconds * 16 / len(heels)
            rows.append(("Performance", f"GZ curve, {len(heels)} angles, free trim", "< 120 s for 16",
                         f"{c.seconds:.1f} s ({per16:.1f} s for 16)", per16 < 120))
    ok = all(x[-1] for x in rows)
    lines.append(f"# Gate 2 validation report\n\nSolidCraft {version}, headless. Result: **{'PASS' if ok else 'FAIL'}**.\n")
    lines.append("V-03: the 20 m x 6 m x 3 m box barge in six conditions of trim and heel, against the closed "
                 "form for a wall-sided box. V-04: the 100 ft hull at the DWL (1.2 m). The independent check is a "
                 "clipped triangle mesh of the hull (`shipshape.meshcheck`), not a separate program: no "
                 "other hydrostatics program was available.\n")
    lines.append("| Test | Value | Pass limit | Error | Result |\n| --- | --- | --- | --- | --- |")
    for name, what, lim, err, passed in rows:
        lines.append(f"| {name} | {what} | {lim} | {err} | {'pass' if passed else 'FAIL'} |")
    lines.append(f"\nOffsets for V-04: 21 stations x 25 waterlines, {t_off:.0f} s.\n")
    lines.append("## 100 ft hull at the DWL\n")
    lines.append("| Method | ∇ (m³) | LCB (m) | KB (m) | KMt (m) | GM, KG 1.6 m (m) |\n| --- | --- | --- | --- | --- | --- |")
    lines.append(f"| B-rep (`upright`) | {r.volume:.3f} | {r.lcb:.3f} | {r.kb:.4f} | {r.kmt:.4f} | {gm:.4f} |")
    lines.append(f"| Station integration | {st.volume:.3f} | {st.lcb:.3f} | {st.kb:.4f} | {st.kmt:.4f} | {gm_s:.4f} |")
    lines.append(f"| Clipped mesh | {mesh['volume']:.3f} | {mesh['lcb']:.3f} | {mesh['kb']:.4f} | "
                 f"{mesh['kb'] + mesh['it'] / mesh['volume']:.4f} | {gm_m:.4f} |")
    lines.append("\n## GZ curve, 100 ft hull, Δ at the DWL, LCG 13.9 m, KG 1.6 m, free trim\n")
    lines.append("| Heel (°) | GZ (m) | Draft at x_ref (m) | Trim (m) |\n| --- | --- | --- | --- |")
    for p in c.points:
        lines.append(f"| {p.heel:g} | {p.gz:.4f} | {p.draft:.4f} | {p.trim:.4f} |")
    lines.append("\nThe reproduce command is `shipshape gate2`.\n")
    return "\n".join(lines), ok
