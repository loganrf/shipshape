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


def test_up_to_hull_speed():
    """--hull-speed: the classic hull speed 1.34 √LWL (ft) is the last speed."""
    from shipshape.resistance import hull_speed, up_to_hull_speed

    assert hull_speed(30.48) == pytest.approx(13.4)                  # 100 ft
    assert hull_speed(30.48) * 0.514444 / (9.80665 * 30.48) ** 0.5 == pytest.approx(0.399, abs=0.001)
    kept, vh, notes = up_to_hull_speed([2, 4, 6, 8, 10, 12, 14, 16], 30.48)
    assert (kept, vh) == ([2, 4, 6, 8, 10, 12, 13.4], 13.4) and len(notes) == 1
    assert up_to_hull_speed([2, 4, 13.4, 20], 30.48)[0] == [2, 4, 13.4]
    assert up_to_hull_speed([2, 4, 6], 30.48) == ([2, 4, 6], 13.4, [])   # nothing above: no change
    assert up_to_hull_speed([20], 30.48)[0] == [13.4]


def test_hull100_command_hull_speed(tmp_path):
    """The 100 ft hull with --hull-speed: LWL 29.4 m gives 13.16 kn as the last speed."""
    import json
    from pathlib import Path

    from shipshape.cli import main
    from shipshape.resistance import hull_speed

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    out = tmp_path / "r.json"
    assert main(["resistance", str(design), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2",
                 "--speeds", "10:16:2", "--hull-speed", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    vh = round(hull_speed(d["used"]["L"]), 2)
    assert d["hull_speed_kn"] == vh
    assert [r["speed"] for r in d["rows"]] == [10, 12, vh]


def test_hull100_command_speed_marks(tmp_path):
    """--cruise-speed and --top-speed: added to the speeds and given in "marked"."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    out = tmp_path / "r.json"
    assert main(["resistance", str(design), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2",
                 "--speeds", "8,10", "--cruise-speed", "9", "--top-speed", "10", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert [r["speed"] for r in d["rows"]] == [8, 9, 10]
    assert [m["name"] for m in d["marked"]] == ["Cruise", "Top"]
    assert d["marked"][0]["rt"] == d["rows"][1]["rt"] == pytest.approx(7.60, abs=0.05)


# -- phase 5, step R4: DSYHS and van Oortmerssen (RP-09, RP-10, V-08) -------------------------------

YACHT = Particulars(L=10.0, B=3.0, TF=0.5, TA=0.5, volume=5.6, lcb=-2.0, lcf=-6.0, cm=0.70, cwp=0.6,
                    S=25.0, rho=1025.0)


def test_dsyhs_table_row_by_hand():
    """Fn 0.40 is a row of Table 2: RR by hand from the a0..a7 of that row."""
    from shipshape.resistance import DSYHS_A, dsyhs_rr

    p = YACHT
    a = DSYHS_A[5]
    V = 5.6
    x = (0.52, V / (10 * 3 * 0.5 * 0.7), V ** (2 / 3) / 18.0, 0.3, 0.52 / 0.56, 6.0, 0.70)
    want = (a[0] + V ** (1 / 3) / 10.0 * sum(ai * xi for ai, xi in zip(a[1:], x))) * 1025.0 * 9.81 * V
    rr, notes = dsyhs_rr(p, 0.40)
    assert rr == pytest.approx(want, rel=1e-12)
    assert notes == []
    # Linear between rows, and the end rows.
    mid = dsyhs_rr(p, 0.425)[0]
    assert mid == pytest.approx((rr + dsyhs_rr(p, 0.45)[0]) / 2, rel=1e-12)
    assert "above 0.75" in dsyhs_rr(p, 0.8)[1][0]
    assert dsyhs_rr(p, 0.075)[0] == pytest.approx(dsyhs_rr(p, 0.15)[0] / 2, rel=1e-12)


def test_dsyhs_rows():
    from shipshape.resistance import KNOT, dsyhs

    (r,) = dsyhs(YACHT, [6.0])
    v = 6.0 * KNOT
    assert r.rn == pytest.approx(v * 7.0 / YACHT.nu)
    assert r.k1 == 1.0 and r.ra == 0.0 and r.rb == 0.0
    assert r.rf == pytest.approx(0.5 * 1025 * v * v * 25.0 * r.cf / 1e3)
    assert r.rt == pytest.approx(r.rf + r.rapp + r.rw)
    assert r.fn == pytest.approx(v / math.sqrt(9.81 * 10.0))
    assert not any("outside" in n for n in r.notes)        # the test yacht is inside Table 1
    wide = Particulars(**{**YACHT.__dict__, "cm": 0.9})
    assert any("Cm" in n for n in dsyhs(wide, [6.0])[0].notes)


def test_oortmerssen_by_hand():
    """RR from Table II of van Oortmerssen (1971) at one point, by hand."""
    from shipshape.resistance import KNOT, OORTMERSSEN_D, oortmerssen

    p = Particulars(L=25.0, B=7.0, TF=2.5, TA=2.5, volume=200.0, lcb=-3.0, cm=0.85, cwp=0.8, S=200.0, ie=25.0)
    cp = p.cp
    cwl = 25.0 * 25.0 / 7.0
    x = (1, -3, 9, cp, cp * cp, 25 / 7, (25 / 7) ** 2, cwl, cwl * cwl, 7 / 2.5, (7 / 2.5) ** 2, 0.85)
    c = [sum(OORTMERSSEN_D[k][i] * x[k] for k in range(12)) / 1000 for i in range(4)]
    m = 0.14347 * cp ** -2.1976
    (r,) = oortmerssen(p, [10.0])
    fn = 10 * KNOT / math.sqrt(9.81 * 25)
    f2 = fn ** -2
    rr = 1025 * 9.81 * 200 * (c[0] * math.exp(-m * f2 / 9) + math.exp(-m * f2) * (c[1] + c[2] * math.sin(f2) + c[3] * math.cos(f2)))
    assert r.rw == pytest.approx(rr / 1e3, rel=1e-12)
    assert r.ra == pytest.approx(0.5 * 1025 * (10 * KNOT) ** 2 * 200 * 0.00035 / 1e3)
    assert r.rt == pytest.approx(r.rf + r.rapp + r.rw + r.ra)
    assert r.notes == []
    assert "above 0.5" in oortmerssen(p, [20.0])[0].notes[-1]


def test_method_names():
    from shipshape.resistance import METHODS, resistance

    assert set(METHODS) == {"holtrop", "dsyhs", "oortmerssen"}
    with pytest.raises(ValueError, match="method"):
        resistance(YACHT, [5.0], "savitsky")
