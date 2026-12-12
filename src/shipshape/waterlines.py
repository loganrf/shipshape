"""A displacement range and the range of waterlines that it gives (spec HS-08).

For each displacement from a minimum to a maximum in equal steps, find the waterplane:

- at even keel (no LCG given): the draft that gives the volume (:func:`stability.upright_draft`);
- or free to trim, for a given LCG and VCG (TCG 0): the draft and trim that give the volume
  and put B on the vertical through G (the HS-05 Newton solver, with heel 0).

Each row gives the drafts at AP, midship and FP, the trim, the waterline length and breadth
(LWL, BWL), the ends of the waterline and the centre of buoyancy. :func:`draw` puts the range
on the design: one profile sketch on the centreplane for each displacement, and one body plan
sketch at midship with the waterline across the section at each displacement.

LWL and BWL come from the waterplane faces: each face is extruded 1 mm along its normal and
the prism's box is measured. LWL is measured in the waterplane (for a trim θ, the length along
the ship's x axis divided by cos θ).

Results are SI: m, m³, t, degrees.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
import numpy as np

from .cad import Cad, CadError
from .hydrostatics import Hull, _box_corners, with_openings
from .stability import (LEVER_TOL, STEP_ANGLE, STEP_T, VOL_TOL, Floater, Immersion, _newton, _target_volume,
                        earth_axes, upright_draft)
from .units import MM

#: The thickness (mm) of the prisms that give the waterline's extent.
SLAB = 1.0
#: The timeline folder for the sketches of :func:`draw`.
FOLDER = "Shipshape waterlines"


@dataclass
class WaterlineRow:
    displacement: float      # t
    volume: float            # m³
    draft_ap: float          # m, on the centreplane
    draft_mid: float         # m, at midship
    draft_fp: float          # m
    trim: float              # m, T_AP − T_FP (+ by the stern)
    trim_angle: float        # degrees (+ by the stern)
    lwl: float               # m, in the waterplane
    bwl: float               # m
    x_aft: float             # m from AP, the aft end of the waterline
    x_fwd: float             # m from AP, the forward end
    lcb: float               # m from AP
    vcb: float               # m above the baseline
    evaluations: int         # cuts for this row
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


COLUMNS = [f for f in WaterlineRow.__dataclass_fields__ if f != "notes"]


@dataclass
class WaterlineRange:
    mode: str                # "even keel" or "free trim"
    lcg: float | None        # m, for free trim
    vcg: float | None        # m
    midship: float           # m from AP, where draft_mid is taken
    lpp: float               # m, AP to FP, for the drafts at the perpendiculars
    rows: list[WaterlineRow]

    @property
    def draft_range(self) -> tuple[float, float]:
        """The least and the greatest draft at midship, m."""
        d = [r.draft_mid for r in self.rows]
        return min(d), max(d)

    def as_dict(self) -> dict:
        return {"mode": self.mode, "lcg": self.lcg, "vcg": self.vcg, "midship": self.midship, "lpp": self.lpp,
                "rows": [r.as_dict() for r in self.rows]}


def displacements(d_min: float, d_max: float, step: float) -> list[float]:
    """From ``d_min`` to ``d_max`` (t) in steps of ``step``. The last value is ``d_max``, also when the
    range is not a whole number of steps."""
    if not 0 < d_min <= d_max:
        raise ValueError("give 0 < minimum <= maximum displacement")
    if d_min == d_max:
        return [d_min]
    if step <= 0:
        raise ValueError("the step must be more than 0")
    n = math.floor((d_max - d_min) / step + 1e-9)
    out = [d_min + k * step for k in range(n + 1)]
    if d_max - out[-1] > 1e-9 * d_max:
        out.append(d_max)
    return out


def _waterplane_extent(fl: Floater, im: Immersion) -> tuple[float, float, float, float]:
    """x_aft, x_fwd (mm, ship frame, of the waterline's ends on the waterplane) and the
    breadth, from 1 mm prisms on the waterplane faces. Leaves the prisms in the design: the
    floater's next cut takes them away."""
    fl.immerse(im.level, im.trim, im.heel)
    faces = fl.waterplane_faces(im)
    if not faces:
        raise CadError("no waterplane face")
    names = [fl.cad.extrude_face(body, f.point, SLAB, fl.s.name("wl")) for body, f in faces]
    fl._dirty = True
    corners = np.vstack([fl.frame.to_ship(c) for b in fl.cad.measure(names).values() for c in _box_corners(b)])
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    # The prism leans with the trim: its top is SLAB·sin θ further along x.
    shift = SLAB * float(im.u[0])
    return lo[0] - min(0.0, shift), hi[0] - max(0.0, shift), hi[1] - lo[1], float(im.u[0])


@with_openings
def waterline_range(cad: Cad, hull: Hull, d_min: float, d_max: float, step: float,
                    lcg: float | None = None, vcg: float | None = None) -> WaterlineRange:
    """The waterline for each displacement (t) from ``d_min`` to ``d_max`` in steps of ``step``.

    With no ``lcg`` (m from AP), the ship floats at even keel. With ``lcg``, it trims freely to
    put B under G; give ``vcg`` (m above the baseline) too, because G's height moves B's lever at a
    trim. TCG is 0 and the heel is 0.
    """
    if (lcg is None) != (vcg is None):
        raise ValueError("give the LCG and the VCG together, or neither for even keel")
    ds = displacements(d_min, d_max, step)
    rows: list[WaterlineRow] = []
    with cad.scratch() as s:
        fl0 = Floater(cad, hull, s)
        lpp = hull.lpp if hull.lpp is not None else fl0.x1
        xm = hull.midship_x if hull.midship_x is not None else lpp / 2
        fl = Floater(cad, hull, s, x_ref=xm)
        G = None if lcg is None else np.array([lcg / MM, 0.0, vcg / MM])
        jac = None
        trim = 0.0
        for d in ds:
            V0 = _target_volume(hull, d)
            n0 = fl.evaluations
            start = upright_draft(fl, V0, trim=trim)
            if G is None:
                im = start
            else:
                def fun(x, V0=V0):
                    im = fl.immerse(x[0], x[1], 0.0)
                    a, _ = earth_axes(im.u)
                    return np.array([(im.volume - V0) / V0, float((im.cob - G) @ a)]), im

                sol = _newton(fun, np.array([start.level, trim]), np.array([STEP_T, STEP_ANGLE]),
                              np.array([VOL_TOL, LEVER_TOL]), jac=jac)
                im = sol.value  # type: ignore[assignment]
                jac, trim = sol.jacobian, im.trim
            x_aft, x_fwd, bwl, sin_t = _waterplane_extent(fl, im)
            cos_t = math.sqrt(1 - sin_t * sin_t)
            ap, fp = fl.drafts(im, lpp)
            rows.append(WaterlineRow(
                displacement=d, volume=im.volume * MM**3,
                draft_ap=ap * MM, draft_mid=im.T * MM, draft_fp=fp * MM, trim=(ap - fp) * MM, trim_angle=im.trim,
                lwl=(x_fwd - x_aft) / cos_t * MM, bwl=bwl * MM, x_aft=x_aft * MM, x_fwd=x_fwd * MM,
                lcb=im.cob[0] * MM, vcb=im.cob[2] * MM, evaluations=fl.evaluations - n0, notes=list(im.notes),
            ))
    return WaterlineRange(mode="even keel" if G is None else "free trim", lcg=lcg, vcg=vcg,
                          midship=xm * MM, lpp=lpp * MM, rows=rows)


# -- on the design ------------------------------------------------------------------------------

def _label(d: float) -> str:
    return f"{d:.6g}".replace(".", "_")


def draw(cad: Cad, hull: Hull, wr: WaterlineRange, labels: bool = True) -> dict[str, int]:
    """Sketch the range on the design: ``SS_WL_<Δ>t`` on the centreplane (the profile) for each
    displacement, and ``SS_WL_body_plan`` at midship with the waterline across the section at each
    displacement. All go into the ``Shipshape waterlines`` timeline folder. Returns the sketch ids
    by name."""
    from .offsets import offsets

    frame = hull.frame
    sketches: dict[str, int] = {}
    height = max(wr.rows[0].lwl * 1000 * 0.005, 20.0)   # text, mm

    def create(name: str, origin, x_dir, y_dir) -> int:
        r = cad.call("sketch.create", plane={"origin": [float(v) for v in origin], "x_dir": [float(v) for v in x_dir],
                                              "y_dir": [float(v) for v in y_dir]}, name=name)
        sid = int(r.get("sketch", r.get("feature", r.get("id"))))
        sketches[name] = sid
        return sid

    # The profile: sketch x is the ship's x, sketch y the ship's z, origin at AP on the baseline.
    for row in wr.rows:
        sid = create(f"SS_WL_{_label(row.displacement)}t", frame.to_model([0.0, 0.0, 0.0]), frame.fwd, frame.upv)
        slope = (row.draft_fp - row.draft_ap) / wr.lpp

        def z(x: float, row=row, slope=slope) -> float:
            return (row.draft_ap + slope * x) * 1000

        xa, xf = row.x_aft * 1000, row.x_fwd * 1000
        cad.call("sketch.line", points=[[xa, z(row.x_aft)], [xf, z(row.x_fwd)]], sketch=sid)
        if labels:
            cad.call("sketch.text", text=f"{row.displacement:g} t", at=[xf + height, z(row.x_fwd) - height / 2],
                     height=height, sketch=sid)
        cad.finish_sketch()

    # The body plan at midship: sketch x is the ship's y (to port), sketch y the ship's z.
    xm = wr.midship * 1000
    z_mid = [r.draft_mid * 1000 for r in wr.rows]
    hb = offsets(cad, hull, [xm], z_mid).hb[0]
    sid = create("SS_WL_body_plan", frame.to_model([xm, 0.0, 0.0]), frame.port, frame.upv)
    for row, zz, h in zip(wr.rows, z_mid, hb):
        if h <= 0:
            continue
        cad.call("sketch.line", points=[[-h, zz], [h, zz]], sketch=sid)
        if labels:
            cad.call("sketch.text", text=f"{row.displacement:g} t", at=[h + height, zz - height / 2],
                     height=height, sketch=sid)
    cad.finish_sketch()
    cad.folder(FOLDER, list(sketches.values()))
    return sketches


def table(wr: WaterlineRange) -> str:
    """The range as a Markdown table."""
    head = ["Δ (t)", "∇ (m³)", "T AP (m)", "T mid (m)", "T FP (m)", "trim (m)", "LWL (m)", "BWL (m)", "LCB (m)"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in wr.rows:
        lines.append("| " + " | ".join([f"{r.displacement:g}", f"{r.volume:.3f}", f"{r.draft_ap:.4f}",
                                        f"{r.draft_mid:.4f}", f"{r.draft_fp:.4f}", f"{r.trim:+.4f}",
                                        f"{r.lwl:.3f}", f"{r.bwl:.3f}", f"{r.lcb:.3f}"]) + " |")
    return "\n".join(lines)

