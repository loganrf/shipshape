"""Phase 5 step R1: ITTC-1957, Holtrop-Mennen (V-06) and the measured inputs (RP-01 to RP-03)."""

from __future__ import annotations

import math

import pytest

from shipshape.hydrostatics import Hull
from shipshape.frame import AxisMap
from shipshape.resistance import (EXAMPLE_1982, EXAMPLE_1982_RESULTS, IE_FIT, Particulars, cf_ittc57,
                                  holtrop_mennen, measure, with_formulas)

from conftest import BOX, WIGLEY


# -- V-06: the worked example of the 1982 paper ------------------------------------------------

def test_cf_ittc57():
    assert cf_ittc57(1e7) == pytest.approx(0.075 / 25)
    assert cf_ittc57(1e9) == pytest.approx(0.075 / 49)


def test_v06_example_inputs():
    p = EXAMPLE_1982
    ref = EXAMPLE_1982_RESULTS
    assert with_formulas(p, s=True).S is None
    assert p.s_formula == pytest.approx(ref["S"], rel=1e-5)
    assert p.lr == pytest.approx(ref["lr"], rel=1e-4)
    assert p.ie_formula == pytest.approx(ref["ie_formula"], abs=0.01)
    assert p.cp == pytest.approx(0.5833, abs=1e-4)


def test_v06_example_resistance():
    """Gate V-06: every component and the total within 1 % of the paper (RA is 0.6 % low)."""
    (r,) = holtrop_mennen(EXAMPLE_1982, [25.0])
    ref = EXAMPLE_1982_RESULTS
    assert r.fn == pytest.approx(0.2868, abs=1e-4)
    for key in ("rf", "rapp", "rw", "ra", "rt", "pe"):
        assert getattr(r, key) == pytest.approx(ref[key], rel=0.01), key
    assert r.rt == pytest.approx(ref["rt"], rel=0.002)
    assert r.rb == pytest.approx(ref["rb"], abs=0.001)
    assert r.rtr == 0.0
    assert not r.notes


def test_speed_trends_and_notes():
    rows = holtrop_mennen(EXAMPLE_1982, [0, 10, 15, 20, 25, 30, 40])
    assert rows[0].rt == 0
    rts = [r.rt for r in rows]
    assert rts == sorted(rts)
    assert rows[-1].notes and "above" in rows[-1].notes[0]


def test_measured_values_are_used():
    p = Particulars(L=30, B=6, TF=1.2, TA=1.2, volume=110, lcb=-2, cm=0.86, cwp=0.78, S=160.0, ie=20.0)
    (a,) = holtrop_mennen(p, [9])
    (b,) = holtrop_mennen(with_formulas(p, ie=True, s=True), [9])
    assert a.rf == pytest.approx(0.5 * 1025 * a.v ** 2 * 160 * a.cf / 1e3)
    assert a.rw != b.rw and a.rf != b.rf


# -- RP-03: measurement on the B-rep -----------------------------------------------------------



@pytest.fixture(scope="module")
def shapes(cad, workdir):
    """A box barge with a box bulb at its bow below the waterline, and the Wigley hull."""
    cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
    cad.box("Bulb", 2000, 1000, 800, [BOX.L, -500, 200])
    cad.box("Rudder", 1000, 100, 2000, [-1500, -50, 0])
    (name,) = cad.insert_step(WIGLEY.write_step(workdir / "wigley.step"))
    return {"wigley": name}


@pytest.mark.cad
def test_measure_box_transom_and_bulb(cad, shapes):
    hull = Hull(bodies=["Barge", "Bulb"])
    m = measure(cad, hull, 1.5, appendages=["Rudder"])
    p = m.particulars
    assert (m.x_ap, m.x_fp) == pytest.approx((0.0, 20.0), abs=1e-6)
    assert p.L == pytest.approx(20.0, abs=1e-6) and p.B == pytest.approx(6.0, abs=1e-6)
    assert p.at == pytest.approx(6.0 * 1.5, rel=1e-6)          # the box's transom below the waterline
    assert p.abt == pytest.approx(1.0 * 0.8, rel=1e-6)         # the bulb's section at FP
    assert p.hb == pytest.approx(0.6, abs=1e-6)
    assert p.sapp == pytest.approx(2 * (1.0 * 0.1 + 1.0 * 1.5 + 0.1 * 1.5) - 1.0 * 0.1, rel=1e-6)
    # The barge and bulb volume; LCB in % of L from the middle of the waterline.
    vol = 20 * 6 * 1.5 + 2 * 1 * 0.8
    assert p.volume == pytest.approx(vol, rel=1e-6)
    assert p.lcb == pytest.approx(((20 * 6 * 1.5) * 10 + 1.6 * 21) / vol / 20 * 100 - 50, abs=1e-4)


@pytest.mark.cad
def test_measure_wigley_entrance(cad, shapes):
    """Wigley waterline y = B/2 · 4ξ(1−ξ): a least-squares line over IE_FIT has the slope at the
    middle of the range, 2B/L (1 − 2·0.03)."""
    hull = Hull(bodies=[shapes["wigley"]])
    T = WIGLEY.T / 1000
    m = measure(cad, hull, T)
    p = m.particulars
    mid = sum(IE_FIT) / len(IE_FIT)
    expect = math.degrees(math.atan(2 * WIGLEY.B / WIGLEY.L * (1 - 2 * mid)))
    assert p.ie == pytest.approx(expect, abs=0.01)
    assert p.at == 0.0 and p.abt == 0.0
    assert p.lcb == pytest.approx(0.0, abs=1e-3)
    assert p.cb == pytest.approx(4 / 9, rel=1e-3)
    rows = holtrop_mennen(p, [5, 10])
    assert all(r.rt > 0 for r in rows)


@pytest.mark.cad
def test_hull100_command(tmp_path):
    """The 100 ft hull at the DWL: the command and the values in docs/resistance.md."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    out = tmp_path / "r.json"
    assert main(["resistance", str(design), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2",
                 "--speeds", "9", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    p = d["used"]
    assert p["at"] == pytest.approx(0.522, abs=0.002)       # 150 mm of transom below the DWL
    assert p["abt"] == 0.0
    assert p["ie"] == pytest.approx(11.11, abs=0.05)
    assert p["S"] == pytest.approx(160.11, abs=0.05)
    (r,) = d["rows"]
    assert r["fn"] == pytest.approx(0.274, abs=0.001)
    assert r["rt"] == pytest.approx(7.60, abs=0.05)
