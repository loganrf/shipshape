"""An independent check of upright hydrostatics: a closed triangle mesh of the hull, clipped at
the waterplane, integrated with the divergence theorem.

The fields used are zero on the waterplane, so only the wetted triangles count, and the cap is
not needed. Model axes: forward +Y, up +Z, as in ``tests/data/hull-100ft.sc``. Triangles have
straight sides, so the mesh lies inside the curved hull: the error falls with the chord
tolerance ε, about linearly. :func:`richardson` removes that first-order term from two meshes.
"""

from __future__ import annotations

import numpy as np

KEYS = ("volume", "lcb", "kb", "awp", "lcf", "it", "il", "wsa")


def _clip(tri: np.ndarray, T: float) -> list[np.ndarray]:
    out = []
    for i in range(3):
        a, b = tri[i], tri[(i + 1) % 3]
        if a[2] <= T:
            out.append(a)
        if (a[2] <= T) != (b[2] <= T):
            out.append(a + (T - a[2]) / (b[2] - a[2]) * (b - a))
    return out


def _sums(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, T: float) -> np.ndarray:
    """Integrals over triangles (n, 3): exact for polynomials of degree 2 (edge-midpoint rule)."""
    nv = 0.5 * np.cross(p1 - p0, p2 - p0)
    nz = nv[:, 2]
    c = (p0 + p1 + p2) / 3
    m = np.stack([(p0 + p1) / 2, (p1 + p2) / 2, (p2 + p0) / 2])  # (3, n, 3)
    q = lambda f: f(m).mean(axis=0)  # noqa: E731
    return np.array([
        (nz * (c[:, 2] - T)).sum(),                                   # V
        (nz * q(lambda p: p[..., 1] * (p[..., 2] - T))).sum(),        # ∫ y dV (forward)
        (nz * q(lambda p: (p[..., 2] ** 2 - T**2) / 2)).sum(),        # ∫ z dV
        -nz.sum(),                                                    # Awp
        -(nz * c[:, 1]).sum(), -(nz * c[:, 0]).sum(),                 # Awp first moments
        -(nz * q(lambda p: p[..., 1] ** 2)).sum(),                    # Awp second moments
        -(nz * q(lambda p: p[..., 0] ** 2)).sum(),
        np.linalg.norm(nv, axis=1).sum(),                             # wetted area
    ])


def hydro(P: np.ndarray, tris: np.ndarray, T: float) -> dict[str, float]:
    """Hydrostatics (m, m², m³, m⁴) below z = T (mm) of a closed mesh (mm, outward triangles)."""
    tri = P[tris]
    below = (tri[:, :, 2] <= T).all(axis=1)
    s = _sums(tri[below, 0], tri[below, 1], tri[below, 2], T)
    cut = [t for t in tri[~below] if (t[:, 2] <= T).any()]
    parts = []
    for t in cut:
        poly = _clip(t, T)
        parts += [(poly[0], poly[k], poly[k + 1]) for k in range(1, len(poly) - 1)]
    if parts:
        a, b, c = (np.array(x) for x in zip(*parts))
        s += _sums(a, b, c, T)
    V, My, Mz, A, Ay, Ax, Ayy, Axx, W = s
    lcf, tcf = Ay / A, Ax / A
    return {"volume": V / 1e9, "lcb": My / V / 1e3, "kb": Mz / V / 1e3, "awp": A / 1e6, "lcf": lcf / 1e3,
            "it": (Axx - A * tcf**2) / 1e12, "il": (Ayy - A * lcf**2) / 1e12, "wsa": W / 1e6}


def richardson(fine: dict[str, float], coarse: dict[str, float], ratio: float = 2.0) -> dict[str, float]:
    """The first-order extrapolation to ε = 0 from meshes at ε and ratio·ε."""
    return {k: (ratio * fine[k] - coarse[k]) / (ratio - 1) for k in fine}
