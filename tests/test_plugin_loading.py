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
    entry(cad, "loading-item", kind="weight", name="Crew", group="deadweight", mass_t=1.2, lcg_m=12.0, tcg_m=0.0, vcg_m=3.5)
    entry(cad, "loading-item", kind="weight", name="Block", body=[{"type": "body", "name": "TankA"}])
    entry(cad, "loading-item", kind="tank", name="A", body=[{"type": "body", "name": "TankA"}], density_t_m3=0.85)
    entry(cad, "loading-item", kind="tank", name="Hold", box_x_from_m=2.0, box_x_to_m=4.0, box_z_from_m=0.0, box_z_to_m=1.0)
    entry(cad, "loading-item", kind="condition", name="Trial", items="Crew, Block", fills="A 98; Hold 3 m3")
    doc = stored(cad)
    assert [i["name"] for i in doc["items"]] == ["Crew", "Block"]
    assert doc["items"][1] == {"name": "Block", "group": "lightship", "body": "TankA"}
    assert doc["tanks"][1]["box"] == {"x": [2.0, 4.0], "z": [0.0, 1.0]}
    assert doc["conditions"][0] == {"name": "Trial", "items": ["Crew", "Block"], "fills": {"A": 98.0, "Hold": {"volume": 3.0}}}
    entry(cad, "loading-item", kind="weight", name="Crew", group="deadweight", mass_t=1.5, lcg_m=12.0, tcg_m=0.0, vcg_m=3.5)
    assert stored(cad)["items"][0]["mass"] == 1.5
    with pytest.raises(Exception, match="no item"):
        entry(cad, "loading-item", kind="weight", name="Block", remove=True)  # the condition still names it
    entry(cad, "loading-item", kind="condition", name="Trial", remove=True)
    entry(cad, "loading-item", kind="weight", name="Block", remove=True)
    assert [i["name"] for i in stored(cad)["items"]] == ["Crew"]
    with pytest.raises(Exception, match="mass, LCG, TCG and VCG"):
        entry(cad, "loading-item", kind="weight", name="Half", mass_t=1.0)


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


WEATHER = {"windage": [{"name": "House", "area": 10.0, "z": 4.5}], "hull_windage": True, "deck_edge": True,
           "bilge_keel_area": 0.0, "sharp_bilge": False}


@pytest.mark.parametrize("tcg", [0.0, 0.3])
def test_weather_criterion(cad, design, tcg):
    """stab-gz with is2008-general: the same 2.3 results as condition_stability, on both sides."""
    data = json.loads(json.dumps(DATA))
    data["items"][1]["tcg"] = tcg
    data["weather"] = WEATHER
    entry(cad, "loading-data", data=json.dumps(data), mode="replace")
    heels = list(range(0, 55, 5))
    res = entry(cad, "stab-gz", hull=[{"type": "body", "name": "Barge"}], forward="+X", condition="Departure",
                criteria="is2008-general", heel_max_deg=50, heel_step_deg=5)
    cs = condition_stability(cad, design, Loading.from_json(data), "Departure", criteria="is2008-general", heels=heels)
    got, want = res["assessment"], cs.assessment.as_dict()
    assert got["set_name"] == want["set_name"]
    assert len(got["weather"]) == len(want["weather"]) == 2
    for g, w in zip(got["weather"], want["weather"]):
        assert g["direction"] == w["direction"]
        for k in ("lw1", "lw2", "z", "theta0", "theta1", "theta_e", "theta2", "area_a", "area_b", "theta0_limit",
                  "x1", "x2", "k", "s", "r", "roll_period"):
            assert g[k] == pytest.approx(w[k], rel=1e-5, abs=1e-6), (w["direction"], k)
        assert (g["theta_c"] is None) == (w["theta_c"] is None)
        assert g["warnings"] == w["warnings"]
    assert [c["id"] for c in got["checks"]] == [c["id"] for c in want["checks"]]
    for g, w in zip(got["checks"], want["checks"]):
        assert g["value"] == pytest.approx(w["value"], rel=1e-5, abs=1e-6), w["id"]
        assert g["passed"] == w["passed"], w["id"]
    assert got["passed"] == want["passed"]


def test_weather_inputs_entries(cad, design):
    """Windage items one at a time (windage-item), and the other 2.3 settings (weather-inputs)."""
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    entry(cad, "loading-item", kind="windage", name="House", area_m2=10.0, z_m=4.5)
    entry(cad, "loading-item", kind="windage", name="Mast", area_m2=1.0, z_m=8.0)
    entry(cad, "loading-item", kind="windage", name="Mast", area_m2=1.5, z_m=8.0)
    entry(cad, "weather-inputs", bilge_keel_area_m2=2.0, roll_period_s=0)
    w = stored(cad)["weather"]
    assert w == {"windage": [{"name": "House", "area": 10.0, "z": 4.5}, {"name": "Mast", "area": 1.5, "z": 8.0}],
                 "hull_windage": True, "windage_from_assembly": False, "deck_edge": True, "bilge_keel_area": 2.0,
                 "sharp_bilge": False}
    entry(cad, "loading-item", kind="windage", name="Mast", remove=True)
    assert [e["name"] for e in stored(cad)["weather"]["windage"]] == ["House"]
    with pytest.raises(Exception, match="lateral area"):
        entry(cad, "loading-item", kind="windage", name="Sail")
    with pytest.raises(Exception, match="no windage item"):
        entry(cad, "loading-item", kind="windage", name="Sail", remove=True)
    with pytest.raises(Exception, match="50°"):
        entry(cad, "stab-gz", hull=[{"type": "body", "name": "Barge"}], forward="+X", condition="Departure",
              criteria="is2008-general", heel_max_deg=40)
