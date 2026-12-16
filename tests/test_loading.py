"""Weights, tanks, conditions and criteria (spec WT-01 to WT-06, ST-04 to ST-06), on the box
barge and a box tank, against closed forms."""

from __future__ import annotations

import math

import numpy as np
import pytest

from conftest import BOX
from shipshape.criteria import IS_CODE_2_2, Spline, assess
from shipshape.hydrostatics import Hull
from shipshape.loading import Condition, Item, Loading, Tank, calibration, fill
from shipshape.stability import condition_stability

# The tank body: 4 m x 2 m x 1.5 m, from x = 2 m, centred on the centreplane, 0.2 m above the baseline.
TANK = dict(L=4000.0, B=2000.0, H=1500.0, corner=[2000.0, -1000.0, 200.0])


@pytest.fixture(scope="module")
def design(cad, bodies):
    cad.box("TankA", TANK["L"], TANK["B"], TANK["H"], TANK["corner"])
    return Hull(bodies=[bodies["box"]])


# -- criteria arithmetic (no CAD) --------------------------------------------------------------

def test_spline_integral_and_maximum():
    heels = np.arange(0, 85, 5.0)
    gz = 0.8 * np.sin(np.radians(2 * heels))
    sp = Spline(heels, gz)
    rad = math.pi / 180
    assert sp.integral(0, 30) * rad == pytest.approx(0.8 * (1 - math.cos(math.radians(60))) / 2, rel=2e-4)
    value, at = sp.maximum(0, 80)
    assert value == pytest.approx(0.8, rel=1e-4) and at == pytest.approx(45, abs=0.1)


def test_is_code_set():
    heels = np.arange(0, 85, 5.0)
    gz = 0.8 * np.sin(np.radians(2 * heels))
    a = assess(heels, gz, gm0=1.0)
    assert a.set_name == "IMO 2008 IS Code, Part A, 2.2"
    assert "2.3" in a.note
    assert a.passed and len(a.checks) == len(IS_CODE_2_2["criteria"])
    by = {c.id: c for c in a.checks}
    assert by["2.2.3"].value == pytest.approx(45, abs=0.1)
    assert by["2.2.2"].value == pytest.approx(0.8, rel=1e-4)
    # The 30° to 40° area stops at φf when φf is less than 40° (Q-08).
    b = assess(heels, gz, gm0=1.0, flooding_angle=35.0)
    exact = 0.8 * (math.cos(math.radians(60)) - math.cos(math.radians(70))) / 2
    assert {c.id: c for c in b.checks}["2.2.1.3"].value == pytest.approx(exact, rel=1e-3)
    assert "φf" in {c.id: c for c in b.checks}["2.2.1.3"].detail
    # A small GM fails 2.2.4 with a negative margin.
    c = assess(heels, gz, gm0=0.1)
    g = {k.id: k for k in c.checks}["2.2.4"]
    assert not g.passed and g.margin == pytest.approx(-0.05) and not c.passed


# -- tanks (WT-03 to WT-05) ---------------------------------------------------------------------


@pytest.mark.cad
def test_calibration_box_tank(cad, design):
    t = Tank("A", density=0.85, body="TankA")
    rows = calibration(cad, design, t, soundings=[0.0, 0.3, 0.75, 1.5])
    for r, s in zip(rows, [0.0, 0.3, 0.75, 1.5]):
        assert r.volume == pytest.approx(4 * 2 * s, rel=1e-9, abs=1e-9)
        assert r.sounding == pytest.approx(s) and r.ullage == pytest.approx(1.5 - s)
        if 0 < s < 1.5:
            assert r.vcg == pytest.approx(0.2 + s / 2, abs=1e-9)
            assert (r.lcg, r.tcg) == pytest.approx((4.0, 0.0), abs=1e-9)
            assert r.fsm == pytest.approx(0.85 * 4 * 2**3 / 12, rel=1e-9)
        else:
            assert r.fsm == 0.0


@pytest.mark.cad
def test_fill_by_percent_and_volume(cad, design):
    t = Tank("A", density=1.0, body="TankA")
    a = fill(cad, design, t, 40)
    assert a.volume == pytest.approx(0.4 * 12, rel=1e-8) and a.sounding == pytest.approx(0.6, abs=1e-6)
    b = fill(cad, design, t, {"volume": 3.0})
    assert b.sounding == pytest.approx(3.0 / 8, abs=1e-6)


@pytest.mark.cad
def test_tank_cut_from_hull(cad, design):
    """WT-03: the hull's inside, cut by a box of ship planes."""
    t = Tank("Hold", density=1.0, box={"x": [2.0, 4.0], "z": [0.0, 1.0]})
    rows = calibration(cad, design, t, soundings=[0.5, 1.0])
    assert rows[0].volume == pytest.approx(2 * 6 * 0.5, rel=1e-9)
    assert rows[0].fsm == pytest.approx(2 * 6**3 / 12, rel=1e-9)
    assert rows[1].volume == pytest.approx(12.0, rel=1e-9) and rows[1].fsm == 0.0
    assert sorted(cad.measure()) == ["Barge", "TankA", "Wigley"]


# -- conditions (WT-01, WT-02, WT-06) and the whole chain ------------------------------------

def _loading() -> Loading:
    return Loading(
        items=[Item("Lightship", "lightship", 150.0, 10.0, 0.0, 1.8),
               Item("Cargo", "deadweight", 24.5, 10.0, 0.0, 3.0),
               Item("Ballast block", "lightship", body="TankA", mass=0.0)],
        tanks=[Tank("A", density=1.0, body="TankA")],
        conditions=[Condition("Departure", ["Lightship", "Cargo"], {"A": 50}),
                    Condition("Light", ["Lightship"], {})],
        downflooding={"vent": [15.0, -2.0, 2.4]},
    )


@pytest.mark.cad
def test_condition_arithmetic(cad, design):
    ld = _loading()
    r = ld.evaluate(cad, design, "Departure")
    assert r.displacement == pytest.approx(150 + 24.5 + 6.0)
    assert r.lcg == pytest.approx((150 * 10 + 24.5 * 10 + 6 * 4) / 180.5)
    assert r.kg == pytest.approx((150 * 1.8 + 24.5 * 3.0 + 6 * 0.575) / 180.5)
    assert r.fsm == pytest.approx(8 / 12 * 4)
    assert r.kg_fluid == pytest.approx(r.kg + r.fsm / r.displacement)
    item = ld.items[2].resolve(cad, design.frame)
    assert (item.lcg, item.tcg, item.vcg) == pytest.approx((4.0, 0.0, 0.95), abs=1e-9) and item.mass == 0.0


@pytest.mark.cad
def test_condition_stability_box(cad, design):
    """ST-01 with free surface, ST-03 and ST-06 on the box barge: GZ is the wall-sided GZ of KG_fluid."""
    ld = _loading()
    ld.conditions[0] = Condition("Departure", ["Lightship", "Cargo"], {})
    cs = condition_stability(cad, design, ld, "Departure", heels=list(range(0, 45, 5)))
    T = 174.5 / 1.025 / (20 * 6)
    for p in cs.curve.points:
        if math.tan(math.radians(p.heel)) <= min(2 * (3 - T), 2 * T) / 6:
            assert p.gz == pytest.approx(BOX.gz_wall_sided(T * 1000, cs.condition.kg_fluid, p.heel), abs=1e-5)
    assert cs.floating.heel == pytest.approx(0, abs=1e-6)
    assert cs.floating.gmt == pytest.approx(T / 2 + 36 / (12 * T) - cs.condition.kg_fluid, abs=1e-5)
    phi_f = cs.assessment.flooding_angle
    assert phi_f == pytest.approx(math.degrees(math.atan((2.4 - T) / 2.0)), abs=0.05)
    assert {c.id for c in cs.assessment.checks} == {c["id"] for c in IS_CODE_2_2["criteria"]}


def test_battery_items_and_arrival_note():
    """EL4: battery items are lightship items with weight_group battery; an arrival condition of a
    battery craft (no fuel tanks) gets a note; a craft with a fuel tank does not."""
    from shipshape.loading import ARRIVAL_NOTE, Loading, arrival_note, battery_energy_note, battery_items

    data = {"items": [{"name": "Hull", "mass": 2.0, "lcg": 3.0, "tcg": 0.0, "vcg": 0.5},
                      {"name": "Pack", "weight_group": "battery", "mass": 0.3, "lcg": 2.5, "tcg": 0.0, "vcg": 0.2}],
            "conditions": [{"name": "Departure", "items": ["Hull", "Pack"]},
                           {"name": "Arrival", "items": ["Hull", "Pack"]},
                           {"name": "Light arrival", "items": ["Hull"]}]}
    ld = Loading.from_json(data)
    assert [i.name for i in battery_items(ld)] == ["Pack"] and ld.items[1].group == "lightship"
    assert arrival_note(ld, "Arrival") == ARRIVAL_NOTE
    assert arrival_note(ld, "Departure") is None and arrival_note(ld, "Departure", arrival=True) == ARRIVAL_NOTE
    assert arrival_note(ld, "Light arrival") is None          # no battery in it
    fuel = Loading.from_json({**data, "tanks": [{"name": "FO 1", "body": "T1", "density": 0.85}]})
    assert arrival_note(fuel, "Arrival") is None
    assert "0.3 t × 120 Wh/kg = 36 kWh" in battery_energy_note(0.3, 120)
