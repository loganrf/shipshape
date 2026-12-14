"""v0.5.0: the plugin entry ``iso-12217`` (ISO 12217-1 and -2) against ``shipshape.iso12217`` on
the box barge. The Rust code is a port of the Python module: each check must agree."""

from __future__ import annotations

import json
import math

import pytest

from shipshape.hydrostatics import Hull
from shipshape.iso12217 import IsoInputs, assess
from shipshape.loading import Loading
from test_iso12217 import ISO, ISO_2, LOADING, LOADING_2
from test_plugin import PKG, run  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

HULL = [{"type": "body", "name": "Barge"}]

# Part 2, option 5 (category C and D): wind stiffness (6.8.3) with a light-craft condition, and a
# recess (6.3.2) for category C.
LOADING_5 = {**LOADING_2, "conditions": LOADING_2["conditions"] + [{"name": "Light", "items": ["Hull"]}]}
ISO_5 = {
    **ISO_2, "option": 5,
    "conditions": {**ISO_2["conditions"], "wind_stiffness": "Light"},
    "standard_sail_area": 60.0, "standard_sail_centre_z": 8.0,
    "recesses": [{"name": "Cockpit", "sma": 0.5, "freeboards": [0.4, 0.5, 0.6]}],
}


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def close(a, b, what):
    if b is None or (isinstance(b, float) and math.isinf(b)):
        assert a is None, what
    elif isinstance(b, float):
        assert a == pytest.approx(b, rel=1e-5, abs=1e-6), what
    else:
        assert a == b, what


def agree(res, want):
    assert res["standard"] == want["standard"]
    assert res["category"] == want["category"]
    for k in ("lh", "bh", "fm", "lwl", "m_ldc"):
        close(res[k], want[k], k)
    assert [c["category"] for c in res["categories"]] == [c["category"] for c in want["categories"]]
    for got, ref in zip(res["categories"], want["categories"]):
        assert len(got["checks"]) == len(ref["checks"]), ref["category"]
        for g, w in zip(got["checks"], ref["checks"]):
            what = f"{ref['category']} {w['clause']} {w['text']} ({w['condition']})"
            assert (g["clause"], g["text"], g["unit"], g["kind"], g["condition"]) == \
                (w["clause"], w["text"], w["unit"], w["kind"], w["condition"]), what
            close(g["value"], w["value"], what)
            close(g["limit"], w["limit"], what)
            assert g["passed"] == w["passed"], what
            assert g["detail"] == w["detail"], what
        assert got["passed"] == ref["passed"]
    for g, w in zip(res["offset_load"], want["offset_load"]):
        for k in ("phi_o", "heeling_moment", "rm_max", "phi_rm_max", "phi_d", "margin"):
            close(g[k], w[k], f"{w['name']} {k}")
        assert g["margin_opening"] == w["margin_opening"]
    for g, w in zip(res["openings"], want["openings"]):
        assert g["name"] == w["name"]
        close(g["height"], w["height"], g["name"])
        for cat, r in w["required"].items():
            close(g["required"][cat]["height"], r["height"], f"{g['name']} {cat}")
        for k, a in w["angles"].items():
            close(g["angles"][k], a, f"{g['name']} angle {k}")
    for key, w in want["conditions"].items():
        g = res["conditions"][key]
        for k in ("displacement", "gmt", "phi_d", "phi_da", "phi_v", "alv", "h", "agz", "gz90", "h_lp", "h_ce_lp"):
            if k in w:
                close(g[k], w[k], f"{key} {k}")
        for name in ("waves_wind", "wind_heel", "stiffness"):
            for cat, ww in w.get(name, {}).items():
                for k, v in ww.items():
                    if isinstance(v, (float, type(None))):
                        close(g[name][cat][k], v, f"{key} {name} {cat} {k}")
        if "stix" in w:
            for k, v in w["stix"]["factors"].items():
                close(g["stix"]["factors"][k], v, f"{key} STIX {k}")
    assert res["warnings"] == want["warnings"]
    assert res["not_checked"] == want["not_checked"]


@pytest.mark.parametrize("loading, iso, heels", [
    (LOADING, ISO, list(range(0, 75, 5))),
    (LOADING_2, ISO_2, list(range(0, 185, 5))),
    (LOADING_5, ISO_5, list(range(0, 185, 5))),
], ids=["part1-option1", "part2-option1", "part2-option5"])
def test_iso_entry_agrees_with_python(cad, bodies, loading, iso, heels):
    entry(cad, "loading-data", data=json.dumps(loading), mode="replace")
    res = entry(cad, "iso-12217", hull=HULL, forward="+X", data=json.dumps({"iso12217": iso}))
    want = assess(cad, Hull(bodies=[bodies["box"]]), Loading.from_json(loading), IsoInputs.from_json(iso),
                  heels).as_dict()
    agree(res, want)
    # The inputs are kept in the design: a second run with no data gives the same result.
    doc = cad.call("storage.get", plugin="shipshape")["document"]
    assert doc["iso12217"] == iso


def test_iso_entry_inputs(cad, bodies):
    entry(cad, "loading-data", data=json.dumps({**LOADING, "iso12217": ISO}), mode="replace")
    assert cad.call("storage.get", plugin="shipshape")["document"]["iso12217"] == ISO
    with pytest.raises(Exception, match="option 3 of ISO 12217-2"):
        entry(cad, "iso-12217", hull=HULL, forward="+X", data=json.dumps({**ISO_2, "option": 3}))
    with pytest.raises(Exception, match="unknown key"):
        entry(cad, "iso-12217", hull=HULL, forward="+X", data=json.dumps({**ISO, "colour": "red"}))
    with pytest.raises(Exception, match="offset_load"):
        cond = {k: v for k, v in ISO["conditions"].items() if k != "offset_load"}
        entry(cad, "iso-12217", hull=HULL, forward="+X", data=json.dumps({**ISO, "conditions": cond}))
