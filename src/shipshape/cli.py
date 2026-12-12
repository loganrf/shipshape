"""``shipshape``: hull setup and hydrostatics from the command line.

    shipshape hydro design.sc --hull Hull --drafts 0.2:2.0:0.1 [--forward +Y --up +Z --origin X,Y,Z]
                              [--density seawater] [--midship 15.0] [--lpp 29.0] [--out table.csv|.json]
    shipshape bonjean design.sc --hull Hull --stations 0:30:3 --drafts 0.5,1.0,1.5 [--out bonjean.csv]
    shipshape setup design.sc --dims dims.json [--n 10 --half-ends --waterlines 0.5,1,2 --buttocks 1,2]
                              --save out.sc
    shipshape gate1 [--out report.md]

Distances on the command line are in m, as in the reports; the design itself is in mm.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

from .cad import Cad
from .frame import AxisMap
from .hullform import PlaneSet, Principal, setup
from .hydrostatics import COLUMNS, Hull, bonjean, upright
from .units import density


def _range(text: str) -> list[float]:
    """``a:b:step`` (inclusive) or ``a,b,c``."""
    if ":" in text:
        a, b, step = (float(v) for v in text.split(":"))
        n = int(round((b - a) / step))
        return [round(a + i * step, 9) for i in range(n + 1)]
    return [float(v) for v in text.split(",") if v.strip()]


def _frame(args) -> AxisMap:
    origin = [float(v) for v in args.origin.split(",")] if args.origin else [0.0, 0.0, 0.0]
    return AxisMap(origin=origin, forward=args.forward, up=args.up)


def _write_table(path: str | None, header: list[str], rows: list[list]) -> None:
    if path and path.endswith(".json"):
        Path(path).write_text(json.dumps([dict(zip(header, r)) for r in rows], indent=1))
        return
    out = open(path, "w", newline="") if path else sys.stdout
    w = csv.writer(out)
    w.writerow(header)
    w.writerows(rows)
    if path:
        out.close()


def _open(design: str, extra: list[str] = ()) -> Cad:
    folders = {str(Path(design).resolve().parent), str(Path.cwd())} | {str(Path(p).resolve().parent) for p in extra if p}
    return Cad.headless(design=design, allow_paths=sorted(folders))


def cmd_hydro(args) -> int:
    hull = Hull(bodies=args.hull, frame=_frame(args), density=density(args.density),
                midship_x=args.midship * 1000 if args.midship is not None else None,
                lpp=args.lpp * 1000 if args.lpp is not None else None)
    with _open(args.design, [args.out]) as cad:
        t = time.perf_counter()
        rows = upright(cad, hull, _range(args.drafts))
        took = time.perf_counter() - t
    _write_table(args.out, COLUMNS, [[getattr(r, c) for c in COLUMNS] for r in rows])
    notes = [n for r in rows for n in r.notes]
    print(f"{len(rows)} drafts in {took:.1f} s" + (f"; {len(notes)} notes: " + "; ".join(notes) if notes else ""), file=sys.stderr)
    return 0


def cmd_bonjean(args) -> int:
    hull = Hull(bodies=args.hull, frame=_frame(args))
    xs = _range(args.stations)
    drafts = _range(args.drafts)
    with _open(args.design, [args.out]) as cad:
        a = bonjean(cad, hull, [x * 1000 for x in xs], drafts)
    _write_table(args.out, ["x_m"] + [f"T={d:g}" for d in drafts], [[x] + list(map(float, a[i])) for i, x in enumerate(xs)])
    return 0


def cmd_setup(args) -> int:
    dims = Principal(**json.loads(Path(args.dims).read_text()))
    planes = PlaneSet(n=args.n, half_ends=args.half_ends,
                      waterlines=_range(args.waterlines) if args.waterlines else [],
                      buttocks=_range(args.buttocks) if args.buttocks else [])
    design = args.design if Path(args.design).exists() else None
    folders = sorted({str(Path(args.save).resolve().parent), str(Path.cwd())})
    with Cad.headless(design=design, allow_paths=folders) as cad:
        r = setup(cad, dims, planes, _frame(args))
        cad.save(Path(args.save).resolve())
    print(f"{len(r.planes)} planes and {len(r.sketches)} construction boxes in folder '{'Shipshape'}'; saved {args.save}", file=sys.stderr)
    return 0


def cmd_gate1(args) -> int:
    from .validation import gate1_report

    text, ok = gate1_report()
    if args.out:
        Path(args.out).write_text(text)
    else:
        print(text)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="shipshape", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def frame_args(q):
        q.add_argument("--forward", default="+X", help="model axis that is ship forward (default +X)")
        q.add_argument("--up", default="+Z", help="model axis that is ship up (default +Z)")
        q.add_argument("--origin", help="model point (mm) of AP, centreplane and baseline: X,Y,Z")

    q = sub.add_parser("hydro", help="upright hydrostatic table")
    q.add_argument("design")
    q.add_argument("--hull", nargs="+", required=True, help="hull body name(s)")
    q.add_argument("--drafts", required=True, help="m: a:b:step or a,b,c")
    q.add_argument("--density", default="seawater")
    q.add_argument("--midship", type=float, help="m from AP (default: middle of the waterline)")
    q.add_argument("--lpp", type=float, help="m, the length for MCT (default: LWL)")
    q.add_argument("--out")
    frame_args(q)
    q.set_defaults(fn=cmd_hydro)

    q = sub.add_parser("bonjean", help="section areas at stations and drafts")
    q.add_argument("design")
    q.add_argument("--hull", nargs="+", required=True)
    q.add_argument("--stations", required=True, help="m from AP: a:b:step or a,b,c")
    q.add_argument("--drafts", required=True)
    q.add_argument("--out")
    frame_args(q)
    q.set_defaults(fn=cmd_bonjean)

    q = sub.add_parser("setup", help="parameters, planes and construction boxes")
    q.add_argument("design", help="design to add to (a new one when the file does not exist)")
    q.add_argument("--dims", required=True, help="JSON file of principal dimensions (m, degrees)")
    q.add_argument("--n", type=int, default=10)
    q.add_argument("--half-ends", action="store_true")
    q.add_argument("--waterlines")
    q.add_argument("--buttocks")
    q.add_argument("--save", required=True)
    frame_args(q)
    q.set_defaults(fn=cmd_setup)

    q = sub.add_parser("gate1", help="run V-01 and V-02 and write the report")
    q.add_argument("--out")
    q.set_defaults(fn=cmd_gate1)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
