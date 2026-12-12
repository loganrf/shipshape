"""Part A, 2.3 (the weather criterion): tables, the roll angle, areas a and b, the hull's windage,
and a condition end to end on the box barge."""

from __future__ import annotations

import math

import numpy as np
import pytest

from conftest import BOX
from shipshape.criteria import IS_CODE_GENERAL, Spline, assess
from shipshape.hydrostatics import Hull
from shipshape.loading import Condition, Item, Loading
from shipshape.stability import condition_stability
from shipshape.weather import (G, P_WIND, TABLE_S, TABLE_X1, WeatherInputs, roll_angle, table, weather,
                               windage)


def _trapz(y, x) -> float:
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2)


def test_tables():
    assert table(TABLE_X1, 2.0) == 1.0          # the end values hold beyond the ends
    assert table(TABLE_X1, 2.45) == pytest.approx(0.99)
    assert table(TABLE_X1, 4.0) == 0.80
    assert table(TABLE_S, 10.0) == pytest.approx(0.079)
    assert table(TABLE_S, 25.0) == 0.035


def _inputs(**kw) -> WeatherInputs:
    base = dict(displacement=200.0, windage_area=60.0, windage_z=4.0, underwater_z=0.8, breadth=7.0,
                draft=2.0, lwl=30.0, cb=0.55, kg=2.5, gm=1.0)
    base.update(kw)
    return WeatherInputs(**base)


def test_roll_angle():
    w = _inputs()
    t1, t = roll_angle(w)
    C = 0.373 + 0.023 * 3.5 - 0.043 * 0.30
    T = 2 * C * 7.0 / 1.0
    assert t["roll_period"] == pytest.approx(T)
    assert t["x1"] == pytest.approx(0.80) and t["x2"] == pytest.approx(0.89) and t["k"] == 1.0
    assert t["r"] == pytest.approx(0.73 + 0.6 * 0.5 / 2.0)
    s = float(np.interp(T, TABLE_S[0], TABLE_S[1]))
    assert t1 == pytest.approx(109 * 1.0 * 0.80 * 0.89 * math.sqrt(t["r"] * s))
    assert roll_angle(_inputs(sharp_bilge=True))[1]["k"] == 0.7
    # Bilge keels: Ak·100/(L·B) = 2.0 gives k = 0.88.
    assert roll_angle(_inputs(bilge_keel_area=0.02 * 30 * 7))[1]["k"] == pytest.approx(0.88)


def test_areas_against_dense_integration():
    """A GZ curve with a known shape: areas a and b against the trapezoidal rule on 20 001 points."""
    heels = np.arange(-80, 85, 5.0)

    def f(p):
        return 0.9 * math.sin(math.radians(p)) * (1 - (p / 75) ** 2)

    sp = Spline(heels, [f(p) for p in heels])
    w = _inputs()
    r = weather(sp, sp.integral, (-80, 80), w, flooding_angle=40.0)
    lw1 = P_WIND * 60.0 * 3.2 / (1000 * G * 200.0)
    assert r.lw1 == pytest.approx(lw1) and r.lw2 == pytest.approx(1.5 * lw1)
    assert sp(r.theta0) == pytest.approx(r.lw1, abs=1e-9)
    assert sp(r.theta_e) == pytest.approx(r.lw2, abs=1e-9)
    assert r.theta2 == 40.0            # φf is less than 50° and θc
    x = np.linspace(r.theta0 - r.theta1, r.theta_e, 20001)
    a = _trapz(r.lw2 - np.array([sp(v) for v in x]), x) * math.pi / 180
    assert r.area_a == pytest.approx(a, rel=1e-6)
    x = np.linspace(r.theta_e, r.theta2, 20001)
    b = _trapz(np.array([sp(v) for v in x]) - r.lw2, x) * math.pi / 180
    assert r.area_b == pytest.approx(b, rel=1e-6)
    assert r.theta0_limit == 16.0 and any("deck edge" in m for m in r.warnings)
    # Without φf, θ2 is the least of 50° and θc.
    r2 = weather(sp, sp.integral, (-80, 80), w, flooding_angle=None)
    assert r2.theta2 == pytest.approx(min(50.0, r2.theta_c))
    # The deck edge limit: 80 % of 15° is less than 16°.
    assert weather(sp, sp.integral, (-80, 80), _inputs(deck_edge_angle=15.0), None).theta0_limit == pytest.approx(12.0)


def test_assess_needs_weather():
    heels = list(range(0, 85, 5))
    gz = [0.5 * math.sin(math.radians(h)) for h in heels]
    with pytest.raises(ValueError, match="weather"):
        assess(heels, gz, 1.0, "is2008-general")


# -- on the design ------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def barge(cad, bodies):
    return Hull(bodies=[bodies["box"]])


@pytest.mark.cad
def test_windage_of_the_box(cad, barge):
    """The box's profile is a rectangle: L·(D − T) above and L·T below a level waterline."""
    p = windage(cad, barge, lambda x: 1.2, tol=0.01)
    L = BOX.L / 1000
    assert p.area_above == pytest.approx(L * 1.8, rel=1e-4)
    assert p.area_below == pytest.approx(L * 1.2, rel=1e-4)
    assert p.z_above == pytest.approx(2.1, abs=1e-4)
    assert p.z_below == pytest.approx(0.6, abs=1e-4)
    # A trimmed waterline, 1.0 m at AP to 1.4 m at FP: the area below is L times the mean draft.
    q = windage(cad, barge, lambda x: 1.0 + 0.02 * x, tol=0.01)
    assert q.area_below == pytest.approx(L * 1.2, rel=1e-4)


@pytest.mark.cad
def test_condition_with_the_general_criteria(cad, barge):
    """2.2 and 2.3 on the box barge with a deckhouse: the inputs come from the design."""
    ld = Loading(items=[Item("Lightship", "lightship", 150.0, 10.0, 0.0, 1.8)], tanks=[],
                 conditions=[Condition("Light", ["Lightship"], {})],
                 weather={"windage": [{"name": "Deckhouse", "area": 12.0, "z": 4.5}]})
    cs = condition_stability(cad, barge, ld, "Light", criteria="is2008-general", heels=list(range(0, 65, 5)))
    a = cs.assessment
    assert [c.id for c in a.checks] == [c["id"] for c in IS_CODE_GENERAL["criteria"]]
    assert len(a.weather) == 2
    stb, port = a.weather
    T = 150 / 1.025 / (20 * 6)
    A = 20 * (3 - T) + 12.0
    zA = (20 * (3 - T) * (3 + T) / 2 + 12.0 * 4.5) / A
    lw1 = P_WIND * A * (zA - T / 2) / (1000 * G * 150.0)
    assert stb.lw1 == pytest.approx(lw1, rel=1e-3)
    # TCG = 0: the two sides are the same.
    assert (port.theta0, port.area_a, port.area_b) == pytest.approx((stb.theta0, stb.area_a, stb.area_b), rel=1e-6)
    # The deck edge goes under at atan(2 (D − T) / B) on the wall-sided box.
    deck = math.degrees(math.atan(2 * (3 - T) / 6))
    assert stb.theta0_limit == pytest.approx(min(16, 0.8 * deck), abs=0.05)
    # B/d = 6 / 1.22 is outside the tables' range: the result says so.
    assert any("B/d" in m for m in stb.warnings)
    heel, area = a.checks[-2], a.checks[-1]
    assert heel.value == pytest.approx(stb.theta0) and area.value == pytest.approx(stb.area_b)
