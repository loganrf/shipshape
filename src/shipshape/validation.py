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
