"""The plugin entry `planing` gives the same results as `shipshape planing` (Savitsky 1964)."""

import json
from pathlib import Path

import pytest

from shipshape.cad import Cad
from shipshape.cli import main
from test_plugin_export import PKG, home, install, package  # noqa: F401 (fixtures)

DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"
FT, LB = 0.3048, 0.45359237e-3


def same(a, b, rel=1e-6):
    if isinstance(a, dict):
        assert set(a) == set(b)
        for k in a:
            same(a[k], b[k], rel)
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            same(x, y, rel)
    elif isinstance(a, float) or isinstance(b, float):
        assert float(a) == pytest.approx(float(b), rel=rel, abs=1e-9)
    else:
        assert a == b


def test_planing_example_and_100ft(home, package, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, package.parent, out, home, PKG]) as cad:
        plug = install(cad, package, out)
        ex = plug.run("planing", displacement_t=10000 * LB, lcg_m=14.4 * FT, beam_mm=7.8 * FT * 1000, deadrise_deg=12.5,
                      dcf=0.0, simple=True, speed_first_kn=20, speed_last_kn=60, speed_count=3,
                      cruise_speed_kn=30, draw_chart=True)
        # v0.9.0: the general case with the dynamic porpoising check.
        dyn = plug.run("planing", displacement_t=10000 * LB, lcg_m=14.4 * FT, beam_mm=7.8 * FT * 1000, deadrise_deg=12.5,
                       dcf=0.0, vcg_m=0.6, r_g_m=0.25 * 32 * FT, speed_first_kn=20, speed_last_kn=60, speed_count=3,
                       note=False)
        hull = plug.run("planing", hull=[{"type": "body", "name": "Hull"}], forward="+Y", displacement_t=80, lcg_m=14,
                        speed_first_kn=10, speed_last_kn=20, speed_count=2, note=True, draw_chart=True, draw_table=True)
        notes = [n["text"] for n in cad.call("note.list")["notes"]]
        assert any(n.startswith("Shipshape: planing") for n in notes)
    assert [round(r["tau"], 2) for r in ex["rows"]] == [2.96, 2.66, 1.99, 1.19]
    py = tmp_path / "ex.json"
    assert main(["planing", "--displacement", str(10000 * LB), "--lcg", str(14.4 * FT), "--beam", str(7.8 * FT),
                 "--deadrise", "12.5", "--dcf", "0", "--simple", "--speeds", "20,40,60", "--cruise-speed", "30",
                 "--out", str(py)]) == 0
    same(ex["rows"], json.loads(py.read_text())["rows"])
    same(ex["marked"], json.loads(py.read_text())["marked"])
    assert ex["marked"][0]["speed"] == 30
    py = tmp_path / "dyn.json"
    assert main(["planing", "--displacement", str(10000 * LB), "--lcg", str(14.4 * FT), "--beam", str(7.8 * FT),
                 "--deadrise", "12.5", "--dcf", "0", "--vcg", "0.6", "--r-g", str(0.25 * 32 * FT), "--speeds", "20,40,60",
                 "--out", str(py)]) == 0
    same(dyn["rows"], json.loads(py.read_text())["rows"], rel=1e-5)
    assert all(r["dyn_stable"] for r in dyn["rows"]) and dyn["rows"][1]["settling"] > 0
    py = tmp_path / "hull.json"
    assert main(["planing", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--displacement", "80", "--lcg", "14",
                 "--speeds", "10,20", "--out", str(py)]) == 0
    d = json.loads(py.read_text())
    same(hull["measured"], d["measured"], rel=1e-5)
    same(hull["rows"], d["rows"], rel=1e-5)
    assert hull["drawing"]["name"] == "Shipshape planing"
