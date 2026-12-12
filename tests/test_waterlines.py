"""HS-08: a displacement range and its range of waterlines, on the box barge (closed forms)."""

from __future__ import annotations

import csv
import math

import pytest

from conftest import BOX
from shipshape.cad import Cad
from shipshape.cli import main
from shipshape.hydrostatics import Hull
from shipshape.waterlines import displacements, draw, waterline_range

RHO = 1.025


def test_displacements():
    assert displacements(60, 240, 60) == [60, 120, 180, 240]
    assert displacements(60, 200, 60) == [60, 120, 180, 200]   # the maximum is always in
    assert displacements(100, 100, 0) == [100]
    with pytest.raises(ValueError):
        displacements(200, 100, 10)
    with pytest.raises(ValueError):
        displacements(100, 200, 0)


@pytest.fixture(scope="module")
def barge(cad, bodies):
    return Hull(bodies=[bodies["box"]])


@pytest.mark.cad
def test_even_keel(cad, barge):
    wr = waterline_range(cad, barge, 60, 240, 60)
    assert wr.mode == "even keel"
    assert [r.displacement for r in wr.rows] == [60, 120, 180, 240]
    for r in wr.rows:
        T = r.displacement / RHO / (BOX.L * BOX.B * 1e-6)
        assert (r.draft_ap, r.draft_mid, r.draft_fp) == pytest.approx((T, T, T), abs=1e-6)
        assert r.trim == pytest.approx(0.0, abs=1e-9)
        assert (r.lwl, r.bwl) == pytest.approx((20.0, 6.0), abs=1e-6)
        assert (r.x_aft, r.x_fwd) == pytest.approx((0.0, 20.0), abs=1e-6)
    assert wr.draft_range == pytest.approx((wr.rows[0].draft_mid, wr.rows[-1].draft_mid))


@pytest.mark.cad
def test_free_trim(cad, barge):
    """For an LCG forward of the box's middle, each waterline is the closed-form equilibrium."""
    G = (10.4, 0.0, 2.0)
    wr = waterline_range(cad, barge, 60, 240, 90, lcg=G[0], vcg=G[2])
    assert wr.mode == "free trim"
    for r in wr.rows:
        ex = BOX.equilibrium(r.displacement / RHO, G)
        assert r.draft_mid == pytest.approx(ex["draft"], abs=1e-6)
        assert r.trim == pytest.approx(ex["trim"], abs=1e-6)
        assert r.trim_angle == pytest.approx(ex["trim_angle"], abs=1e-5)
        assert r.lcb == pytest.approx(ex["lcb"], abs=1e-5)
        # The waterline runs from end to end; in the waterplane it is L / cos θ long.
        assert r.lwl == pytest.approx(20.0 / math.cos(math.radians(r.trim_angle)), abs=1e-6)
        assert r.bwl == pytest.approx(6.0, abs=1e-6)


@pytest.mark.cad
def test_needs_lcg_and_vcg(cad, barge):
    with pytest.raises(ValueError):
        waterline_range(cad, barge, 60, 120, 60, lcg=10.0)


@pytest.mark.cad
def test_from_the_command_line(tmp_path, monkeypatch):
    """The CLI writes the table and sketches the range on the saved design."""
    monkeypatch.chdir(tmp_path)
    with Cad.headless(allow_paths=[tmp_path]) as cad:
        cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
        cad.save(tmp_path / "barge.sc")
    assert main(["waterlines", "barge.sc", "--hull", "Barge", "--displacement", "60", "180", "60",
                 "--g", "10.4,0,2", "--out", "wl.csv", "--save", "wl.sc"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "wl.csv")))
    assert [float(r["displacement"]) for r in rows] == [60, 120, 180]
    assert float(rows[0]["trim"]) < 0   # by the head
    with Cad.headless(design=tmp_path / "wl.sc", allow_paths=[tmp_path]) as cad:
        for name in ("SS_WL_60t", "SS_WL_120t", "SS_WL_180t", "SS_WL_body_plan"):
            assert cad.call("sketch.inspect", sketch=name)["name"] == name


@pytest.mark.cad
def test_draw(cad, barge):
    wr = waterline_range(cad, barge, 60, 120, 60)
    names = draw(cad, barge, wr)
    assert list(names) == ["SS_WL_60t", "SS_WL_120t", "SS_WL_body_plan"]
    # The body plan line spans the box's breadth at the midship draft.
    info = cad.call("sketch.inspect", sketch=names["SS_WL_body_plan"])
    xs = [p["at"][0] for p in info["points"] if p["id"] != "origin" and p["id"].startswith("l")]
    assert max(xs) == pytest.approx(3000.0, abs=0.1)
    assert min(xs) == pytest.approx(-3000.0, abs=0.1)
