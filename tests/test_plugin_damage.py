"""v0.5.0, step D3: the plugin's damage entries (``compartment``, ``damage-stability`` with the
analyses ``damage`` and ``floodable``) against ``shipshape.damage`` on the box barge."""

from __future__ import annotations

import json

import pytest

from conftest import BOX
from shipshape.damage import Compartment, Damage, damage_stability, floodable_length, margin_line
from shipshape.hydrostatics import Hull
from shipshape.loading import Loading
from test_plugin import PKG, run  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

RHO = 1.025
HULL = [{"type": "body", "name": "Barge"}]
DATA = {
    "items": [{"name": "Barge", "group": "lightship", "mass": 180.0 * RHO, "lcg": 10.0, "tcg": 0.0, "vcg": 1.6}],
    "tanks": [],
    "conditions": [{"name": "Loaded", "items": ["Barge"], "fills": {}}],
    "downflooding": {"Vent P": [10.0, 2.8, 2.9]},
    "compartments": [
        {"name": "Side P", "box": {"x": [8.0, 12.0], "y": [0.0, 3.5]}, "permeability": 1.0},
        {"name": "Aft", "box": {"x": [0.0, 2.0]}, "permeability": 0.95},
        {"name": "Tank", "body": "Tank", "permeability": 0.9},
    ],
    "damage_cases": [{"name": "Side P open", "compartments": ["Side P"]},
                     {"name": "Aft and tank", "compartments": ["Aft", "Tank"]}],
}


@pytest.fixture(scope="module")
def design(cad, bodies):
    cad.box("Tank", 4000, 4000, BOX.D, [14000, -2000, 0])
    return Hull(bodies=[bodies["box"]])


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def stored(cad):
    return cad.call("storage.get", plugin="shipshape")["document"]


def test_compartment_entry(cad, design):
    entry(cad, "loading-data", data=json.dumps({"items": [], "tanks": [], "conditions": []}), mode="replace")
    entry(cad, "loading-item", kind="compartment", name="ER", box_x_from_m=8.0, box_x_to_m=12.0, permeability=0.85, cases="ER, ER and aft")
    entry(cad, "loading-item", kind="compartment", name="Aft", box_x_from_m=0.0, box_x_to_m=2.0, cases="ER and aft")
    entry(cad, "loading-item", kind="compartment", name="Tank", body=[{"type": "body", "name": "Tank"}])
    doc = stored(cad)
    assert doc["compartments"] == [
        {"name": "ER", "permeability": 0.85, "box": {"x": [8.0, 12.0]}},
        {"name": "Aft", "permeability": 0.95, "box": {"x": [0.0, 2.0]}},
        {"name": "Tank", "permeability": 0.95, "body": "Tank"},
    ]
    assert doc["damage_cases"] == [{"name": "ER", "compartments": ["ER"]},
                                   {"name": "ER and aft", "compartments": ["ER", "Aft"]}]
    entry(cad, "loading-item", kind="compartment", name="ER", box_x_from_m=8.0, box_x_to_m=12.0, cases="-")
    assert stored(cad)["damage_cases"] == [{"name": "ER and aft", "compartments": ["Aft"]}]
    entry(cad, "loading-item", kind="compartment", name="Aft", remove=True)
    assert stored(cad)["damage_cases"] == []
    with pytest.raises(Exception, match="permeability|at most 1"):
        entry(cad, "loading-item", kind="compartment", name="Bad", box_x_from_m=1.0, box_x_to_m=2.0, permeability=1.5)


@pytest.mark.parametrize("case", ["Side P open", "Aft and tank"])
def test_damage_stability_agrees_with_python(cad, design, case):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "damage-stability", hull=HULL, forward="+X", condition="Loaded", case=case,
                heel_max_deg=40, heel_step_deg=5)
    want = damage_stability(cad, design, Loading.from_json(DATA), Damage.from_json(DATA), "Loaded", case,
                            heels=range(0, 45, 5)).as_dict()
    for k in ("draft", "draft_ap", "draft_fp", "trim", "heel", "gmt"):
        assert res["floating"][k] == pytest.approx(want["floating"][k], abs=1e-6), k
    assert res["gm_upright"] == pytest.approx(want["gm_upright"], abs=1e-6)
    assert res["side"] == want["side"]
    for k in ("phi_e", "phi_v", "phi_f"):
        assert (res[k] is None) == (want[k] is None), k
        if want[k] is not None:
            assert res[k] == pytest.approx(want[k], abs=1e-5), k
    for g, w in zip(res["gz"], want["gz"]):
        assert g["gz"] == pytest.approx(w["gz"], abs=1e-6), w["heel"]
    assert res["openings"]["Vent P"] == pytest.approx(want["openings"]["Vent P"], abs=1e-6)
    assert res["deck_dry"] == want["deck_dry"]
    got, ref = res["criteria"], want["criteria"]
    assert got["set_name"] == ref["set_name"]
    for g, w in zip(got["checks"], ref["checks"]):
        assert (g["id"], g["text"]) == (w["id"], w["text"])
        assert g["value"] == pytest.approx(w["value"], rel=1e-5, abs=1e-6), w["text"]
        assert g["limit"] == w["limit"] and g["passed"] == w["passed"], w["text"]
    assert got["passed"] == ref["passed"]
    assert sorted(cad.measure()) == ["Barge", "Tank", "Wigley"]   # all cuts are undone


def test_one_compartment_as_case(cad, design):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "damage-stability", hull=HULL, forward="+X", condition="Loaded", case="Aft",
                heel_max_deg=30, heel_step_deg=10)
    assert [c["name"] for c in res["compartments"]] == ["Aft"]
    with pytest.raises(Exception, match="no damage case"):
        entry(cad, "damage-stability", hull=HULL, forward="+X", condition="Loaded", case="Nope")


def test_floodable_agrees_with_python(cad, design):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "damage-stability", hull=HULL, forward="+X", analysis="floodable", displacement_t=180.0 * RHO,
                lcg_m=10.0, kg_m=2.0, permeability=0.95, centres="10, 7")
    marg = margin_line(cad, design, n=10)
    want = floodable_length(cad, design, 180.0 * RHO, 10.0, 2.0, [10.0, 7.0], permeability=0.95, margin=marg)
    assert res["intact_clearance"] == pytest.approx(want.intact_clearance, abs=1e-6)
    for g, w in zip(res["points"], want.points):
        assert g["length"] == pytest.approx(w.length, abs=0.01), w.x
        assert g["limited"] == w.limited
    # The closed form at the middle (V-21).
    assert res["points"][0]["length"] == pytest.approx(20 * (1 - 1.5 / 2.924) / 0.95, abs=0.02)
    assert sorted(cad.measure()) == ["Barge", "Tank", "Wigley"]
    assert cad.measure(["Barge"])["Barge"].volume == pytest.approx(BOX.L * BOX.B * BOX.D, rel=1e-9)
