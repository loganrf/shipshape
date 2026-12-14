"""Phase 6, step A3: baseline and compare (AS-08, AS-09) and V-11.

V-11: a baseline of the abstract box barge, with lightship items equal to the weight groups of
the assembly. A compare of the assembly with that baseline gives zero change and no flag."""

from __future__ import annotations

import json

import pytest

from shipshape.cli import main
from shipshape.compare import Baseline, assembly_loading, compare, group_name, report, save_baseline
from shipshape.hydrostatics import Hull

from test_assembly import B, BATTERY_AT, BATTERY_CG, BATTERY_KG, PLATES, L, D, T, _plates, barge  # noqa: F401

pytestmark = pytest.mark.cad

HEELS = [0, 10, 20, 30, 40, 50, 60]
CREW = {"name": "Crew", "group": "deadweight", "mass": 0.3, "lcg": 10.0, "tcg": 0.0, "vcg": 3.0}


def _data(groups, extra=()):
    """Loading data with one estimate item per weight group (and the crew)."""
    items = [{"name": f"Estimate: {n}", "group": "lightship", "weight_group": n, "mass": m, "lcg": c[0],
              "tcg": c[1], "vcg": c[2]} for n, m, c in groups] + list(extra) + [CREW]
    return {"items": items, "tanks": [],
            "conditions": [{"name": "Arrival", "items": [i["name"] for i in items]}]}


def _same(barge):
    return [(g.name, g.mass, (g.lcg, g.tcg, g.vcg)) for g in barge.groups()]


def _abstract():
    return Hull(bodies=["Moulded hull"])


def test_group_name():
    assert group_name({"name": "Estimate: Hull structure"}) == "Hull structure"
    assert group_name({"name": "Assembly: Electronics"}) == "Electronics"
    assert group_name({"name": "Shell", "weight_group": "Hull structure"}) == "Hull structure"
    assert group_name({"name": "Outfit"}) == "Outfit"


def test_v11_round_trip_zero_change(cad, barge):
    base = save_baseline(cad, _abstract(), _data(_same(barge)), "Concept", heels=HEELS, date="2026-12-14")
    assert [g["name"] for g in base.groups] == ["Hull structure", "Electronics"]
    again = Baseline.from_dict(json.loads(json.dumps(base.as_dict())))   # JSON round trip
    c = compare(cad, again, barge, barge.hull())
    assert c.flags == 0 and not c.hull_changed
    assert abs(c.lightship["change"]) < 1e-9
    for g in c.groups:
        assert g["status"] == "modelled" and abs(g["change"]) < 1e-9
    for row in c.conditions[0]["rows"]:
        assert abs(row["change"]) < 1e-6, row
    assert all(r["baseline_passed"] == r["assembly_passed"] for r in c.criteria)
    assert "no reference" in " ".join(c.notes)


def test_not_modelled_group_keeps_baseline_value(cad, barge):
    outfit = {"name": "Outfit", "group": "lightship", "mass": 2.0, "lcg": 10.0, "tcg": 0.0, "vcg": 2.5}
    base = save_baseline(cad, _abstract(), _data(_same(barge), [outfit]), "Concept", heels=HEELS)
    data, modelled, missing = assembly_loading(base, barge)
    assert modelled == ["Hull structure", "Electronics"] and missing == ["Outfit"]
    arrival = data["conditions"][0]["items"]
    assert "Outfit" in arrival and "Crew" in arrival and "Assembly: Hull structure" in arrival
    assert not any(n.startswith("Estimate: ") for n in arrival)
    c = compare(cad, base, barge, barge.hull())
    row = next(g for g in c.groups if g["name"] == "Outfit")
    assert row["status"] == "not modelled" and row["change"] == 0.0
    assert c.flags == 0
    assert "Not modelled yet" in " ".join(c.notes)


def test_flags_mass_draft_gm_and_criterion(cad, barge):
    """The estimate is light and low. The assembly is heavier and its G is higher: the group,
    the lightship, the draft and GMt are flagged. A GM0 criterion between the two fails."""
    groups = [(n, m * 0.7, (c[0], c[1], c[2] - 0.5)) for n, m, c in _same(barge)]
    m0 = sum(g[1] for g in groups) + CREW["mass"]
    m1 = barge.total().mass + CREW["mass"]

    def gm(mass, kg):          # box barge, upright
        t = mass / (1.025 * L * B * 1e-6)
        return t / 2 + (B * 1e-3) ** 2 / (12 * t) - kg

    kg0 = (sum(g[1] * g[2][2] for g in groups) + CREW["mass"] * CREW["vcg"]) / m0
    tot = barge.total()
    kg1 = (tot.mass * tot.vcg + CREW["mass"] * CREW["vcg"]) / m1
    limit = (gm(m0, kg0) + gm(m1, kg1)) / 2
    crit = {"name": "GM only", "criteria": [{"id": "gm", "text": "GM0", "kind": "gm0", "min": limit, "unit": "m"}]}
    base = save_baseline(cad, _abstract(), _data(groups), "Concept", criteria=crit, heels=HEELS)
    c = compare(cad, base, barge, barge.hull())
    hs = next(g for g in c.groups if g["name"] == "Hull structure")
    assert hs["flag"] and hs["change_pct"] == pytest.approx(100 * (1 / 0.7 - 1), rel=1e-6)
    assert c.lightship["flag"]
    rows = {r["quantity"]: r for r in c.conditions[0]["rows"]}
    assert rows["draft"]["flag"] and rows["draft"]["change"] > 0
    assert rows["gmt"]["flag"]
    gm_row = c.criteria[0]
    assert gm_row["baseline_passed"] and not gm_row["assembly_passed"] and gm_row["flag"]
    text = report(c)
    assert "FLAG" in text and "| Hull structure | modelled |" in text
    loose = compare(cad, base, barge, barge.hull(), {"mass_pct": 100.0, "draft_m": 10.0, "gmt_pct": 1000.0})
    assert loose.flags == 1           # the criterion is always a flag


def test_hull_change_is_noted(cad, barge):
    if "Box 2" not in cad.measure():
        cad.box("Box 2", L, B + 1000.0, D, [0.0, -(B + 1000.0) / 2, 0.0])
    base = save_baseline(cad, Hull(bodies=["Box 2"]), _data(_same(barge)), "Wide", heels=HEELS)
    c = compare(cad, base, barge, barge.hull())
    assert c.hull_changed and "hull changed" in " ".join(c.notes)
    cad.call("solid.remove", bodies=["Box 2"])


def test_baseline_needs_name_and_condition(cad, barge):
    with pytest.raises(ValueError):
        save_baseline(cad, _abstract(), _data(_same(barge)), " ")
    with pytest.raises(KeyError):
        save_baseline(cad, _abstract(), _data(_same(barge)), "A", conditions=["Nope"])


def test_cli_baseline_and_compare(workdir):
    from shipshape.cad import Cad

    design = workdir / "compare-barge.sc"
    with Cad.headless(allow_paths=[workdir]) as cad:
        env = cad.call("component.create", name="Hull form", activate=True)
        cad.box("Moulded hull", L, B, D, [0.0, -B / 2, 0.0])
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=env["component"], bom_type="reference",
                 properties={"shipshape.role": "envelope"})
        st = cad.call("component.create", name="Hull structure", activate=True)
        plates = _plates(cad)
        cad.call("material.assign", bodies=plates, material="Steel")
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=st["component"], properties={"shipshape.role": "weight"})
        cad.save(design)
        from shipshape.assembly import read
        groups = _same(read(cad))
    loading = workdir / "compare-loading.json"
    loading.write_text(json.dumps(_data(groups)))
    base = workdir / "baseline.json"
    assert main(["baseline", str(design), "--hull", "Moulded hull", "--loading", str(loading), "--name", "Concept",
                 "--heels", "0:60:10", "--out", str(base)]) == 0
    assert json.loads(base.read_text())["name"] == "Concept"
    rep, out = workdir / "compare.md", workdir / "compare.json"
    assert main(["compare", str(design), "--baseline", str(base), "--report", str(rep), "--out", str(out)]) == 0
    assert json.loads(out.read_text())["flags"] == 0
    assert "Compare with baseline \"Concept\"" in rep.read_text()
    assert main(["compare", str(design), "--baseline", str(base), "--envelope-from", "Hull structure",
                 "--limits", "mass=5,draft=0.01,gmt=10", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["hull_changed"] is False   # same outside as the box
