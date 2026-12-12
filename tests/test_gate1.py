"""Gate 1 (spec Validation plan): V-01 box barge and V-02 Wigley hull, analysed in a headless
SolidCraft and compared with closed forms at the spec's pass limits."""

from __future__ import annotations

import pytest

from conftest import BOX, WIGLEY
from shipshape.hydrostatics import Hull, bonjean, upright

pytestmark = pytest.mark.cad

BOX_DRAFTS = [0.25, 0.5, 1.0, 1.5, 2.0, 2.75]
WIGLEY_DRAFTS = [0.2, 0.5, 1.0, 1.5, 1.875, 2.5]  # 1.875 m is the edge between hull and wall faces


@pytest.fixture(scope="module")
def box_rows(cad, bodies):
    return upright(cad, Hull(bodies=[bodies["box"]]), BOX_DRAFTS)


@pytest.fixture(scope="module")
def wigley_rows(cad, bodies):
    return upright(cad, Hull(bodies=[bodies["wigley"]]), WIGLEY_DRAFTS)


# -- V-01: ∇ within 0.1 %; KB and BM within 1 mm -----------------------------------------

@pytest.mark.parametrize("i", range(len(BOX_DRAFTS)))
def test_v01_box_barge(box_rows, i):
    r = box_rows[i]
    ex = BOX.exact(r.draft * 1000)
    assert r.volume == pytest.approx(ex["volume"], rel=1e-3)
    assert abs(r.kb - ex["kb"]) <= 1e-3
    assert abs(r.bmt - ex["bmt"]) <= 1e-3
    assert abs(r.bml - ex["bml"]) <= 1e-3
    # Beyond the gate: every other column the closed form gives.
    for k in ("awp", "lcb", "lcf", "it", "il", "wsa", "lwl", "bwl", "cb", "cp", "cm", "cwp"):
        assert getattr(r, k) == pytest.approx(ex[k], rel=1e-6), k
    assert r.tcb == pytest.approx(0, abs=1e-6) and r.tcf == pytest.approx(0, abs=1e-6)
    assert r.displacement == pytest.approx(1.025 * ex["volume"])
    assert r.tpc == pytest.approx(1.025 * ex["awp"] / 100)
    assert not r.notes


# -- V-02: ∇ within 0.1 %; KB and BM within 0.2 % ----------------------------------------

@pytest.mark.parametrize("i", range(len(WIGLEY_DRAFTS)))
def test_v02_wigley(wigley_rows, i):
    r = wigley_rows[i]
    ex = WIGLEY.exact(r.draft * 1000)
    assert r.volume == pytest.approx(ex["volume"], rel=1e-3)
    assert r.kb == pytest.approx(ex["kb"], rel=2e-3)
    assert r.bmt == pytest.approx(ex["bmt"], rel=2e-3)
    assert r.bml == pytest.approx(ex["bml"], rel=2e-3)
    for k in ("awp", "lcb", "lcf", "it", "il", "lwl", "bwl", "am", "cb", "cp", "cm", "cwp"):
        assert getattr(r, k) == pytest.approx(ex[k], rel=1e-6), k


def test_v02_wigley_design_draft_coefficients(wigley_rows):
    r = wigley_rows[WIGLEY_DRAFTS.index(1.875)]
    assert r.cb == pytest.approx(4 / 9, rel=1e-6)
    assert r.cwp == pytest.approx(2 / 3, rel=1e-6)
    assert r.kb == pytest.approx(0.625 * 1.875, rel=1e-6)
    assert r.bmt == pytest.approx(3 * 3.0**2 / (35 * 1.875), rel=1e-6)


@pytest.mark.parametrize("i", [0, 2, 4, 5])
def test_wigley_wetted_surface(wigley_rows, i):
    r = wigley_rows[i]
    assert r.wsa == pytest.approx(WIGLEY.wetted_surface(r.draft * 1000), rel=1e-5)


# -- HS-04: Bonjean curves -----------------------------------------------------------------

def test_bonjean_wigley(cad, bodies):
    xs = [0.0, 3000.0, 7500.0, 15000.0, 27000.0, 30000.0]
    drafts = [1.875, 0.5, 2.5]  # out of order on purpose
    a = bonjean(cad, Hull(bodies=[bodies["wigley"]]), xs, drafts)
    for i, x in enumerate(xs):
        for j, d in enumerate(drafts):
            assert a[i, j] == pytest.approx(WIGLEY.section_area(x, d * 1000), rel=1e-6, abs=1e-9), (x, d)


def test_bonjean_box_includes_transom(cad, bodies):
    xs = [0.0, 10000.0, 20000.0]
    a = bonjean(cad, Hull(bodies=[bodies["box"]]), xs, [1.0, 2.0])
    for i, x in enumerate(xs):
        assert a[i, 0] == pytest.approx(6.0, rel=1e-9)
        assert a[i, 1] == pytest.approx(12.0, rel=1e-9)


# -- Analysis leaves the design as it was (Q-01 for the Python prototype) --------------------

def test_design_is_unchanged(cad, bodies, box_rows, wigley_rows):
    m = cad.measure()
    assert sorted(m) == ["Barge", "Wigley"]
    assert m["Barge"].volume == pytest.approx(BOX.L * BOX.B * BOX.D)
    assert m["Wigley"].volume == pytest.approx(WIGLEY.exact(WIGLEY.D)["volume"] * 1e9)
    upright(cad, Hull(bodies=["Wigley"]), [1.0])
    assert sorted(cad.measure()) == ["Barge", "Wigley"]


def test_draft_outside_hull_is_refused(cad, bodies):
    with pytest.raises(ValueError, match="outside the hull"):
        upright(cad, Hull(bodies=["Barge"]), [3.5])
