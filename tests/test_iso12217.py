"""ISO 12217-1:2015 by calculation (IS-01), step I1.

The standard has no worked example with numbers. The checks are:

- hand calculations of each formula, with the numbers worked out in the comments;
- closed forms for the separate calculations (a straight or sine righting moment curve);
- the box barge end to end, against an exact calculation of the box section with no CAD (the
  barge has its centre of gravity at the middle of its length, so it does not trim and each
  section is the same).
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from conftest import BOX
from shipshape.hydrostatics import Hull
from shipshape.iso12217 import (IsoInputs, Opening, Recess, assess, assess_part1, crew_moment, downflooding_angle_area,
                                freeboard_margin_limit, non_sailing, offset_heel_limit, offset_load, recess_loss,
                                required_downflooding_angle, required_height, roll_angle, waves_and_wind, wind_heel,
                                wind_moment)
from shipshape.loading import Loading


# -- hand calculations ---------------------------------------------------------------------------

def test_non_sailing():
    # m_LDC = 8000 kg: 0.07 × 8000^(2/3) = 0.07 × 400 = 28.0 m².
    c = non_sailing(27.9, 8000.0)
    assert c.limit == pytest.approx(28.0, rel=1e-12) and c.passed
    assert not non_sailing(28.0, 8000.0).passed


def test_offset_heel_limit_table4():
    # Table 4 of the standard, to its one decimal place.
    for lh, phi in [(6, 22.7), (7, 20.9), (8, 19.4), (9, 18.0), (10, 16.8), (12, 14.8), (15, 12.9), (18, 11.9),
                    (21, 11.6), (24, 11.5)]:
        assert round(offset_heel_limit(lh), 1) == pytest.approx(phi)


def test_freeboard_margin_table5():
    assert freeboard_margin_limit("A", 1, 10.0) is None
    assert freeboard_margin_limit("C", 1, 10.0) is None
    assert freeboard_margin_limit("C", 2, 10.0) == pytest.approx(0.14)      # 0.014 × 10
    assert freeboard_margin_limit("C", 4, 6.0) == pytest.approx(0.1)        # 0.084, not less than 0.1
    assert freeboard_margin_limit("D", 2, 10.0) == pytest.approx(0.010)
    assert freeboard_margin_limit("C", 5, 9.0) == pytest.approx(0.33)       # 0.110 × 3
    assert freeboard_margin_limit("D", 6, 16.0) == pytest.approx(0.28)      # 0.070 × 4


def test_required_height_annex_a():
    """LH 12 m, BH 4 m, FM 1.0 m, m_LDC 15 375 kg (VD 15 m³), category B, option 1.

    An opening in the deck at 3 m from the stern, 0.5 m from the side (half breadth 2 m at the
    opening, y = 1.5 m), 40 000 mm² in all, in a non-quick-draining recess of 2.4 m³:

    - H1 = 12 / 15 = 0.8
    - xD = 3 (aft end), yD = 0.5: F1 = max(1 − 3/12, 1 − 0.5/4) = max(0.75, 0.875) = 0.875
    - (30 LH)² = 129 600 > a: F2 = 1 + (9/12)(√40 000 / 900 − 0.4) = 1 + 0.75 × (0.22222 − 0.4)
      = 0.866667
    - k = 2.4 / (12 × 4 × 1) = 0.05: F3 = 0.7 + √0.05 = 0.923607
    - F4 = (10 × 15 / (12 × 16))^(1/3) = 0.78125^(1/3) = 0.921008
    - F5 = 1
    - hD(R) = 0.8 × 0.875 × 0.866667 × 0.923607 × 0.921008 = 0.516060 (limits 0.4 to 1.41)
    """
    op = Opening("Hatch", [3.0, 1.5, 1.5], area=40000.0, recess={"volume": 2.4})
    h, f = required_height(op, "B", 1, 12.0, 4.0, 1.0, 15375.0, 0.0, 2.0, 40000.0)
    assert f["F1"] == pytest.approx(0.875)
    assert f["F2"] == pytest.approx(0.866667, abs=1e-6)
    assert f["F3"] == pytest.approx(0.923607, abs=1e-6)
    assert f["F4"] == pytest.approx(0.921008, abs=1e-6)
    assert h == pytest.approx(0.516060, abs=1e-6)
    # Category C, option 6: the same 0.516060 is in Table A.1 (0.5 to 0.75); 6.1.2.2 b) does not
    # apply aft. The same opening 1 m from the bow: F1 = max(1 − 1/12, 0.875) = 0.916667,
    # F2 = 1 + (1/12)(0.22222 − 0.4) = 0.985185: hD(R) = 0.8 × 0.916667 × 0.985185 × 0.923607
    # × 0.921008 = 0.614568; Figure 5: x'D = 1 < 4, × (1 + 0.15 × (1 − 1/4)) = × 1.1125 = 0.683707.
    fwd = Opening("Hatch", [11.0, 1.5, 1.5], area=40000.0, recess={"volume": 2.4})
    h6, f6 = required_height(fwd, "C", 6, 12.0, 4.0, 1.0, 15375.0, 0.0, 2.0, 40000.0)
    assert f6["bow"] == pytest.approx(1.1125)
    assert h6 == pytest.approx(0.683707, abs=1e-6)
    # Table A.1 limits: a small boat gives less than the minimum.
    low = Opening("Vent", [5.0, 1.9, 1.0], periphery=True, recess={"quick_draining": True})
    h_lo, _ = required_height(low, "A", 1, 6.0, 2.5, 0.6, 1500.0, 0.0, 1.25, None)
    # 0.4 × 1 × 1 × 0.7 × (10 × 1.46341 / 37.5)^(1/3) = 0.28 × 0.730767 = 0.204615: less than 0.5.
    assert h_lo == pytest.approx(0.5)
    # 6.1.2.2 c): 20 % less in way of an outboard engine, options 3, 4 and 6 only.
    ob = Opening("Well", [0.5, 0.0, 0.5], outboard=True)
    h4, _ = required_height(ob, "C", 4, 12.0, 4.0, 1.0, 15375.0, 0.0, 2.0, None)
    h2, _ = required_height(ob, "C", 2, 12.0, 4.0, 1.0, 15375.0, 0.0, 2.0, None)
    # Option 2: 0.8 × (1 − 0.5/12) × 1 × 1 × 0.921008 = 0.706106; option 4: × F5 0.8 × 0.8.
    assert h2 == pytest.approx(0.706106, abs=1e-6)
    assert h4 == pytest.approx(max(0.706106 * 0.8, 0.3) * 0.8, abs=1e-6)


def test_downflooding_angle_area():
    # 1.2 LH BH FM = 1.2 × 10 × 3 × 1 = 36 cm² = 3600 mm².
    angles = {"a": 20.0, "b": 30.0, "c": 25.0, "d": None}
    areas = {"a": 1000.0, "b": 3000.0, "c": 2000.0, "d": 1e6}
    assert downflooding_angle_area(angles, areas, 36.0) == 30.0       # 10 + 20 cm² at 25°, + 30 at 30°
    assert downflooding_angle_area(angles, areas, 29.0) == 25.0
    assert downflooding_angle_area(angles, areas, 60.0) is None
    assert required_downflooding_angle("A", 8.0) == 33.0
    assert required_downflooding_angle("A", 2.0) == 30.0
    assert required_downflooding_angle("B", 8.0) == 25.0


def test_offset_load_sine_curve():
    """RM = R sin φ against m0 cos φ: φO = atan(m0 / R)."""
    R, m0 = 400.0, 30.0
    o = offset_load("LC1", lambda p: R * math.sin(math.radians(p)), 60.0, m0, 50.0)
    assert o.phi_o == pytest.approx(math.degrees(math.atan(m0 / R)), abs=1e-6)
    assert o.rm_max == pytest.approx(R * math.sin(math.radians(50.0)), rel=1e-9)
    # B.3.2.4: 961 × 6 × (2.4 / 2 − 0.2) = 5766 N·m; with narrow side decks 480 × 6 × 2.4 = 6912.
    assert crew_moment(6, 2.4, False) == pytest.approx(5766.0)
    assert crew_moment(6, 2.4, True) == pytest.approx(6912.0)


def test_wind_moment_and_roll_angle():
    # A'LV 20 m², h 1.2 m, vW 28: MW1 = 0.53 × 20 × 1.2 × 784 = 9972.48 N·m;
    # LWL 10, TM 0.6: MW2 = 0.30 × 20 × (2 + 0.6) × 784 = 12230.4 N·m. The smaller counts.
    mw, info = wind_moment(20.0, 1.2, 10.0, 0.6, 28.0)
    assert info["MW1"] == pytest.approx(9972.48) and info["MW2"] == pytest.approx(12230.4)
    assert mw == pytest.approx(9972.48) and info["formula"] == "2"
    mw3, info3 = wind_moment(20.0, None, 10.0, 0.6, 28.0)
    assert mw3 == pytest.approx(12230.4) and info3["formula"] == "3"
    assert roll_angle("A", 8.0) == pytest.approx(27.5)
    assert roll_angle("B", 8.0) == pytest.approx(22.5)


def test_waves_and_wind_straight_line():
    """RM = k φ (kN·m, φ in degrees) to 60°, MW constant: φe = MW / k,
    A1 = MW φR − k (φe² − (φe − φR)²) / 2, A2 = k (φA2² − φe²) / 2 − MW (φA2 − φe), φA2 = 50°."""
    k, mw, phi_r = 2.0, 10.0, 26.0
    rm = (lambda p: k * p)
    area = (lambda a, b: k * (b * b - a * a) / 2)
    ww = waves_and_wind(rm, area, -60.0, 60.0, mw, phi_r, None, None, 5000.0)
    pe = mw / k
    assert ww.phi_e == pytest.approx(pe, abs=1e-9)
    assert ww.phi_a2 == 50.0
    assert ww.a1 == pytest.approx(mw * phi_r - k * (pe ** 2 - (pe - phi_r) ** 2) / 2, rel=1e-9)
    assert ww.a2 == pytest.approx(k * (50 ** 2 - pe ** 2) / 2 - mw * (50 - pe), rel=1e-9)
    # 6.3.3: the maximum is at the limit (50°), so a) applies: RM30 = 60 kN·m, GZ30 = 60 / (5000 × 9.806 / 1000).
    assert ww.phi_gz_max == pytest.approx(50.0) and ww.rm_30 == pytest.approx(60.0)
    assert ww.gz_30 == pytest.approx(60.0 / 49.03)
    # φDA of 30° ends A2 and the range of 6.3.3.
    ww2 = waves_and_wind(rm, area, -60.0, 60.0, mw, phi_r, 30.0, None, 5000.0)
    assert ww2.phi_a2 == 30.0 and ww2.limit_angle == 30.0
    assert wind_heel(rm, 60.0, mw) == pytest.approx(5.0, abs=1e-9)


def test_recess_loss():
    # 6.5.2.2: 102 500 × 0.5 / (8000 × 0.8) = 8.0078 %; 6.5.2.4: 270 × (2 × 1.5³ / (10 × 3³))^0.7
    # = 270 × 0.025^0.7 = 270 × 0.075799 = 20.466 %.
    assert recess_loss(Recess("C", sma=0.5), 10.0, 3.0, 8000.0, 0.8)[0] == pytest.approx(8.0078125)
    loss, how = recess_loss(Recess("C", length=2.0, breadth=1.5), 10.0, 3.0, 8000.0, 0.8)
    assert how == "6.5.2.4" and loss == pytest.approx(270 * 0.025 ** 0.7)
    assert Recess("C", freeboards=[0.3, 0.4, 0.6]).fr == pytest.approx(0.425)


# -- the box barge end to end --------------------------------------------------------------------

L, B, D = BOX.L / 1000, BOX.B / 1000, BOX.D / 1000      # 20 x 6 x 3 m: LH 20 m
RHO = 1.025


def section(phi: float, area: float, g: tuple[float, float]) -> tuple[float, float]:
    """GZ (m) and the water level c of the box section heeled φ to starboard, with a given
    immersed area (m²) and G = (y, z). Exact: a polygon cut by a line."""
    s, c_ = math.sin(math.radians(phi)), math.cos(math.radians(phi))
    rect = [(-B / 2, 0.0), (B / 2, 0.0), (B / 2, D), (-B / 2, D)]

    def clip(c):
        out = []
        n = len(rect)
        for i in range(n):
            p, q = rect[i], rect[(i + 1) % n]
            hp, hq = p[0] * s + p[1] * c_ - c, q[0] * s + q[1] * c_ - c
            if hp <= 0:
                out.append(p)
            if hp * hq < 0:
                t = hp / (hp - hq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        return out

    def props(poly):
        a = cy = cz = 0.0
        for (y0, z0), (y1, z1) in zip(poly, poly[1:] + poly[:1]):
            cr = y0 * z1 - y1 * z0
            a += cr
            cy += (y0 + y1) * cr
            cz += (z0 + z1) * cr
        a /= 2
        return a, cy / (6 * a), cz / (6 * a)

    lo, hi = -10.0, 10.0
    for _ in range(100):
        m = (lo + hi) / 2
        a = props(clip(m))[0] if len(clip(m)) >= 3 else 0.0
        lo, hi = (m, hi) if a < area else (lo, m)
    c = (lo + hi) / 2
    _, yb, zb = props(clip(c))
    t = (c_, -s)
    gz = (g[0] - yb) * t[0] + (g[1] - zb) * t[1]
    return gz, c


def height(phi: float, c: float, y: float, z: float) -> float:
    s, c_ = math.sin(math.radians(phi)), math.cos(math.radians(phi))
    return y * s + z * c_ - c


def first_under(area, g, y, z, hi=70.0):
    """The heel at which (y, z) goes under, or the mirror point (−y, z)."""
    def f(p):
        _, c = section(p, area, g)
        return min(height(p, c, y, z), height(p, c, -y, z))
    if f(hi) > 0:
        return None
    lo = 0.0
    for _ in range(50):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) > 0 else (lo, m)
    return (lo + hi) / 2


CREW = 10
LOADING = {
    "items": [
        {"name": "Barge", "mass": 122.25, "lcg": 10.0, "tcg": 0.0, "vcg": 2.9},
        {"name": "Crew", "group": "deadweight", "mass": 0.75, "lcg": 10.0, "tcg": 0.0, "vcg": 3.1},
        {"name": "Crew min", "group": "deadweight", "mass": 0.225, "lcg": 10.0, "tcg": 0.0, "vcg": 3.1},
    ],
    "conditions": [
        {"name": "Max load", "items": ["Barge", "Crew"]},
        {"name": "No crew", "items": ["Barge"]},
        {"name": "Min operating", "items": ["Barge", "Crew min"]},
    ],
}
ISO = {
    "option": 1, "crew_limit": CREW,
    "conditions": {"maximum_load": "Max load", "offset_load": "No crew", "loaded_arrival": "Max load",
                   "minimum_operating": "Min operating"},
    "crew_area": {"x": [4.0, 16.0], "breadth": 6.0, "z": 3.1},
    "openings": [
        {"name": "Hatch", "point": [10.0, -2.0, 3.0], "area": 500000.0},
        {"name": "Vent", "point": [6.0, 2.5, 3.6], "area": 3000.0},
        {"name": "Door", "point": [14.0, 0.0, 3.4], "area": 1500000.0, "keep_shut": True},
    ],
    "recesses": [{"name": "Well", "length": 2.0, "breadth": 1.5, "freeboards": [2.0, 2.0, 2.0]}],
}
HEELS = list(range(0, 75, 5))


@pytest.fixture(scope="module")
def result(cad, bodies):
    hull = Hull(bodies=[bodies["box"]])
    return assess_part1(cad, hull, Loading.from_json(LOADING), IsoInputs.from_json(ISO), HEELS)


def _ref_curve(mass, kg):
    area = mass / RHO / L
    return area, (lambda p: section(p, area, (0.0, kg))[0])


@pytest.mark.cad
def test_barge_dimensions(result):
    # T = 123 / 1.025 / 120 = 1.0 m: FM = 3 − 1 = 2 m; LWL 20 m; m_LDC 123 000 kg.
    assert result.lh == pytest.approx(20.0) and result.bh == pytest.approx(6.0)
    assert result.fm == pytest.approx(2.0, abs=1e-4)
    assert result.lwl == pytest.approx(20.0, abs=0.05)
    assert result.m_ldc == pytest.approx(123000.0)
    assert result.categories[0].checks[0].clause == "5.2"


@pytest.mark.cad
def test_barge_downflooding_height(result):
    # Heights above the water at T = 1.0: hatch 2.0, vent 2.6, door 2.4.
    hs = {o["name"]: o["height"] for o in result.openings}
    assert hs["Hatch"] == pytest.approx(2.0, abs=1e-4)
    assert hs["Vent"] == pytest.approx(2.6, abs=1e-4)
    assert hs["Door"] == pytest.approx(2.4, abs=1e-4)
    # Hatch, category A: H1 = 20/15; xD = 10 → 1 − 0.5 = 0.5; yD = 3 − 2 = 1 → 1 − 1/6 = 0.833333:
    # F1 = 0.833333. a = 500 000 mm² (the hatch is the lowest), (30 × 20)² = 360 000 < a: F2 = 1.
    # F4 = (10 × 120 / (20 × 36))^(1/3) = 1.666667^(1/3) = 1.185631. hD(R) = 1.333333 × 0.833333
    # × 1.185631 = 1.317368 (less than 1.41).
    hatch = next(o for o in result.openings if o["name"] == "Hatch")
    assert hatch["required"]["A"]["height"] == pytest.approx(1.317368, abs=1e-5)


@pytest.mark.cad
def test_barge_offset_load(result):
    mass = 122.25 + CREW * 0.085
    kg = (122.25 * 2.9 + CREW * 0.085 * 3.1) / mass
    area, gz = _ref_curve(mass, kg)
    w = mass * 1000 * 9.806 / 1000
    m0 = 961 * CREW * (3.0 - 0.2) / 1000
    # φO: GZ w = m0 cos φ, by bisection on the exact section.
    lo, hi = 0.0, 30.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if gz(m) * w < m0 * math.cos(math.radians(m)) else (lo, m)
    for o in result.offset:
        assert o.heeling_moment == pytest.approx(m0)
        assert o.phi_o == pytest.approx((lo + hi) / 2, abs=0.02)
    lc1 = result.conditions["offset_LC1"]
    assert lc1["crew_x"] == pytest.approx(13.0)
    assert result.conditions["offset_LC2"]["crew_x"] == pytest.approx(7.0)
    for p in lc1["gz"]:
        assert p["gz"] == pytest.approx(gz(p["heel"]), abs=2e-3), p["heel"]


@pytest.mark.cad
def test_barge_conditions(result):
    """φD, φDA and the GZ of the loaded arrival condition against the exact section."""
    mass, kg = 123.0, (122.25 * 2.9 + 0.75 * 3.1) / 123.0
    area, gz = _ref_curve(mass, kg)
    la = result.conditions["loaded_arrival"]
    for p in la["gz"]:
        assert p["gz"] == pytest.approx(gz(p["heel"]), abs=2e-3), p["heel"]
    hatch = first_under(area, (0.0, kg), -2.0, 3.0)
    vent = first_under(area, (0.0, kg), 2.5, 3.6)
    assert la["angles"]["Hatch"] == pytest.approx(hatch, abs=0.1)
    assert la["angles"]["Vent"] == pytest.approx(vent, abs=0.1)
    # φDA: 1.2 × 20 × 6 × 2 = 288 cm². The vent (30 cm²) alone is not enough; the door is "keep
    # shut"; with the hatch (5000 cm²) the area is more than 288 cm²: φDA = the later of the two.
    assert la["phi_da_area_cm2"] == pytest.approx(288.0, rel=1e-4)
    assert la["phi_da"] == pytest.approx(max(hatch, vent), abs=0.1)
    door = first_under(area, (0.0, kg), 0.0, 3.4)
    assert (door is None) == (la["angles"]["Door"] is None)
    assert la["phi_d"] == pytest.approx(min(a for a in (hatch, vent, door) if a is not None), abs=0.1)


@pytest.mark.cad
def test_barge_waves_and_wind(result):
    """6.3.2 by hand from the exact section: ALV = 20 × 2 = 40 m², less than 0.5 × 20 × 6 = 60:
    A'LV = 60 m². h = 2.0 − 0.5 = 1.5 m. Category A: MW1 = 0.53 × 60 × 1.5 × 28² = 37 396.8 N·m,
    MW2 = 0.30 × 60 × (3 + 1) × 784 = 56 448 N·m: MW = 37.3968 kN·m. VD = 123 000 / 1025 = 120 m³:
    φR = 25 + 20/120 = 25.1667°."""
    la = result.conditions["loaded_arrival"]
    assert la["alv"] == pytest.approx(40.0, rel=2e-3)
    assert la["h"] == pytest.approx(1.5, abs=2e-3)
    ww = la["waves_wind"]["A"]
    assert ww["MW1"] == pytest.approx(37396.8, rel=3e-3)
    assert ww["MW2"] == pytest.approx(56448.0, rel=1e-3)
    assert ww["phi_r"] == pytest.approx(25 + 20 / 120)
    mass, kg = 123.0, (122.25 * 2.9 + 0.75 * 3.1) / 123.0
    _, gz = _ref_curve(mass, kg)
    w = mass * 9.806
    mw = ww["mw"]
    rm = (lambda p: (gz(p) if p >= 0 else -gz(-p)) * w)
    lo, hi = 0.0, 30.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if rm(m) < mw else (lo, m)
    pe = (lo + hi) / 2
    assert ww["phi_e"] == pytest.approx(pe, abs=0.02)
    ts = np.linspace(pe - ww["phi_r"], pe, 2001)
    a1 = mw * ww["phi_r"] - np.trapezoid([rm(t) for t in ts], ts)
    ts2 = np.linspace(pe, ww["phi_a2"], 2001)
    a2 = np.trapezoid([rm(t) for t in ts2], ts2) - mw * (ww["phi_a2"] - pe)
    assert ww["a1"] == pytest.approx(a1, rel=5e-3)
    assert ww["a2"] == pytest.approx(a2, rel=5e-3)


@pytest.mark.cad
def test_barge_categories(result):
    cats = {c.category: c for c in result.categories}
    assert set(cats) == {"A", "B"}
    for c in result.categories:
        clauses = {k.clause for k in c.checks}
        assert {"5.2", "6.1.2", "6.2.3 a)", "B.3.2.5", "6.1.3", "6.3.2", "6.5.2.4"} <= clauses
        for k in c.checks:
            if k.clause == "6.5.2.4":
                # 270 × (2 × 1.5³ / (20 × 6³))^0.7 = 270 × 0.0015625^0.7; limit K × 2 / 20.
                assert k.value == pytest.approx(270 * 0.0015625 ** 0.7)
                assert k.limit == pytest.approx({"A": 25.0, "B": 55.0}[c.category])
    assert result.as_dict()["standard"] == "ISO 12217-1:2015"


# -- ISO 12217-2:2013 (sailing boats) -----------------------------------------------------------

from shipshape.iso12217 import stix, vanishing_angle_required, wind_stiffness  # noqa: E402


def test_stix_hand_calculation():
    """A 10 m yacht: LH 10, LWL 9, BH 3.3, BWL 2.9 m, m 5000 kg, AGZ 60 m·°, φV 120°, GZ90 0.4 m,
    AS 50 m², hCE 6.0 m, a main hatch that goes under at 60° (GZ there 0.8 m), hCE + hLP 7.0 m,
    φDA 70°, no recess:

    - FDS = (60 / (15.81 √10))^0.3 = 1.056248
    - FIR = 120 / (125 − 5000/1600) = 120 / 121.875 = 0.984615
    - FR = 0.4 × 5000 / (2 × 50 × 6) = 3.333333 ≥ 1.5: FKR = 0.875 + 0.0833 × 3.333333 = 1.152667
    - LBS = (18 + 10) / 3 = 9.333333, FL = (9.333333/11)^0.2 = 0.967673,
      FDL = (0.6 + 15 × 5000 × 0.967673 / (9.333333³ × (333 − 74.666667)))^0.5 = 0.972389
    - FB = 3.3 × 3.3 / 150^(1/3) = 2.049576 (1.45 to 2.20): FBD = 1.118 √(2.9/3.3) = 1.048054
    - φDW = 60°: vAW = (13 × 5000 × 0.8 / (50 × 7 × 0.5^1.3))^0.5 = 19.1266 m/s, FWM = 1.1251 → 1.0
    - φDF = min(60, 70, 120) = 60: FDF = 0.666667
    - STIX = (7 + 2.25 × 9.333333) × (product 0.814458)^0.5 = 28 × 0.902473 = 25.2693
    """
    s = stix(10.0, 9.0, 3.3, 2.9, 5000.0, 60.0, 120.0, 0.4, 50.0, 6.0, None, 60.0, 70.0, 0.8, 7.0)
    f = s["factors"]
    assert f["FDS"] == pytest.approx(1.056248, abs=1e-6)
    assert f["FIR"] == pytest.approx(0.984615, abs=1e-6)
    assert f["FKR"] == pytest.approx(1.152667, abs=1e-6)
    assert f["FDL"] == pytest.approx(0.972389, abs=1e-6)
    assert f["FBD"] == pytest.approx(1.048054, abs=1e-6)
    assert s["vAW"] == pytest.approx(19.1266, abs=1e-4) and f["FWM"] == 1.0
    assert f["FDF"] == pytest.approx(2 / 3)
    assert s["stix"] == pytest.approx(25.2693, abs=1e-4)
    # φV < 90°: FKR = 0.5; FIR for m ≥ 40 000 kg is φV / 100; the limits of each factor.
    s2 = stix(10.0, 9.0, 3.3, 2.9, 45000.0, 1.0, 80.0, 0.1, 50.0, 6.0, None, None, None, None, None)
    assert s2["factors"]["FKR"] == 0.5 and s2["raw"]["FIR"] == pytest.approx(0.8)
    assert s2["factors"]["FDS"] == 0.5          # (1 / 50)^0.3 = 0.31, not less than 0.5
    assert s2["factors"]["FWM"] == 1.0 and s2["factors"]["FDF"] == pytest.approx(80 / 90)


def test_part2_tables():
    # Table 5: A 130 − 0.002 m, not less than 100; B 130 − 0.005 m, not less than 95 (6.5.2 a): 75).
    assert vanishing_angle_required("A", 5000.0) == pytest.approx(120.0)
    assert vanishing_angle_required("A", 20000.0) == pytest.approx(100.0)
    assert vanishing_angle_required("B", 5000.0) == pytest.approx(105.0)
    assert vanishing_angle_required("B", 10000.0) == pytest.approx(95.0)
    assert vanishing_angle_required("B", 10000.0, alternative_b=True) == pytest.approx(80.0)
    assert vanishing_angle_required("C", 1.0) == 90.0 and vanishing_angle_required("D", 1.0) == 75.0
    # Annex A of part 2: the limits of Table A.1 are by category; a casing on the centreline: half.
    op = Opening("Casing", [5.0, 0.0, 0.3], casing=True)
    h, f = required_height(op, "C", 2, 12.0, 4.0, 1.0, 15375.0, 0.0, 2.0, None, part=2)
    # 0.8 × max(1 − 5/12, 1 − 2/4) × 1 × 1 × 0.921008 = 0.8 × 0.583333 × 0.921008 = 0.429804; / 2.
    assert h == pytest.approx(0.429804 / 2, abs=1e-6)
    # 6.3.2.4 of part 2: 240 in place of 270.
    loss, how = recess_loss(Recess("C", length=2.0, breadth=1.5), 10.0, 3.0, 8000.0, 0.8, part=2)
    assert how == "6.3.2.4" and loss == pytest.approx(240 * 0.025 ** 0.7)


def test_wind_stiffness_closed_form():
    """RM = R sin φ (N·m): R sin φ + 294 BH cos φ = 0.75 v² A (h) cos^1.3 φ. With R 20 000, BH 2.5,
    A′S 20 m², h 5 m, v 11 m/s: the root by bisection, here and in the function."""
    R, bh, a, h, v = 20000.0, 2.5, 20.0, 5.0, 11.0

    def f(p):
        c = math.cos(math.radians(p))
        return R * math.sin(math.radians(p)) + 294 * bh * c - 0.75 * v * v * a * h * c ** 1.3
    lo, hi = 0.0, 45.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    phi, lim = wind_stiffness(lambda p: R * math.sin(math.radians(p)), 90.0, bh, a, h, v, 40.0)
    assert lim == 40.0 and phi == pytest.approx((lo + hi) / 2, abs=1e-6)


LOADING_2 = {
    "items": [
        {"name": "Hull", "mass": 122.25, "lcg": 10.0, "tcg": 0.0, "vcg": 1.0},
        {"name": "Crew", "group": "deadweight", "mass": 0.75, "lcg": 10.0, "tcg": 0.0, "vcg": 1.0},
    ],
    "conditions": [{"name": "Arrival", "items": ["Hull", "Crew"]}, {"name": "Min op", "items": ["Hull", "Crew"]}],
}
ISO_2 = {
    "part": 2, "option": 1, "crew_limit": 10, "sail_area": 120.0, "sail_centre_z": 12.0,
    "conditions": {"maximum_load": "Arrival", "loaded_arrival": "Arrival", "minimum_operating": "Min op"},
    "openings": [{"name": "Companionway", "point": [10.0, 0.0, 3.5], "area": 300000.0, "kind": "hatch"}],
}


@pytest.fixture(scope="module")
def result2(cad, bodies):
    hull = Hull(bodies=[bodies["box"]])
    return assess(cad, hull, Loading.from_json(LOADING_2), IsoInputs.from_json(ISO_2), list(range(0, 185, 5)))


@pytest.mark.cad
def test_barge_part2(result2):
    """The barge as a sailing boat (KG 1.0 m, T 1.0 m), against the exact section: GZ, φV, AGZ,
    GZ90, φDH, then STIX from the same formulae with those values."""
    from shipshape.criteria import Spline

    mass, kg = 123.0, 1.0
    area = mass / RHO / L
    hs = list(range(0, 181, 5))
    ref = [section(h, area, (0.0, kg))[0] for h in hs]
    la = result2.conditions["loaded_arrival"]
    for p, g in zip(la["gz"], ref):
        assert p["gz"] == pytest.approx(g, abs=2e-3), p["heel"]
    lo, hi = 100.0, 115.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if section(m, area, (0.0, kg))[0] > 0 else (lo, m)
    phi_v = (lo + hi) / 2
    assert la["phi_v"] == pytest.approx(phi_v, abs=0.05)
    ts = np.linspace(0.0, phi_v, 801)
    agz = np.trapezoid([section(t, area, (0.0, kg))[0] for t in ts], ts)
    assert la["agz"] == pytest.approx(agz, rel=2e-3)
    assert la["gz90"] == pytest.approx(section(90.0, area, (0.0, kg))[0], abs=2e-3)
    hatch = first_under(area, (0.0, kg), 0.0, 3.5, hi=180.0)
    assert la["phi_dh"] == pytest.approx(hatch, abs=0.1)
    # hCE = 12 − 1 = 11 m; hLP = 1 − 0.5 = 0.5 m; above water: hull 40 m² at 2.0 m and sails 120 m²
    # at 12 m: centre 9.5 m, hCE + hLP (6.6.7) = 9.5 − 0.5 = 9.0 m.
    assert la["h_ce"] == pytest.approx(11.0, abs=1e-3)
    assert la["h_lp"] == pytest.approx(0.5, abs=2e-3)
    assert la["h_ce_lp"] == pytest.approx(9.0, abs=0.01)
    s = stix(20.0, 20.0, 6.0, 6.0, 123000.0, agz, phi_v, section(90.0, area, (0.0, kg))[0], 120.0, 11.0, None,
             hatch, la["phi_da"], Spline(hs, ref)(hatch) if hatch < 90 else None, 9.0)
    assert la["stix"]["stix"] == pytest.approx(s["stix"], rel=2e-3)
    cats = {c.category: c for c in result2.categories}
    assert set(cats) == {"A", "B"}
    clauses = {k.clause for k in cats["A"].checks}
    assert {"6.2.2", "6.2.3", "6.4", "6.5.1", "6.6"} <= clauses
    assert result2.as_dict()["standard"] == "ISO 12217-2:2013"
