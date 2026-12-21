"""The plugin on the catamaran test hull (v0.9.0): hydro-table and stab-gz against the closed
forms, and resistance against the CLI (n × one demihull)."""

from __future__ import annotations

import json
import math

import pytest

from test_catamaran import BODIES, CAT, RHO
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad
HULL = [{"type": "body", "name": n} for n in BODIES]


@pytest.fixture(scope="module")
def cat(tmp_path_factory):
    from shipshape.cad import Cad

    d = tmp_path_factory.mktemp("cat")
    design = d / "cat.sc"
    with Cad.headless(allow_paths=[d]) as c:
        for step in CAT.write_steps(d):
            c.insert_step(step)
        c.save(design)
    with Cad.headless(design=design, allow_paths=[d, PKG]) as c:
        yield c, design


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def test_hydro_table(cat):
    cad, _ = cat
    res = entry(cad, "hydro-table", hull=HULL, forward="+X", first_mm=50.0, last_mm=200.0, count=4)
    for row in res["rows"]:
        ex = CAT.exact(row["draft"] * 1000)
        for k in ("volume", "kb", "awp", "it", "il", "bmt", "bml", "bwl", "cb", "cwp"):
            assert row[k] == pytest.approx(ex[k], rel=1e-6), (row["draft"], k)


def test_stab_gz(cat):
    cad, _ = cat
    ex = CAT.exact(100)
    res = entry(cad, "stab-gz", hull=HULL, forward="+X", displacement_t=ex["volume"] * RHO, kg_m=0.30, lcg_m=1.0,
                heel_max_deg=40.0, heel_step_deg=1.0, criteria="none")
    gm = ex["kb"] + ex["bmt"] - 0.30
    assert res["equilibrium"]["gmt"] == pytest.approx(gm, rel=1e-6)
    gz = {p["heel"]: p["gz"] for p in res["curve"]["points"]}
    assert gz[1.0] == pytest.approx(gm * math.sin(math.radians(1)), rel=2e-3)
    peak = max(gz, key=gz.get)
    assert 10 <= peak <= 20


def test_resistance_matches_python(cat, tmp_path):
    from shipshape.cli import main

    cad, design = cat
    got = entry(cad, "resistance", hull=HULL, forward="+X", draft_mm=100.0, speed_first_kn=1.0, speed_last_kn=5.0,
                speed_count=3)
    out = tmp_path / "r.json"
    assert main(["resistance", str(design), "--hull", *BODIES, "--forward", "+X", "--draft", "0.1",
                 "--speeds", "1:5:2", "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    assert got["used"]["hulls"] == 2
    for k in ("L", "B", "volume", "cm", "cwp", "S", "ie_formula"):
        assert got["used"][k] == pytest.approx(want["used"][k], rel=1e-6), k
    for g, w in zip(got["rows"], want["rows"], strict=True):
        for k in ("rf", "rw", "rt", "pe", "ct"):
            assert g[k] == pytest.approx(w[k], rel=1e-6), k
    assert any(n.startswith("a multihull of 2 equal hulls") for n in got["measured"]["notes"])
