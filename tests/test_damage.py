"""Damaged stability by lost buoyancy on the box barge (DS-01 to DS-05, V-20).

The references are closed forms (a compartment at the middle) and a direct calculation of the
box with a plane waterline: exact integrals over rectangles, with no CAD (a compartment at one
end gives trim, a compartment on one side gives heel)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.optimize import fsolve

from conftest import BOX
from shipshape.damage import Compartment, Damage, assess, damage_stability, damaged_equilibrium, upright_gm
from shipshape.hydrostatics import Hull
from shipshape.loading import Loading

pytestmark = pytest.mark.cad

RHO = 1.025
L, B, D = BOX.L / 1000, BOX.B / 1000, BOX.D / 1000
V0 = 180.0              # m³: 1.5 m upright
G = (10.0, 0.0, 2.0)
GL = np.polynomial.legendre.leggauss(3)


def _rect(T, a, b, x0, x1, y0, y1):
    """∫∫ of z, x z, y z and z²/2 over a rectangle, z = T + a (x − L/2) + b y (exact: Gauss, 3 points)."""
    out = np.zeros(4)
    for xi, wx in zip(*GL):
        x = (x0 + x1) / 2 + (x1 - x0) / 2 * xi
        for yi, wy in zip(*GL):
            y = (y0 + y1) / 2 + (y1 - y0) / 2 * yi
            z = T + a * (x - L / 2) + b * y
            w = wx * wy * (x1 - x0) * (y1 - y0) / 4
            out += w * np.array([z, x * z, y * z, z * z / 2])
    return out


def reference(regions, volume=V0, g=G):
    """Floating position of the box with lost buoyancy. ``regions``: (weight, x0, x1, y0, y1) of
    full-depth prisms; the hull is weight 1 over the whole box."""
    parts = [(1.0, 0.0, L, -B / 2, B / 2)] + list(regions)

    def sums(v):
        s = np.zeros(4)
        for w, x0, x1, y0, y1 in parts:
            s += w * _rect(*v, x0, x1, y0, y1)
        return s

    def f(v):
        s = sums(v)
        bx, by, bz = s[1] / s[0], s[2] / s[0], s[3] / s[0]
        return [s[0] - volume, (bx - g[0]) + v[1] * (bz - g[2]), (by - g[1]) + v[2] * (bz - g[2])]

    T, a, b = fsolve(f, [volume / (L * B), 0.0, 0.0], xtol=1e-12)
    corners = [T + a * (x - L / 2) + b * y for x in (0, L) for y in (-B / 2, B / 2)]
    assert 0 < min(corners) and max(corners) < D, "the waterplane leaves the side walls: the reference is not exact"
    n = math.sqrt(1 + a * a + b * b)
    u = (-a / n, -b / n, 1 / n)
    return {"draft": T, "trim": -a * L, "trim_angle": math.degrees(math.asin(u[0])),
            "heel": math.degrees(math.atan2(u[1], u[2]))}


@pytest.fixture(scope="module")
def barge(cad, bodies):
    # A closed compartment body inside the barge: x 14..18 m, y −2..2 m, full depth.
    cad.box("Tank", 4000, 4000, BOX.D, [14000, -2000, 0])
    return Hull(bodies=[bodies["box"]])


MID = Compartment("Mid", permeability=1.0, box={"x": [8.0, 12.0]})


@pytest.mark.parametrize("mu", [1.0, 0.5])
def test_v20_midship_closed_form(cad, barge, mu):
    """A compartment at the middle, full breadth: T1 = T L / (L − μ l), KB1 = T1 / 2,
    BM1 = (L − μ l) B³ / (12 ∇), no trim and no heel."""
    c = Compartment("Mid", permeability=mu, box={"x": [8.0, 12.0]})
    f = damaged_equilibrium(cad, barge, [c], V0 * RHO, *G)
    le = L - mu * 4.0
    t1 = 1.5 * L / le
    gm = t1 / 2 + le * B**3 / 12 / V0 - G[2]
    assert f.draft == pytest.approx(t1, abs=1e-6)
    assert abs(f.trim) <= 1e-6 and abs(f.heel) <= 1e-5
    assert f.vcb == pytest.approx(t1 / 2, abs=1e-6)
    assert f.displacement == pytest.approx(V0 * RHO, rel=1e-7)
    assert f.gmt == pytest.approx(gm, abs=1e-5)


CASES = [
    # name, compartment, regions of the reference
    ("end", Compartment("Aft", permeability=1.0, box={"x": [0.0, 2.0]}), [(-1.0, 0.0, 2.0, -B / 2, B / 2)]),
    ("end, mu 0.6", Compartment("Aft", permeability=0.6, box={"x": [0.0, 3.0]}), [(-0.6, 0.0, 3.0, -B / 2, B / 2)]),
    ("side", Compartment("Side P", permeability=1.0, box={"x": [8.0, 12.0], "y": [0.0, 3.5]}),
     [(-1.0, 8.0, 12.0, 0.0, B / 2)]),
    ("corner", Compartment("Corner S", permeability=0.95, box={"x": [17.0, 25.0], "y": [-4.0, -1.5]}),
     [(-0.95, 17.0, 20.0, -B / 2, -1.5)]),
    ("body", Compartment("Tank", permeability=0.9, body="Tank"), [(-0.9, 14.0, 18.0, -2.0, 2.0)]),
]


@pytest.mark.parametrize("name, comp, regions", CASES, ids=[c[0] for c in CASES])
def test_v20_trim_and_heel(cad, barge, name, comp, regions):
    """V-20: draft within 1 mm, trim and heel within 0.05° (the limits of V-03)."""
    f = damaged_equilibrium(cad, barge, [comp], V0 * RHO, *G)
    ex = reference(regions)
    assert abs(f.draft - ex["draft"]) <= 1e-3
    assert abs(f.trim_angle - ex["trim_angle"]) <= 0.05
    assert abs(f.heel - ex["heel"]) <= 0.05
    # Beyond the gate: as good as the kernel.
    assert f.draft == pytest.approx(ex["draft"], abs=1e-5)
    assert f.heel == pytest.approx(ex["heel"], abs=1e-4)
    assert f.trim == pytest.approx(ex["trim"], abs=1e-5)


def test_two_compartments(cad, barge):
    comps = [MID, Compartment("Aft", permeability=1.0, box={"x": [0.0, 1.5]})]
    f = damaged_equilibrium(cad, barge, comps, V0 * RHO, *G)
    ex = reference([(-1.0, 8.0, 12.0, -B / 2, B / 2), (-1.0, 0.0, 1.5, -B / 2, B / 2)])
    assert f.draft == pytest.approx(ex["draft"], abs=1e-5)
    assert f.trim == pytest.approx(ex["trim"], abs=1e-5)


def test_upright_gm_mid(cad, barge):
    gm = upright_gm(cad, barge, [MID], V0 * RHO, *G)
    t1 = 1.5 * 20 / 16
    assert gm == pytest.approx(t1 / 2 + 16 * B**3 / 12 / V0 - 2.0, abs=1e-5)


def test_damage_stability_side_case(cad, barge):
    """End to end on a loading file: a side compartment lists the barge to port."""
    data = {
        "items": [{"name": "Barge", "mass": V0 * RHO, "lcg": 10.0, "tcg": 0.0, "vcg": 1.6}],
        "conditions": [{"name": "Loaded", "items": ["Barge"]}],
        "downflooding": {"Vent P": [10.0, 2.8, 2.9]},
        "compartments": [{"name": "Side P", "box": {"x": [8.0, 12.0], "y": [0.0, 3.5]}, "permeability": 1.0}],
        "damage_cases": [{"name": "Side P open", "compartments": ["Side P"]}],
    }
    ld, dm = Loading.from_json(data), Damage.from_json(data)
    r = damage_stability(cad, barge, ld, dm, "Loaded", "Side P open", heels=range(0, 45, 5))
    ex = reference([(-1.0, 8.0, 12.0, 0.0, B / 2)], g=(10.0, 0.0, 1.6))
    assert r.damaged.side == "port"
    assert r.floating.heel == pytest.approx(ex["heel"], abs=1e-4)
    assert r.damaged.phi_e == pytest.approx(-ex["heel"], abs=1e-4)
    # The curve goes to port and GZ' is zero at φ'e.
    assert all(h <= 0 for h in r.curve.heel)
    assert r.damaged.spline()(r.damaged.phi_e) == pytest.approx(0.0, abs=2e-3)
    ids = [c.id for c in r.assessment.checks]
    assert ids == ["(a)", "(c)", "(d)", "(e)", "(e)", "(e)"]
    assert r.openings["Vent P"] > 0
    assert r.assessment.checks[0].passed
    assert r.as_dict()["criteria"]["passed"] in (True, False)


def test_assess_kinds():
    """The criteria arithmetic on a known curve: GZ' = 0.5 sin(2 (φ' − 5°)) from φ'e = 5°."""
    from shipshape.damage import DamagedCurve

    hs = list(range(0, 95, 5))
    gz = [0.5 * math.sin(math.radians(2 * (h - 5))) for h in hs]
    dc = DamagedCurve(side="starboard", heels=hs, gz=gz, phi_e=5.0, phi_v=95.0, phi_f=None)
    a = assess(dc, 0.3, {"V": 0.4}, deck_dry=False)
    by = {(c.id, c.text): c for c in a.checks}
    assert by[("(c)", "Angle of heel")].limit == 15.0
    assert by[("(e)", "Range of positive GZ beyond φe")].value == pytest.approx(85.0)
    area = 0.5 * (1 - math.cos(math.radians(40))) / 2   # ∫ 0.5 sin 2t dt, t from 0 to 20°
    assert by[("(e)", "Area in the range")].value == pytest.approx(area, rel=2e-3)
    assert by[("(e)", "Maximum GZ in the range")].value == pytest.approx(0.5 * math.sin(math.radians(40)), rel=2e-3)
    assert assess(dc, 0.3, {}, deck_dry=True).checks[1].limit == 17.0
    assert not assess(dc, 0.0, {}, deck_dry=True).checks[2].passed   # GM must be more than 0


def test_flooding_angle_wall_sided(cad, barge):
    """A middle compartment keeps the barge wall-sided: the centreline draft stays T₁ = 1.875 m,
    so a point (10, −2.5, 2.6) goes under at tan φ = (2.6 − T₁) / 2.5 (16.17°), before the deck
    edge (20.56°)."""
    data = {
        "items": [{"name": "Barge", "mass": V0 * RHO, "lcg": 10.0, "tcg": 0.0, "vcg": 2.0}],
        "conditions": [{"name": "Loaded", "items": ["Barge"]}],
        "compartments": [{"name": "Mid", "box": {"x": [8.0, 12.0]}, "permeability": 1.0}],
        "damage_cases": [{"name": "Mid open", "compartments": ["Mid"]}],
        "downflooding": {"Vent S": [10.0, -2.5, 2.6]},
    }
    r = damage_stability(cad, barge, Loading.from_json(data), Damage.from_json(data), "Loaded", "Mid open",
                         heels=range(0, 35, 5))
    assert r.damaged.side == "starboard"
    assert r.damaged.phi_f == pytest.approx(math.degrees(math.atan((2.6 - 1.875) / 2.5)), abs=0.05)
    assert r.openings["Vent S"] == pytest.approx(2.6 - 1.875, abs=1e-5)
    assert r.gm_upright == pytest.approx(r.floating.gmt, abs=1e-5)
    assert r.deck_dry   # the deck edge is out of the water at φe = 0
    assert r.assessment.checks[3].value == pytest.approx(r.damaged.phi_f, abs=1e-6)   # the range ends at φf


# -- V-21: floodable length ---------------------------------------------------------------------

def _margin_ref(l, xc, mu, xs, dm):
    """Clearance of the margin line (height dm at the stations xs) above the reference waterline."""
    a0, a1 = max(xc - l / 2, 0.0), min(xc + l / 2, L)
    try:
        ex = reference([(-mu, a0, a1, -B / 2, B / 2)])
    except AssertionError:
        return -1.0   # the deck or the bottom is at the water: past the margin line in any case
    T, alpha = ex["draft"], -ex["trim"] / L
    return min(dm - (T + alpha * (x - L / 2)) for x in xs)


@pytest.mark.parametrize("xc, mu", [(10.0, 1.0), (10.0, 0.95), (7.0, 0.95), (14.0, 0.85)])
def test_v21_floodable_length(cad, barge, xc, mu):
    """V-21: the floodable length of the box barge to 0.02 m. At the middle the closed form is
    l = L (1 − T / Dm) / μ, with Dm = D − 0.076 m."""
    from shipshape.damage import floodable_length, margin_line

    marg = margin_line(cad, barge, n=10)
    dm = D - 0.076
    assert all(p[2] == pytest.approx(dm, abs=1e-6) for p in marg)
    curve = floodable_length(cad, barge, V0 * RHO, G[0], G[2], [xc], permeability=mu, margin=marg)
    (pt,) = curve.points
    xs = [p[0] for p in marg]
    if xc == 10.0:
        ref = L * (1 - 1.5 / dm) / mu
    else:
        lo, hi = 0.0, 2 * min(xc, L - xc)
        for _ in range(60):   # bisection: the clearance falls as l grows
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if _margin_ref(mid, xc, mu, xs, dm) > 0 else (lo, mid)
        ref = (lo + hi) / 2
        assert _margin_ref(ref - 0.01, xc, mu, xs, dm) > 0   # the root is in the valid (wall-sided) range
    assert not pt.limited
    assert pt.length == pytest.approx(ref, abs=0.02)
    assert curve.intact_clearance == pytest.approx(dm - 1.5, abs=1e-5)


def test_battery_space_flooded(cad, barge):
    """EL4: a flooded battery space gets a note, and the top height of the space above the damaged
    waterline (below it here: the box top is at 1.0 m and the barge floats deeper than 1.5 m)."""
    data = {
        "items": [{"name": "Barge", "mass": V0 * RHO, "lcg": 10.0, "tcg": 0.0, "vcg": 1.6}],
        "conditions": [{"name": "Loaded", "items": ["Barge"]}],
        "compartments": [{"name": "Batt", "box": {"x": [8.0, 12.0], "y": [0.0, 3.5], "z": [0.2, 1.0]},
                          "permeability": 0.6, "battery": True},
                         {"name": "Store", "box": {"x": [2.0, 4.0]}, "permeability": 0.6}],
        "damage_cases": [{"name": "Batt open", "compartments": ["Batt", "Store"]}],
    }
    ld, dm = Loading.from_json(data), Damage.from_json(data)
    r = damage_stability(cad, barge, ld, dm, "Loaded", "Batt open", heels=range(0, 30, 10))
    (b,) = r.battery
    assert b["name"] == "Batt" and b["below"] is True and b["top_height"] < -0.4
    assert "battery space Batt is flooded" in b["note"] and "below the damaged waterline" in b["note"]
    assert "battery" in r.compartments[0] and "battery" not in r.compartments[1]
    assert r.as_dict()["battery"] == r.battery
