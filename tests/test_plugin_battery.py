"""EL4: battery items, battery spaces and the arrival note in the plugin, against Python."""

from __future__ import annotations

import json

import pytest
from test_plugin import (  # noqa: F401 (skips the module when the plugin is not built)
    PKG,
    run,
)

from shipshape.damage import Damage, damage_stability
from shipshape.hydrostatics import Hull
from shipshape.loading import ARRIVAL_NOTE, Loading

pytestmark = pytest.mark.cad

RHO = 1.025
HULL = [{"type": "body", "name": "Barge"}]
DATA = {
    "items": [{"name": "Barge", "group": "lightship", "mass": 180.0 * RHO, "lcg": 10.0, "tcg": 0.0, "vcg": 1.6},
              {"name": "Packs", "group": "lightship", "weight_group": "battery", "mass": 2.0, "lcg": 10.0,
               "tcg": 0.0, "vcg": 0.6, "chemistry": "lfp", "energy_kwh": 300.0}],
    "tanks": [],
    "conditions": [{"name": "Loaded departure", "items": ["Barge", "Packs"], "fills": {}},
                   {"name": "Loaded arrival", "items": ["Barge", "Packs"], "fills": {}}],
    "compartments": [
        {"name": "Batt", "box": {"x": [8.0, 12.0], "y": [0.0, 3.5], "z": [0.2, 1.0]}, "permeability": 0.6,
         "battery": True},
        {"name": "Store", "box": {"x": [2.0, 4.0]}, "permeability": 0.6},
    ],
    "damage_cases": [{"name": "Batt open", "compartments": ["Batt", "Store"]}],
}


@pytest.fixture(scope="module")
def design(cad, bodies):
    return Hull(bodies=[bodies["box"]])


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def stored(cad):
    return cad.call("storage.get", plugin="shipshape")["document"]


def test_weight_item_and_compartment_fields(cad, design):
    entry(cad, "loading-data", data=json.dumps({"items": [], "tanks": [], "conditions": []}), mode="replace")
    entry(cad, "loading-item", kind="weight", name="Packs", battery=True, chemistry="nmc", energy_kwh=40.0,
          mass_t=0.3, lcg_m=4.0, tcg_m=0.0, vcg_m=0.5)
    entry(cad, "loading-item", kind="weight", name="Engine", weight_group="machinery", chemistry="nmc", energy_kwh=40.0,
          mass_t=1.0, lcg_m=3.0, tcg_m=0.0, vcg_m=0.8)
    entry(cad, "loading-item", kind="compartment", name="Batt", box_x_from_m=8.0, box_x_to_m=12.0, battery=True)
    doc = stored(cad)
    assert doc["items"] == [
        {"name": "Packs", "group": "lightship", "weight_group": "battery", "chemistry": "nmc", "energy_kwh": 40.0,
         "mass": 0.3, "lcg": 4.0, "tcg": 0.0, "vcg": 0.5},
        {"name": "Engine", "group": "lightship", "weight_group": "machinery", "mass": 1.0, "lcg": 3.0, "tcg": 0.0,
         "vcg": 0.8},
    ]
    assert doc["compartments"] == [{"name": "Batt", "permeability": 0.95, "battery": True, "box": {"x": [8.0, 12.0]}}]
    Loading.from_json(doc)   # Python reads what the plugin writes


def test_damage_battery_space_agrees_with_python(cad, design):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "damage-stability", hull=HULL, forward="+X", condition="Loaded departure", case="Batt open",
                heel_max_deg=20, heel_step_deg=10)
    want = damage_stability(cad, design, Loading.from_json(DATA), Damage.from_json(DATA), "Loaded departure",
                            "Batt open", heels=range(0, 30, 10)).as_dict()
    (g,), (w,) = res["battery"], want["battery"]
    assert g["name"] == w["name"] == "Batt"
    assert g["below"] is w["below"] is True
    assert g["top_height"] == pytest.approx(w["top_height"], abs=1e-6)
    assert g["note"] == w["note"]


def test_arrival_note(cad, design):
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace")
    res = entry(cad, "loading-report", hull=HULL, forward="+X")
    by = {c["name"]: c for c in res["conditions"]}
    assert by["Loaded arrival"]["notes"] == [ARRIVAL_NOTE]
    assert "notes" not in by["Loaded departure"]
    packs = [ln for ln in by["Loaded arrival"]["lines"] if ln["name"] == "Packs"]
    assert packs[0]["battery"] is True
    # A fuel tank: not a battery craft, so no note.
    fuel = dict(DATA, tanks=[{"name": "Fuel P", "density": 0.85, "box": {"x": [1.0, 2.0], "z": [0.0, 1.0]}}])
    entry(cad, "loading-data", data=json.dumps(fuel), mode="replace")
    res = entry(cad, "loading-report", hull=HULL, forward="+X", condition="Loaded arrival")
    assert "notes" not in res["conditions"][0]
