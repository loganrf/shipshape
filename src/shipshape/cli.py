"""``shipshape``: hull setup and hydrostatics from the command line.

    shipshape hydro design.sc --hull Hull --drafts 0.2:2.0:0.1 (or 10%:90%:10%) [--forward +Y --up +Z --origin X,Y,Z]
                              [--density seawater] [--midship 15.0] [--lpp 29.0] [--out table.csv|.json]
    shipshape bonjean design.sc --hull Hull --stations 0:30:3 --drafts 0.5,1.0,1.5 [--out bonjean.csv]
    shipshape setup design.sc --dims dims.json [--n 10 --half-ends --waterlines 0.5,1,2 --buttocks 1,2]
                              --save out.sc
    shipshape gate1 [--out report.md]
    shipshape equilibrium design.sc --hull Hull --displacement 113.4 --g 13.9,0,1.6 [--out floating.json]
    shipshape gz design.sc --hull Hull --displacement 113.4 --g 13.9,0,1.6 [--heels 0:80:5] [--out gz.csv]
    shipshape kn design.sc --hull Hull --displacements 60:160:20 [--heels 0:80:5] [--out kn.csv]
    shipshape tanks design.sc --hull Hull --loading loading.json [--tank "FO 1P"] [--steps 10] [--out tanks.csv]
    shipshape condition design.sc --hull Hull --loading loading.json --condition "Full load departure"
                              [--criteria is2008-2.2|criteria.json] [--heels 0:80:5] [--out result.json]
    shipshape damage design.sc --hull Hull --loading loading.json [--damage damage.json] --condition "Full load departure"
                              --case "Engine room" [--criteria cfr42-damage|criteria.json] [--heels 0:60:5]
                              [--out result.json]
    shipshape floodable design.sc --hull Hull (--loading loading.json --condition C | --displacement 113.4 --g 13.9,0,1.6)
                              [--centres 3:27:3] [--permeability 0.95 0.85] [--margin 0.076] [--out floodable.csv|.json]
    shipshape iso12217 design.sc --hull Hull --loading loading.json [--iso iso.json] [--heels 0:180:5] [--out iso.json]
    shipshape offsets design.sc --hull Hull --stations 20 --dz 0.05 --top 2.0 [--out offsets.csv]
    shipshape lightship design.sc --hull Hull [--material-density 7.85 --shell-mm 7 --deck-mm 6 --bulkhead-mm 5]
                              [--bulkheads 3,8,13 --inner-decks 1.0 --house House --house-mm 4]
                              [--framing 0.4 --margin 0.05 --kg-margin 0.1] [--loading loading.json]
                              [--dwl 1.2] [--out lightship.json] [--write-loading new.json]
    shipshape resistance design.sc --hull Hull (--draft 1.2 | --loading l.json --condition C) --speeds 5:12:0.5 [--stern normal|u|v|pram]
                              [--appendages Rudder Skeg | --sapp 4.5] [--k2 1.5] [--ie-formula] [--s-formula]
                              [--out resistance.json|.csv]
    shipshape propulsion design.sc --hull Hull (--draft 1.2 | --loading l.json --condition C) --D 0.9 [--screws 2] [--rpm 600]
    shipshape planing [design.sc --hull Hull] (--loading l.json --condition C | --displacement 4.5 --lcg 4.4)
                              [--vcg 0.6 --f 0 --epsilon 0] [--beam 2.4] [--deadrise 12.5] --speeds 20:60:5
                              [--dcf 0.0004] [--out planing.json|.csv]
    shipshape cfd-case design.sc --hull Hull (--draft 1.2 | --loading l.json --condition C) --speeds 8,9,10
                              --out case-folder [--cells 16] [--hull-level 4] [--layers 3] [--iterations 2000]
                              [--np 4] [--full] [--mesh-study] [--design-speed 9]
    shipshape cfd-import case-folder [--out cfd.json|.csv]
    shipshape assembly design.sc [--role "Hull form=envelope" ...] [--envelope-from "Hull structure" --cap 3.0]
                              [--loading loading.json --write-loading new.json] [--no-afloat] [--out assembly.json]
    shipshape baseline design.sc --hull Hull --loading loading.json --name Concept [--conditions A B]
                              [--criteria is2008-2.2] [--heels 0:80:5] [--out baseline.json]
    shipshape compare design.sc --baseline baseline.json [--role ...] [--envelope-from ... --cap 3.0]
                              [--limits mass=5,draft=0.05,gmt=10] [--report compare.md] [--out compare.json]
    shipshape gate2 [--hull100 tests/data/hull-100ft.sc] [--out report.md]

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

from .cad import Cad, CadError
from .frame import AxisMap
from .hullform import PlaneSet, Principal, setup
from .hydrostatics import COLUMNS, Hull, bonjean, pct_drafts, upright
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
                lpp=args.lpp * 1000 if args.lpp is not None else None,
                openings=list(args.openings or []))
    with _open(args.design, [args.out]) as cad:
        t = time.perf_counter()
        if "%" in args.drafts:
            drafts = pct_drafts(cad, hull, _range(args.drafts.replace("%", "")))
        else:
            drafts = _range(args.drafts)
        rows = upright(cad, hull, drafts)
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


def _point(text: str) -> list[float]:
    v = [float(x) for x in text.split(",")]
    if len(v) != 3:
        raise SystemExit(f"give a point as x,y,z (m), not {text!r}")
    return v


def _hull(args) -> Hull:
    return Hull(bodies=args.hull, frame=_frame(args), density=density(args.density),
                lpp=args.lpp * 1000 if getattr(args, "lpp", None) is not None else None,
                openings=list(getattr(args, "openings", None) or []))


def _dump(path: str | None, data) -> None:
    text = json.dumps(data, indent=1, default=float)
    if path:
        Path(path).write_text(text)
    else:
        print(text)


def cmd_equilibrium(args) -> int:
    from .stability import equilibrium

    with _open(args.design, [args.out]) as cad:
        f = equilibrium(cad, _hull(args), args.displacement, *_point(args.g))
    _dump(args.out, f.as_dict())
    return 0


def cmd_waterlines(args) -> int:
    from .waterlines import COLUMNS as WL_COLUMNS, draw, waterline_range

    lo, hi, step = args.displacement
    lcg = vcg = None
    if args.g is not None:
        lcg, _, vcg = _point(args.g)
    hull = Hull(bodies=args.hull, frame=_frame(args), density=density(args.density),
                midship_x=args.midship * 1000 if args.midship is not None else None,
                lpp=args.lpp * 1000 if args.lpp is not None else None,
                openings=list(args.openings or []))
    with _open(args.design, [args.out, args.save]) as cad:
        t = time.perf_counter()
        wr = waterline_range(cad, hull, lo, hi, step, lcg=lcg, vcg=vcg)
        took = time.perf_counter() - t
        if args.save:
            names = draw(cad, hull, wr, labels=not args.no_labels)
            cad.save(Path(args.save).resolve())
            print(f"{len(names)} sketches in folder 'Shipshape waterlines'; saved {args.save}", file=sys.stderr)
    _write_table(args.out, WL_COLUMNS, [[getattr(r, c) for c in WL_COLUMNS] for r in wr.rows])
    a, b = wr.draft_range
    print(f"{len(wr.rows)} waterlines ({wr.mode}) in {took:.1f} s; midship draft {a:.3f} m to {b:.3f} m", file=sys.stderr)
    return 0


def cmd_gz(args) -> int:
    from .stability import gz_curve

    points = {}
    for item in args.point or []:
        name, _, xyz = item.partition("=")
        points[name] = _point(xyz)
    with _open(args.design, [args.out]) as cad:
        c = gz_curve(cad, _hull(args), args.displacement, *_point(args.g), _range(args.heels), points=points)
    names = list(points)
    _write_table(args.out, ["heel", "gz", "draft", "trim", "lcb", "tcb", "vcb"] + [f"h_{n}" for n in names],
                 [[p.heel, p.gz, p.draft, p.trim, p.lcb, p.tcb, p.vcb] + [p.heights[n] for n in names] for p in c.points])
    for n, a in c.flooding.items():
        print(f"{n}: under at {a:.2f}°" if a is not None else f"{n}: not under", file=sys.stderr)
    print(f"{len(c.points)} heels in {c.seconds:.1f} s ({c.evaluations} cuts)", file=sys.stderr)
    return 0


def cmd_kn(args) -> int:
    from .stability import kn_table

    with _open(args.design, [args.out]) as cad:
        t = kn_table(cad, _hull(args), _range(args.displacements), _range(args.heels))
    _write_table(args.out, ["displacement", "lcg"] + [f"KN{h:g}" for h in t.heels],
                 [[d, t.lcg[i]] + list(map(float, t.kn[i])) for i, d in enumerate(t.displacements)])
    return 0


def cmd_tanks(args) -> int:
    from .loading import Loading, calibration

    ld = Loading.load(args.loading)
    tanks = [t for t in ld.tanks if args.tank is None or t.name == args.tank]
    if not tanks:
        raise SystemExit(f"no tank {args.tank!r}")
    out = []
    with _open(args.design, [args.out]) as cad:
        for t in tanks:
            out += calibration(cad, _hull(args), t, n=args.steps)
    cols = ["name", "sounding", "ullage", "volume", "percent", "mass", "lcg", "tcg", "vcg", "fsm"]
    _write_table(args.out, cols, [[getattr(r, c) for c in cols] for r in out])
    return 0


def cmd_condition(args) -> int:
    from .loading import Loading
    from .stability import condition_stability

    ld = Loading.load(args.loading)
    with _open(args.design, [args.out]) as cad:
        cs = condition_stability(cad, _hull(args), ld, args.condition, args.criteria, _range(args.heels))
    a = cs.assessment
    from .loading import arrival_note

    note = arrival_note(ld, args.condition)
    data = {"condition": cs.condition.as_dict(), "floating": cs.floating.as_dict(), "notes": [note] if note else [],
            "gz": [{"heel": p.heel, "gz": p.gz, "draft": p.draft, "trim": p.trim} for p in cs.curve.points],
            "flooding": cs.curve.flooding, "criteria": a.as_dict(),
            "limit": "Results support design work. They are not from approved software (spec R-09)."}
    _dump(args.out, data)
    print(f"{a.set_name}: {'PASS' if a.passed else 'FAIL'}", file=sys.stderr)
    for c in a.checks:
        print(f"  {c.id:8} {c.text:28} {c.value:9.4f} {c.unit:6} min {c.limit:g}  margin {c.margin:+.4f}  "
              f"{'pass' if c.passed else 'FAIL'} {c.detail}", file=sys.stderr)
    for w in a.weather:
        print(f"  2.3, wind to {w.direction}: lw1 {w.lw1:.4f} m, θ0 {w.theta0:.2f}° (max {w.theta0_limit:.2f}°), "
              f"θ1 {w.theta1:.2f}°, θ2 {w.theta2:.2f}°, area a {w.area_a:.4f}, area b {w.area_b:.4f} m·rad", file=sys.stderr)
        for m in w.warnings:
            print(f"    warning: {m}", file=sys.stderr)
    if a.note:
        print(f"  Note: {a.note}", file=sys.stderr)
    if note:
        print(f"  Note: {note}", file=sys.stderr)
    return 0 if a.passed else 1


def cmd_damage(args) -> int:
    from .damage import Damage, damage_stability
    from .loading import Loading

    ld, dm = Loading.load(args.loading), Damage.load(args.damage or args.loading)
    cases = [c.name for c in dm.cases] if args.case == ["all"] else args.case
    out, ok = [], True
    with _open(args.design, [args.out]) as cad:
        for case in cases:
            r = damage_stability(cad, _hull(args), ld, dm, args.condition, case, args.criteria, _range(args.heels))
            out.append(r.as_dict())
            a, f = r.assessment, r.floating
            ok = ok and a.passed
            print(f"{case}: {'PASS' if a.passed else 'FAIL'} ({a.set_name})", file=sys.stderr)
            print(f"  T {f.draft:.3f} m, T AP {f.draft_ap:.3f} m, T FP {f.draft_fp:.3f} m, heel {f.heel:+.2f}°, "
                  f"GM {f.gmt:.3f} m, GM upright {r.gm_upright:.3f} m", file=sys.stderr)
            for b in r.battery:
                print(f"  Note: {b['note']}", file=sys.stderr)
            for c in a.checks:
                lim = f"max {c.limit:g}" if c.text == "Angle of heel" else f"min {c.limit:g}"
                print(f"  {c.id:6} {c.text:36} {c.value:9.4f} {c.unit:6} {lim:9} {'pass' if c.passed else 'FAIL'} "
                      f"{c.detail}", file=sys.stderr)
    _dump(args.out, {"condition": args.condition, "cases": out,
                     "limit": "Results support design work. They are not from approved software (spec R-09)."})
    return 0 if ok else 1


def cmd_floodable(args) -> int:
    from .damage import floodable_length, margin_line

    with _open(args.design, [args.out]) as cad:
        hull = _hull(args)
        if args.loading:
            from .loading import Loading

            if not args.condition:
                raise SystemExit("give --condition with --loading")
            res = Loading.load(args.loading).evaluate(cad, hull, args.condition)
            disp, lcg, kg = res.displacement, res.lcg, res.kg_fluid
        elif args.displacement is not None and args.g:
            disp, (lcg, _, kg) = args.displacement, _point(args.g)
        else:
            raise SystemExit("give --loading and --condition, or --displacement and --g")
        marg = margin_line(cad, hull, margin=args.margin)
        if args.centres:
            centres = _range(args.centres)
        else:
            x0, x1 = min(p[0] for p in marg), max(p[0] for p in marg)
            centres = [x0 + (x1 - x0) * i / 10 for i in range(1, 10)]
        curves = []
        for mu in args.permeability:
            t0 = time.perf_counter()
            c = floodable_length(cad, hull, disp, lcg, kg, centres, permeability=mu, margin=marg)
            curves.append(c)
            print(f"μ {mu}: {time.perf_counter() - t0:.0f} s", file=sys.stderr)
            for p in c.points:
                print(f"  x {p.x:8.3f} m  floodable length {p.length:8.3f} m{'  (to the end of the hull)' if p.limited else ''}",
                      file=sys.stderr)
    if args.out and args.out.endswith(".csv"):
        header = ["x"] + [f"length_mu_{c.permeability:g}" for c in curves]
        rows = [[centres[i]] + [c.points[i].length for c in curves] for i in range(len(centres))]
        _write_table(args.out, header, rows)
    else:
        _dump(args.out, {"displacement": disp, "lcg": lcg, "kg": kg, "curves": [c.as_dict() for c in curves],
                         "limit": "Results support design work. They are not from approved software (spec R-09)."})
    return 0


def cmd_iso12217(args) -> int:
    from .iso12217 import IsoInputs, assess
    from .loading import Loading

    ld, iso = Loading.load(args.loading), IsoInputs.load(args.iso or args.loading)
    with _open(args.design, [args.out]) as cad:
        r = assess(cad, _hull(args), ld, iso, _range(args.heels) if args.heels else None,
                   progress=lambda s: print(f"  {s} ...", file=sys.stderr))
    from .loading import arrival_note

    note = arrival_note(ld, iso.conditions["loaded_arrival"], arrival=True) if "loaded_arrival" in iso.conditions else None
    if note and note not in r.warnings:
        r.warnings.append(note)
    data = r.as_dict()
    data["limit"] = "Results support design work. They are not from approved software (spec R-09)."
    _dump(args.out, data)
    print(f"{data['standard']}, option {r.option}: LH {r.lh:.2f} m, BH {r.bh:.2f} m, FM {r.fm:.3f} m, "
          f"m_LDC {r.m_ldc:.0f} kg", file=sys.stderr)
    for o in r.offset:
        phi = f"{o.phi_o:.2f}°" if o.phi_o is not None else "none (capsize)"
        print(f"  offset-load {o.name}: φO {phi}, crew moment {o.heeling_moment:.3f} kN·m", file=sys.stderr)
    for c in r.categories:
        print(f"Category {c.category}: {'PASS' if c.passed else 'FAIL'}", file=sys.stderr)
        for k in c.checks:
            v = "-" if k.value is None else f"{k.value:.4g}"
            lim = "-" if k.limit is None else f"{k.limit:.4g}"
            print(f"  {k.clause:9} {k.text:44} {v:>9} {k.kind} {lim:>9} {k.unit:7} {'pass' if k.passed else 'FAIL'} "
                  f"{k.condition} {k.detail}", file=sys.stderr)
    print(f"Category given by the calculated tests: {r.category or 'none'}", file=sys.stderr)
    for w in r.warnings:
        print(f"  warning: {w}", file=sys.stderr)
    print("  Not checked: " + "; ".join(r.not_checked), file=sys.stderr)
    return 0 if r.category else 1


def cmd_offsets(args) -> int:
    from .offsets import offsets, station_grid

    hull = _hull(args)
    with _open(args.design, [args.out]) as cad:
        xs, zs = station_grid(cad, hull, args.stations, args.dz * 1000, args.top * 1000)
        off = offsets(cad, hull, xs, zs)
    _write_table(args.out, ["x_m"] + [f"WL{z / 1000:g}" for z in off.z], off.rows())
    return 0


def cmd_lightship(args) -> int:
    from .lightship import Scantlings, estimate, lightship, with_estimate
    from .loading import Loading

    sc = Scantlings(density=args.material_density, shell_mm=args.shell_mm, deck_mm=args.deck_mm,
                    transom_mm=args.transom_mm, bulkhead_mm=args.bulkhead_mm,
                    bulkheads=_range(args.bulkheads) if args.bulkheads else (),
                    inner_deck_mm=args.inner_deck_mm,
                    inner_decks=_range(args.inner_decks) if args.inner_decks else (),
                    house_bodies=list(args.house or []), house_mm=args.house_mm,
                    framing=args.framing, margin=args.margin)
    data = json.loads(Path(args.loading).read_text()) if args.loading else {}
    with _open(args.design, [args.out, args.loading]) as cad:
        hull = _hull(args)
        est = estimate(cad, hull, sc)
        ls = lightship(cad, hull, est, Loading.from_json(data) if data else None, kg_margin=args.kg_margin, dwl=args.dwl)
    _dump(args.out, {"scantlings": sc.__dict__, "structure": est.as_dict(), "lightship": ls.as_dict(),
                     "limit": "An estimate for early design. The thicknesses and the allowances are inputs: check them."})
    if args.write_loading:
        _dump(args.write_loading, with_estimate(data, est))
    return 0


def _resistance(args, fuel_tanks=None):
    """The resistance of ``args`` (measured on the B-rep). With ``fuel_tanks`` and a condition:
    also the fuel mass (t) in those tanks; None: tanks named FO... or ...fuel..."""
    from .loading import Loading
    from .resistance import STERN, afloat, at_condition, measure, resistance, with_formulas

    if (args.draft is None) == (args.condition is None) or (args.condition and not args.loading):
        raise SystemExit("give --draft, or --condition with --loading")
    kw = dict(cstern=STERN[args.stern], appendages=list(args.appendages or []), k2=args.k2, sapp=args.sapp)
    fl, fuel = None, None
    with _open(args.design, [args.out, args.loading]) as cad:
        t = time.perf_counter()
        if args.hull:
            hull = _hull(args)
        else:
            # An assembly: the hull is the envelope; the appendage bodies give SAPP.
            from .assembly import read

            asm = read(cad, _frame(args))
            env = asm.with_role("envelope")
            if not env:
                raise SystemExit("give --hull, or give a component of the assembly the role envelope")
            hull = Hull(bodies=env, frame=_frame(args), density=density(args.density), openings=asm.with_role("opening"))
            if not args.appendages and args.sapp is None:
                kw["appendages"] = asm.with_role("appendage")
        if args.condition:
            loading = Loading.from_json(_loading_data(args))
            fl = afloat(cad, hull, loading, args.condition)
            m = at_condition(cad, hull, fl, **kw)
            if fuel_tanks is not False:
                names = set(fuel_tanks or [t.name for t in loading.tanks if is_fuel_tank(t.name)])
                lines = loading.evaluate(cad, hull, args.condition).lines
                fuel = sum(ln["mass"] for ln in lines if ln["name"] in names)
        else:
            m = measure(cad, hull, args.draft, **kw)
        planing = _planing_inputs(cad, hull, args, m) if getattr(args, "method", None) == "savitsky" else None
        m.planing = planing
        m.waterplane = None
        if getattr(args, "drive_check", False):
            # KB and BMl at the mean draft, for the trim from the thrust (propulsion).
            from .hydrostatics import upright

            m.waterplane = upright(cad, hull, [fl.mean if fl else args.draft])[0]
        took = time.perf_counter() - t
    p = with_formulas(m.particulars, ie=args.ie_formula, s=args.s_formula)
    from .resistance import speed_marks, with_marks

    marks = speed_marks(getattr(args, "cruise_speed", None), getattr(args, "top_speed", None))
    speeds = with_marks(_range(args.speeds), marks)
    if getattr(args, "hull_speed", False):
        from .resistance import up_to_hull_speed

        speeds, _, extra = up_to_hull_speed(speeds, p.L)
        m.notes.extend(extra)
    try:
        if planing is not None:
            from .planing import savitsky
            from .propulsion import planing_rows

            rows, extra = planing_rows(savitsky(planing, speeds))
            m.notes.extend(extra)
            if not rows:
                raise ValueError("Savitsky gives no result at any speed: give faster speeds")
        else:
            rows = resistance(p, speeds, args.method)
    except ValueError as e:
        raise SystemExit(str(e))
    return m, p, rows, fl, fuel, took


def _loading_data(args) -> dict:
    """The loading data of ``--loading``, or the copy that battery sizing changed (EL3)."""
    data = getattr(args, "loading_data", None)
    return data if data is not None else json.loads(Path(args.loading).read_text())


SIZED = "Battery (sized)"


def _with_battery(data: dict, condition: str, mass_t: float, centre: tuple[float, float, float]) -> dict:
    """``data`` with the item "Battery (sized)" (lightship, weight group battery) in ``condition``,
    in place of an earlier one."""
    data = json.loads(json.dumps(data))
    data["items"] = [i for i in data.get("items", []) if i.get("name") != SIZED]
    data["items"].append({"name": SIZED, "group": "lightship", "weight_group": "battery", "mass": mass_t,
                          "lcg": centre[0], "tcg": centre[1], "vcg": centre[2]})
    for c in data.get("conditions", []):
        if c["name"] == condition:
            c["items"] = [n for n in c.get("items", []) if n != SIZED] + [SIZED]
    return data


def _size_battery(args, battery, drive, power_at) -> tuple[dict, list[str]]:
    """EL3b: the battery for ``--target-range`` at ``--target-speed``. ``power_at(args)`` gives
    (P kW at the target speed, electrical: bool) for the hull of ``args``. With ``--condition`` the
    battery goes into the condition and the run repeats until the mass changes by less than 1 %
    (at most 5 repeats). It sets ``args.battery_kwh`` (and ``args.loading_data``)."""
    from dataclasses import replace

    from marinekit.energy import Drive, size_battery

    if args.target_speed is None or not args.target_speed > 0:
        raise SystemExit("give --target-speed (kn) with --target-range")
    centre = (args.battery_lcg, args.battery_tcg, args.battery_vcg)
    if args.condition and None in (centre[0], centre[2]):
        raise SystemExit("give --battery-lcg and --battery-vcg (m) to put the sized battery in the condition")
    notes, repeats, mass, sizing = [], [], None, None
    base = _loading_data(args) if args.condition else None
    for i in range(6):
        pkw, electrical = power_at(args)
        d = Drive(motor_rated=None, hotel=drive.hotel, margin=0.0, electrical=True) if electrical else drive
        try:
            sizing = size_battery(args.target_speed, pkw, args.target_range, battery, d,
                                  args.specific_energy, args.energy_density)
        except ValueError as e:
            raise SystemExit(str(e))
        new = sizing.mass_kg / 1000
        repeats.append({"repeat": i, "energy_kwh": sizing.energy_kwh, "mass_t": new, "pb_kw": pkw,
                        "draft": getattr(args, "_mean_draft", None)})
        if not args.condition:
            notes.append("with --draft the displacement does not change: give --condition (and the battery "
                         "position) to add the battery mass and repeat")
            break
        if mass is not None and abs(new - mass) <= 0.01 * mass:
            break
        if i == 5:
            notes.append("the battery mass did not settle within 1 % in 5 repeats")
            break
        mass = new
        args.loading_data = _with_battery(base, args.condition, new, (centre[0], centre[1] or 0.0, centre[2]))
    args.battery_kwh = sizing.energy_kwh
    battery = replace(battery, energy=sizing.energy_kwh)
    return {"sizing": sizing.as_dict(), "repeats": repeats, "battery_item": SIZED if args.condition else None,
            "notes": notes + sizing.notes}, notes + sizing.notes


def _planing_inputs(cad, hull, args, m):
    """The Savitsky inputs (EL3, ``propulsion --method savitsky``): the displacement and LCG of the
    condition, or of the hull at the draft (LCG = LCB); the beam and deadrise measured at the LCG
    (or given); VCG of the condition (general case) or none (simple case)."""
    from .loading import Loading
    from .planing import Planing, measure as measure_planing

    p = m.particulars
    vcg = args.vcg
    if args.condition:
        c = Loading.from_json(_loading_data(args)).evaluate(cad, hull, args.condition)
        disp, lcg = c.displacement, c.lcg
        vcg = c.kg if vcg is None else vcg
    else:
        disp = p.volume * p.hulls * p.rho / 1000
        lcg = (m.x_ap + m.x_fp) / 2 + p.lcb / 100 * p.L
    pm = measure_planing(cad, hull, lcg)
    m.notes.extend(n for n in pm.notes if n not in m.notes)
    beam = args.beam if args.beam is not None else pm.beam
    beta = args.deadrise if args.deadrise is not None else pm.deadrise
    try:
        return Planing(displacement=disp, beam=beam, deadrise=beta, lcg=lcg - pm.x_transom,
                       vcg=None if args.simple else vcg, f=args.f, epsilon=args.epsilon, rho=p.rho)
    except ValueError as e:
        raise SystemExit(str(e))


from .loading import is_fuel_tank  # noqa: E402,F401 (moved to loading for EL4; kept here for old imports)


def cmd_resistance(args) -> int:
    from .resistance import COLUMNS as RCOLS, METHOD_NAMES, hull_speed, marked_points, speed_marks

    m, p, rows, fl, _, took = _resistance(args, fuel_tanks=False)
    marked = marked_points(rows, speed_marks(args.cruise_speed, args.top_speed), ["rt", "pe"], m.notes)
    if args.out and args.out.endswith(".csv"):
        _write_table(args.out, RCOLS, [[getattr(r, c) for c in RCOLS] for r in rows])
    else:
        _dump(args.out, {"method": METHOD_NAMES[args.method], "draft": args.draft,
                         "condition": fl.as_dict() if fl else None, "measured": m.as_dict(), "used": p.as_dict(),
                         "hull_speed_kn": round(hull_speed(p.L), 2), "marked": marked, "rows": [r.as_dict() for r in rows]})
    notes = list(dict.fromkeys(m.notes + [n for r in rows for n in r.notes]))
    print(f"measured in {took:.1f} s" + (f"; {len(notes)} notes: " + "; ".join(notes) if notes else ""), file=sys.stderr)
    return 0


def cmd_planing(args) -> int:
    """Planing hull resistance, Savitsky (1964)."""
    from .loading import Loading
    from .planing import COLUMNS as PCOLS, Planing, measure, savitsky

    disp, lcg, vcg, cond = args.displacement, args.lcg, args.vcg, None
    measured = None
    if args.condition and not (args.loading and args.design):
        raise SystemExit("--condition needs the design and --loading")
    if not args.condition and (disp is None or lcg is None):
        raise SystemExit("give --displacement and --lcg, or --loading and --condition")
    beam, beta, x_t = args.beam, args.deadrise, args.transom
    if args.design:
        if not args.hull:
            raise SystemExit("give --hull with the design")
        with _open(args.design, [args.out, args.loading]) as cad:
            hull = _hull(args)
            if args.condition:
                c = Loading.from_json(json.loads(Path(args.loading).read_text())).evaluate(cad, hull, args.condition)
                disp, lcg = c.displacement, c.lcg
                vcg = c.kg if vcg is None and not args.simple else vcg
                cond = args.condition
            measured = measure(cad, hull, lcg)
        beam = beam if beam is not None else measured.beam
        beta = beta if beta is not None else measured.deadrise
        x_t = x_t if x_t is not None else measured.x_transom
    if beam is None or beta is None:
        raise SystemExit("give --beam and --deadrise (or the design and --hull, to measure them)")
    x_t = x_t or 0.0
    # The radius of gyration in pitch for the dynamic porpoising check: given, or 0.25 of the hull length.
    r_g = args.r_g if args.r_g is not None else (0.25 * measured.length if measured and measured.length else None)
    try:
        p = Planing(displacement=disp, beam=beam, deadrise=beta, lcg=lcg - x_t, vcg=None if args.simple else vcg,
                    f=args.f, epsilon=args.epsilon, rho=density(args.density) * 1000, dcf=args.dcf,
                    r_g=r_g if r_g else None)
    except ValueError as e:
        raise SystemExit(str(e))
    from .resistance import marked_points, speed_marks, with_marks

    marks = speed_marks(args.cruise_speed, args.top_speed)
    rows = savitsky(p, with_marks(_range(args.speeds), marks))
    if args.out and args.out.endswith(".csv"):
        _write_table(args.out, PCOLS, [[getattr(r, c) for c in PCOLS] for r in rows])
    else:
        _dump(args.out, {"method": "Savitsky (1964), planing hull", "condition": cond, "inputs": p.as_dict(),
                         "measured": measured.as_dict() if measured else None,
                         "marked": marked_points(rows, marks, ["rt", "pe", "rt_bf", "pe_bf"]),
                         "rows": [r.as_dict() for r in rows]})
    notes = list(dict.fromkeys((measured.notes if measured and (args.beam is None or args.deadrise is None) else [])
                               + [n for r in rows for n in r.notes]))
    if notes:
        print(f"{len(notes)} notes: " + "; ".join(notes), file=sys.stderr)
    return 0


def cmd_cfd_case(args) -> int:
    """An OpenFOAM resistance case of the hull at the draft or the condition (CF-01 to CF-09, CF-11)."""
    import numpy as np

    from . import cfd

    if not args.out:
        raise SystemExit("give --out, the case folder")
    args.method, args.ie_formula, args.s_formula = "holtrop", False, False
    args.stern, args.appendages, args.sapp, args.k2 = "normal", [], 0.0, 1.5
    m, p, _, fl, _, _ = _resistance(args, fuel_tanks=False)
    frame = _frame(args)
    with _open(args.design) as cad:
        bodies = args.hull or []
        if not bodies:
            from .assembly import read

            bodies = read(cad, frame).with_role("envelope")
        pts, tris = [], []
        for b in bodies:
            mesh, tol = None, args.chord
            for _ in range(12):   # SolidCraft gives at most 16384 triangles a call: coarser until it fits
                try:
                    mesh = cad.call("model.mesh", body=b, tolerance=tol)
                    break
                except CadError as e:
                    if "budget" not in str(e):
                        raise
                    tol *= 2
            if mesh is None:
                raise SystemExit(f"{b}: the mesh does not fit the transfer budget")
            if tol > args.chord:
                print(f"{b}: chord tolerance {tol:g} mm (asked {args.chord:g} mm; at most 16384 triangles)", file=sys.stderr)
            tris.append(np.array(mesh["triangles"], dtype=int).reshape(-1, 3) + sum(len(x) for x in pts))
            pts.append(np.array(mesh["positions"], dtype=float).reshape(-1, 3))
    P = (np.vstack(pts) - np.asarray(frame.origin, dtype=float)) @ frame.rotation * 1e-3
    lpp = float(P[:, 0].max())
    ta, tf = (fl.draft_ap, fl.draft_fp) if fl else (args.draft, args.draft)
    wl = lambda x: [x, 0.0, ta + (tf - ta) * x / lpp]  # noqa: E731
    ends = cfd.to_case(np.array([wl(m.x_ap), wl(m.x_fp)]), ta, tf, lpp)
    try:
        setup = cfd.Setup(name=Path(args.out).name, L=p.L, B=p.B, T=p.T, S=p.S, x_ap=float(ends[0, 0]),
                          x_fp=float(ends[1, 0]), speeds=_range(args.speeds), rho=p.rho, nu=p.nu,
                          half=not args.full, cells=args.cells, hull_level=args.hull_level, layers=args.layers,
                          iterations=args.iterations, processors=args.np, mesh_study=args.mesh_study,
                          design_speed=args.design_speed)
    except ValueError as e:
        raise SystemExit(str(e))
    files = cfd.case_files(setup, cfd.stl_ascii("hull", cfd.to_case(P, ta, tf, lpp), np.vstack(tris)))
    cfd.write_case(args.out, files)
    plan = cfd.plan(setup)
    print(f"wrote {len(files)} files in {args.out}: {len(plan.meshes)} mesh(es), {len(plan.runs)} run(s); "
          f"run ./Allrun there with OpenFOAM, then shipshape cfd-import {args.out}", file=sys.stderr)
    return 0


def cmd_cfd_import(args) -> int:
    """The results of an OpenFOAM case from cfd-case (CF-10, CF-11)."""
    from . import cfd

    try:
        desc, res, notes = cfd.read_results(args.case)
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"cannot read the case: {e}")
    design = desc["setup"]["design_speed"]
    if design is None:
        sp = sorted(desc["setup"]["speeds"])
        design = sp[(len(sp) - 1) // 2]
    study = cfd.mesh_study(res, design)
    if args.out and args.out.endswith(".csv"):
        _write_table(args.out, cfd.COLUMNS, [[getattr(r, c) for c in cfd.COLUMNS] for r in res])
    else:
        _dump(args.out, {"case": desc["name"], "setup": desc["setup"], "runs": [r.as_dict() for r in res],
                         "mesh_study": study, "notes": notes})
    if notes:
        print(f"{len(notes)} notes: " + "; ".join(notes), file=sys.stderr)
    return 0


def cmd_propulsion(args) -> int:
    from marinekit.energy import COLUMNS as ECOLS

    from .propulsion import COLUMNS as PCOLS, Fuel, Propeller, add_battery, battery_inputs, propulsion
    from .resistance import hull_speed, marked_points, speed_marks

    battery = drive = None
    args.sizing = None
    if args.target_range is not None:
        if args.fuel_mass or args.fuel_tanks:
            raise SystemExit("battery sizing (--target-range) needs no fuel")
        if args.battery_kwh is None:
            args.battery_kwh = 1.0          # a template: sizing sets the energy
        try:
            battery, drive = battery_inputs(args)
        except ValueError as e:
            raise SystemExit(str(e))
        args.sizing, _ = _size_battery(args, battery, drive, _power_at)
    elif args.battery_kwh is None and args.condition and args.specific_energy and args.loading:
        # EL4: the battery energy from the battery items of the condition (mass × specific energy).
        from .loading import Loading, battery_energy_note, battery_items

        items = battery_items(Loading.from_json(_loading_data(args)), args.condition)
        if items:
            if any(i.mass is None for i in items):
                raise SystemExit("battery items with a body: give --battery-kwh")
            mass = sum(i.mass for i in items)
            args.battery_kwh = mass * args.specific_energy
            args.battery_note = battery_energy_note(mass, args.specific_energy)
    if args.battery_kwh is not None:
        if args.fuel_mass or args.fuel_tanks:
            raise SystemExit("give a battery (--battery-kwh) or fuel (--fuel-mass, --fuel-tanks), not both")
        try:
            battery, drive = battery_inputs(args)
        except ValueError as e:
            raise SystemExit(str(e))
    if args.thruster:
        return _thruster_propulsion(args, battery, drive)
    if args.D is None:
        raise SystemExit("give --D (propeller diameter) or --thruster (data sheet)")
    args.drive_check = True
    m, p, rows, fl, fuel_mass, took = _resistance(args, fuel_tanks=False if battery else args.fuel_tanks)
    if args.fuel_mass is not None:
        fuel_mass = args.fuel_mass
    fuel = None
    if fuel_mass and not battery:
        fuel = Fuel(mass=fuel_mass, sfc=args.sfc, reserve=args.reserve, aux_kw=args.aux_kw, margin=args.margin)
    prop = Propeller(D=args.D, Z=args.Z, count=args.screws, hub=args.hub, ear=args.ear, pd=args.pd, rpm=args.rpm,
                     keller_k=args.keller_k, eta_s=args.eta_s, eta_g=args.eta_g, scale=not args.no_scale)
    try:
        wake = _pair(args.wake, "--wake") if args.wake else ((0.0, 0.0) if args.method == "savitsky" else None)
        res = propulsion(p, rows, prop, design_speed=args.design_speed, fuel=fuel, max_power_kw=args.max_power,
                         wake=wake)
    except ValueError as e:
        raise SystemExit(str(e))
    check, extra = _drive_checks(args, m, p, max(q.thrust for q in res.points) * 1e3 * prop.count,
                                 prop.hub_height, prop.D)
    res.notes.extend(extra)
    energy = None
    if battery:
        energy = add_battery(res, battery, drive, args.eta_g)
    marks = speed_marks(args.cruise_speed, args.top_speed)
    if args.out and args.out.endswith(".csv"):
        cols = PCOLS + ([c for c in ECOLS if c not in PCOLS] if energy else [])
        epts = {q.speed: q for q in energy.points} if energy else {}
        _write_table(args.out, cols, [[getattr(q, c) if hasattr(q, c) else getattr(epts.get(q.speed), c, None)
                                       for c in cols] for q in res.points])
    else:
        _dump(args.out, {"power_source": "battery" if battery else "fuel", "sizing": args.sizing,
                         "battery_note": getattr(args, "battery_note", None),
                         **({"battery": energy.battery.as_dict(), "drive": energy.drive.as_dict(),
                             "best_range": energy.best_range,
                             "energy": energy.as_dict() | {"marked": marked_points(
                                 energy.points, marks, ["p_draw_kw", "current_a", "range_nm", "energy_per_nm"])}}
                            if energy else {}),
                         "method": ("given w, t, etaR 1" if wake else "Holtrop and Mennen (1982) w, t, etaR")
                                   + "; Wageningen B-series (Oosterveld and van Oossanen 1975); Keller",
                         "resistance_method": args.method, "draft": args.draft,
                         "planing": m.planing.as_dict() if m.planing else None,
                         "condition": fl.as_dict() if fl else None, "used": p.as_dict(),
                         "hull_speed_kn": round(hull_speed(p.L), 2),
                         "marked": marked_points(res.points, marks,
                                                 ["pe", "pd_kw", "pb_kw", "rpm", "fuel_kg_h", "range_nm"]),
                         "fuel": fuel.__dict__ if fuel else None, "propeller": prop.__dict__,
                         "drive_check": check,
                         "result": res.as_dict(), "resistance": [r.as_dict() for r in rows]})
    notes = list(dict.fromkeys((args.sizing["notes"] if args.sizing else [])
                               + ([args.battery_note] if getattr(args, "battery_note", None) else []) + m.notes + res.notes
                               + [n for q in res.points for n in q.notes]))
    print(f"measured in {took:.1f} s; P/D {res.pd:.3f}, AE/A0 {res.ear:.3f}"
          + (f"; {len(notes)} notes: " + "; ".join(notes) if notes else ""), file=sys.stderr)
    return 0


def _power_at(args) -> tuple[float, bool]:
    """kW at ``args.target_speed`` for battery sizing: PB of the propellers, or the electrical power
    of the thrusters (then True)."""
    import argparse

    from .propulsion import Propeller, propulsion, thruster_inputs

    # The full speed list with the target speed: the propeller is chosen as in the main run.
    q = argparse.Namespace(**{**vars(args), "cruise_speed": args.target_speed, "top_speed": None, "hull_speed": False})
    m, p, rows, fl, *_ = _resistance(q, fuel_tanks=False)
    args._mean_draft = fl.mean if fl else args.draft
    if not rows:
        raise SystemExit(f"no resistance at the target speed {args.target_speed} kn")
    if args.thruster:
        from marinekit.thruster import thruster_points

        w, t = _pair(args.thruster_wake, "--thruster-wake")
        pts = thruster_points(rows, thruster_inputs(args), w=w, t=t, margin=args.margin)
        pt = next(x for x in pts if abs(x.speed - args.target_speed) < 1e-9)
        if pt.pb_kw is None:
            raise SystemExit(f"the thrusters cannot give the thrust at the target speed {args.target_speed} kn")
        return pt.pb_kw, True
    if args.D is None:
        raise SystemExit("give --D (propeller diameter) or --thruster (data sheet)")
    prop = Propeller(D=args.D, Z=args.Z, count=args.screws, hub=args.hub, ear=args.ear, pd=args.pd, rpm=args.rpm,
                     keller_k=args.keller_k, eta_s=args.eta_s, eta_g=args.eta_g, scale=not args.no_scale)
    wake = _pair(args.wake, "--wake") if args.wake else ((0.0, 0.0) if args.method == "savitsky" else None)
    try:
        res = propulsion(p, rows, prop, design_speed=args.design_speed, wake=wake)
    except ValueError as e:
        raise SystemExit(str(e))
    return next(x for x in res.points if abs(x.speed - args.target_speed) < 1e-9).pb_kw, False


def _drive_checks(args, m, p, thrust_n, z_shaft, D):
    """``propulsion.drive_checks`` for a propulsion run: the shaft height and the largest thrust."""
    from .propulsion import drive_checks

    wp = m.waterplane
    if z_shaft >= p.TA:
        raise SystemExit(f"the shaft centre ({z_shaft:.3f} m) is above the waterline at AP ({p.TA:.3f} m)")
    return drive_checks(thrust_n, z_shaft, D, p.TA, p.T, p.volume * p.hulls * p.rho / 1000, wp.kb if wp else None,
                        wp.bml if wp else None, args.vcg, trim=args.method != "savitsky")


def _thruster_propulsion(args, battery, drive) -> int:
    """``shipshape propulsion --thruster``: thrusters from a data sheet (EL2), with a battery or alone."""
    from marinekit.energy import COLUMNS as ECOLS, Drive
    from marinekit.thruster import COLUMNS as TCOLS, thruster_points

    from .propulsion import add_battery, thruster_inputs, thruster_notes
    from .resistance import hull_speed, marked_points, speed_marks

    if args.fuel_mass or args.fuel_tanks:
        raise SystemExit("thrusters are electrical: give a battery (--battery-kwh), not fuel")
    if args.D is not None:
        raise SystemExit("give --D (propeller) or --thruster (data sheet), not both")
    try:
        w, t = (float(x) for x in args.thruster_wake.split(","))
    except ValueError:
        raise SystemExit("give --thruster-wake as w,t, for example 0.05,0.05")
    try:
        thruster = thruster_inputs(args)
    except (OSError, ValueError) as e:
        raise SystemExit(f"thruster table: {e}")
    if (args.thruster_z is None) != (args.thruster_d is None):
        raise SystemExit("give --thruster-z and --thruster-d together (the checks of the thrust and the ventilation)")
    args.drive_check = args.thruster_z is not None
    m, p, rows, fl, _, took = _resistance(args, fuel_tanks=False)
    try:
        points = thruster_points(rows, thruster, w=w, t=t, margin=args.margin)
    except ValueError as e:
        raise SystemExit(str(e))
    notes = thruster_notes(thruster, points)
    check = None
    if args.drive_check:
        check, extra = _drive_checks(args, m, p, max(thruster.thrust) * thruster.count, args.thruster_z, args.thruster_d)
        notes.extend(extra)
    energy = None
    if battery:
        # The data sheet power is electrical and the margin is already on the thrust.
        drive = Drive(motor_rated=None, hotel=drive.hotel, margin=0.0, electrical=True)
        res = _ThrusterResult(points, notes)
        energy = add_battery(res, battery, drive)
    marks = speed_marks(args.cruise_speed, args.top_speed)
    epts = {q.speed: q for q in energy.points} if energy else {}
    if args.out and args.out.endswith(".csv"):
        cols = TCOLS + ([c for c in ECOLS if c not in TCOLS] if energy else [])
        _write_table(args.out, cols, [[getattr(q, c) if hasattr(q, c) else getattr(epts.get(q.speed), c, None)
                                       for c in cols] for q in points])
    else:
        _dump(args.out, {"power_source": "battery" if battery else None, "drive": "thruster",
                         "sizing": getattr(args, "sizing", None), "battery_note": getattr(args, "battery_note", None),
                         "thruster": thruster.as_dict(), "wake": {"w": w, "t": t}, "margin_pct": args.margin,
                         "drive_check": check,
                         **({"battery": energy.battery.as_dict(), "battery_drive": energy.drive.as_dict(),
                             "best_range": energy.best_range,
                             "energy": energy.as_dict() | {"marked": marked_points(
                                 energy.points, marks, ["p_draw_kw", "current_a", "range_nm", "energy_per_nm"])}}
                            if energy else {}),
                         "method": "thruster bollard data, thrust falls linearly to the pitch speed",
                         "resistance_method": args.method, "draft": args.draft,
                         "condition": fl.as_dict() if fl else None, "used": p.as_dict(),
                         "hull_speed_kn": round(hull_speed(p.L), 2),
                         "marked": marked_points(points, marks, ["pe", "thrust", "power_w", "pb_kw", "rpm"]),
                         "points": [q.as_dict() for q in points], "notes": notes,
                         "resistance": [r.as_dict() for r in rows]})
    all_notes = list(dict.fromkeys((args.sizing["notes"] if getattr(args, "sizing", None) else [])
                                   + ([args.battery_note] if getattr(args, "battery_note", None) else []) + m.notes + notes + (energy.notes if energy else [])
                                   + [n for q in points for n in q.notes]))
    print(f"measured in {took:.1f} s; {thruster.count} thruster(s), {len(thruster.power)} table points"
          + (f"; {len(all_notes)} notes: " + "; ".join(all_notes) if all_notes else ""), file=sys.stderr)
    return 0


class _ThrusterResult:
    """The parts of a propulsion ``Result`` that ``add_battery`` uses."""

    def __init__(self, points, notes):
        self.points, self.notes = points, notes


def _pair(text: str, name: str) -> tuple[float, float]:
    try:
        a, b = (float(x) for x in text.split(","))
    except ValueError:
        raise SystemExit(f"give {name} as w,t, for example 0.05,0.05")
    return a, b


def _roles(args) -> dict[str, str]:
    roles = {}
    for text in args.role or []:
        name, sep, role = text.rpartition("=")
        if not sep or not name:
            raise SystemExit(f"give a role as component=role, not {text!r}")
        roles[name.strip()] = role.strip()
    return roles


def _read_assembly(cad, args, frame, out: dict):
    """Read the assembly; with --envelope-from, make the envelope first (it goes in ``out``)."""
    from .assembly import make_envelope, read

    roles = _roles(args)
    body_roles = {}
    if args.envelope_from:
        pre = read(cad, frame, roles)
        plates = [b.name for b in pre.bodies if b.group in args.envelope_from or
                  pre.parts[b.component].name in args.envelope_from]
        if not plates:
            raise SystemExit(f"no bodies in {', '.join(args.envelope_from)}")
        env = make_envelope(cad, plates, frame, cap=args.cap)
        out["envelope"] = env.as_dict()
        body_roles[env.body] = "envelope"
        for b in pre.bodies:     # an envelope made here replaces the envelopes of the design
            if "envelope" in b.roles:
                body_roles[b.name] = ",".join(r for r in b.roles if r != "envelope") or "ignore"
    return read(cad, frame, roles, body_roles)


def cmd_assembly(args) -> int:
    from .assembly import with_assembly
    from .stability import equilibrium

    frame = _frame(args)
    data = json.loads(Path(args.loading).read_text()) if args.loading else None
    out: dict = {}
    with _open(args.design, [args.out, args.loading, args.write_loading]) as cad:
        with cad.scratch():
            asm = _read_assembly(cad, args, frame, out)
            out.update(asm.as_dict())
            if not args.no_afloat and asm.lines:
                tot = asm.total()
                hull = asm.hull(density(args.density))
                fl = equilibrium(cad, hull, tot.mass, tot.lcg, tot.tcg, tot.vcg)
                out["hull"] = {"bodies": hull.bodies, "openings": hull.openings}
                out["floating"] = {k: float(getattr(fl, k)) for k in ("draft", "draft_ap", "draft_fp", "trim", "heel", "gmt")}
                if fl.gmt is not None:
                    out["inertia"]["roll_period"] = asm.inertia().roll_period(fl.gmt)
    _dump(args.out, out)
    if args.write_loading:
        _dump(args.write_loading, with_assembly(data or {}, asm))
    for g in asm.groups():
        print(f"  {g.name:28} {g.mass:10.3f} t  LCG {g.lcg:8.3f}  TCG {g.tcg:7.3f}  VCG {g.vcg:7.3f} m", file=sys.stderr)
    t = asm.total()
    print(f"  {t.name:28} {t.mass:10.3f} t  LCG {t.lcg:8.3f}  TCG {t.tcg:7.3f}  VCG {t.vcg:7.3f} m", file=sys.stderr)
    if asm.lines:
        gy = out["inertia"]
        roll = f"; roll period {gy['roll_period']:.2f} s (no added mass)" if gy.get("roll_period") else ""
        print(f"  radii of gyration: kxx {gy['kxx']:.3f}  kyy {gy['kyy']:.3f}  kzz {gy['kzz']:.3f} m{roll}", file=sys.stderr)
        if gy["point_masses"]:
            print(f"  warning: point masses (no body inertia): {', '.join(gy['point_masses'])}", file=sys.stderr)
    for w in asm.warnings + out.get("envelope", {}).get("notes", []):
        print(f"  warning: {w}", file=sys.stderr)
    return 0


def cmd_baseline(args) -> int:
    from .compare import save_baseline

    data = json.loads(Path(args.loading).read_text())
    with _open(args.design, [args.out, args.loading]) as cad:
        with cad.scratch():
            b = save_baseline(cad, _hull(args), data, args.name, args.criteria, args.conditions, _range(args.heels))
    _dump(args.out, b.as_dict())
    for g in b.groups:
        print(f"  {g['name']:28} {g['mass']:10.3f} t  VCG {g['vcg']:7.3f} m", file=sys.stderr)
    for c in b.conditions:
        print(f"  {c['name']:28} {c['displacement']:10.3f} t  T {c['draft']:6.3f} m  GMt {c['gmt']:7.3f} m  "
              f"{'pass' if c['passed'] else 'FAIL'}", file=sys.stderr)
    return 0


def _limits(text: str | None) -> dict | None:
    if not text:
        return None
    keys = {"mass": "mass_pct", "draft": "draft_m", "gmt": "gmt_pct"}
    out = {}
    for part in text.split(","):
        k, sep, v = part.partition("=")
        if not sep or k.strip() not in keys:
            raise SystemExit(f"give limits as mass=5,draft=0.05,gmt=10, not {text!r}")
        out[keys[k.strip()]] = float(v)
    return out


def cmd_compare(args) -> int:
    from .compare import Baseline, compare, report

    base = Baseline.from_dict(json.loads(Path(args.baseline).read_text()))
    frame = _frame(args)
    out: dict = {}
    with _open(args.design, [args.out, args.baseline, args.report]) as cad:
        with cad.scratch():
            asm = _read_assembly(cad, args, frame, out)
            hull = asm.hull(density(args.density))
            c = compare(cad, base, asm, hull, _limits(args.limits))
    out.update(c.as_dict())
    if args.out:
        _dump(args.out, out)
    text = report(c)
    if args.report:
        Path(args.report).write_text(text)
    elif not args.out:
        print(text)
    print(f"  {c.flags} flag(s); lightship {c.lightship['baseline']['mass']:.3f} -> {c.lightship['assembly']['mass']:.3f} t",
          file=sys.stderr)
    for n in c.notes + asm.warnings:
        print(f"  note: {n}", file=sys.stderr)
    return 1 if c.flags else 0


def cmd_gate2(args) -> int:
    from .validation import gate2_report

    text, ok = gate2_report(args.hull100)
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
    q.add_argument("--openings", nargs="+", help="bodies open to the sea, such as a moon pool (HS-06)")
    q.add_argument("--drafts", required=True, help="m: a:b:step or a,b,c; with %%, percent of the hull height "
                   "(0 %%: keel, 100 %%: top), for example 10%%:90%%:10%%")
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

    def hull_args(q, lpp=True, required=True):
        q.add_argument("design")
        q.add_argument("--hull", nargs="+", required=required,
                       help="hull body name(s)" + ("" if required else "; default: the assembly's envelope bodies"))
        q.add_argument("--openings", nargs="+", help="bodies open to the sea, such as a moon pool (HS-06)")
        q.add_argument("--density", default="seawater")
        if lpp:
            q.add_argument("--lpp", type=float, help="m, the length to FP for the FP draft (default: the hull's length)")
        q.add_argument("--out")
        frame_args(q)

    q = sub.add_parser("equilibrium", help="free-floating draft, trim and heel (HS-05)")
    hull_args(q)
    q.add_argument("--displacement", type=float, required=True, help="t")
    q.add_argument("--g", required=True, help="centre of gravity LCG,TCG,KG (m, ship frame)")
    q.set_defaults(fn=cmd_equilibrium)

    q = sub.add_parser("waterlines", help="the range of waterlines for a displacement range (HS-08)")
    hull_args(q)
    q.add_argument("--displacement", type=float, nargs=3, required=True, metavar=("MIN", "MAX", "STEP"), help="t")
    q.add_argument("--g", help="LCG,TCG,KG (m) to trim freely (TCG is not used); default: even keel")
    q.add_argument("--midship", type=float, help="m from AP, for the midship draft (default: half of LPP)")
    q.add_argument("--save", help="also sketch the waterlines on the design and save it here (.sc)")
    q.add_argument("--no-labels", action="store_true", help="no displacement labels in the sketches")
    q.set_defaults(fn=cmd_waterlines)

    q = sub.add_parser("gz", help="GZ curve with free trim (ST-01, ST-03)")
    hull_args(q)
    q.add_argument("--displacement", type=float, required=True, help="t")
    q.add_argument("--g", required=True, help="LCG,TCG,KG (m)")
    q.add_argument("--heels", default="0:80:5", help="degrees to starboard")
    q.add_argument("--point", action="append", help="name=x,y,z (m): a point to find the immersion angle of")
    q.set_defaults(fn=cmd_gz)

    q = sub.add_parser("kn", help="KN cross curves (ST-02)")
    hull_args(q)
    q.add_argument("--displacements", required=True, help="t: a:b:step or a,b,c")
    q.add_argument("--heels", default="0:80:5")
    q.set_defaults(fn=cmd_kn)

    q = sub.add_parser("tanks", help="tank calibration tables (WT-05)")
    hull_args(q, lpp=False)
    q.add_argument("--loading", required=True, help="loading JSON file (items, tanks, conditions)")
    q.add_argument("--tank", help="one tank (default: all)")
    q.add_argument("--steps", type=int, default=10)
    q.set_defaults(fn=cmd_tanks)

    q = sub.add_parser("condition", help="a loading condition: equilibrium, GZ and criteria (ST-04 to ST-06)")
    hull_args(q)
    q.add_argument("--loading", required=True)
    q.add_argument("--condition", required=True)
    q.add_argument("--criteria", default="is2008-2.2", help="is2008-2.2, is2008-general (2.2 and 2.3) or a criteria JSON file")
    q.add_argument("--heels", default="0:80:5")
    q.set_defaults(fn=cmd_condition)

    q = sub.add_parser("damage", help="a damage case: damaged equilibrium, GZ and damage criteria (DS-01 to DS-05)")
    hull_args(q)
    q.add_argument("--loading", required=True, help="loading JSON file")
    q.add_argument("--damage", help="JSON file with compartments, damage_cases and downflooding (default: the loading file)")
    q.add_argument("--condition", required=True)
    q.add_argument("--case", nargs="+", required=True, help="damage case name(s), or all")
    q.add_argument("--criteria", default="cfr42-damage", help="cfr42-damage or a damage criteria JSON file")
    q.add_argument("--heels", default="0:60:5", help="heels to the side of the list, from 0")
    q.set_defaults(fn=cmd_damage)

    q = sub.add_parser("floodable", help="margin line and floodable length curve (DS-06)")
    hull_args(q)
    q.add_argument("--loading")
    q.add_argument("--condition")
    q.add_argument("--displacement", type=float, help="t")
    q.add_argument("--g", help="LCG,TCG,KG in m (TCG is not used)")
    q.add_argument("--centres", help="compartment centres, m (default: 9 equal steps along the margin line)")
    q.add_argument("--permeability", type=float, nargs="+", default=[0.95])
    q.add_argument("--margin", type=float, default=0.076, help="m below the deck edge (default 0.076)")
    q.set_defaults(fn=cmd_floodable)

    q = sub.add_parser("iso12217", help="ISO 12217-1:2015 (non-sailing) or -2:2013 (sailing, STIX) tests by calculation (IS-01, IS-03)")
    hull_args(q)
    q.add_argument("--loading", required=True, help="loading JSON file")
    q.add_argument("--iso", help="JSON file with the iso12217 inputs (default: the loading file)")
    q.add_argument("--heels", help="heels from 0 (the boat is symmetric); default 0:70:5 (part 1), 0:180:5 (part 2)")
    q.set_defaults(fn=cmd_iso12217)

    q = sub.add_parser("offsets", help="table of offsets: half-breadths at stations and waterlines (EX-04)")
    hull_args(q, lpp=False)
    q.add_argument("--stations", type=int, default=20, help="equal spaces over the hull's length")
    q.add_argument("--dz", type=float, default=0.1, help="m between waterlines")
    q.add_argument("--top", type=float, required=True, help="m, the highest waterline")
    q.set_defaults(fn=cmd_offsets)

    q = sub.add_parser("lightship", help="an early estimate of the lightship weight and KG")
    hull_args(q)
    q.add_argument("--material-density", type=float, default=7.85, help="t/m³ of the plating: steel 7.85, aluminium 2.66")
    q.add_argument("--shell-mm", type=float, default=7.0)
    q.add_argument("--deck-mm", type=float, default=6.0)
    q.add_argument("--transom-mm", type=float, help="default: the shell thickness")
    q.add_argument("--bulkhead-mm", type=float, default=5.0)
    q.add_argument("--bulkheads", help="m from AP: a,b,c or a:b:step")
    q.add_argument("--inner-deck-mm", type=float, help="default: the deck thickness")
    q.add_argument("--inner-decks", help="m above the baseline: a,b,c")
    q.add_argument("--house", nargs="+", help="deckhouse body name(s)")
    q.add_argument("--house-mm", type=float, default=4.0)
    q.add_argument("--framing", type=float, default=0.40, help="stiffeners, frames and girders: fraction of the plating mass")
    q.add_argument("--margin", type=float, default=0.05, help="fraction of the structure mass")
    q.add_argument("--kg-margin", type=float, default=0.0, help="m, added to the lightship KG")
    q.add_argument("--loading", help="loading JSON file: its lightship items are added to the structure")
    q.add_argument("--dwl", type=float, help="m: the draft for the deadweight")
    q.add_argument("--write-loading", help="write the loading data with the estimate as weight items")
    q.set_defaults(fn=cmd_lightship)

    q = sub.add_parser("resistance", help="calm-water resistance and effective power, Holtrop-Mennen (RP-01 to RP-03)")
    hull_args(q, lpp=False, required=False)
    q.add_argument("--draft", type=float, help="m, even keel")
    q.add_argument("--loading", help="loading JSON file, for --condition")
    q.add_argument("--condition", help="a loading condition: its floating position gives the drafts at AP and FP")
    q.add_argument("--speeds", default="2:12:1", help="kn: a,b,c or a:b:step")
    q.add_argument("--cruise-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.add_argument("--top-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.add_argument("--hull-speed", action="store_true",
                   help="stop at the hull speed 1.34 √LWL (LWL in ft, about Fn 0.40): faster speeds are left out")
    q.add_argument("--method", choices=["holtrop", "dsyhs", "oortmerssen"], default="holtrop",
                   help="holtrop (ships), dsyhs (sailing yacht canoe body), oortmerssen (small ships)")
    q.add_argument("--stern", choices=["pram", "v", "normal", "u"], default="normal", help="stern shape (Cstern)")
    q.add_argument("--appendages", nargs="+",
                   help="appendage body name(s): their wetted area is SAPP (default with no --hull: the assembly's appendage bodies)")
    q.add_argument("--sapp", type=float, help="m², appendage wetted area (in place of --appendages)")
    q.add_argument("--k2", type=float, default=1.5, help="1+k2 of the appendages")
    q.add_argument("--ie-formula", action="store_true", help="use Holtrop's formula for iE, not the measured angle")
    q.add_argument("--s-formula", action="store_true", help="use Holtrop's formula for S, not the measured area")
    q.set_defaults(fn=cmd_resistance)

    q = sub.add_parser("propulsion", help="propeller, delivered and brake power, fuel and range (RP-05 to RP-08)")
    hull_args(q, lpp=False)
    q.add_argument("--draft", type=float, help="m, even keel")
    q.add_argument("--loading", help="loading JSON file, for --condition")
    q.add_argument("--condition", help="a loading condition: drafts at AP and FP, and the fuel on board")
    q.add_argument("--speeds", default="2:12:1", help="kn: a,b,c or a:b:step")
    q.add_argument("--cruise-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.add_argument("--top-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.add_argument("--hull-speed", action="store_true",
                   help="stop at the hull speed 1.34 √LWL (LWL in ft, about Fn 0.40): faster speeds are left out")
    q.add_argument("--method", choices=["holtrop", "dsyhs", "oortmerssen", "savitsky"], default="holtrop",
                   help="holtrop (ships), dsyhs (sailing yacht canoe body), oortmerssen (small ships), "
                        "savitsky (planing hulls, EL3: the planing options below)")
    q.add_argument("--stern", choices=["pram", "v", "normal", "u"], default="normal", help="stern shape (Cstern)")
    q.add_argument("--appendages", nargs="+", help="appendage body name(s): their wetted area is SAPP")
    q.add_argument("--sapp", type=float, help="m², appendage wetted area (in place of --appendages)")
    q.add_argument("--k2", type=float, default=1.5, help="1+k2 of the appendages")
    q.add_argument("--ie-formula", action="store_true", help="use Holtrop's formula for iE")
    q.add_argument("--s-formula", action="store_true", help="use Holtrop's formula for S")
    q.add_argument("--D", type=float, help="m, propeller diameter (not with --thruster)")
    q.add_argument("--Z", type=int, default=4, help="number of blades")
    q.add_argument("--screws", type=int, choices=[1, 2], default=1, help="1: single screw, 2: twin screw")
    q.add_argument("--hub", type=float, help="m, shaft centre above the baseline (default D/2 + 0.2)")
    q.add_argument("--ear", type=float, help="AE/A0 (default: Keller at the design speed)")
    q.add_argument("--pd", type=float, help="P/D (default: from --rpm, or the highest open-water efficiency)")
    q.add_argument("--rpm", type=float, help="propeller rpm at the design speed")
    q.add_argument("--design-speed", type=float, help="kn, where the propeller is chosen (default: the fastest)")
    q.add_argument("--keller-k", type=float, help="Keller's K (default 0.2 single, 0.1 twin screw)")
    q.add_argument("--eta-s", type=float, default=0.99, help="shaft efficiency")
    q.add_argument("--eta-g", type=float, default=1.0, help="gearbox or electric drive efficiency")
    q.add_argument("--no-scale", action="store_true", help="no full-scale correction of KT and KQ")
    q.add_argument("--max-power", type=float, help="kW, installed brake power of all engines or motors: a note "
                   "at each speed that needs more")
    q.add_argument("--fuel-mass", type=float, help="t, fuel on board (default: the fuel tanks of --condition)")
    q.add_argument("--fuel-tanks", nargs="+", help="the fuel tanks (default: tanks named FO... or ...fuel...)")
    q.add_argument("--sfc", type=float, default=210.0, help="g/kWh at the brake power")
    q.add_argument("--reserve", type=float, default=10.0, help="%% of the fuel kept as reserve")
    q.add_argument("--aux-kw", type=float, default=0.0, help="kW, other loads on the same fuel")
    q.add_argument("--margin", type=float, default=15.0, help="%% sea margin on the brake power for the range")
    b = q.add_argument_group("battery (EL1): range and endurance from a battery in place of fuel")
    b.add_argument("--battery-kwh", type=float, help="kWh, nominal energy of all packs: turns on the battery path")
    b.add_argument("--chemistry", choices=["lfp", "nmc", "lead"], default="lfp", help="sets the defaults below")
    b.add_argument("--pack-v", type=float, default=48.0, help="V, nominal pack voltage (for the current)")
    b.add_argument("--dod", type=float, help="%%, usable depth of discharge (default: lfp 90, nmc 80, lead 50)")
    b.add_argument("--soh", type=float, default=100.0, help="%%, state of health (80: end of life)")
    b.add_argument("--temp-factor", type=float, default=1.0, help="capacity factor for cold (0.5 to 1)")
    b.add_argument("--battery-reserve", type=float, default=10.0, help="%% of the battery energy kept back")
    b.add_argument("--c-rate", type=float, help="1/h, continuous discharge limit (default: lfp 1, nmc 1, lead 0.2)")
    b.add_argument("--peukert", type=float, help="Peukert exponent (default: lfp 1.03, nmc 1.03, lead 1.2)")
    b.add_argument("--rated-hours", type=float, help="h, discharge time of the rated capacity (default: lead 20, else 1)")
    b.add_argument("--eta-bus", type=float, default=0.98, help="BMS, cables and fuses")
    b.add_argument("--motor-rated", type=float, help="kW, rated power of all motors")
    b.add_argument("--motor-eta", default="0.92", help="motor efficiency: 0.92, or load %%:eta pairs '10:0.8,50:0.92'")
    b.add_argument("--ctrl-eta", type=float, default=0.97, help="motor controller efficiency")
    b.add_argument("--hotel", type=float, default=0.0, help="kW, other loads on the battery")
    g = q.add_argument_group("planing (EL3): with --method savitsky")
    g.add_argument("--vcg", type=float, help="m above the keel (general case; default with --condition: KG)")
    g.add_argument("--simple", action="store_true", help="the simple case: all forces through G, thrust horizontal")
    g.add_argument("--f", type=float, default=0.0, help="m, thrust line below G (general case)")
    g.add_argument("--epsilon", type=float, default=0.0, help="degrees, thrust line to the keel (general case)")
    g.add_argument("--beam", type=float, help="m, chine beam (default: measured at the LCG)")
    g.add_argument("--deadrise", type=float, help="degrees (default: measured at the LCG)")
    g.add_argument("--wake", help="w,t for the propeller in place of Holtrop's (default with savitsky: 0,0, ηR 1)")
    z = q.add_argument_group("battery sizing (EL3): the battery for a target range (sets --battery-kwh)")
    z.add_argument("--target-range", type=float, help="nm, the range to make at --target-speed: turns on sizing")
    z.add_argument("--target-speed", type=float, help="kn, the speed of the target range")
    z.add_argument("--specific-energy", type=float, help="Wh/kg at pack level (default: lfp 120, nmc 160, lead 35); "
                   "with --condition and no --battery-kwh: the energy of the battery items (EL4)")
    z.add_argument("--energy-density", type=float, help="Wh/L at pack level (default: lfp 200, nmc 300, lead 80)")
    z.add_argument("--battery-lcg", type=float, help="m, ship frame: the battery centre (with --condition)")
    z.add_argument("--battery-tcg", type=float, default=0.0, help="m, ship frame (default 0)")
    z.add_argument("--battery-vcg", type=float, help="m above the baseline (with --condition)")
    h = q.add_argument_group("thrusters (EL2): electrical power from a maker's data sheet in place of a propeller")
    h.add_argument("--thruster", help="CSV with power_w or power_kw, thrust_n, thrust_kgf or thrust_kn, and "
                   "optional rpm (bollard data): turns on the thruster path")
    h.add_argument("--thruster-count", type=int, default=1, help="number of equal thrusters that push forward")
    h.add_argument("--thruster-vmax", type=float, default=7.0, help="kn, advance speed of zero thrust at full "
                   "power (pitch speed)")
    h.add_argument("--thruster-volts", type=float, help="V, the supply voltage of the data (for the record)")
    h.add_argument("--thruster-z", type=float, help="m, shaft centre of the thrusters above the keel (with --thruster-d: "
                   "checks of the thrust against the weight and of the ventilation)")
    h.add_argument("--thruster-d", type=float, help="m, propeller diameter of the thrusters")
    h.add_argument("--thruster-wake", default="0,0", help="w,t: wake fraction and thrust deduction (default 0,0)")
    h.add_argument("--thruster-speed-table", help="CSV with speed_kn, power and thrust at speed: used in place "
                   "of the bollard model")
    q.set_defaults(fn=cmd_propulsion)

    q = sub.add_parser("planing", help="planing hull resistance and effective power, Savitsky 1964")
    q.add_argument("design", nargs="?", help="the design (to measure the beam and deadrise, and for --condition)")
    q.add_argument("--hull", nargs="+", help="hull body name(s)")
    q.add_argument("--density", default="seawater")
    q.add_argument("--out")
    frame_args(q)
    q.add_argument("--loading", help="loading JSON file, for --condition")
    q.add_argument("--condition", help="a loading condition: its displacement, LCG and KG")
    q.add_argument("--displacement", type=float, help="t")
    q.add_argument("--lcg", type=float, help="m, ship frame (from AP), or from the transom with no design")
    q.add_argument("--vcg", type=float, help="m above the keel (general case; default with --condition: KG)")
    q.add_argument("--simple", action="store_true", help="the simple case: all forces through G, thrust horizontal")
    q.add_argument("--f", type=float, default=0.0, help="m, thrust line below G (general case)")
    q.add_argument("--epsilon", type=float, default=0.0, help="degrees, thrust line to the keel (general case)")
    q.add_argument("--beam", type=float, help="m, chine beam (default: measured at the LCG)")
    q.add_argument("--deadrise", type=float, help="degrees (default: measured at the LCG)")
    q.add_argument("--transom", type=float, help="m, ship frame x of the transom (default: the aft end of the hull)")
    q.add_argument("--dcf", type=float, default=0.0004, help="roughness allowance ΔCF")
    q.add_argument("--r-g", type=float, help="m, radius of gyration in pitch, for the dynamic porpoising check "
                                             "(default with a design: 0.25 of the hull length; 0: no check)")
    q.add_argument("--speeds", default="10:40:5", help="kn: a,b,c or a:b:step")
    q.add_argument("--cruise-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.add_argument("--top-speed", type=float, help="kn: a marked speed (added to the speeds; in the JSON and on the plugin charts)")
    q.set_defaults(fn=cmd_planing)

    q = sub.add_parser("cfd-case", help="an OpenFOAM resistance case at the draft or condition (CF-01 to CF-09, CF-11)")
    hull_args(q, lpp=False, required=False)
    q.add_argument("--draft", type=float, help="m, even keel")
    q.add_argument("--loading", help="loading JSON file, for --condition")
    q.add_argument("--condition", help="a loading condition: its floating position gives the draft and trim")
    q.add_argument("--speeds", default="9", help="kn: a,b,c or a:b:step (one run each)")
    q.add_argument("--cells", type=float, default=16.0, help="background cells per LWL (base mesh)")
    q.add_argument("--hull-level", type=int, default=4, help="refinement level of the hull surface")
    q.add_argument("--layers", type=int, default=3, help="prism layers on the hull (0: none; without layers the friction is too low)")
    q.add_argument("--iterations", type=int, default=2000, help="LTS iterations of each run")
    q.add_argument("--np", type=int, default=1, help="processors for each run")
    q.add_argument("--full", action="store_true", help="the full width (default: the port half)")
    q.add_argument("--mesh-study", action="store_true", help="add a coarse and a fine mesh at the design speed (CF-11)")
    q.add_argument("--design-speed", type=float, help="kn, for the mesh study (default: the middle speed)")
    q.add_argument("--chord", type=float, default=1.0, help="mm, chord tolerance of the STL")
    q.set_defaults(fn=cmd_cfd_case)

    q = sub.add_parser("cfd-import", help="RT, CT and the mesh study of an OpenFOAM case from cfd-case (CF-10, CF-11)")
    q.add_argument("case", help="the case folder")
    q.add_argument("--out", help="cfd.json or cfd.csv")
    q.set_defaults(fn=cmd_cfd_import)

    q = sub.add_parser("assembly", help="weights and hull from the components of an assembly (AS-01 to AS-06, AS-11)")
    q.add_argument("design")
    q.add_argument("--role", action="append", help="component=role, in place of the property shipshape.role")
    q.add_argument("--envelope-from", nargs="+", help="component(s) whose plates and frames make the envelope")
    q.add_argument("--cap", type=float, help="m above the baseline: the top of an open deck, for --envelope-from")
    q.add_argument("--density", default="seawater")
    q.add_argument("--loading", help="loading JSON file, for --write-loading")
    q.add_argument("--write-loading", help="write the loading data with the weight groups as lightship items")
    q.add_argument("--no-afloat", action="store_true", help="do not find the floating position of the lightship")
    q.add_argument("--out")
    frame_args(q)
    q.set_defaults(fn=cmd_assembly)

    q = sub.add_parser("baseline", help="keep the inputs and results of the design as a baseline (AS-08)")
    hull_args(q)
    q.add_argument("--loading", required=True, help="loading JSON file; give lightship items a weight_group")
    q.add_argument("--name", required=True, help="the baseline name, for example Concept")
    q.add_argument("--conditions", nargs="+", help="the loading conditions (default: all)")
    q.add_argument("--criteria", default="is2008-2.2", help="is2008-2.2, is2008-general or a criteria JSON file")
    q.add_argument("--heels", default="0:80:5")
    q.set_defaults(fn=cmd_baseline)

    q = sub.add_parser("compare", help="compare an assembly with a baseline (AS-09)")
    q.add_argument("design")
    q.add_argument("--baseline", required=True, help="baseline JSON file from 'shipshape baseline'")
    q.add_argument("--role", action="append", help="component=role, in place of the property shipshape.role")
    q.add_argument("--envelope-from", nargs="+", help="component(s) whose plates and frames make the envelope")
    q.add_argument("--cap", type=float, help="m above the baseline: the top of an open deck, for --envelope-from")
    q.add_argument("--density", default="seawater")
    q.add_argument("--limits", help="flag limits: mass=5 (%% of lightship),draft=0.05 (m),gmt=10 (%%); no reference")
    q.add_argument("--report", help="write the compare as Markdown here")
    q.add_argument("--out", help="write the compare as JSON here")
    frame_args(q)
    q.set_defaults(fn=cmd_compare)

    q = sub.add_parser("gate2", help="run V-03 and V-04 and write the report")
    q.add_argument("--hull100", default="tests/data/hull-100ft.sc")
    q.add_argument("--out")
    q.set_defaults(fn=cmd_gate2)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
