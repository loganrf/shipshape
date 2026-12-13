"""The phase 3 plugin (``plugin/shipshape``) against the Python prototype and the closed forms.

The plugin's `hydro-table` must give the same table as ``shipshape.hydrostatics.upright``
(the same method on the same B-rep), and pass V-01 and V-02. Skipped until the component is
built (``plugin/build.sh``).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import BOX, WIGLEY
from shipshape.cad import Cad
from shipshape.frame import AxisMap
from shipshape.hydrostatics import COLUMNS, Hull, upright

pytestmark = pytest.mark.cad

PKG = Path(__file__).resolve().parents[1] / "plugin" / "shipshape"
DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"

if not (PKG / "shipshape.wasm").exists():
    pytest.skip("the plugin component is not built: run plugin/build.sh", allow_module_level=True)


def solidcraft_cli(*args: str) -> subprocess.CompletedProcess:
    cli = shutil.which("solidcraft")
    if cli is None:
        pytest.skip("the solidcraft command is not on PATH")
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=600)


def test_plugin_check():
    r = solidcraft_cli("plugin", "check", str(PKG))
    assert r.returncode == 0, r.stdout + r.stderr


def test_plugin_cases():
    r = solidcraft_cli("plugin", "test", str(PKG), "--require-cases")
    assert r.returncode == 0, r.stdout + r.stderr


def run_table(cad: Cad, body: str, drafts_mm: list[float], **params) -> dict:
    """Runs `hydro-table` at drafts in equal steps (the plugin takes first, last and count)."""
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry="hydro-table",
                 params={"hull": [{"type": "body", "name": body}], "first_mm": drafts_mm[0],
                         "last_mm": drafts_mm[-1], "count": len(drafts_mm), "note": False, **params})
    return r.get("result", r)


def assert_same(rows: list[dict], expected, rel: float) -> None:
    assert len(rows) == len(expected)
    for got, want in zip(rows, expected):
        for key in COLUMNS:
            w = getattr(want, key)
            assert got[key] == pytest.approx(w, rel=rel, abs=1e-6), f"{key} at {want.draft} m"


def state(cad: Cad):
    return {b.name: b.volume for b in cad.measure().values()}, cad.call("document.revision")


def test_v01_box_barge(cad, bodies):
    """V-01 in the plugin: ∇ within 0.1 %, KB and BM within 1 mm. Same as Python."""
    before = state(cad)
    drafts = [500.0, 1500.0, 2500.0]
    res = run_table(cad, bodies["box"], drafts, forward="+X", midship_mm=BOX.L / 2)
    assert state(cad) == before
    for row, t in zip(res["rows"], drafts):
        ex = BOX.exact(t)
        assert row["volume"] == pytest.approx(ex["volume"], rel=1e-3)
        assert row["kb"] == pytest.approx(ex["kb"], abs=1e-3)
        assert row["bmt"] == pytest.approx(ex["bmt"], abs=1e-3)
        assert row["bml"] == pytest.approx(ex["bml"], abs=1e-3)
        assert row["am"] == pytest.approx(BOX.B * t * 1e-6, rel=1e-9)
    hull = Hull(bodies=[bodies["box"]], midship_x=BOX.L / 2)
    assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)


def test_v02_wigley(cad, bodies):
    """V-02 in the plugin: ∇ within 0.1 %, KB and BM within 0.2 %. Same as Python."""
    drafts = [1000.0, WIGLEY.T]
    res = run_table(cad, bodies["wigley"], drafts, forward="+X", midship_mm=WIGLEY.L / 2)
    for row, t in zip(res["rows"], drafts):
        ex = WIGLEY.exact(t)
        assert row["volume"] == pytest.approx(ex["volume"], rel=1e-3)
        assert row["kb"] == pytest.approx(ex["kb"], rel=2e-3)
        assert row["bmt"] == pytest.approx(ex["bmt"], rel=2e-3)
    hull = Hull(bodies=[bodies["wigley"]], midship_x=WIGLEY.L / 2)
    assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)


def test_100ft_hull_length_along_y():
    """The 100 ft hull (forward +Y): the plugin finds the frame by itself and agrees with Python."""
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, PKG]) as cad:
        drafts = [600.0, 1200.0, 1800.0]
        res = run_table(cad, "Hull", drafts, note=True)
        assert res["frame"]["forward"] == [0.0, 1.0, 0.0]
        assert res["budget"]["host_calls"] < 60
        hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"), midship_x=15240.0)
        assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)
        # docs/hull-100ft.md, DWL row: BMt 2.787 m, BMl 61.847 m.
        dwl = res["rows"][1]
        assert dwl["bmt"] == pytest.approx(2.787, abs=1e-3)
        assert dwl["bml"] == pytest.approx(61.847, abs=1e-3)
        notes = cad.call("note.list")["notes"]
        assert [n["text"].splitlines()[0][:31] for n in notes] == ["Shipshape: upright hydrostatics"]
