"""The analysis extents (v0.5.2, docs/extents.md): by default the origin of the ship frame comes
from the model's extents (AP at the aft end, the baseline at the keel, the centreplane in the
middle of the beam); Drawing units can save other extents and shows them as a construction box;
drafts and the lines plan take lengths as a percent of the box."""

from __future__ import annotations

import pytest

from shipshape.cad import Cad
from test_plugin import PKG

pytestmark = pytest.mark.cad

HULL = [{"type": "body", "name": "Barge"}]


def _run(cad: Cad, entry: str, **params) -> dict:
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry, params=params)
    return r.get("result", r)


@pytest.fixture()
def centred(workdir):
    """A 20 m x 6 m x 3 m barge with its centre at the model origin."""
    with Cad.headless(allow_paths=[workdir, PKG]) as cad:
        cad.box("Barge", 20000.0, 6000.0, 3000.0, [-10000.0, -3000.0, -1500.0])
        # conftest saves extents at the model origin: go back to the model's extents (the default).
        _run(cad, "drawing-units", design_units="keep", extents="model", hull=HULL, forward="+X", show_box=False)
        yield cad


def test_default_origin_is_the_model_extents(centred):
    res = _run(centred, "hydro-table", hull=HULL, forward="+X", first_mm=1000, count=1, note=False)
    row = res["rows"][0]
    assert res["frame"]["origin"] == pytest.approx([-10000.0, 0.0, -1500.0])
    assert row["volume"] == pytest.approx(120.0)
    assert row["lcb"] == pytest.approx(10.0)
    assert row["kb"] == pytest.approx(0.5)


def test_given_origin_still_works(centred):
    """Origin "given": the origin of the form."""
    res = _run(centred, "hydro-table", hull=HULL, forward="+X", first_mm=500, count=1, note=False, origin_from="given",
               origin_x_mm=-10000.0, origin_y_mm=0.0, origin_z_mm=-1000.0)
    assert res["rows"][0]["volume"] == pytest.approx(120.0)  # 0.5 m above a baseline 0.5 m above the keel


def test_percent_drafts_on_the_model(centred):
    res = _run(centred, "hydro-table", hull=HULL, forward="+X", draft_basis="percent", first_pct=25, last_pct=75,
               count=3, note=True)
    assert [r["draft"] for r in res["rows"]] == pytest.approx([0.75, 1.5, 2.25])
    assert [r["draft_pct"] for r in res["rows"]] == pytest.approx([25, 50, 75])
    text = [n["text"] for n in centred.call("note.list")["notes"] if n["text"].startswith("Shipshape: upright")][0]
    assert "Drafts in % of the analysis height (0.000 m to 3.000 m above the baseline): 25, 50, 75" in text


def test_saved_extents_and_box(centred):
    """Extents given in Drawing units: the analyses use them, and four construction sketches show
    the box. A second run replaces the sketches; `model` goes back to the model's extents."""
    res = _run(centred, "drawing-units", extents="given", hull=HULL, forward="+X", origin_x_mm=-8000.0,
               origin_y_mm=0.0, origin_z_mm=-1500.0, length_mm=16000.0, height_mm=2000.0)
    ext = res["extents"]
    assert ext["length"] == pytest.approx(16.0) and ext["height"] == pytest.approx(2.0)
    assert ext["half_breadth"] == pytest.approx(3.0)
    assert sorted(ext["sketches"]) == ["SS_Extents_Bottom", "SS_Extents_Side_port", "SS_Extents_Side_stbd", "SS_Extents_Top"]
    tl = centred.call("document.inspect", bodies=False, timeline="summary")["timeline"]
    assert sorted(f["name"] for f in tl if f["name"].startswith("SS_Extents_")) == sorted(ext["sketches"])
    assert len(centred.call("document.inspect", bodies=True)["bodies"]) == 1
    # 50 % of the saved height (2 m) is 1 m; LCB from the saved AP, 2 m forward of the aft end.
    row = _run(centred, "hydro-table", hull=HULL, forward="+X", draft_basis="percent", first_pct=50, count=1,
               note=False)["rows"][0]
    assert row["draft"] == pytest.approx(1.0)
    assert row["lcb"] == pytest.approx(8.0)
    # Origin "model" in an analysis ignores the saved extents.
    row = _run(centred, "hydro-table", hull=HULL, forward="+X", origin_from="model", first_mm=1000, count=1,
               note=False)["rows"][0]
    assert row["lcb"] == pytest.approx(10.0)
    _run(centred, "drawing-units", extents="model", hull=HULL, forward="+X")
    tl = centred.call("document.inspect", bodies=False, timeline="summary")["timeline"]
    assert len([f for f in tl if f["name"].startswith("SS_Extents_")]) == 4
    row = _run(centred, "hydro-table", hull=HULL, forward="+X", first_mm=1000, count=1, note=False)["rows"][0]
    assert row["lcb"] == pytest.approx(10.0)
    _run(centred, "drawing-units", extents="model", hull=HULL, forward="+X", show_box=False)
    tl = centred.call("document.inspect", bodies=False, timeline="summary")["timeline"]
    assert not [f for f in tl if f["name"].startswith("SS_Extents_")]


def test_lines_plan_spans_the_model(centred):
    """The stations go from the aft end to the bow end and the waterlines from the keel, also
    when the model is not at the origin. In percent: spacings of the box."""
    res = _run(centred, "export-lines", hull=HULL, forward="+X", stations=5, write_files=False, note=False)
    assert res["offsets"]["stations"] == pytest.approx([0.0, 5.0, 10.0, 15.0, 20.0])
    res = _run(centred, "export-lines", hull=HULL, forward="+X", stations=5, write_files=False, note=False,
               size_basis="percent", waterline_spacing_pct=25, buttock_spacing_pct=50, lpp_pct=50)
    assert res["offsets"]["stations"] == pytest.approx([0.0, 2.5, 5.0, 7.5, 10.0])
    assert res["offsets"]["waterlines"] == pytest.approx([0.75, 1.5, 2.25])
    assert res["offsets"]["buttocks"] == pytest.approx([1.5])


def test_bonjean_top_in_percent(centred):
    res = _run(centred, "bonjean", hull=HULL, forward="+X", stations=3, count=2, size_basis="percent", top_pct=50,
               draw=False, note=False)
    assert res["drafts"] == pytest.approx([0.75, 1.5])
