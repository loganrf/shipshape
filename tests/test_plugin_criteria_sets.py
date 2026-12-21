"""User criteria sets in the plugin (v0.9.0): the JSON file of Python's `--criteria` in the
export folder (`criteria` = `file`), and a Python baseline with its set (import, compare)."""

from __future__ import annotations

import json

import pytest

from marinekit.criteria import assess
from test_catamaran import BODIES, CAT, RHO
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)
from test_plugin_export import home, install, package  # noqa: F401 (fixtures)

pytestmark = pytest.mark.cad

SET = {"name": "Small catamaran (test)", "note": "A test set, not a standard.", "criteria": [
    {"id": "A30", "text": "Area 0° to 30°", "kind": "area", "from": 0, "to": 30, "min": 0.01, "unit": "m·rad"},
    {"id": "A20f", "text": "Area 0° to 20° or φf", "kind": "area", "from": 0, "to": 20, "to_flooding": True, "min": 0.01,
     "unit": "m·rad"},
    {"id": "GZ20", "kind": "gz_at", "at": 20, "min": 0.1, "unit": "m"},
    {"id": "GZmax", "text": "GZ at 10° or more", "kind": "gz_max_from", "from": 10, "min": 0.05, "unit": "m"},
    {"id": "Max", "text": "Angle of maximum GZ", "kind": "angle_of_max_gz", "min": 15, "unit": "°"},
    {"id": "GM", "text": "Initial GM0", "kind": "gm0", "min": 0.35, "unit": "m"}]}


@pytest.fixture(scope="module")
def plugin(home, package, tmp_path_factory):  # noqa: F811
    from shipshape.cad import Cad

    d = tmp_path_factory.mktemp("cat")
    out = tmp_path_factory.mktemp("exports")
    (out / "small-cat.json").write_text(json.dumps(SET))
    (out / "bad.json").write_text(json.dumps({"name": "Bad", "criteria": [{"id": "R", "kind": "roll", "min": 1}]}))
    with Cad.headless(allow_paths=[d, out, package.parent, home, PKG]) as c:
        for step in CAT.write_steps(d):
            c.insert_step(step)
        yield install(c, package, out)


def test_stab_gz_with_a_criteria_file(plugin):
    """The plugin's checks are those of `marinekit.criteria.assess` on the same GZ curve."""
    ex = CAT.exact(100)
    base = dict(hull=[{"type": "body", "name": n} for n in BODIES], forward="+X", displacement_t=ex["volume"] * RHO,
                kg_m=0.30, lcg_m=1.0, heel_max_deg=40.0, heel_step_deg=5.0)
    res = plugin.run("stab-gz", criteria="file", criteria_file="small-cat.json", **base)
    a = res["assessment"]
    heels = [p["heel"] for p in res["curve"]["points"]]
    gz = [p["gz"] for p in res["curve"]["points"]]
    want = assess(heels, gz, res["equilibrium"]["gmt"], SET, flooding_angle=res["curve"]["flooding_angle"],
                  gz_tol=1e-6).as_dict()
    assert a["set_name"] == SET["name"] and a["note"] == SET["note"]
    assert [c["id"] for c in a["checks"]] == [c["id"] for c in want["checks"]]
    for g, w in zip(a["checks"], want["checks"]):
        for k in ("text", "unit", "passed", "flag", "limit"):
            assert g[k] == w[k], (g["id"], k)
        assert g["value"] == pytest.approx(w["value"], rel=1e-6, abs=1e-12), g["id"]  # the maximum search
    assert a["passed"] == all(c["passed"] for c in want["checks"])
    # The IMO note (the IS Code is for ships of 24 m and over) is not for a user set.
    assert not any("IS Code" in w for w in res.get("warnings", []))
    with pytest.raises(Exception, match="unknown kind"):
        plugin.run("stab-gz", criteria="file", criteria_file="bad.json", **base)
    with pytest.raises(Exception, match="no file"):
        plugin.run("stab-gz", criteria="file", criteria_file="none.json", **base)
    with pytest.raises(Exception, match="criteria_file|criteria JSON"):
        plugin.run("stab-gz", criteria="file", **base)
    with pytest.raises(Exception, match="to 30"):
        plugin.run("stab-gz", criteria="file", criteria_file="small-cat.json", **{**base, "heel_max_deg": 25.0})
