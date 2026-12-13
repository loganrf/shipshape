"""Phase 3, step 3: the plugin's loading data (``weight-item``, ``tank``, ``condition``,
``loading-data``, ``loading-report``) and ``stab-gz`` from a loading condition, against
``shipshape.loading`` and ``shipshape.stability`` on the box barge and a box tank."""

from __future__ import annotations

import json

import pytest

from shipshape.hydrostatics import Hull
from shipshape.loading import Loading, fill, Tank
from shipshape.stability import condition_stability
from test_plugin import PKG, run  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

TANK = dict(L=4000.0, B=2000.0, H=1500.0, corner=[2000.0, -1000.0, 200.0])
DATA = {
    "items": [
        {"name": "Lightship", "group": "lightship", "mass": 150.0, "lcg": 10.0, "tcg": 0.0, "vcg": 1.8},
        {"name": "Cargo", "group": "deadweight", "mass": 24.5, "lcg": 10.0, "tcg": 0.0, "vcg": 3.0},
        {"name": "Ballast block", "group": "lightship", "body": "TankA", "mass": 0.0},
    ],
    "tanks": [{"name": "A", "density": 1.0, "body": "TankA"},
              {"name": "Hold", "density": 1.025, "box": {"x": [2.0, 4.0], "z": [0.0, 1.0]}}],
    "conditions": [{"name": "Departure", "items": ["Lightship", "Cargo", "Ballast block"], "fills": {"A": 50, "Hold": 40}},
                   {"name": "No tanks", "items": ["Lightship", "Cargo"], "fills": {}}],
    "downflooding": {"vent": [15.0, -2.0, 2.4]},
}


@pytest.fixture(scope="module")
def design(cad, bodies):
    cad.box("TankA", TANK["L"], TANK["B"], TANK["H"], TANK["corner"])
    return Hull(bodies=[bodies["box"]])


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def stored(cad):
    return cad.call("storage.get", plugin="shipshape")["document"]


def test_form_entries_edit_the_data(cad, design):
    entry(cad, "loading-data", data=json.dumps({"items": [], "tanks": [], "conditions": []}), mode="replace")
    entry(cad, "weight-item", name="Crew", group="deadweight", mass_t=1.2, lcg_m=12.0, tcg_m=0.0, vcg_m=3.5)
    entry(cad, "weight-item", name="Block", body=[{"type": "body", "name": "TankA"}])
    entry(cad, "tank", name="A", body=[{"type": "body", "name": "TankA"}], density_t_m3=0.85)
    entry(cad, "tank", name="Hold", box_x_from_m=2.0, box_x_to_m=4.0, box_z_from_m=0.0, box_z_to_m=1.0)
    entry(cad, "condition", name="Trial", items="Crew, Block", fills="A 98; Hold 3 m3")
    doc = stored(cad)
    assert [i["name"] for i in doc["items"]] == ["Crew", "Block"]
    assert doc["items"][1] == {"name": "Block", "group": "lightship", "body": "TankA"}
    assert doc["tanks"][1]["box"] == {"x": [2.0, 4.0], "z": [0.0, 1.0]}
    assert doc["conditions"][0] == {"name": "Trial", "items": ["Crew", "Block"], "fills": {"A": 98.0, "Hold": {"volume": 3.0}}}
    entry(cad, "weight-item", name="Crew", group="deadweight", mass_t=1.5, lcg_m=12.0, tcg_m=0.0, vcg_m=3.5)
    assert stored(cad)["items"][0]["mass"] == 1.5
    with pytest.raises(Exception, match="no item"):
        entry(cad, "weight-item", name="Block", remove=True)  # the condition still names it
    entry(cad, "condition", name="Trial", remove=True)
    entry(cad, "weight-item", name="Block", remove=True)
    assert [i["name"] for i in stored(cad)["items"]] == ["Crew"]
    with pytest.raises(Exception, match="mass, LCG, TCG and VCG"):
        entry(cad, "weight-item", name="Half", mass_t=1.0)


def test_report_agrees_with_python(cad, design):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    ld = Loading.from_json(DATA)
    res = entry(cad, "loading-report", hull=[{"type": "body", "name": "Barge"}], forward="+X", draw_table=True)
    assert [c["name"] for c in res["conditions"]] == ["Departure", "No tanks"]
    for got in res["conditions"]:
        want = ld.evaluate(cad, design, got["name"]).as_dict()
        for k in ("displacement", "lcg", "tcg", "kg", "fsm", "kg_fluid"):
            assert got[k] == pytest.approx(want[k], abs=1e-6), (got["name"], k)
    # The hold: 40 % of 2 m x 6 m x 1 m of seawater, FSM 1.025 x 2 x 6³ / 12.
    hold = next(l for l in res["conditions"][0]["lines"] if l["name"] == "Hold")
    st = fill(cad, design, Tank("Hold", density=1.025, box={"x": [2.0, 4.0], "z": [0.0, 1.0]}), 40)
    assert hold["mass"] == pytest.approx(st.mass, rel=1e-9) and hold["fsm"] == pytest.approx(1.025 * 2 * 6**3 / 12, rel=1e-9)
    assert sorted(cad.measure()) == ["Barge", "TankA", "Wigley"]
    assert res["drawing"]["name"] == "Shipshape loading"


def test_stability_from_condition(cad, design):
    """stab-gz with a loading condition: the same as condition_stability, with the data's vent."""
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "stab-gz", hull=[{"type": "body", "name": "Barge"}], forward="+X", condition="Departure",
                heel_max_deg=40, heel_step_deg=5)
    ld = Loading.from_json(DATA)
    cs = condition_stability(cad, design, ld, "Departure", heels=list(range(0, 45, 5)))
    assert res["condition"]["kg_fluid"] == pytest.approx(cs.condition.kg_fluid, abs=1e-9)
    assert res["equilibrium"]["gmt"] == pytest.approx(cs.floating.gmt, abs=1e-6)
    assert res["equilibrium"]["heel"] == pytest.approx(cs.floating.heel, abs=1e-5)
    for g, w in zip(res["curve"]["points"], cs.curve.points):
        assert g["gz"] == pytest.approx(w.gz, abs=1e-6), w.heel
    assert res["curve"]["flooding"]["vent"] == pytest.approx(cs.curve.flooding["vent"], abs=1e-6)
    assert res["assessment"]["flooding_angle"] == pytest.approx(cs.assessment.flooding_angle, abs=1e-6)
    with pytest.raises(Exception, match="no condition"):
        entry(cad, "stab-gz", hull=[{"type": "body", "name": "Barge"}], forward="+X", condition="Nope")
