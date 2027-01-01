"""Phase 6, step A2: the plugin entries `assembly-role` and `assembly-weights`, and the hull from
the assembly's roles in an entry with an empty hull selection, against `shipshape.assembly`."""

from __future__ import annotations

import pytest

from shipshape.assembly import make_envelope, read
from shipshape.cad import Cad
from shipshape.hydrostatics import upright
from shipshape.stability import equilibrium
from test_assembly import BATTERY_AT, BATTERY_CG, BATTERY_KG, PLATES, B, D, L, _plates, hand_lightship
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params=params)
    return r.get("result", r)


def stored(cad):
    return cad.call("storage.get", plugin="shipshape")["document"]


@pytest.fixture(scope="module")
def barge(cad):
    """The V-10 barge, with its roles set by the entry `assembly-role`."""
    env = cad.call("component.create", name="Hull form", activate=True)
    cad.box("Moulded hull", L, B, D, [0.0, -B / 2, 0.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=env["component"], bom_type="reference")
    cad.call("component.create", name="Hull structure", activate=True)
    cad.call("material.assign", bodies=_plates(cad), material="Steel")
    cad.call("component.activate.parent")
    el = cad.call("component.create", name="Electronics", activate=True)
    cad.box("Battery", 1000.0, 600.0, 500.0, [0.0, -300.0, 100.0])
    cad.call("component.activate.parent")
    cad.call("occurrence.move", occurrence=el["occurrence"], translate=[BATTERY_AT[0], 0.0, 0.0])
    cad.call("occurrence.copy", occurrence=el["occurrence"], translate=[BATTERY_AT[1] - BATTERY_AT[0], 0.0, 0.0])
    entry(cad, "assembly", action="role", component="Hull form", role="envelope")
    entry(cad, "assembly", action="role", component="Hull structure", role="weight")
    r = entry(cad, "assembly", action="role", component="Electronics", role="mass-item", mass_kg=BATTERY_KG,
              cg_mm=",".join(str(v) for v in BATTERY_CG))
    assert float(r["properties"]["shipshape.mass_kg"]) == BATTERY_KG
    return read(cad)


def test_role_entry_sets_the_property(cad, barge):
    md = cad.call("component.metadata", component="Electronics")["properties"]
    assert md["shipshape.role"] == "mass-item" and md["shipshape.cg_mm"] == "500.0,0.0,400.0"
    assert barge.warnings == []
    with pytest.raises(Exception, match="unknown role|must be one of"):
        entry(cad, "assembly", action="role", component="Hull structure", role="ballast")


def test_weights_agree_with_python(cad, barge):
    before = sorted(cad.measure())
    res = entry(cad, "assembly", action="weights", forward="+X", note=False)
    got = res["assembly"]
    want = {g.name: g for g in barge.groups()}
    assert [g["name"] for g in got["groups"]] == list(want)
    for g in got["groups"]:
        for k in ("mass", "lcg", "tcg", "vcg"):
            assert g[k] == pytest.approx(getattr(want[g["name"]], k), rel=1e-9, abs=1e-9), (g["name"], k)
    m, c = hand_lightship()
    assert got["total"]["mass"] == pytest.approx(m, rel=1e-3)
    assert res["hull"] == ["Moulded hull"]
    tot = barge.total()
    f = equilibrium(cad, barge.hull(), tot.mass, tot.lcg, tot.tcg, tot.vcg)
    for k in ("draft", "draft_ap", "draft_fp", "trim"):
        assert res["floating"][k] == pytest.approx(getattr(f, k), abs=2e-4), k
    assert res["saved"] is False and sorted(cad.measure()) == before


def test_weights_into_loading_data(cad, barge):
    entry(cad, "assembly", action="weights", forward="+X", note=False, afloat=False, save_items=True)
    doc = stored(cad)
    names = [i["name"] for i in doc["items"]]
    assert "Assembly: Hull structure" in names and "Assembly: Electronics" in names
    cond = next(c for c in doc["conditions"] if c["name"] == "Lightship (assembly)")
    assert cond["items"] == ["Assembly: Hull structure", "Assembly: Electronics"]


def test_empty_hull_selection_takes_the_envelope(cad, barge):
    res = entry(cad, "hydro-table", hull=[], forward="+X", first_mm=500.0, last_mm=1500.0, count=3, note=False)
    want = upright(cad, barge.hull(), [0.5, 1.0, 1.5])
    for got, w in zip(res["rows"], want):
        assert got["volume"] == pytest.approx(w.volume, rel=1e-9)


def test_envelope_from_plates():
    with Cad.headless() as cad:
        st = cad.call("component.create", name="Hull structure", activate=True)
        plates = _plates(cad)
        cad.call("material.assign", bodies=plates, material="Steel")
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=st["component"], properties={"shipshape.role": "weight"})
        before = sorted(cad.measure())
        res = entry(cad, "assembly", action="weights", envelope_from="Hull structure", forward="+X", note=False)
        assert sorted(cad.measure()) == before            # nothing is kept
        with cad.scratch():
            want = make_envelope(cad, plates)
        env = res["envelope"]
        assert env["volume"] == pytest.approx(want.volume, rel=1e-9) == pytest.approx(L * B * D * 1e-9, rel=1e-6)
        assert len(env["compartments"]) == len(want.compartments) == 2
        m = sum(s[0] * s[1] * s[2] * 1e-9 * 7.85 for s, _ in PLATES.values())
        assert res["floating"]["draft"] == pytest.approx(m / (1.025 * L * B * 1e-6), abs=1e-3)
        res = entry(cad, "assembly", action="weights", envelope_from="Hull structure", keep_envelope=True, afloat=False, note=False)
        assert res["kept_envelope"] and "Envelope" in cad.measure()
