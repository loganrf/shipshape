"""Upright hydrostatics on the exact B-rep (spec HS-01 to HS-04, HS-07).

Method: cut the hull with the waterplane (``solid.split_body``) and measure the submerged
piece. The waterplane is the cut face. Its second moments come from a prism extruded from
the cut face: for a prism of thickness t and density ρ, the in-plane terms of its mass
covariance are ρ·t times the area second moments, with no approximation (see ``_area_moments``).
All temporary geometry is undone with a checkpoint, so the design is left as it was.

Results are SI: m, m², m³, m⁴, t, t/cm, t·m/cm.

The hull and the cut helpers (``Hull``, ``with_openings``, ``_split_at``, ``_area_moments`` and
the others) are in marinekit (``marinekit.hydrostatics``, Shipshape 0.8.0). The upright table
and the Bonjean curves stay here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Sequence

import numpy as np

from .cad import Cad, CadError
from .units import MM, MM2, MM3, MM4

from marinekit.hydrostatics import (  # noqa: F401 (moved names, kept here for old imports)
    ON_PLANE,
    NUDGE,
    CUT_TOL,
    Hull,
    cut_openings,
    with_openings,
    _ship_z_range,
    _ship_extent,
    _box_corners,
    _split_nudged,
    _HALVES,
    _split_at,
    _faces_on_seams,
    _faces_on_plane,
    _area_moments,
)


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


@with_openings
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
