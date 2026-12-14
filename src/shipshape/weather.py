"""The severe wind and rolling criterion (weather criterion) of the 2008 IS Code, Part A, 2.3.

The ship is in steady beam wind, heels to the angle θ0 under the wind lever lw1, and rolls to
windward by the angle θ1. A gust then acts with the lever lw2 = 1.5·lw1. Area b must be equal to or
more than area a (figure 2.3.1)::

    lw1 = P·A·Z / (1000·g·Δ)        P = 504 Pa, g = 9.81 m/s², A in m², Z in m, Δ in t
    θ1  = 109·k·X1·X2·√(r·s)        degrees
    r   = 0.73 + 0.6·OG/d,          OG = KG − d
    T   = 2·C·B / √GM,              C = 0.373 + 0.023·(B/d) − 0.043·(Lwl/100)

- Area a: between lw2 and the GZ curve, from θ0 − θ1 to the first intercept θe of lw2 and GZ.
- Area b: between GZ and lw2, from θe to θ2, the least of φf, 50° and θc (the second intercept).
- θ0 must not be more than 16° or 80 % of the deck edge immersion angle, whichever is less.

X1, X2, k and s come from tables 2.3.4-1 to 2.3.4-4, with linear interpolation. The tables are
for B/d < 3.5, −0.3 < KG/d − 1 < 0.5 and T < 20 s (2.3.5); outside these limits the result has a
warning, because θ1 must then come from model tests or a method that the Administration accepts.

The tables here are the well-known values of the 2008 IS Code. They were typed from that source, not
copied from a file in this project: check them against your copy of MSC.267(85) (see
docs/is-code-check.md).

:func:`windage` finds the lateral area of the hull above and below the waterline from the design.
Add deckhouses, masts and deck cargo as ``windage`` items in the loading file.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Callable, Sequence

import numpy as np

#: Wind pressure (Pa) and g (m/s²) of 2.3.2.
P_WIND = 504.0
G = 9.81

#: Table 2.3.4-1: X1 from B/d.
TABLE_X1 = ([2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.0, 3.1, 3.2, 3.4, 3.5],
            [1.00, 0.98, 0.96, 0.95, 0.93, 0.91, 0.90, 0.88, 0.86, 0.82, 0.80])
#: Table 2.3.4-2: X2 from Cb.
TABLE_X2 = ([0.45, 0.50, 0.55, 0.60, 0.65, 0.70], [0.75, 0.82, 0.89, 0.95, 0.97, 1.00])
#: Table 2.3.4-3: k from Ak·100 / (L·B), for a ship with bilge keels, a bar keel or both.
TABLE_K = ([0.0, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0], [1.00, 0.98, 0.95, 0.88, 0.79, 0.74, 0.72, 0.70])
#: Table 2.3.4-4: s from the roll period T (s).
TABLE_S = ([6.0, 7.0, 8.0, 12.0, 14.0, 16.0, 18.0, 20.0], [0.100, 0.098, 0.093, 0.065, 0.053, 0.044, 0.038, 0.035])


def _trapz(y: np.ndarray, x: np.ndarray) -> float:
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2)


def table(t: tuple[list[float], list[float]], v: float) -> float:
    """Linear interpolation in a table; the end values hold beyond its ends."""
    return float(np.interp(v, t[0], t[1]))


@dataclass
class WeatherInputs:
    """What 2.3 needs besides the GZ curve. Lengths in m, Δ in t."""

    displacement: float
    windage_area: float          # A, m²: the projected lateral area above the waterline
    windage_z: float             # m above the baseline: the centre of A
    underwater_z: float          # m above the baseline: the centre of the underwater lateral area
    breadth: float               # B, moulded
    draft: float                 # d, mean moulded draught
    lwl: float
    cb: float
    kg: float                    # with the free-surface correction
    gm: float                    # GM0 with the free-surface correction
    bilge_keel_area: float = 0.0  # Ak, m²: bilge keels, bar keel or both
    sharp_bilge: bool = False    # k = 0.7 for a ship with sharp bilges
    roll_period: float | None = None  # T, s; default from the formula of 2.3.4
    deck_edge_angle: float | None = None  # degrees, to the side the wind heels the ship

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class WeatherResult:
    lw1: float
    lw2: float
    z: float                     # m, the lever of the wind (Z)
    theta0: float                # degrees
    theta1: float
    theta_e: float               # first intercept of lw2 and GZ
    theta_c: float | None        # second intercept
    theta2: float
    area_a: float                # m·rad
    area_b: float
    theta0_limit: float
    x1: float
    x2: float
    k: float
    s: float
    r: float
    roll_period: float
    direction: str               # "starboard" or "port": the side the wind heels the ship to
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def roll_angle(w: WeatherInputs) -> tuple[float, dict]:
    """θ1 (degrees) and the table values (2.3.4)."""
    B, d = w.breadth, w.draft
    x1 = table(TABLE_X1, B / d)
    x2 = table(TABLE_X2, w.cb)
    if w.sharp_bilge:
        k = 0.7
    else:
        k = table(TABLE_K, w.bilge_keel_area * 100 / (w.lwl * B))
    og = w.kg - d
    r = 0.73 + 0.6 * og / d
    if w.roll_period is not None:
        T = w.roll_period
    else:
        if w.gm <= 0:
            raise ValueError("the roll period needs GM > 0")
        C = 0.373 + 0.023 * (B / d) - 0.043 * (w.lwl / 100)
        T = 2 * C * B / math.sqrt(w.gm)
    s = table(TABLE_S, T)
    theta1 = 109 * k * x1 * x2 * math.sqrt(r * s)
    return theta1, {"x1": x1, "x2": x2, "k": k, "s": s, "r": r, "roll_period": T}


def _roots(f: Callable[[float], float], lo: float, hi: float, n: int = 2000) -> list[tuple[float, int]]:
    """The zeros of f on [lo, hi], each with the sign of f's change (+1: from − to +)."""
    ts = np.linspace(lo, hi, n + 1)
    vs = [f(t) for t in ts]
    out = []
    for a, b, fa, fb in zip(ts, ts[1:], vs, vs[1:]):
        if fa == 0 or fa * fb < 0:
            x0, x1 = a, b
            for _ in range(80):
                m = (x0 + x1) / 2
                if (f(m) > 0) == (fa > 0):
                    x0 = m
                else:
                    x1 = m
            out.append(((x0 + x1) / 2, 1 if fb > fa else -1))
    return out


def weather(gz: Callable[[float], float], gz_area: Callable[[float, float], float], heel_range: tuple[float, float],
            w: WeatherInputs, flooding_angle: float | None, direction: str = "starboard") -> WeatherResult:
    """2.3 for a GZ function of the heel (degrees, + to the side the wind heels the ship),
    ``gz_area(a, b)`` its integral in m·degree, and the heels that it covers."""
    warnings = []
    z = w.windage_z - w.underwater_z
    lw1 = P_WIND * w.windage_area * z / (1000 * G * w.displacement)
    lw2 = 1.5 * lw1
    theta1, t = roll_angle(w)
    B, d = w.breadth, w.draft
    if not B / d < 3.5:
        warnings.append(f"B/d = {B / d:.2f} is not less than 3.5 (2.3.5)")
    if not -0.3 < w.kg / d - 1 < 0.5:
        warnings.append(f"KG/d − 1 = {w.kg / d - 1:.2f} is outside −0.3 to 0.5 (2.3.5)")
    if not t["roll_period"] < 20:
        warnings.append(f"T = {t['roll_period']:.1f} s is not less than 20 s (2.3.5)")
    lo, hi = heel_range
    up1 = [r for r, sgn in _roots(lambda p: gz(p) - lw1, lo, hi) if sgn > 0]
    if not up1:
        raise ValueError("the GZ curve does not reach lw1: the ship capsizes in the steady wind")
    theta0 = up1[0]
    roots2 = _roots(lambda p: gz(p) - lw2, theta0, hi)
    ups = [r for r, sgn in roots2 if sgn > 0]
    theta_e = ups[0] if ups else None
    theta_c = next((r for r, sgn in roots2 if sgn < 0 and theta_e is not None and r > theta_e), None)
    limits = [50.0] + [v for v in (flooding_angle, theta_c) if v is not None]
    theta2 = min(limits)
    start = theta0 - theta1
    if start < lo:
        raise ValueError(f"area a needs the GZ curve from {start:.1f}°; it starts at {lo:.1f}°")
    rad = math.pi / 180
    if theta_e is None:
        area_a = (lw2 * (hi - start) - gz_area(start, hi)) * rad
        area_b = 0.0
        theta_e = float("nan")
        warnings.append("lw2 is above the GZ curve at all heels")
    else:
        area_a = (lw2 * (theta_e - start) - gz_area(start, theta_e)) * rad
        area_b = (gz_area(theta_e, theta2) - lw2 * (theta2 - theta_e)) * rad if theta2 > theta_e else 0.0
    limit0 = 16.0 if w.deck_edge_angle is None else min(16.0, 0.8 * w.deck_edge_angle)
    if w.deck_edge_angle is None:
        warnings.append("no deck edge immersion angle: the θ0 limit is 16°")
    return WeatherResult(lw1=lw1, lw2=lw2, z=z, theta0=theta0, theta1=theta1, theta_e=theta_e, theta_c=theta_c,
                         theta2=theta2, area_a=area_a, area_b=area_b, theta0_limit=limit0, direction=direction,
                         warnings=warnings, **t)


# -- windage from the design --------------------------------------------------------------------

@dataclass
class Profile:
    """The hull's lateral (profile) area on the centreplane, split at a waterline."""

    area_above: float      # m²
    z_above: float         # m above the baseline, centre of the area above
    area_below: float
    z_below: float


def windage(cad, hull, waterline: Callable[[float], float], n: int = 81, tol: float = 1.0) -> Profile:
    """The hull's profile area above and below a waterline ``z = waterline(x)`` (m, ship frame).

    At each of ``n`` stations, the profile is the range of z on the centreplane that is inside
    the hull: from a coarse column of points, then bisection to ``tol`` mm for its bottom and its
    top (``inspect.classify_points``). This needs the centreplane to be inside the hull from the
    keel to the deck at each station, as for a normal monohull, and the profile to be one piece in
    each column. The areas come from the trapezoidal rule.
    """
    from .hydrostatics import _ship_extent, _ship_z_range
    from .offsets import _inside
    from .units import MM

    frame = hull.frame
    whole = cad.measure(hull.bodies)
    x0, x1 = _ship_extent(frame, list(whole.values()), 0)
    z0 = min(_ship_z_range(frame, b)[0] for b in whole.values())
    z1 = max(_ship_z_range(frame, b)[1] for b in whole.values())
    xs = np.linspace(x0, x1, n)
    xs[0] += 0.5
    xs[-1] -= 0.5
    m = 33
    zs = np.linspace(z0, z1, m)
    zs[0] += 0.5
    zs[-1] -= 0.5

    def inside(pts: list[tuple[float, float]]) -> np.ndarray:
        model = np.array([frame.to_model([x, 0.0, z]) for x, z in pts])
        hit = np.zeros(len(pts), dtype=bool)
        for body in hull.bodies:
            hit |= _inside(cad, body, model)
        return hit

    grid = inside([(x, z) for x in xs for z in zs]).reshape(n, m)
    bottom = np.full(n, np.nan)
    top = np.full(n, np.nan)
    cols = [i for i in range(n) if grid[i].any()]
    if cols:
        # Bisection between the last outside and the first inside point at each end.
        lo_out, lo_in, hi_in, hi_out = [], [], [], []
        for i in cols:
            idx = np.flatnonzero(grid[i])
            a, b = idx[0], idx[-1]
            lo_out.append(zs[a - 1] if a > 0 else z0 - 1.0)
            lo_in.append(zs[a])
            hi_in.append(zs[b])
            hi_out.append(zs[b + 1] if b < m - 1 else z1 + 1.0)
        lo_out, lo_in, hi_in, hi_out = map(np.array, (lo_out, lo_in, hi_in, hi_out))
        span = max(float(np.max(lo_in - lo_out)), float(np.max(hi_out - hi_in)), tol)
        for _ in range(int(math.ceil(math.log2(span / tol))) + 1):
            mid_lo = (lo_out + lo_in) / 2
            mid_hi = (hi_in + hi_out) / 2
            r = inside([(xs[i], z) for i, z in zip(cols, mid_lo)] + [(xs[i], z) for i, z in zip(cols, mid_hi)])
            k = len(cols)
            lo_in = np.where(r[:k], mid_lo, lo_in)
            lo_out = np.where(r[:k], lo_out, mid_lo)
            hi_in = np.where(r[k:], mid_hi, hi_in)
            hi_out = np.where(r[k:], hi_out, mid_hi)
        bottom[cols] = (lo_out + lo_in) / 2
        top[cols] = (hi_in + hi_out) / 2
    wl = np.array([waterline(x * MM) / MM for x in xs])
    b = np.nan_to_num(bottom, nan=0.0)
    t = np.nan_to_num(top, nan=0.0)
    above_lo = np.maximum(b, wl)
    h_above = np.where(np.isnan(bottom), 0.0, np.maximum(t - above_lo, 0.0))
    m_above = h_above * (t + above_lo) / 2
    below_hi = np.minimum(t, wl)
    h_below = np.where(np.isnan(bottom), 0.0, np.maximum(below_hi - b, 0.0))
    m_below = h_below * (b + below_hi) / 2
    A_up = (_trapz(h_above, xs))
    A_dn = (_trapz(h_below, xs))
    z_up = (_trapz(m_above, xs)) / A_up if A_up > 0 else float("nan")
    z_dn = (_trapz(m_below, xs)) / A_dn if A_dn > 0 else float("nan")
    return Profile(area_above=A_up * MM**2, z_above=z_up * MM, area_below=A_dn * MM**2, z_below=z_dn * MM)


#: The named views of ``inspect.silhouette``: (right, up) in model axes.
VIEWS = {"front": ((1, 0, 0), (0, 0, 1)), "back": ((-1, 0, 0), (0, 0, 1)), "left": ((0, -1, 0), (0, 0, 1)),
         "right": ((0, 1, 0), (0, 0, 1)), "top": ((1, 0, 0), (0, 1, 0)), "bottom": ((1, 0, 0), (0, -1, 0))}


def side_view(frame) -> str:
    """The named view that looks square to the centreplane (along the ship's y axis)."""
    for name, (r, u) in VIEWS.items():
        if abs(float(np.cross(r, u) @ frame.port)) > 0.999:
            return name
    raise ValueError("no side view for this ship frame: forward and up must be model axes")


def silhouette(cad, bodies: Sequence[str], frame, waterline: Callable[[float], float], rows: int = 1024) -> Profile:
    """The lateral area of ``bodies`` above and below a waterline ``z = waterline(x)`` (m, ship
    frame), from their silhouette seen from the side (``inspect.silhouette``, parallel projection).

    The bodies can be anywhere: off the centreplane (a mast, a sensor), open or closed. Where
    bodies are behind each other, the area counts once. ``rows`` (at most 1024) is the number of
    pixels on the shorter side of the picture; the longer side has at most 4 times as many. A
    pixel is in the silhouette when its centre is; the waterline splits a pixel. The error is
    about half a pixel on each edge of the silhouette (0.5 % on the test barge).
    """
    from .units import MM

    s = cad.call("inspect.silhouette", view=side_view(frame), bodies=list(bodies), rows=int(rows))
    right, up = np.asarray(s["right"], dtype=float), np.asarray(s["up"], dtype=float)
    px = float(s["mm_per_px"])
    (u0, _), (_, v1) = s["box_mm"]
    mask = np.zeros((int(s["height"]), int(s["width"])), dtype=bool)
    for i, runs in enumerate(s["mask"]):
        for a, b in runs:
            mask[i, a:b] = True
    jj, ii = np.nonzero(mask.T)
    u = u0 + (jj + 0.5) * px
    v = v1 - (ii + 0.5) * px
    pts = np.outer(u, right) + np.outer(v, up)
    ship = (pts - np.asarray(frame.origin, dtype=float)) @ frame.rotation
    x, z = ship[:, 0], ship[:, 2]
    xs, inv = np.unique(np.round(x, 3), return_inverse=True)
    wl = np.array([waterline(t * MM) / MM for t in xs])[inv] if len(x) else np.zeros(0)
    if abs(float(up @ frame.upv)) > 0.999:
        # Each pixel is a column of height px: split it at the waterline.
        lo, hi = z - px / 2, z + px / 2
        a_lo, a_hi = np.maximum(lo, wl), np.maximum(hi, wl)     # the part above
        b_lo, b_hi = np.minimum(lo, wl), np.minimum(hi, wl)     # the part below
        h_up, h_dn = a_hi - a_lo, b_hi - b_lo
        m_up, m_dn = (h_up * (a_hi + a_lo) / 2).sum(), (h_dn * (b_hi + b_lo) / 2).sum()
        s_up, s_dn = float(h_up.sum()) * px, float(h_dn.sum()) * px
    else:
        above = z > wl
        s_up, s_dn = float(above.sum()) * px * px, float((~above).sum()) * px * px
        m_up, m_dn = z[above].sum() * px, z[~above].sum() * px
    z_up = float(m_up) * px / s_up * MM if s_up > 0 else float("nan")
    z_dn = float(m_dn) * px / s_dn * MM if s_dn > 0 else float("nan")
    return Profile(area_above=s_up * MM**2, z_above=z_up, area_below=s_dn * MM**2, z_below=z_dn)


def combine(parts: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """The total area and its centre height from (area, z) parts."""
    A = sum(a for a, _ in parts)
    return A, (sum(a * z for a, z in parts) / A if A > 0 else float("nan"))
