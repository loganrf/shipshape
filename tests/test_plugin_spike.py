"""The plugin spike (Q-01, Q-02, Q-03): an `edit` entry splits, measures and goes back to a
checkpoint in one run. Skipped until the component is built (see spike/README.md)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import WIGLEY

pytestmark = pytest.mark.cad

PKG = Path(__file__).resolve().parents[1] / "spike" / "shipshape-spike"
DRAFTS = {"first_mm": 500, "last_mm": 2500, "count": 3}
WIGLEY_HULL = [{"type": "body", "name": "Wigley"}]

if not (PKG / "shipshape-spike.wasm").exists():
    pytest.skip("the spike component is not built: run spike/build.sh", allow_module_level=True)


def solidcraft_cli(*args: str) -> subprocess.CompletedProcess:
    """``solidcraft-cli`` through the ``solidcraft`` command of the Python package."""
    cli = shutil.which("solidcraft")
    if cli is None:
        pytest.skip("the solidcraft command is not on PATH")
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=600)


def test_plugin_check():
    r = solidcraft_cli("plugin", "check", str(PKG))
    assert r.returncode == 0, r.stdout + r.stderr


def test_plugin_cases():
    """The cases in spike/shipshape-spike/tests, on SolidCraft's own plugin test host."""
    r = solidcraft_cli("plugin", "test", str(PKG), "--require-cases")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture(scope="module")
def spike(cad, bodies):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]

    def run(entry: str, **params):
        return cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry, params={"hull": WIGLEY_HULL, "note": False, **params})
    return run


def state(cad):
    bodies = {b["name"]: b["volume_mm3"] for b in cad.call("inspect.measure")["bodies"]}
    return bodies, cad.call("document.revision")


def test_wigley_in_one_run(cad, spike):
    """Q-01: the results agree with the closed forms, and the design and its revision do not change."""
    before = state(cad)
    r = spike("waterplane", **DRAFTS)
    assert state(cad) == before
    rows = r["result"]["rows"]
    assert [row["draft_mm"] for row in rows] == [500, 1500, 2500]
    for row in rows:
        ex = WIGLEY.exact(row["draft_mm"])
        assert row["volume_mm3"] * 1e-9 == pytest.approx(ex["volume"], rel=1e-6)
        assert row["bmt_mm"] * 1e-3 == pytest.approx(ex["bmt"], rel=1e-6)
        assert row["bml_mm"] * 1e-3 == pytest.approx(ex["bml"], rel=1e-6)
    # Q-03: the guest time is a few ms. The native CAD time is not counted.
    assert r["usage"]["running_ms"] < 500


def test_failed_run_changes_nothing(cad, spike):
    before = state(cad)
    with pytest.raises(Exception, match="on purpose"):
        spike("waterplane", **DRAFTS, finish="fail")
    assert state(cad) == before


def test_form_is_app_only(cad):
    """Q-02: `plugin.edit` opens the entry's form in the app only."""
    with pytest.raises(Exception, match="interactive_required"):
        cad.call("plugin.edit", plugin="shipshape-spike", entry="waterplane", params={"hull": WIGLEY_HULL})


def test_analysis_adds_no_undo_step(cad, spike):
    """Q-01: after a run that went back to its checkpoint, Undo undoes the step before it
    (here the STEP insert of the Wigley hull). Keep this test last: it changes the design."""
    spike("waterplane", first_mm=1000, count=1)
    assert "Wigley" in state(cad)[0]
    cad.call("edit.undo")
    assert "Wigley" not in state(cad)[0]


def test_many_splits_on_the_100ft_hull():
    """60 splits on the lofted 100 ft hull. SolidCraft 0.62 refuses 4 of the whole-hull cuts below
    0.3 m, and a refused command fails the whole run; the plugin cuts the hull in halves first,
    and the halves take all 60. The design does not change."""
    from shipshape.cad import Cad

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    with Cad.headless(design=design, allow_paths=[design.parent, PKG]) as cad:
        approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
        before = state(cad)
        r = cad.call("plugin.run", path=str(PKG), approval=approval, entry="splits",
                     params={"hull": [{"type": "body", "name": "Hull"}], "count": 60, "finish": "restore", "note": False})
        res = r.get("result", r)
        assert res["splits"] == 60
        assert res["budget"]["host_calls"] <= 256
        v = [below for _, below in res["volumes"]]
        assert all(b > a for a, b in zip(v, v[1:]))
        assert state(cad) == before


def test_results_note_on_the_100ft_hull():
    """The results show in the app as a note above the hull. A second run replaces the note,
    and the bodies do not change. The note is one undo step."""
    from shipshape.cad import Cad

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    with Cad.headless(design=design, allow_paths=[design.parent, PKG]) as cad:
        approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
        bodies = state(cad)[0]
        for entry, count in (("splits", 10), ("splits", 5), ("waterplane", 3)):
            drafts = {"first_mm": 500, "last_mm": 2500} if entry == "waterplane" else {}
            cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry,
                     params={"hull": [{"type": "body", "name": "Hull"}], "count": count, **drafts})
            notes = cad.call("note.list")["notes"]
            assert len(notes) == 1
            lines = notes[0]["text"].splitlines()
            assert lines[0].startswith("Shipshape spike: ")
            assert len(lines) == 2 + count
            assert notes[0]["anchor"][2] == pytest.approx(3048, abs=1)
            assert state(cad)[0] == bodies
        assert lines[0] == "Shipshape spike: Waterplanes"
        cad.call("edit.undo")
        assert cad.call("note.list")["notes"][0]["text"].startswith("Shipshape spike: Many splits (5 cuts)")


def test_results_drawing_on_the_100ft_hull():
    """With `drawing`, a run makes the drawing "Shipshape results": a side view with the
    waterlines and the DWL, a table and a plot. A second run replaces it. The bodies do not change."""
    from shipshape.cad import Cad

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    with Cad.headless(design=design, allow_paths=[design.parent, PKG]) as cad:
        approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
        bodies = state(cad)[0]
        hull = [{"type": "body", "name": "Hull"}]
        r = cad.call("plugin.run", path=str(PKG), approval=approval, entry="splits",
                     params={"hull": hull, "count": 30, "drawing": True, "displacement_t": 250})
        d = r["result"]["drawing"]
        assert d["lines"] == 7  # 50 t to 350 t
        assert d["dwl_mm"] == pytest.approx(2158, abs=15)  # 60 splits give 2.158 m
        r = cad.call("plugin.run", path=str(PKG), approval=approval, entry="waterplane",
                     params={"hull": hull, "first_mm": 500, "last_mm": 2500, "count": 5,
                             "drawing": True, "side": "port", "displacement_t": 150})
        d = r["result"]["drawing"]
        assert d["lines"] == 5
        # The hull's length is along y. At 1.5 m the values agree with docs/hull-100ft.md.
        row = r["result"]["rows"][2]
        assert row["bmt_mm"] == pytest.approx(2096, abs=2)
        assert row["bml_mm"] == pytest.approx(47168, abs=20)
        assert row["kb_mm"] == pytest.approx(896, abs=3)
        drawings = cad.call("drawing.list")["drawings"]
        assert [x["name"] for x in drawings] == ["Shipshape results"]
        scene = cad.call("drawing.scene", sheet=d["sheet"])
        assert all(v["status"] == "drawn" for v in scene["views"])
        assert all(s["status"] == "drawn" for s in scene["sketches"])
        assert all(n["drawn"] for n in scene.get("notes", []))
        assert state(cad)[0] == bodies
