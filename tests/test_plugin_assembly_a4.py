"""Phase 6, step A4 in the plugin: the lightship inertia (AS-07), the windage from the assembly
(AS-10) and the appendages in `resistance`, against Python."""

from __future__ import annotations

import json

import pytest

from shipshape.assembly import read
from shipshape.cli import main
from shipshape.loading import Loading
from shipshape.stability import condition_stability
from test_assembly_a4 import RUDDER, _box, ship  # noqa: F401 (fixture)
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def test_inertia_agrees_with_python(cad, ship):
    asm, _ = ship
    res = entry(cad, "assembly", action="weights", forward="+X")
    got, want = res["assembly"]["inertia"], asm.inertia()
    assert got["mass"] == pytest.approx(want.mass, rel=1e-9)
    for i in range(3):
        for j in range(3):
            assert got["inertia"][i][j] == pytest.approx(want.inertia[i][j], rel=1e-9, abs=1e-9), (i, j)
    for k in ("kxx", "kyy", "kzz"):
        assert got[k] == pytest.approx(getattr(want, k), rel=1e-9)
    assert got["point_masses"] == want.point_masses == []
    assert got["roll_period"] == pytest.approx(want.roll_period(res["floating"]["gmt"]), rel=1e-9)
    # The note in the design shows them (the app does not show the returned JSON).
    entry(cad, "assembly", action="weights", forward="+X", note=True)
    text = next(n["text"] for n in cad.call("note.list")["notes"] if "Radii of gyration" in n["text"])
    assert f"kxx {want.kxx:.3f}" in text and "roll period" in text


def test_weather_windage_from_assembly(cad, ship):
    asm, _ = ship
    items = [{"name": f"Assembly: {g.name}", "group": "lightship", "mass": g.mass, "lcg": g.lcg, "tcg": g.tcg,
              "vcg": g.vcg} for g in asm.groups()]
    data = {"items": items, "tanks": [], "conditions": [{"name": "Arrival", "items": [i["name"] for i in items]}],
            "weather": {"windage_from_assembly": True, "deck_edge": False}}
    entry(cad, "loading-data", data=json.dumps(data), mode="replace")
    doc = cad.call("storage.get", plugin="shipshape")["document"]
    assert doc["weather"]["windage_from_assembly"] is True
    res = entry(cad, "stab-gz", hull=[], condition="Arrival", criteria="is2008-general", forward="+X",
                heel_max_deg=60, heel_step_deg=5)
    cs = condition_stability(cad, asm.hull(), Loading.from_json(data), "Arrival", "is2008-general", list(range(0, 65, 5)))
    got, want = res["assessment"], cs.assessment.as_dict()
    assert len(got["weather"]) == len(want["weather"]) == 2
    for g, w in zip(got["weather"], want["weather"]):
        for k in ("lw1", "lw2", "z", "theta0", "theta1", "theta_e", "theta2", "area_a", "area_b"):
            assert g[k] == pytest.approx(w[k], rel=1e-5, abs=1e-6), (w["direction"], k)
    assert [(c["id"], c["passed"]) for c in got["checks"]] == [(c["id"], c["passed"]) for c in want["checks"]]
    # The settings entry keeps the switch.
    entry(cad, "weather-inputs", windage_from_assembly=True, deck_edge=False)
    assert cad.call("storage.get", plugin="shipshape")["document"]["weather"]["windage_from_assembly"] is True


def test_resistance_appendages_from_roles(workdir):
    from conftest import WIGLEY
    from shipshape.cad import Cad

    design = workdir / "a4-wigley-plugin.sc"
    with Cad.headless(allow_paths=[workdir, PKG]) as cad:
        env = cad.call("component.create", name="Hull form", activate=True)
        (hull,) = cad.insert_step(WIGLEY.write_step(workdir / "a4-wigley-plugin.step"))
        cad.call("component.activate.parent")
        for c in cad.call("component.list", compact=True, bodies=True)["components"]:
            if hull in (c.get("bodies") or []) or c["id"] == env["component"]:
                cad.call("component.metadata.set", component=c["id"], properties={"shipshape.role": "envelope"})
        rud = cad.call("component.create", name="Rudder", activate=True)
        _box(cad, "Rudder blade", RUDDER)
        cad.call("material.assign", bodies=["Rudder blade"], material="Steel")
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=rud["component"], properties={"shipshape.role": "appendage"})
        cad.save(design)
        got = entry(cad, "resistance", hull=[], forward="+X", draft_mm=1875.0, speed_first_kn=4.0, speed_last_kn=6.0,
                    speed_count=2)
        assert read(cad).with_role("appendage") == ["Rudder blade"]
    out = workdir / "a4-res.json"
    assert main(["resistance", str(design), "--draft", "1.875", "--speeds", "4,6", "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    assert got["used"]["sapp"] == pytest.approx(want["measured"]["particulars"]["sapp"], rel=1e-9)
    assert [r["rt"] for r in got["rows"]] == pytest.approx([r["rt"] for r in want["rows"]], rel=1e-4)
