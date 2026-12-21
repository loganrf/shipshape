"""Validation bodies with closed-form hydrostatics (spec V-01, V-02).

All geometry is in the ship frame, in mm: x forward from the aft end, y to port, z up from
the keel. Closed-form results are in SI units (m, m², m³, m⁴).

Wigley hull, centred form (spec):  y = B/2 (1 - (2x'/L)²)(1 - (z'/T)²),  -L/2 ≤ x' ≤ L/2, -T ≤ z' ≤ 0.
Here x = x' + L/2 and z = z' + T. Above the design waterline (z > T) the body continues
wall-sided to the depth D, so drafts above T can be checked too. The surface is bi-quadratic,
so a 3 x 3 Bézier net holds it exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .step import Brep
from .units import MM


@dataclass(frozen=True)
class Box:
    """A box barge L x B x D (mm), aft end at x = 0, keel at z = 0, centred on y = 0."""

    L: float
    B: float
    D: float

    def corner(self) -> list[float]:
        return [0.0, -self.B / 2, 0.0]

    def exact(self, draft_mm: float) -> dict[str, float]:
        L, B, T = self.L * MM, self.B * MM, draft_mm * MM
        vol = L * B * T
        return {
            "volume": vol, "lcb": L / 2, "kb": T / 2, "awp": L * B, "lcf": L / 2,
            "it": L * B**3 / 12, "il": B * L**3 / 12,
            "bmt": B**2 / (12 * T), "bml": L**2 / (12 * T),
            "wsa": L * B + 2 * (L + B) * T,
            "cb": 1.0, "cp": 1.0, "cm": 1.0, "cwp": 1.0,
            "lwl": L, "bwl": B,
        }

    def section_area(self, x_mm: float, draft_mm: float) -> float:
        return (self.B * MM) * (draft_mm * MM) if 0 <= x_mm <= self.L else 0.0

    # -- inclined waterplanes (V-03) -----------------------------------------------------
    def inclined(self, T: float, alpha: float, beta: float) -> tuple[float, tuple[float, float, float]]:
        """Volume (m³) and centre of buoyancy (m, ship frame) below the plane
        z = T + α (x − L/2) + β y (m). Exact while the plane cuts only the four side walls."""
        L, B = self.L * MM, self.B * MM
        V = L * B * T
        return V, (L / 2 + alpha * L**2 / (12 * T), beta * B**2 / (12 * T),
                   T / 2 + (alpha**2 * L**2 + beta**2 * B**2) / (24 * T))

    def equilibrium(self, volume: float, G: tuple[float, float, float]) -> dict[str, float]:
        """The closed-form floating position of the box for a volume (m³) and a centre of gravity
        G (m, ship frame), while the waterplane cuts only the side walls (V-03).

        The waterplane is z = T + α (x − L/2) + β y with T = ∇ / (L B). B − G is parallel to the
        plane's normal (−α, −β, 1), which gives α (BMl + z̄ − KG) = LCG − L/2 and
        β (BMt + z̄ − KG) = TCG, with BMl = L²/(12T), BMt = B²/(12T) and
        z̄ = T/2 + (α² L² + β² B²)/(24 T): the wall-sided formulas. They are solved by fixed-point
        steps to machine precision.

        Returns the draft at L/2 (m), trim T_AP − T_FP (m), the trim angle θ and the heel φ
        (degrees, as :func:`shipshape.stability.up_vector` defines them) and the centre of
        buoyancy.
        """
        import math

        L, B = self.L * MM, self.B * MM
        T = volume / (L * B)
        xg, yg, zg = G[0] - L / 2, G[1], G[2]
        a = b = 0.0
        for _ in range(500):
            zb = T / 2 + (a**2 * L**2 + b**2 * B**2) / (24 * T)
            a_new = xg / (L**2 / (12 * T) + zb - zg)
            b_new = yg / (B**2 / (12 * T) + zb - zg)
            if abs(a_new - a) < 1e-15 and abs(b_new - b) < 1e-15:
                break
            a, b = a_new, b_new
        n = math.sqrt(1 + a * a + b * b)
        u = (-a / n, -b / n, 1 / n)
        trim_angle = math.degrees(math.asin(u[0]))
        heel = math.degrees(math.atan2(u[1], u[2]))
        V, cob = self.inclined(T, a, b)
        return {"draft": T, "trim": -a * L, "trim_angle": trim_angle, "heel": heel,
                "lcb": cob[0], "tcb": cob[1], "vcb": cob[2]}

    def gz_wall_sided(self, draft_mm: float, kg: float, heel_deg: float) -> float:
        """GZ (m) of the box upright at a draft, G on the centreplane at LCB, by the wall-sided
        formula GZ = sin φ (GM + ½ BM tan² φ). Exact until the deck edge goes under or the bilge
        comes out: tan φ ≤ min(2 (D − T), 2 T) / B."""
        import math

        T, B = draft_mm * MM, self.B * MM
        bm = B**2 / (12 * T)
        gm = T / 2 + bm - kg
        p = math.radians(heel_deg)
        return math.sin(p) * (gm + 0.5 * bm * math.tan(p) ** 2)


@dataclass(frozen=True)
class Wigley:
    """A Wigley hull of length L, beam B, design draft T and depth D (mm, D ≥ T). ``y0`` (mm) moves
    the centre plane to port: a demihull of a catamaran. ``name``: the body name in the STEP file."""

    L: float
    B: float
    T: float
    D: float
    y0: float = 0.0
    name: str = "Wigley"

    # -- geometry -----------------------------------------------------------------------
    def half_breadth(self, x_mm: float, z_mm: float) -> float:
        xi = x_mm / self.L
        f = 4 * xi * (1 - xi)
        zeta = min(z_mm / self.T, 1.0)
        g = 2 * zeta - zeta**2
        return self.B / 2 * f * g

    def brep(self) -> Brep:
        """The exact closed body: two hull faces (bi-quadratic Bézier), two wall faces above the
        design waterline and a flat deck."""
        L, B, T, D = self.L, self.B, self.T, self.D
        s = Brep(name=self.name)
        y0 = self.y0
        a0, f0 = s.vertex((0, y0, 0)), s.vertex((L, y0, 0))
        at, ft = s.vertex((0, y0, T)), s.vertex((L, y0, T))
        ad, fd = s.vertex((0, y0, D)), s.vertex((L, y0, D))

        def line(p, q):
            return s.bspline_curve(1, [p, q])

        def parabola(z, side):
            return s.bspline_curve(2, [(0, y0, z), (L / 2, y0 + side * B, z), (L, y0, z)])

        keel = s.edge(a0, f0, line((0, y0, 0), (L, y0, 0)))
        aft_lo = s.edge(a0, at, line((0, y0, 0), (0, y0, T)))
        fwd_lo = s.edge(f0, ft, line((L, y0, 0), (L, y0, T)))
        wl_p = s.edge(at, ft, parabola(T, +1))
        wl_s = s.edge(at, ft, parabola(T, -1))
        aft_up = s.edge(at, ad, line((0, y0, T), (0, y0, D)))
        fwd_up = s.edge(ft, fd, line((L, y0, T), (L, y0, D)))
        dk_p = s.edge(ad, fd, parabola(D, +1))
        dk_s = s.edge(ad, fd, parabola(D, -1))

        xs, f, g, zs = (0.0, L / 2, L), (0.0, 2.0, 0.0), (0.0, 1.0, 1.0), (0.0, T / 2, T)

        def hull_net(side):
            return [[(xs[i], y0 + side * B / 2 * f[i] * g[j], zs[j]) for j in range(3)] for i in range(3)]

        def wall_net(side):
            return [[(xs[i], y0 + side * B / 2 * f[i], z) for z in (T, D)] for i in range(3)]

        # The surfaces' own normals point inboard on the port side and outboard on starboard.
        s.face([(aft_lo, True), (wl_p, True), (fwd_lo, False), (keel, False)], s.bspline_surface(2, 2, hull_net(+1)), False)
        s.face([(keel, True), (fwd_lo, True), (wl_s, False), (aft_lo, False)], s.bspline_surface(2, 2, hull_net(-1)), True)
        s.face([(aft_up, True), (dk_p, True), (fwd_up, False), (wl_p, False)], s.bspline_surface(2, 1, wall_net(+1)), False)
        s.face([(wl_s, True), (fwd_up, True), (dk_s, False), (aft_up, False)], s.bspline_surface(2, 1, wall_net(-1)), True)
        s.face([(dk_s, True), (dk_p, False)], s.plane((0, y0, D), (0, 0, 1), (1, 0, 0)), True)
        return s

    def write_step(self, path: str | Path) -> Path:
        return self.brep().write(path)

    # -- closed forms -------------------------------------------------------------------
    def _g_moments(self, d: float) -> tuple[float, float, float]:
        """∫g dz, ∫z g dz over 0..d (m units in, m out) and g at d; g = 2ζ - ζ² below T, 1 above."""
        T = self.T * MM
        if d <= T:
            t = d / T
            return T * (t**2 - t**3 / 3), T**2 * (2 * t**3 / 3 - t**4 / 4), 2 * t - t**2
        g0, g1, _ = self._g_moments(T)
        return g0 + (d - T), g1 + (d**2 - T**2) / 2, 1.0

    def exact(self, draft_mm: float) -> dict[str, float]:
        """Closed-form upright hydrostatics at a draft (no wetted surface: see wetted_surface)."""
        L, B, T = self.L * MM, self.B * MM, self.T * MM
        d = draft_mm * MM
        G0, G1, g = self._g_moments(d)
        vol = B * (2 * L / 3) * G0
        awp = B * g * (2 * L / 3)
        it = 4 / 105 * B**3 * L * g**3
        il = B * g * L**3 / 30
        am = B * G0  # midship section area: f = 1 at x = L/2
        bwl = B * g
        out = {
            "volume": vol, "lcb": L / 2, "kb": G1 / G0, "awp": awp, "lcf": L / 2,
            "it": it, "il": il, "bmt": it / vol, "bml": il / vol,
            "lwl": L, "bwl": bwl, "am": am,
            "cb": vol / (L * bwl * d), "cm": am / (bwl * d), "cwp": awp / (L * bwl),
        }
        out["cp"] = vol / (am * L)
        return out

    def section_area(self, x_mm: float, draft_mm: float) -> float:
        """Bonjean: the section area (m²) at x below a draft."""
        xi = x_mm / self.L
        if not 0 <= xi <= 1:
            return 0.0
        G0, _, _ = self._g_moments(draft_mm * MM)
        return self.B * MM * 4 * xi * (1 - xi) * G0

    def wetted_surface(self, draft_mm: float) -> float:
        """Wetted surface (m²) below a draft, by adaptive quadrature (needs SciPy)."""
        from scipy import integrate

        L, B, T = self.L * MM, self.B * MM, self.T * MM
        d = draft_mm * MM

        def da(z, x):
            xi = x / L
            zeta = min(z / T, 1.0)
            f, g = 4 * xi * (1 - xi), 2 * zeta - zeta**2
            fx, gz = 4 * (1 - 2 * xi) / L, (2 - 2 * zeta) / T if z < T else 0.0
            yx, yz = B / 2 * fx * g, B / 2 * f * gz
            return (1 + yx**2 + yz**2) ** 0.5

        sides, _ = integrate.dblquad(da, 0, L, 0, min(d, T), epsabs=1e-10, epsrel=1e-10)
        if d > T:
            def wall(x):
                xi = x / L
                return (1 + (B / 2 * 4 * (1 - 2 * xi) / L) ** 2) ** 0.5
            sides += integrate.quad(wall, 0, L, epsabs=1e-12, epsrel=1e-12)[0] * (d - T)
        return 2 * sides


@dataclass(frozen=True)
class Catamaran:
    """Two equal Wigley demihulls with their centre planes at y = ±s/2 (mm), no cross deck (the
    multihull test hull of v0.9.0). The bodies are "Port hull" and "Starboard hull"."""

    demi: Wigley
    s: float

    def hulls(self) -> list[Wigley]:
        d = self.demi
        return [Wigley(d.L, d.B, d.T, d.D, y0=self.s / 2, name="Port hull"),
                Wigley(d.L, d.B, d.T, d.D, y0=-self.s / 2, name="Starboard hull")]

    def write_steps(self, folder: str | Path) -> list[Path]:
        return [h.write_step(Path(folder) / f"{h.name.split()[0].lower()}.step") for h in self.hulls()]

    def exact(self, draft_mm: float) -> dict[str, float]:
        """Closed-form upright hydrostatics: two demihulls, with the parallel-axis term for IT."""
        e = self.demi.exact(draft_mm)
        half = self.s / 2 * MM
        vol, awp = 2 * e["volume"], 2 * e["awp"]
        it = 2 * (e["it"] + e["awp"] * half**2)
        il = 2 * e["il"]
        bwl = self.s * MM + e["bwl"]      # overall, outside to outside
        d = draft_mm * MM
        return {"volume": vol, "lcb": e["lcb"], "kb": e["kb"], "awp": awp, "lcf": e["lcf"], "it": it, "il": il,
                "bmt": it / vol, "bml": il / vol, "lwl": e["lwl"], "bwl": bwl, "am": 2 * e["am"],
                "cb": vol / (e["lwl"] * bwl * d), "cm": 2 * e["am"] / (bwl * d), "cp": e["cp"],
                "cwp": awp / (e["lwl"] * bwl)}
