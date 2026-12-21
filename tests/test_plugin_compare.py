"""Phase 6, step A3: the plugin entries `baseline` and `baseline-compare` against
`shipshape.compare`, and V-11 in the plugin."""

from __future__ import annotations

import json

import pytest

from shipshape.assembly import read
from shipshape.compare import Baseline, compare, save_baseline
from shipshape.hydrostatics import Hull
from test_assembly import BATTERY_AT, BATTERY_CG, BATTERY_KG, B, D, L, _plates
from test_compare import HEELS, _data, _same
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)
from test_plugin_export import home, package  # noqa: F401 (fixtures)

pytestmark = pytest.mark.cad

RECORD = ("displacement", "kg_fluid", "draft", "draft_ap", "draft_fp", "trim", "gmt", "gz_max", "heel_gz_max")


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def blobs(cad):
    return sorted(b["name"] for b in cad.call("storage.get", plugin="shipshape")["blobs"])


@pytest.fixture(scope="module")
def barge(cad):
    """The V-10 barge with its roles, and the loading data of an estimate equal to it."""
    env = cad.call("component.create", name="Hull form", activate=True)
    cad.box("Moulded hull", L, B, D, [0.0, -B / 2, 0.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=env["component"], bom_type="reference",
             properties={"shipshape.role": "envelope"})
    st = cad.call("component.create", name="Hull structure", activate=True)
    cad.call("material.assign", bodies=_plates(cad), material="Steel")
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=st["component"], properties={"shipshape.role": "weight"})
    el = cad.call("component.create", name="Electronics", activate=True)
    cad.box("Battery", 1000.0, 600.0, 500.0, [0.0, -300.0, 100.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=el["component"],
             properties={"shipshape.role": "mass-item", "shipshape.mass_kg": str(BATTERY_KG),
                         "shipshape.cg_mm": ",".join(str(v) for v in BATTERY_CG)})
    cad.call("occurrence.move", occurrence=el["occurrence"], translate=[BATTERY_AT[0], 0.0, 0.0])
    cad.call("occurrence.copy", occurrence=el["occurrence"], translate=[BATTERY_AT[1] - BATTERY_AT[0], 0.0, 0.0])
    return read(cad)


def put_loading(cad, data):
    entry(cad, "loading-data", data=json.dumps(data), mode="replace")


def assert_records(got, want, abs_=2e-4):
    assert got["name"] == want["name"]
    for k in RECORD:
        assert got[k] == pytest.approx(want[k], abs=abs_), k
    assert [(c["id"], c["passed"]) for c in got["criteria"]] == [(c["id"], c["passed"]) for c in want["criteria"]]
    for g, w in zip(got["criteria"], want["criteria"]):
        assert g["value"] == pytest.approx(w["value"], abs=2e-3), g["id"]


def test_save_agrees_with_python(cad, barge):
    data = _data(_same(barge))
    put_loading(cad, data)
    res = entry(cad, "baseline", name="Concept", hull=[{"type": "body", "name": "Moulded hull"}], forward="+X",
                heel_max_deg=60, heel_step_deg=10)
    got = res["baseline"]
    assert res["baselines"] == ["Concept"] and "baselines/Concept.json" in blobs(cad)
    want = save_baseline(cad, Hull(bodies=["Moulded hull"]), data, "Concept", heels=HEELS).as_dict()
    assert got["heels"] == want["heels"] and got["criteria"] == want["criteria"] == "is2008-2.2"
    assert got["hull"]["volume"] == pytest.approx(want["hull"]["volume"], rel=1e-9)
    assert got["hull"]["area"] == pytest.approx(want["hull"]["area"], rel=1e-9)
    assert [g["name"] for g in got["groups"]] == [g["name"] for g in want["groups"]]
    for g, w in zip(got["groups"], want["groups"]):
        for k in ("mass", "lcg", "tcg", "vcg"):
            assert g[k] == pytest.approx(w[k], rel=1e-9, abs=1e-9)
        assert g["items"] == w["items"]
    for g, w in zip(got["conditions"], want["conditions"]):
        assert_records(g, w)
    # The plugin's baseline is a Python baseline.
    Baseline.from_dict(got)


def test_v11_in_the_plugin(cad, barge):
    put_loading(cad, _data(_same(barge)))
    entry(cad, "baseline", name="Concept", hull=[{"type": "body", "name": "Moulded hull"}], forward="+X",
          heel_max_deg=60, heel_step_deg=10)
    before = sorted(cad.measure())
    res = entry(cad, "baseline", action="compare", forward="+X")
    c = res["compare"]
    assert c["flags"] == 0 and c["hull_changed"] is False
    assert abs(c["lightship"]["change"]) < 1e-9
    for row in c["conditions"][0]["rows"]:
        assert abs(row["change"]) < 1e-6, row
    assert "no reference" in " ".join(c["notes"])
    assert sorted(cad.measure()) == before


def test_compare_agrees_with_python(cad, barge):
    """A light, low estimate and an outfit group that is not modelled: the same flags and values."""
    groups = [(n, m * 0.7, (c[0], c[1], c[2] - 0.5)) for n, m, c in _same(barge)]
    outfit = {"name": "Outfit", "group": "lightship", "mass": 2.0, "lcg": 10.0, "tcg": 0.0, "vcg": 2.5}
    data = _data(groups, [outfit])
    put_loading(cad, data)
    entry(cad, "baseline", name="Light", hull=[{"type": "body", "name": "Moulded hull"}], forward="+X",
          heel_max_deg=60, heel_step_deg=10)
    got = entry(cad, "baseline", action="compare", baseline="Light", forward="+X", draft_mm=10.0)["compare"]
    base = save_baseline(cad, Hull(bodies=["Moulded hull"]), data, "Light", heels=HEELS)
    want = compare(cad, base, barge, barge.hull(), {"draft_m": 0.01}).as_dict()
    assert got["flags"] == want["flags"] > 0
    assert got["lightship"]["not_modelled"] == want["lightship"]["not_modelled"] == ["Outfit"]
    for g, w in zip(got["groups"], want["groups"]):
        assert (g["name"], g["status"], g["flag"]) == (w["name"], w["status"], w["flag"])
        assert g["change"] == pytest.approx(w["change"], abs=1e-9)
    for g, w in zip(got["conditions"][0]["rows"], want["conditions"][0]["rows"]):
        assert (g["quantity"], g["flag"]) == (w["quantity"], w["flag"])
        assert g["assembly"] == pytest.approx(w["assembly"], abs=2e-4), g["quantity"]
    assert [r["flag"] for r in got["criteria"]] == [r["flag"] for r in want["criteria"]]
    assert got["limits"]["draft_m"] == pytest.approx(0.01)
    assert not any("no reference" in n for n in got["notes"])


def test_import_list_remove(cad, barge):
    """Does not use what other tests of this module put in the design: with pytest-xdist a worker
    can run this test first, or without the test that saves "Concept"."""
    data = _data(_same(barge))
    put_loading(cad, data)                                    # the compare is against this loading
    before = entry(cad, "baseline", action="list")["baselines"]
    base = save_baseline(cad, Hull(bodies=["Moulded hull"]), data, "From Python", heels=HEELS).as_dict()
    res = entry(cad, "baseline", name="Python run", action="import", data=json.dumps(base))
    assert res["baseline"]["name"] == "Python run" and "Python run" in res["baselines"]
    res = entry(cad, "baseline", action="compare", baseline="Python run", forward="+X")
    assert res["compare"]["flags"] == 0
    entry(cad, "baseline", name="Python run 2", action="import", data=json.dumps(base))
    with pytest.raises(Exception, match="give the baseline name"):
        entry(cad, "baseline", action="compare", forward="+X")          # more than one baseline
    for name in ("Python run", "Python run 2"):
        assert entry(cad, "baseline", name=name, action="remove")["done"] == "removed"
    assert entry(cad, "baseline", action="list")["baselines"] == before
    with pytest.raises(Exception, match="a baseline needs"):
        entry(cad, "baseline", name="Bad", action="import", data=json.dumps({"name": "x"}))
    with pytest.raises(Exception, match="baseline name"):
        entry(cad, "baseline", name="a/b")


def test_envelope_from_plates_and_crew_only(cad, barge):
    """The compare with an envelope made from the plates: the same outside, so no hull change."""
    put_loading(cad, _data(_same(barge)))
    entry(cad, "baseline", name="Concept", hull=[{"type": "body", "name": "Moulded hull"}], forward="+X",
          heel_max_deg=60, heel_step_deg=10)
    before = sorted(cad.measure())
    c = entry(cad, "baseline", action="compare", baseline="Concept", envelope_from="Hull structure", forward="+X")["compare"]
    assert c["hull_changed"] is False and c["flags"] == 0
    assert sorted(cad.measure()) == before


def test_export_and_report_files(home, package, tmp_path):
    """Export writes the baseline JSON, and the compare writes its report, in the export folder."""
    from shipshape.cad import Cad
    from test_plugin_export import install  # noqa: PLC0415

    out = tmp_path / "out"
    out.mkdir()
    design = PKG / "tests" / "compare-barge.sc"
    with Cad.headless(design=str(design), allow_paths=[package.parent, out, home, PKG, tmp_path]) as cad:
        plug = install(cad, package, out)
        res = plug.run("baseline", name="Concept", action="export")
        assert res["file"] == "baseline-Concept.json"
        Baseline.from_dict(json.loads((out / "baseline-Concept.json").read_text()))
        res = plug.run("baseline", action="compare", baseline="Concept", forward="+X", write_report=True)
        assert res["files"] == ["compare-Concept.md", "compare-Concept.json"]
        text = (out / "compare-Concept.md").read_text()
        assert text.startswith('# Compare with baseline "Concept"') and "| Hull structure | modelled |" in text
        assert json.loads((out / "compare-Concept.json").read_text())["flags"] == 0


def test_python_baseline_with_a_user_set(cad, barge, tmp_path):
    """v0.9.0: a Python baseline with a criteria file keeps the set itself; the plugin imports it
    and compares with that set, as Python."""
    rules = {"name": "Barge set (test)", "criteria": [
        {"id": "A30", "text": "Area 0° to 30°", "kind": "area", "from": 0, "to": 30, "min": 0.05, "unit": "m·rad"},
        {"id": "GZ20", "kind": "gz_at", "at": 20, "min": 0.2, "unit": "m"},
        {"id": "GM", "text": "Initial GM0", "kind": "gm0", "min": 0.5, "unit": "m"}]}
    path = tmp_path / "barge-set.json"
    path.write_text(json.dumps(rules))
    data = _data(_same(barge))
    put_loading(cad, data)
    base = save_baseline(cad, Hull(bodies=["Moulded hull"]), data, "User set", criteria=str(path), heels=HEELS)
    assert base.criteria == rules
    entry(cad, "baseline", name="User set", action="import", data=json.dumps(base.as_dict()))
    try:
        got = entry(cad, "baseline", action="compare", baseline="User set", forward="+X")["compare"]
    finally:
        entry(cad, "baseline", name="User set", action="remove")
    want = compare(cad, base, barge, barge.hull(), {}).as_dict()
    assert [(r["id"], r["flag"]) for r in got["criteria"]] == [(r["id"], r["flag"]) for r in want["criteria"]]
    assert {r["id"] for r in got["criteria"]} == {"A30", "GZ20", "GM"}
    assert got["flags"] == want["flags"] == 0
