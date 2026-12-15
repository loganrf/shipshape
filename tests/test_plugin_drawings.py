"""Phase 4: the plugin's drawings. `tank-table` against `shipshape.loading.calibration` and the
closed form of a box tank, and the sheets of `lines-drawing` and `arrangement-drawing`."""

from __future__ import annotations

import json
import math

import pytest

from shipshape.hydrostatics import Hull
from shipshape.loading import Tank, calibration
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

HULL = [{"type": "body", "name": "Barge"}]
BODY_TANK = dict(L=4000.0, B=2000.0, H=1500.0, corner=[2000.0, -1000.0, 200.0])
DATA = {
    "items": [{"name": "Lightship", "group": "lightship", "mass": 150.0, "lcg": 10.0, "tcg": 0.0, "vcg": 1.8},
              {"name": "Genset", "group": "lightship", "mass": 3.0, "lcg": 6.0, "tcg": 1.5, "vcg": 1.2}],
    "tanks": [{"name": "A", "density": 0.85, "body": "TankA"},
              {"name": "Hold", "density": 1.025, "box": {"x": [12.0, 14.0], "z": [0.0, 1.0]}},
              {"name": "Wing", "density": 1.0, "box": {"x": [8.0, 10.0], "y": [1.0, 3.0], "z": [0.5, 1.5]}},
              {"name": "Peak", "density": 1.025, "box": {"x": [17.0, 20.0], "z": [0.0, 2.0]}}],
    "conditions": [],
}


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params=params)
    return r.get("result", r)


@pytest.fixture(scope="module")
def design(cad, bodies):
    cad.box("TankA", BODY_TANK["L"], BODY_TANK["B"], BODY_TANK["H"], BODY_TANK["corner"])
    entry(cad, "loading-data", data=json.dumps(DATA), mode="replace", note=False)
    return Hull(bodies=[bodies["box"]])


def sheets_of(cad, drawing: str) -> list[dict]:
    return cad.call("drawing.inspect", drawing=drawing)["sheets"]


def test_tank_table_agrees_with_python(cad, design):
    before = sorted(cad.measure())
    res = entry(cad, "tank-table", hull=HULL, forward="+X", steps=4, note=False, draw_table=False)
    assert [t["name"] for t in res["tanks"]] == ["A", "Hold", "Wing", "Peak"] and res["drawing"] is None
    for spec, got in zip(DATA["tanks"], res["tanks"]):
        tank = Tank(spec["name"], density=spec["density"], body=spec.get("body"), box=spec.get("box"))
        want = calibration(cad, design, tank, n=4)
        assert len(got["rows"]) == len(want) == 5
        assert got["capacity"] == pytest.approx(want[-1].volume, rel=1e-9)
        for g, w in zip(got["rows"], want):
            for k, v in w.as_dict().items():
                if k == "name":
                    continue
                if math.isnan(v):
                    # An empty tank has no centre: JSON has no NaN, so the plugin gives null.
                    assert g[k] is None, (spec["name"], k, w.sounding)
                else:
                    assert g[k] == pytest.approx(v, rel=1e-6, abs=1e-6), (spec["name"], k, w.sounding)
    # The closed form. Hold: 2 m long over the full 6 m beam, 1 m deep, seawater.
    hold = res["tanks"][1]["rows"]
    assert [r["volume"] for r in hold] == pytest.approx([0.0, 3.0, 6.0, 9.0, 12.0], abs=1e-6)
    assert hold[2]["mass"] == pytest.approx(1.025 * 6.0) and hold[2]["vcg"] == pytest.approx(0.25)
    assert hold[2]["fsm"] == pytest.approx(1.025 * 2 * 6.0 ** 3 / 12)
    # Wing: 2 m x 2 m x 1 m, off the centreline, from 0.5 m above the baseline.
    wing = res["tanks"][2]["rows"]
    assert wing[4]["volume"] == pytest.approx(4.0) and wing[2]["tcg"] == pytest.approx(2.0)
    assert wing[2]["vcg"] == pytest.approx(0.75) and wing[2]["fsm"] == pytest.approx(2 * 2.0 ** 3 / 12)
    assert wing[2]["fill_height"] == pytest.approx(1.0) and wing[2]["ullage"] == pytest.approx(0.5)
    assert sorted(cad.measure()) == before, "the tank table left bodies in the design"


def test_tank_table_note_and_drawing(cad, design):
    res = entry(cad, "tank-table", hull=HULL, forward="+X", steps=10, note=True, draw_table=True)
    note = next(n for n in cad.call("note.list")["notes"] if n["text"].startswith("Shipshape: tank calibration tables"))
    for name in ("A", "Hold", "Wing", "Peak"):
        assert f"Tank {name}" in note["text"]
    # A note holds 4000 characters: 4 tables of 11 rows do not fit, so the note thins the rows.
    assert len(note["text"]) <= 4000 and "one row of each 2" in note["text"]
    assert note["text"].count("\n") == 2 + 4 * (2 + 6) - 1
    dr = res["drawing"]
    assert dr["name"] == "Shipshape tanks"
    sheets = sheets_of(cad, dr["drawing"])
    # The tables fill two columns on an A3 sheet: four tanks of 11 rows go on one sheet.
    assert [s["id"] for s in sheets] == dr["sheets"] and len(sheets) == 1
    one = entry(cad, "tank-table", hull=HULL, forward="+X", tank="Wing", steps=5, note=False, draw_table=True)
    assert [t["name"] for t in one["tanks"]] == ["Wing"] and len(one["drawing"]["sheets"]) == 1
    # A second run replaces the drawing: one drawing with this name.
    names = [d["name"] for d in cad.call("drawing.list")["drawings"]]
    assert names.count("Shipshape tanks") == 1


def test_tank_table_bad_inputs(cad, design):
    with pytest.raises(Exception, match="no tank `Nope`"):
        entry(cad, "tank-table", hull=HULL, forward="+X", tank="Nope")
    # The plugin's message, or SolidCraft's (it checks the schema first when a field has a
    # visibility rule).
    with pytest.raises(Exception, match="1 to 50 steps|at least 1"):
        entry(cad, "tank-table", hull=HULL, forward="+X", steps=0)


def test_lines_drawing(cad, design):
    res = entry(cad, "lines-drawing", hull=HULL, forward="+X", stations=11, dwl_mm=1500.0)
    assert res["name"] == "Shipshape lines" and res["curves"]["stations"] == 11
    sheets = sheets_of(cad, res["drawing"])
    assert [s["id"] for s in sheets] == res["sheets"] and len(sheets) == 2
    # A 20 m barge at 1:40 is 500 mm long: it fills an A2 sheet.
    assert res["paper"] == "a2" and res["scale"] == "1:40" and sheets[0]["size_mm"] == [594.0, 420.0]
    small = entry(cad, "lines-drawing", hull=HULL, forward="+X", stations=5, dwl_mm=1500.0, paper="a3", offsets_table=False)
    assert small["paper"] == "a3" and small["scale"] == "1:75" and len(small["sheets"]) == 1
    names = [d["name"] for d in cad.call("drawing.list")["drawings"]]
    assert names.count("Shipshape lines") == 1
    assert sorted(cad.measure()) == ["Barge", "TankA", "Wigley"]


def test_arrangement_drawing(cad, design):
    res = entry(cad, "arrangement-drawing", hull=HULL, forward="+X", sections="5 13", draft_mm=1500.0)
    assert res["name"] == "Shipshape arrangement" and res["sections"] == [5.0, 13.0]
    # Profile, plan and one view for each section.
    assert len(res["views"]) == 4
    # The names of 4 tanks and 2 weight items. A design with no roles has no sub-assemblies.
    assert res["names"] == 6 and res["sub_assemblies"] == []
    (sheet,) = sheets_of(cad, res["drawing"])
    assert sheet["id"] == res["sheet"]
    plain = entry(cad, "arrangement-drawing", hull=HULL, forward="+X", sections="none", labels=False, draft_mm=1500.0)
    assert len(plain["views"]) == 2 and plain["names"] == 0
    with pytest.raises(Exception, match="section"):
        entry(cad, "arrangement-drawing", hull=HULL, forward="+X", sections="99", draft_mm=1500.0)
    assert sorted(cad.measure()) == ["Barge", "TankA", "Wigley"]


def test_long_note_does_not_fail_the_run(cad, design):
    """A note holds 4000 characters. A longer result is cut at a line, and the note says so."""
    res = entry(cad, "hydro-table", hull=HULL, forward="+X", first_mm=100.0, last_mm=2900.0, count=57, note=True)
    assert len(res["rows"]) == 57
    note = next(n for n in cad.call("note.list")["notes"] if n["text"].startswith("Shipshape: upright hydrostatics"))
    assert len(note["text"]) <= 4000
    assert "more lines are not shown" in note["text"].splitlines()[-1]


def test_drawing_units(cad, design):
    """`drawing-units` keeps the units in the design; the drawings use them; SI is the default."""
    res = entry(cad, "drawing-units", length="ft", mass="LT", small_length="in")
    assert res["drawing_units"] == {"length": "ft", "mass": "LT", "small_length": "in", "power": "auto"}
    assert res["examples"]["immersion"] == "LT/in" and res["examples"]["mct"] == "LT·ft/in"
    # Loading data that replaces the old data keeps the units.
    shown = entry(cad, "loading-data", data=json.dumps(DATA), mode="replace", note=False)
    assert shown["loading"]["drawing_units"]["length"] == "ft"
    tanks = entry(cad, "tank-table", hull=HULL, forward="+X", steps=4, note=False, draw_table=True)
    # The results in the reply stay in SI: only the sheet changes.
    assert tanks["tanks"][0]["rows"][-1]["volume"] == pytest.approx(BODY_TANK["L"] * BODY_TANK["B"] * BODY_TANK["H"] * 1e-9)
    # The sheet texts are outlines in an export, so the test cannot read them: the sheets in
    # imperial units were checked by eye (PR 23).
    assert len(tanks["drawing"]["sheets"]) == 1
    with pytest.raises(Exception, match="use one of|must be one of"):
        entry(cad, "drawing-units", length="furlong")
    # Small craft: cm, kg, and N and W.
    small = entry(cad, "drawing-units", length="cm", mass="kg", small_length="mm", power="W", design_units="keep")
    assert small["drawing_units"] == {"length": "cm", "mass": "kg", "small_length": "mm", "power": "W"}
    assert small["examples"] == {"length": "cm", "mass": "kg", "small_length": "mm", "area": "cm²", "volume": "cm³",
                                 "immersion": "kg/cm", "mct": "kg·cm/cm", "moment": "kg·cm"}
    hydro = entry(cad, "hydro-table", hull=HULL, forward="+X", first_mm=500.0, last_mm=1500.0, count=3, note=False,
                  draw_table=True)
    assert hydro["drawing"]["name"]
    back = entry(cad, "drawing-units", length="m", mass="t", small_length="mm", power="auto", design_units="mm")
    assert back["drawing_units"] == {"length": "m", "mass": "t", "small_length": "mm", "power": "auto"}


def _text_boxes(cad, sheet) -> list[tuple[str, list[float]]]:
    """The texts of the symbols on a sheet and their boxes on paper (mm), from the glyphs that
    drawing.scene gives: from the base line to the cap height (about 1400 font units)."""
    out = []
    for g in cad.call("drawing.scene", sheet=sheet)["scene"]["groups"]:
        if g["kind"] != "placed_symbol":
            continue
        for it in g["items"]:
            if it["kind"] == "text" and it["glyphs"]:
                (x, y), last = it["origin"], it["glyphs"][-1]
                out.append((it["text"], [x, y, x + last["x"] + last["advance"], y + 1400 * it["scale"]]))
    return out


def test_arrangement_names_do_not_overlap(cad, design):
    # Five weight items at the same centre: their names must not go on top of each other.
    many = dict(DATA, items=DATA["items"] + [
        {"name": f"Item {i}", "group": "lightship", "mass": 1.0, "lcg": 10.0, "tcg": 0.0, "vcg": 1.0}
        for i in range(5)])
    entry(cad, "loading-data", data=json.dumps(many), mode="replace", note=False)
    try:
        res = entry(cad, "arrangement-drawing", hull=HULL, forward="+X", sections="none", draft_mm=1500.0)
    finally:
        entry(cad, "loading-data", data=json.dumps(DATA), mode="replace", note=False)
    names = {it["name"] for it in many["items"]} | {t["name"] for t in many["tanks"]}
    boxes = [(s, b) for s, b in _text_boxes(cad, res["sheet"]) if s in names]
    assert len(boxes) == 2 * len(names)
    for i, (s, a) in enumerate(boxes):
        for t, b in boxes[i + 1:]:
            apart = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
            assert apart, f"{s!r} overlaps {t!r}"


def test_title_block_has_no_part_template_text(cad, design):
    res = entry(cad, "arrangement-drawing", hull=HULL, forward="+X", sections="none", draft_mm=1500.0)
    (sheet,) = sheets_of(cad, res["drawing"])
    cells = {c["name"]: c["text"] for c in sheet["title_block_cells"]}
    assert cells["document_type"] == "General arrangement"
    assert cells["material"] == cells["mass"] == cells["general_tolerances"] == ""
    lines = entry(cad, "lines-drawing", hull=HULL, forward="+X")
    for sh in sheets_of(cad, lines["drawing"]):
        cells = {c["name"]: c["text"] for c in sh["title_block_cells"]}
        assert cells["document_type"] == "Lines plan" and cells["mass"] == ""
