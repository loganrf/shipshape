"""Phase 6, step A5: the drawings of the assembly. The weight table by group (`assembly-weights`),
the compare sheet (`baseline-compare`) and the sub-assemblies in `arrangement-drawing`.

The sheet texts are outlines in an export, so the tests check the replies and the drawings in
the design. The sheets were checked by eye (PR description)."""

from __future__ import annotations

import json

import pytest

from test_assembly_a4 import ship  # noqa: F401 (fixture)
from test_compare import _data, _same
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    # Entries with a dialog hook refuse inputs that they do not have, and arrangement-drawing has no note.
    base = {} if which == "arrangement-drawing" else {"note": False}
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={**base, **params})
    return r.get("result", r)


def drawings(cad, name):
    return [d for d in cad.call("drawing.list")["drawings"] if d["name"] == name]


@pytest.fixture(scope="module")
def loaded(cad, ship):
    """Loading data with an estimate of each group (the structure 10 % heavier) and a group
    that is not modelled, and a baseline of it on the abstract hull."""
    asm, _ = ship
    groups = [(n, m * (1.1 if n == "Hull structure" else 1.0), c) for n, m, c in _same(asm)]
    groups.append(("Outfit", 2.0, (10.0, 0.0, 2.5)))
    entry(cad, "loading-data", data=json.dumps(_data(groups)), mode="replace")
    entry(cad, "baseline", name="Concept", hull=[{"type": "body", "name": "Moulded hull"}], forward="+X",
          heel_max_deg=60, heel_step_deg=10)
    return asm


def test_weight_table(cad, loaded):
    plain = entry(cad, "assembly", action="weights", forward="+X")
    assert plain["drawing"] is None
    res = entry(cad, "assembly", action="weights", forward="+X", draw_table=True)
    dr = res["drawing"]
    assert dr["name"] == "Shipshape assembly"
    assert dr["rows"] == [g.name for g in loaded.groups()] + ["Lightship"]
    assert dr["warnings"] == len(res["assembly"]["warnings"])
    (sheet,) = cad.call("drawing.inspect", drawing=dr["drawing"])["sheets"]
    assert sheet["id"] == dr["sheet"]
    # A second run replaces the drawing.
    entry(cad, "assembly", action="weights", forward="+X", draw_table=True, afloat=False)
    assert len(drawings(cad, "Shipshape assembly")) == 1


def test_compare_sheet(cad, loaded):
    res = entry(cad, "baseline", action="compare", baseline="Concept", forward="+X", draw_table=True)
    c, dr = res["compare"], res["drawing"]
    assert dr["name"] == "Shipshape compare"
    # The groups and the lightship; 8 quantities for each condition; each criterion.
    assert dr["rows"] == {"groups": len(c["groups"]) + 1, "conditions": 8 * len(c["conditions"]),
                          "criteria": len(c["criteria"])}
    assert any(g["status"] == "not modelled" for g in c["groups"]) and c["flags"] >= 1
    (sheet,) = cad.call("drawing.inspect", drawing=dr["drawing"])["sheets"]
    assert sheet["id"] == dr["sheet"]
    assert entry(cad, "baseline", action="compare", baseline="Concept", forward="+X")["drawing"] is None
    assert len(drawings(cad, "Shipshape compare")) == 1


def test_arrangement_sub_assemblies(cad, loaded):
    # The weight groups of the assembly also go in the loading data (Assembly: <group>).
    entry(cad, "assembly", action="weights", forward="+X", save_items=True, afloat=False)
    res = entry(cad, "arrangement-drawing", hull=[], forward="+X", draft_mm=1200.0, paper="a3")
    # The mast has the role windage: it has no mass, so it is not a weight group.
    assert res["sub_assemblies"] == [g.name for g in loaded.groups()] == ["Hull structure", "Rudder", "Superstructure"]
    # The items of the estimate and of the assembly for these groups are not drawn again: the
    # names are the crew and the group that is not modelled.
    assert res["names"] == 2
    off = entry(cad, "arrangement-drawing", hull=[], forward="+X", draft_mm=1200.0, paper="a3", sub_assemblies=False)
    assert off["sub_assemblies"] == []
    items = cad.call("storage.get", plugin="shipshape")["document"]["items"]
    assert off["names"] == len(items)
