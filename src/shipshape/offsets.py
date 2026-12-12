"""The table of offsets (spec EX-04) and upright hydrostatics by station integration from it
(the fallback of spec Requirements 2 and the V-04 cross-check).

Half-breadths come from ``inspect.classify_points``: for each station and waterline, a
bisection on y between the centreplane (inside) and the side of the hull's box (outside),
256 points for each call. This needs each section to be inside the hull from the centreplane
out to the half-breadth at each waterline (true for a normal monohull section, not for a
catamaran or a section with a tunnel).

The integration uses Simpson's rule on equal station and waterline spacing. Results are SI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .cad import Cad
from .hydrostatics import Hull, _ship_extent
from .units import MM, MM2, MM3, MM4

#: Points for each ``inspect.classify_points`` call.
BATCH = 256


@dataclass
class Offsets:
    """Half-breadths ``hb[i, j]`` (mm) at stations ``x[i]`` and waterlines ``z[j]`` (mm, ship frame)."""

    x: np.ndarray
    z: np.ndarray
    hb: np.ndarray

    def rows(self) -> list[list[float]]:
        """The table in m: one row for each station, x then a half-breadth for each waterline."""
        return [[float(self.x[i] * MM)] + [float(v * MM) for v in self.hb[i]] for i in range(len(self.x))]


def _inside(cad: Cad, body: str, pts: np.ndarray) -> np.ndarray:
    out = np.zeros(len(pts), dtype=bool)
    for k in range(0, len(pts), BATCH):
        r = cad.call("inspect.classify_points", body=body, points=pts[k:k + BATCH].tolist())["results"]
        out[k:k + BATCH] = [c["class"] != "outside" for c in r]
    return out


def offsets(cad: Cad, hull: Hull, x_mm: Sequence[float], z_mm: Sequence[float], tol: float = 0.05) -> Offsets:
    """Half-breadths (mm) at each station x and waterline z (mm, ship frame), to ``tol`` mm.

    A point that is outside the hull on the centreplane has a half-breadth of 0. For a hull of
    more than one body, the largest half-breadth counts.
    """
    frame = hull.frame
    whole = cad.measure(hull.bodies)
    y_out = max(max(abs(v) for v in _ship_extent(frame, [b], 1)) for b in whole.values()) * 1.01 + 1.0
    X, Z = np.meshgrid(np.asarray(x_mm, dtype=float), np.asarray(z_mm, dtype=float), indexing="ij")
    xs, zs = X.ravel(), Z.ravel()
    best = np.zeros(len(xs))
    for body in hull.bodies:
        def model(y: np.ndarray) -> np.ndarray:
            return np.array([frame.to_model([x, yy, z]) for x, yy, z in zip(xs, y, zs)])

        hit = _inside(cad, body, model(np.zeros(len(xs))))
        lo = np.zeros(len(xs))
        hi = np.full(len(xs), y_out)
        n = int(np.ceil(np.log2(y_out / tol))) + 1
        for _ in range(n):
            mid = (lo + hi) / 2
            ins = _inside(cad, body, model(mid))
            lo = np.where(ins, mid, lo)
            hi = np.where(ins, hi, mid)
        best = np.maximum(best, np.where(hit, (lo + hi) / 2, 0.0))
    return Offsets(x=np.asarray(x_mm, dtype=float), z=np.asarray(z_mm, dtype=float), hb=best.reshape(X.shape))


def _simpson(f: np.ndarray, h: float, axis: int = -1) -> np.ndarray:
    """Composite Simpson's rule on an odd number of equally spaced points (h apart)."""
    f = np.moveaxis(np.asarray(f, dtype=float), axis, -1)
    n = f.shape[-1]
    if n < 3 or n % 2 == 0:
        raise ValueError(f"Simpson's rule needs an odd number of points (3 or more), not {n}")
    w = np.ones(n)
    w[1:-1:2], w[2:-1:2] = 4, 2
    return f @ w * h / 3


@dataclass
class StationRow:
    """Upright hydrostatics by station integration at one draft (m, m², m³, m⁴)."""

    draft: float
    volume: float
    lcb: float
    kb: float
    awp: float
    lcf: float
    it: float
    il: float
    bmt: float
    bml: float
    kmt: float


def station_hydrostatics(off: Offsets, draft_mm: float) -> StationRow:
    """Hydrostatics below a draft (mm) by Simpson's rule in x and z. The draft must be on a
    waterline, with an even number of equal spaces from the lowest waterline; the stations
    must be equally spaced, with an even number of spaces."""
    x, z, hb = off.x, off.z, off.hb
    hx, hz = np.diff(x), np.diff(z)
    if not (np.allclose(hx, hx[0]) and np.allclose(hz, hz[0])):
        raise ValueError("stations and waterlines must be equally spaced")
    j = int(np.argmin(np.abs(z - draft_mm)))
    if abs(z[j] - draft_mm) > 1e-6:
        raise ValueError(f"the draft {draft_mm} mm is not on a waterline")
    zz, hh = z[: j + 1], hb[:, : j + 1]
    area = 2 * _simpson(hh, hz[0])                       # section areas, mm²
    zmom = 2 * _simpson(hh * zz, hz[0])                  # mm³
    V = _simpson(area, hx[0])
    lcb = _simpson(area * x, hx[0]) / V
    kb = _simpson(zmom, hx[0]) / V
    y = hb[:, j]
    awp = 2 * _simpson(y, hx[0])
    lcf = 2 * _simpson(y * x, hx[0]) / awp
    it = 2 / 3 * _simpson(y**3, hx[0])
    il = 2 * _simpson(y * x**2, hx[0]) - awp * lcf**2
    v = V * MM3
    return StationRow(draft=draft_mm * MM, volume=v, lcb=lcb * MM, kb=kb * MM, awp=awp * MM2, lcf=lcf * MM,
                      it=it * MM4, il=il * MM4, bmt=it * MM4 / v, bml=il * MM4 / v, kmt=kb * MM + it * MM4 / v)


def station_grid(cad: Cad, hull: Hull, n_stations: int, dz: float, top: float) -> tuple[np.ndarray, np.ndarray]:
    """Equal stations over the hull's length (n_stations spaces, even) and waterlines from the
    baseline to ``top`` (mm) every ``dz`` mm, for :func:`offsets` and :func:`station_hydrostatics`.
    A part of the hull below the baseline (spec R-06) is left out."""
    whole = list(cad.measure(hull.bodies).values())
    x0, x1 = _ship_extent(hull.frame, whole, 0)
    nz = int(round(top / dz))
    zs = np.arange(nz + 1) * dz
    return np.linspace(x0, x1, n_stations + 1), zs
