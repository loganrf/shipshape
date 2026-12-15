"""Upright hydrostatics on the exact B-rep (spec HS-01 to HS-04, HS-07).

Method: cut the hull with the waterplane (``solid.split_body``) and measure the submerged
piece. The waterplane is the cut face. Its second moments come from a prism extruded from
the cut face: for a prism of thickness t and density ρ, the in-plane terms of its mass
covariance are ρ·t times the area second moments, with no approximation (see ``_area_moments``).
All temporary geometry is undone with a checkpoint, so the design is left as it was.

Results are SI: m, m², m³, m⁴, t, t/cm, t·m/cm.
"""

from __future__ import annotations

import functools
import math
from dataclasses import asdict, dataclass, field, replace
from typing import Sequence

import numpy as np

from .cad import Body, Cad, CadError, Face
from .frame import AxisMap
from .units import MM, MM2, MM3, MM4, SEAWATER

#: Distance (mm) within which a face counts as lying on the cut plane.
ON_PLANE = 1e-3
#: R-03, first retry: when a split fails, retry with the plane moved by this much (mm), both ways.
NUDGE = 0.01
#: Distance (mm) within which a piece or a face counts as on a waterplane cut, also after an
#: R-03 retry has moved the cut by NUDGE.
CUT_TOL = NUDGE + ON_PLANE


@dataclass
class Row:
    """One draft of the upright hydrostatic table."""

    draft: float            # m, above the baseline
    volume: float           # m³  (∇)
    displacement: float     # t   (Δ)
    lcb: float              # m from AP
    tcb: float              # m, + to port
    kb: float               # m
    awp: float              # m²
    lcf: float              # m from AP
    tcf: float              # m
    it: float               # m⁴, transverse second moment of the waterplane about its centroid
    il: float               # m⁴, longitudinal, about the centroid (LCF)
    bmt: float              # m
    bml: float              # m
    kmt: float              # m
    kml: float              # m
    tpc: float              # t/cm
    mct: float              # t·m/cm  (Δ·BMl / (100·L), BMl taken for GMl)
    wsa: float              # m², wetted surface, the waterplane excluded
    lwl: float              # m
    bwl: float              # m
    am: float               # m², section area at midship
    cb: float
    cp: float
    cm: float
    cwp: float
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


COLUMNS = [f for f in Row.__dataclass_fields__ if f != "notes"]


@dataclass
class Hull:
    """What to analyse: the hull body (or bodies) and where the ship frame is."""

    bodies: list[str]
    frame: AxisMap = field(default_factory=AxisMap)
    density: float = SEAWATER           # t/m³
    midship_x: float | None = None      # mm from AP; default: the middle of the waterline
    lpp: float | None = None            # mm; the length for MCT; default: LWL
    openings: list[str] = field(default_factory=list)   # HS-06: bodies open to the sea, such as a moon pool


# -- openings to the sea (HS-06) ------------------------------------------------------------

def cut_openings(cad: Cad, hull: Hull) -> Hull:
    """Cut the hull's openings (bodies open to the sea, such as a moon pool or a sea chest) out of
    its bodies, in the design. Returns the hull with no openings and with any new pieces. Use it
    inside ``cad.scratch()``: the cut is temporary."""
    bodies = list(hull.bodies)
    for i, body in enumerate(hull.bodies):
        r = cad.call("solid.combine", target=body, tools=list(hull.openings), operation="cut",
                     keep_tools=i < len(hull.bodies) - 1)
        bodies += [b for b in r.get("created_bodies", []) or [] if b not in bodies and b not in hull.openings]
    return replace(hull, bodies=bodies, openings=[])


def with_openings(func):
    """For an analysis ``func(cad, hull, ...)``: with openings, run it on the hull with the
    openings cut out, and then undo the cut."""
    @functools.wraps(func)
    def run(cad, hull, *args, **kwargs):
        if not getattr(hull, "openings", None):
            return func(cad, hull, *args, **kwargs)
        with cad.scratch():
            return func(cad, cut_openings(cad, hull), *args, **kwargs)
    return run


# -- geometry helpers ----------------------------------------------------------------------

def _ship_z_range(frame: AxisMap, b: Body) -> tuple[float, float]:
    """The body's extent along the ship's z, from its model bounding box (exact when the
    frame's axes are model axes)."""
    corners = np.array([[x, y, z] for x in (b.bbox_min[0], b.bbox_max[0])
                        for y in (b.bbox_min[1], b.bbox_max[1])
                        for z in (b.bbox_min[2], b.bbox_max[2])])
    zs = [frame.to_ship(c)[2] for c in corners]
    return min(zs), max(zs)


def _ship_extent(frame: AxisMap, bodies: Sequence[Body], axis: int) -> tuple[float, float]:
    lo, hi = math.inf, -math.inf
    for b in bodies:
        for c in [[x, y, z] for x in (b.bbox_min[0], b.bbox_max[0])
                  for y in (b.bbox_min[1], b.bbox_max[1]) for z in (b.bbox_min[2], b.bbox_max[2])]:
            v = frame.to_ship(c)[axis]
            lo, hi = min(lo, v), max(hi, v)
    return lo, hi


def _box_corners(b: Body) -> np.ndarray:
    return np.array([[x, y, z] for x in (b.bbox_min[0], b.bbox_max[0])
                     for y in (b.bbox_min[1], b.bbox_max[1]) for z in (b.bbox_min[2], b.bbox_max[2])])


def _split_nudged(cad: Cad, body: str, origin: np.ndarray, normal: np.ndarray, notes: list[str]) -> list[str]:
    """``Cad.split`` with the R-03 retry: the plane moved by ±NUDGE mm when a split fails."""
    try:
        return cad.split(body, origin, normal)
    except CadError as first:
        for sign in (1, -1):
            try:
                pieces = cad.split(body, origin + sign * NUDGE * normal, normal)
                notes.append(f"split of {body} retried {sign * NUDGE:+} mm off the plane (R-03): {first}")
                return pieces
            except CadError:
                continue
        raise


#: R-03, second retry: the planes that cut a body in two before the real cut, by the ship axis of
#: their normal.
_HALVES = (("port", "the centreplane"), ("fwd", "a transverse plane"), ("upv", "a waterplane"))


def _split_at(cad: Cad, frame: AxisMap, body: str, origin: np.ndarray, normal: np.ndarray, notes: list[str],
              seams: list[tuple[np.ndarray, np.ndarray]] | None = None) -> list[str]:
    """Split a body by a plane, with two retries when the CAD kernel refuses the cut (spec R-03).

    First retry: the plane moved by ±NUDGE mm. Second retry: the body cut in two by a ship plane at
    right angles to the cut, through the middle of the body's box (the centreplane, else a
    transverse plane, else a waterplane), and each part cut by the plane (with the first retry).
    The two parts touch on a new face inside the body; ``seams`` gets that plane (a point and its
    normal), so that the wetted surface can leave those faces out. A failed try is undone.
    """
    try:
        return _split_nudged(cad, body, origin, normal, notes)
    except CadError as e:
        first = e
    whole = cad.measure([body])[body]
    centre = (whole.bbox_min + whole.bbox_max) / 2
    for attr, label in _HALVES:
        axis = getattr(frame, attr)
        if abs(float(axis @ normal)) > 1 - 1e-9:
            continue
        cp = cad.call("edit.checkpoint")["checkpoint"]
        try:
            pieces: list[str] = []
            for part in cad.split(body, centre, axis):
                d = (_box_corners(cad.measure([part])[part]) - origin) @ normal
                if d.min() >= -ON_PLANE or d.max() <= ON_PLANE:
                    pieces.append(part)  # the part is on one side of the cut plane
                else:
                    pieces += _split_nudged(cad, part, origin, normal, notes)
        except CadError:
            cad.call("edit.restore_checkpoint", checkpoint=cp)
            continue
        # SolidCraft keeps 16 checkpoints: drop this one, so the caller's scratch checkpoint stays.
        cad.call("edit.restore_checkpoint", checkpoint=cp, forget=True)
        notes.append(f"split of {body} failed ({first}); cut in two on {label} first (R-03)")
        if seams is not None:
            seams.append((centre, axis))
        return pieces
    raise first


def _faces_on_seams(cad: Cad, body: str, seams: Sequence[tuple[np.ndarray, np.ndarray]]) -> list[Face]:
    """Planar faces of a body on a seam plane of an R-03 cut in two, with either normal: faces inside the hull."""
    out = []
    for f in cad.faces(body):
        if f.kind != "plane" or f.normal is None:
            continue
        for point, axis in seams:
            if abs(float(f.normal @ axis)) >= 1 - 1e-9 and abs(float((f.centroid - point) @ axis)) <= ON_PLANE:
                out.append(f)
                break
    return out


def _faces_on_plane(cad: Cad, frame: AxisMap, body: str, axis: int, value: float, normal: np.ndarray,
                    tol: float = ON_PLANE) -> list[Face]:
    """Planar faces of a body that lie on the ship plane ``axis = value`` (mm) with the outward
    normal ``normal`` (model direction)."""
    out = []
    for f in cad.faces(body):
        if f.kind != "plane" or f.normal is None:
            continue
        if float(f.normal @ normal) < 1 - 1e-9:
            continue
        if abs(frame.to_ship(f.centroid)[axis] - value) <= tol:
            out.append(f)
    return out


def _area_moments(cad: Cad, frame: AxisMap, faces: Sequence[tuple[str, Face]], scratch,
                  thickness: float) -> tuple[list[np.ndarray], list[np.ndarray], list[str]]:
    """For planar faces: the second moments ∫ r rᵀ dA (mm⁴, ship axes) about each face's own
    centroid (one 3 x 3 matrix per face), the centroids (mm, ship frame), and the names of the
    prisms made for them.

    Each face is extruded into a prism of ``thickness`` along its normal. For the prism, the
    covariance C = ρ ∫ r rᵀ dV about its centre of mass is ½ tr(I) 1 - I, from the inertia
    tensor I. Its in-plane block is ρ·t·∫ r rᵀ dA exactly; ρ·t = mass / face area. The face's
    centroid is the prism's centre of mass moved back by t/2. (The centroid that ``model.faces``
    gives is not exact: on the 100 ft hull it is up to 12 mm off.)
    """
    names = [cad.extrude_face(body, f.point, thickness, scratch.name("slab")) for body, f in faces]
    props = cad.inertia(names)
    moments, centroids = [], []
    for name, (_, f) in zip(names, faces):
        mass, com, inertia = props[name]
        cov = 0.5 * np.trace(inertia) * np.eye(3) - inertia
        rho_t = mass / f.area
        moments.append(frame.tensor_to_ship(cov) / rho_t)
        centroids.append(frame.to_ship(com - 0.5 * thickness * f.normal))
    return moments, centroids, names


# -- the table ------------------------------------------------------------------------------

@with_openings
def pct_drafts(cad: Cad, hull: Hull, pcts: Sequence[float]) -> list[float]:
    """The drafts (m above the baseline) at percents of the hull height: 0 % is the lowest point
    of the hull bodies (the keel) and 100 % is their highest point."""
    whole = cad.measure(hull.bodies)
    z_lo = min(_ship_z_range(hull.frame, b)[0] for b in whole.values())
    z_hi = max(_ship_z_range(hull.frame, b)[1] for b in whole.values())
    for p in pcts:
        if not 0 < p < 100:
            raise ValueError(f"give a percent more than 0 and less than 100, not {p}: at 0 % (the keel) "
                             "and 100 % (the top) the hull has no waterplane")
    return [round((z_lo + p / 100 * (z_hi - z_lo)) * MM, 9) for p in pcts]


def upright(cad: Cad, hull: Hull, drafts_m: Sequence[float], slab: float = 10.0) -> list[Row]:
    """The upright hydrostatic table (HS-01, HS-02, HS-03, HS-07) at each draft (m)."""
    frame = hull.frame
    up, fwd = frame.upv, frame.fwd
    rho = hull.density
    rows: list[Row] = []
    whole = cad.measure(hull.bodies)
    z_lo = min(_ship_z_range(frame, b)[0] for b in whole.values())
    z_hi = max(_ship_z_range(frame, b)[1] for b in whole.values())
    with cad.scratch() as s:
        for i, draft in enumerate(drafts_m):
            if i:
                s.restore()
            T = draft / MM
            if not z_lo < T < z_hi:
                raise ValueError(f"draft {draft} m is outside the hull, {z_lo * MM:.3f} m to {z_hi * MM:.3f} m above the baseline")
            notes: list[str] = []
            seams: list[tuple[np.ndarray, np.ndarray]] = []
            origin = frame.to_model([0.0, 0.0, T])
            # 1. Cut each hull body at the waterplane; keep the pieces below it.
            pieces: list[str] = []
            for body in hull.bodies:
                lo, hi = _ship_z_range(frame, whole[body])
                if hi <= T:
                    pieces.append(body)
                elif lo < T:
                    pieces += _split_at(cad, frame, body, origin, up, notes, seams)
            measured = cad.measure(pieces)
            sub = [b for b in measured.values() if _ship_z_range(frame, b)[1] <= T + CUT_TOL]
            vol = sum(b.volume for b in sub)
            if vol <= 0:
                raise CadError(f"no closed volume below {draft} m")
            cob = frame.to_ship(sum(b.volume * b.center for b in sub) / vol)
            # 2. The waterplane: the cut faces of the submerged pieces.
            wp = [(b.name, f) for b in sub for f in _faces_on_plane(cad, frame, b.name, 2, T, up, CUT_TOL)]
            awp = sum(f.area for _, f in wp)
            if awp <= 0:
                raise CadError(f"no waterplane face at {draft} m")
            wsa = sum(b.area for b in sub) - awp
            if seams:  # faces of an R-03 cut in two are inside the hull, not wetted
                wsa -= sum(f.area for b in sub for f in _faces_on_seams(cad, b.name, seams))
            # 3. The waterplane's centroid and its second moments about it, from thin prisms.
            moments, centroids, slabs = _area_moments(cad, frame, wp, s, slab)
            cf = sum(f.area * c for (_, f), c in zip(wp, centroids)) / awp
            it = il = 0.0
            for (_, f), m, c in zip(wp, moments, centroids):
                il += m[0, 0] + f.area * (c[0] - cf[0]) ** 2
                it += m[1, 1] + f.area * (c[1] - cf[1]) ** 2
            # 4. Waterline length and breadth from the cut faces' extents.
            ext = list(cad.measure(slabs).values())
            x0, x1 = _ship_extent(frame, ext, 0)
            y0, y1 = _ship_extent(frame, ext, 1)
            lwl, bwl = x1 - x0, y1 - y0
            # 5. Midship section area: cut the submerged pieces at midship.
            xm = hull.midship_x if hull.midship_x is not None else (x0 + x1) / 2
            m_origin = frame.to_model([xm, 0.0, 0.0])
            am = 0.0
            for b in sub:
                bx0, bx1 = _ship_extent(frame, [b], 0)
                if bx0 + ON_PLANE < xm < bx1 - ON_PLANE:
                    for piece in _split_at(cad, frame, b.name, m_origin, fwd, notes):
                        am += sum(f.area for f in _faces_on_plane(cad, frame, piece, 0, xm, fwd))
                elif abs(bx1 - xm) <= ON_PLANE:  # the piece ends at midship (an R-03 seam there)
                    am += sum(f.area for f in _faces_on_plane(cad, frame, b.name, 0, xm, fwd))
            rows.append(_row(draft, vol, cob, awp, cf, it, il, wsa, lwl, bwl, am, rho, hull.lpp, notes))
    return rows


def _row(draft, vol, cob, awp, cf, it, il, wsa, lwl, bwl, am, rho, lpp, notes) -> Row:
    V = vol * MM3
    T = draft
    L = lwl * MM
    Bw = bwl * MM
    Am = am * MM2
    It, Il = it * MM4, il * MM4
    kb = cob[2] * MM
    bmt, bml = It / V, Il / V
    disp = rho * V
    lref = (lpp if lpp else lwl) * MM
    return Row(
        draft=T, volume=V, displacement=disp,
        lcb=cob[0] * MM, tcb=cob[1] * MM, kb=kb,
        awp=awp * MM2, lcf=cf[0] * MM, tcf=cf[1] * MM,
        it=It, il=Il, bmt=bmt, bml=bml, kmt=kb + bmt, kml=kb + bml,
        tpc=rho * awp * MM2 / 100, mct=disp * bml / (100 * lref),
        wsa=wsa * MM2, lwl=L, bwl=Bw, am=Am,
        cb=V / (L * Bw * T), cp=V / (Am * L) if Am else float("nan"),
        cm=Am / (Bw * T), cwp=awp * MM2 / (L * Bw),
        notes=notes,
    )


# -- Bonjean curves and the sectional area curve (HS-04) -----------------------------------

@with_openings
def bonjean(cad: Cad, hull: Hull, stations_mm: Sequence[float], drafts_m: Sequence[float], slab: float = 1.0) -> np.ndarray:
    """Section areas (m²) below each draft at each station: ``a[i, j]`` at station i, draft j.

    The hull is cut at the station; the section face is extruded into a prism of ``slab`` mm
    along x; the prism is then cut at each draft, lowest first, and the volume of each lower
    piece over ``slab`` gives the area between two drafts.
    """
    frame = hull.frame
    up, fwd = frame.upv, frame.fwd
    drafts = sorted(drafts_m)
    out = np.zeros((len(stations_mm), len(drafts)))
    whole = cad.measure(hull.bodies)
    with cad.scratch() as s:
        for i, x in enumerate(stations_mm):
            if i:
                s.restore()
            notes: list[str] = []
            origin = frame.to_model([x, 0.0, 0.0])
            prisms: list[str] = []
            for body in hull.bodies:
                x0, x1 = _ship_extent(frame, [whole[body]], 0)
                if abs(x - x0) <= ON_PLANE or abs(x - x1) <= ON_PLANE:
                    # The station is on an end of the body: its section is the transom (or a
                    # flat bow) face on that plane, if there is one.
                    end_normal = -fwd if abs(x - x0) <= ON_PLANE else fwd
                    for f in _faces_on_plane(cad, frame, body, 0, x, end_normal):
                        prisms.append(cad.extrude_face(body, f.point, slab, s.name("sect")))
                    continue
                if not x0 < x < x1:
                    continue
                for piece in _split_at(cad, frame, body, origin, fwd, notes):
                    for f in _faces_on_plane(cad, frame, piece, 0, x, fwd):
                        prisms.append(cad.extrude_face(piece, f.point, slab, s.name("sect")))
            for prism in prisms:
                rest = [prism]  # the parts of the prism above the last draft (two after an R-03 cut in two)
                acc = 0.0  # mm³ of prism below the last draft
                for j, d in enumerate(drafts):
                    T = d / MM
                    above: list[str] = []
                    for name, rb in (cad.measure(rest) if rest else {}).items():
                        lo, hi = _ship_z_range(frame, rb)
                        if T >= hi - ON_PLANE:
                            acc += rb.volume
                        elif T > lo + ON_PLANE:
                            pieces = cad.measure(_split_at(cad, frame, name, frame.to_model([0.0, 0.0, T]), up, notes))
                            for n, b in pieces.items():
                                if _ship_z_range(frame, b)[1] <= T + CUT_TOL:
                                    acc += b.volume
                                else:
                                    above.append(n)
                        else:
                            above.append(name)
                    rest = above
                    out[i, j] += acc / slab * MM2
    order = np.argsort(np.argsort(drafts_m))
    return out[:, order]


def stations(lpp_mm: float, n: int = 10, half_ends: bool = False) -> list[float]:
    """Station positions (mm from AP): n equal spaces, optionally with half stations at the ends."""
    xs = [lpp_mm * i / n for i in range(n + 1)]
    if half_ends:
        xs += [lpp_mm * 0.5 / n, lpp_mm * 1.5 / n, lpp_mm * (n - 1.5) / n, lpp_mm * (n - 0.5) / n]
    return sorted(xs)
