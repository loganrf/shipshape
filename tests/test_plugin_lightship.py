"""The plugin's `lightship-estimate` against `shipshape.lightship` on the box barge."""

from __future__ import annotations

import json

import pytest

from shipshape.hydrostatics import Hull
from shipshape.lightship import PREFIX, Scantlings, estimate, lightship
from shipshape.loading import Loading
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

HULL = [{"type": "body", "name": "Barge"}]
DATA = {
    "items": [{"name": "Engines", "group": "lightship", "mass": 12.0, "lcg": 4.0, "tcg": 0.0, "vcg": 1.0},
              {"name": "Genset", "group": "lightship", "body": "Genset", "mass": 3.0},
              {"name": "Cargo", "group": "deadweight", "mass": 50.0, "lcg": 10.0, "tcg": 0.0, "vcg": 2.0}],
    "tanks": [{"name": "Hold", "density": 1.025, "box": {"x": [2.0, 4.0], "z": [0.0, 1.0]}}],
    "conditions": [{"name": "Departure", "items": ["Engines", "Cargo"], "fills": {"Hold": 40}}],
}
FORM = dict(material_density_t_m3=2.66, shell_mm=8.0, deck_mm=6.0, transom_mm=10.0, bulkhead_mm=5.0, bulkheads="5 15",
            inner_deck_mm=4.0, inner_decks="1.0", house=[{"type": "body", "name": "House"}], house_mm=4.0,
            framing_percent=50.0, margin_percent=10.0)
SCANTLINGS = Scantlings(density=2.66, shell_mm=8.0, deck_mm=6.0, transom_mm=10.0, bulkhead_mm=5.0, bulkheads=[5.0, 15.0],
                        inner_deck_mm=4.0, inner_decks=[1.0], house_bodies=["House"], house_mm=4.0, framing=0.5, margin=0.1)


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params=params)
    return r.get("result", r)


def stored(cad):
    return cad.call("storage.get", plugin="shipshape")["document"]


@pytest.fixture(scope="module")
def design(cad, bodies):
    cad.box("House", 4000.0, 4000.0, 2500.0, [6000.0, -2000.0, 3000.0])
    cad.box("Genset", 2000.0, 1000.0, 1000.0, [7000.0, 500.0, 200.0])
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace", note=False)
    return Hull(bodies=[bodies["box"]])


def test_estimate_agrees_with_python(cad, design):
    before = sorted(cad.measure())
    res = entry(cad, "lightship-estimate", hull=HULL, forward="+X", **FORM, kg_margin_mm=100.0, dwl_mm=1500.0,
                save_items=False, note=False)
    want = estimate(cad, design, SCANTLINGS)
    got = res["structure"]
    assert [g["name"] for g in got["groups"]] == [g.name for g in want.groups]
    for g, w in zip(got["groups"], want.groups):
        for k in ("mass", "lcg", "tcg", "vcg"):
            assert g[k] == pytest.approx(getattr(w, k), rel=1e-9, abs=1e-9), (w.name, k)
        if w.area is not None:
            assert g["area"] == pytest.approx(w.area, rel=1e-9) and g["thickness"] == w.thickness
    for k in ("plating", "mass", "lcg", "tcg", "vcg"):
        assert got[k] == pytest.approx(getattr(want, k), rel=1e-9, abs=1e-9), k
    # The lightship: the structure, the engines and the generator set body (typed mass, body centre).
    ls = lightship(cad, design, want, Loading.from_json(DATA), kg_margin=0.1, dwl=1.5)
    out = res["lightship"]
    assert [l["name"] for l in out["lines"]][-2:] == ["Engines", "Genset"]
    for k in ("structure", "other", "mass", "lcg", "tcg", "vcg", "kg"):
        assert out[k] == pytest.approx(getattr(ls, k), rel=1e-9, abs=1e-9), k
    assert out["other"] == pytest.approx(15.0) and out["kg"] == pytest.approx(out["vcg"] + 0.1)
    for k in ("draft", "draft_ap", "draft_fp", "trim", "gmt"):
        assert out["floating"][k] == pytest.approx(ls.floating[k], abs=2e-4), k
    assert out["floating"]["heel"] == pytest.approx(ls.floating["heel"], abs=0.01)
    assert out["floating"]["heel"] < 0, "the generator set is to port: the heel is to port"
    for k in ("displacement", "kmt", "deadweight"):
        assert out["dwl"][k] == pytest.approx(ls.dwl[k], rel=1e-9), k
    # Nothing is saved, and the design is as before.
    assert res["saved"] is False and not any(i["name"].startswith(PREFIX) for i in stored(cad)["items"])
    assert sorted(cad.measure()) == before


def test_estimate_goes_in_the_loading_data(cad, design):
    res = entry(cad, "lightship-estimate", hull=HULL, forward="+X", afloat=False, note=True, draw_table=True)
    doc = stored(cad)
    names = [i["name"] for i in doc["items"]]
    groups = [PREFIX + g["name"] for g in res["structure"]["groups"]]
    assert names == ["Engines", "Genset", "Cargo"] + groups
    cond = doc["conditions"][-1]
    assert cond == {"name": "Lightship (estimate)", "items": ["Engines", "Genset"] + groups, "fills": {}}
    # The structure is on board in each condition.
    assert doc["conditions"][0] == {"name": "Departure", "items": ["Engines", "Cargo"] + groups, "fills": {"Hold": 40}}
    assert doc["tanks"] == DATA["tanks"]
    # The condition gives the lightship of the estimate.
    rep = entry(cad, "loading-report", hull=HULL, forward="+X", condition="Lightship (estimate)", note=False)
    assert rep["conditions"][0]["displacement"] == pytest.approx(res["lightship"]["mass"], rel=1e-6)
    assert rep["conditions"][0]["kg"] == pytest.approx(res["lightship"]["vcg"], abs=1e-5)
    # The note and the drawing.
    note = next(n for n in cad.call("note.list")["notes"] if n["text"].startswith("Shipshape: lightship estimate"))
    assert "shell plating" in note["text"] and "Lightship (estimate)" in note["text"] and "-0.000" not in note["text"]
    assert res["drawing"]["name"] == "Shipshape lightship" and res["lightship"]["floating"] is None

    # A second run with other plating replaces the items: no item is there two times.
    again = entry(cad, "lightship-estimate", hull=HULL, forward="+X", shell_mm=10.0, framing_percent=0.0, margin_percent=0.0,
                  afloat=False, note=False)
    doc = stored(cad)
    names = [i["name"] for i in doc["items"]]
    assert names == ["Engines", "Genset", "Cargo"] + [PREFIX + n for n in ("shell plating", "deck plating", "transom plating")]
    assert [c["name"] for c in doc["conditions"]] == ["Departure", "Lightship (estimate)"]
    assert doc["conditions"][0]["items"] == ["Engines", "Cargo"] + names[3:]
    assert again["structure"]["mass"] == pytest.approx((258.0 * 0.010 + 120.0 * 0.006 + 18.0 * 0.010) * 7.85)


def test_bad_inputs(cad, design):
    with pytest.raises(Exception, match="bulkhead at 25.000 m is not inside the hull"):
        entry(cad, "lightship-estimate", hull=HULL, forward="+X", bulkheads="25")
    with pytest.raises(Exception, match="inner deck at 9.000 m is not inside the hull"):
        entry(cad, "lightship-estimate", hull=HULL, forward="+X", inner_decks="9")
    with pytest.raises(Exception, match="`x` is not a number"):
        entry(cad, "lightship-estimate", hull=HULL, forward="+X", bulkheads="3 x")
    with pytest.raises(Exception, match="0 % to 300 %|at most 300"):
        entry(cad, "lightship-estimate", hull=HULL, forward="+X", framing_percent=400.0)
