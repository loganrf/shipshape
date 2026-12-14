"""Phase 5, step R3: propulsion (spec RP-04 to RP-06, gate V-06 for w, t, ηR and η0)."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from shipshape.propulsion import (EXAMPLE_1982_PROPELLER, EXAMPLE_1982_PROPULSION, Fuel, Propeller, holtrop_factors,
                                  keller, kt_kq, propulsion, scale_correction)
from shipshape.resistance import EXAMPLE_1982, holtrop_mennen

P = EXAMPLE_1982_PROPULSION
#: docs/propulsion.md: the 100 ft hull at 9 kn, twin screw, both shafts (kW).
PB_100FT_9KN = 58.33


def test_bseries_coefficients():
    """B4-70, P/D 1.0: values of the open-water chart, and the term counts (39 KT, 47 KQ)."""
    from shipshape.propulsion import KQ_TERMS, KT_TERMS

    assert (len(KT_TERMS), len(KQ_TERMS)) == (39, 47)
    kt, kq = kt_kq(0.0, 1.0, 0.70, 4)
    assert kt == pytest.approx(0.4547, abs=1e-4) and 10 * kq == pytest.approx(0.6754, abs=1e-4)
    kt, kq = kt_kq(0.9, 1.0, 0.70, 4)
    assert 0.6 * kt == pytest.approx(0.0483, abs=1e-3)
    assert 0.9 * kt / (2 * math.pi * kq) == pytest.approx(0.681, abs=0.002)


def test_scale_correction_raises_efficiency():
    dkt, dkq = scale_correction(1.0, 0.7, 4, 8.0)
    assert dkt > 0 and dkq > 0 and dkq / 0.0331 > dkt / 0.1878


def test_v06_keller_and_factors():
    """The 1982 example at 25 kn: Keller AE/A0, w, t and ηR."""
    (row,) = holtrop_mennen(EXAMPLE_1982, [25.0])
    ear = keller(P["thrust"], 8.0, 4, 10.0 - 4.2, 0.2)
    assert ear == pytest.approx(0.7393, abs=5e-4)
    f = holtrop_factors(EXAMPLE_1982, row, EXAMPLE_1982_PROPELLER, 1.0, ear)
    assert f.w == pytest.approx(P["w"], rel=0.005)
    assert f.t == pytest.approx(P["t"], abs=1e-4)
    assert f.etar == pytest.approx(P["etar"], abs=1e-4)


def test_v06_operating_point():
    """At the paper's rpm: thrust, η0 and PS within 1 %."""
    rows = holtrop_mennen(EXAMPLE_1982, [25.0])
    r = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=P["n_hz"] * 60))
    (q,) = r.points
    assert r.ear == pytest.approx(0.739, abs=1e-3)
    assert q.thrust == pytest.approx(P["thrust"], rel=0.002)
    assert q.eta0 == pytest.approx(P["eta0"], rel=0.01)
    assert q.ps_kw == pytest.approx(P["ps_kw"], rel=0.01)
    assert q.rpm == pytest.approx(P["n_hz"] * 60, rel=1e-6)
    assert r.notes == [] and q.notes == []


def test_pitch_choices_and_notes():
    rows = holtrop_mennen(EXAMPLE_1982, [15.0, 20.0, 25.0])
    best = propulsion(EXAMPLE_1982, rows, EXAMPLE_1982_PROPELLER)
    at_rpm = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=99.564))
    assert best.points[-1].eta0 >= at_rpm.points[-1].eta0 - 1e-9
    fixed = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, pd=1.0, ear=0.7))
    assert fixed.pd == 1.0 and fixed.ear == 0.7
    assert "risk of cavitation" in fixed.points[-1].notes[0]
    # A fixed pitch: rpm goes up with speed, J about the same.
    rpm = [q.rpm for q in fixed.points]
    assert rpm == sorted(rpm)
    with pytest.raises(ValueError, match="no P/D"):
        propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=400.0))
    with pytest.raises(ValueError, match="above the waterline"):
        propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, hub=11.0))


def test_twin_screw_and_range():
    rows = holtrop_mennen(EXAMPLE_1982, [20.0])
    prop = Propeller(D=6.0, count=2, hub=3.2, rpm=110.0, eta_g=0.97)
    r = propulsion(EXAMPLE_1982, rows, prop, fuel=Fuel(mass=2000.0, sfc=180.0, reserve=10.0, margin=15.0))
    (q,) = r.points
    cb, cp, D = EXAMPLE_1982.cb, EXAMPLE_1982.cp, 6.0
    bt = math.sqrt(EXAMPLE_1982.B * EXAMPLE_1982.T)
    assert q.t == pytest.approx(0.325 * cb - 0.1885 * D / bt, abs=1e-12)
    assert q.etar == pytest.approx(0.9737 + 0.111 * (cp + 0.0225 * 0.75) - 0.06325 * r.pd, abs=1e-12)
    assert q.thrust == pytest.approx(q.rt / (1 - q.t) / 2, rel=1e-9)
    assert q.pb_kw == pytest.approx(q.pe / q.etad / 0.99 / 0.97, rel=1e-9)
    assert q.fuel_kg_h == pytest.approx(q.pb_kw * 1.15 * 0.180, rel=1e-9)
    assert q.range_nm == pytest.approx(2000e3 * 0.9 / q.fuel_kg_h * 20.0, rel=1e-9)
    assert q.rpm == pytest.approx(110.0, rel=1e-6)


@pytest.mark.cad
def test_hull100_command(tmp_path):
    """The 100 ft hull at "Full load departure", twin screw, D 0.9 m, 300 rpm at 9 kn
    (docs/propulsion.md). The fuel comes from the FO tanks of the condition."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    root = Path(__file__).parents[1]
    out = tmp_path / "p.json"
    assert main(["propulsion", str(root / "tests" / "data" / "hull-100ft.sc"), "--hull", "Hull", "--forward", "+Y",
                 "--loading", str(root / "examples" / "hull-100ft" / "loading.json"),
                 "--condition", "Full load departure", "--speeds", "8,9,10", "--D", "0.9", "--hub", "0.55",
                 "--screws", "2", "--rpm", "300", "--design-speed", "9", "--eta-g", "0.92",
                 "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert d["fuel"]["mass"] == pytest.approx(8.108, abs=0.005)
    r = d["result"]
    q = r["points"][1]
    assert q["speed"] == 9 and q["rpm"] == pytest.approx(300.0, rel=1e-6)
    assert q["rt"] == pytest.approx(7.44, abs=0.01)
    assert q["pb_kw"] == pytest.approx(PB_100FT_9KN, rel=0.005)
