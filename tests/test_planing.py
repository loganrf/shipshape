"""Savitsky (1964) planing hull resistance."""

import math

import pytest

from shipshape.cli import main
from shipshape.planing import Planing, cl0_of, lam_of, savitsky

FT, LB = 0.3048, 0.45359237e-3   # m, t


def example():
    """Savitsky (2009), "The effect of bottom warp on the performance of planing hulls", SNAME
    New York section, March 2009: 32 ft monohull, 10 000 lb, chine beam 7.8 ft, deadrise 12.5°,
    LCG 14.4 ft forward of the transom, no roughness allowance, simple case."""
    return Planing(displacement=10000 * LB, beam=7.8 * FT, deadrise=12.5, lcg=14.4 * FT, dcf=0.0)


def test_published_example():
    # Printed: 20 kn τ ≈ 3°, RT/Δ ≈ 0.10; 40 kn τ = 2°, RT/Δ = 0.20; 60 kn τ ≈ 1°, RT/Δ ≈ 0.35.
    rows = {r.speed: r for r in savitsky(example(), [20, 40, 60])}
    assert rows[40].clb == pytest.approx(0.036, abs=0.001)       # printed CLβ 0.036 at 40 kn
    assert rows[20].tau == pytest.approx(3.0, abs=0.25) and rows[20].rt_w == pytest.approx(0.10, rel=0.1)
    assert rows[40].tau == pytest.approx(2.0, abs=0.1) and rows[40].rt_w == pytest.approx(0.20, rel=0.06)
    assert rows[60].tau == pytest.approx(1.0, abs=0.25) and rows[60].rt_w == pytest.approx(0.35, rel=0.06)
    # The simple case: the centre of pressure is at G.
    assert rows[40].lp == pytest.approx(14.4 * FT, rel=1e-6)


def test_lift_equations():
    assert cl0_of(0.036, 0) == 0.036
    c = cl0_of(0.036, 12.5)
    assert c - 0.0065 * 12.5 * c ** 0.6 == pytest.approx(0.036, rel=1e-9)
    lam = lam_of(c, 2.0, 4.26)
    assert 2.0 ** 1.1 * (0.012 * lam ** 0.5 + 0.0055 * lam ** 2.5 / 4.26 ** 2) == pytest.approx(c, rel=1e-9)


def test_general_case():
    # With a = f = 0 and ε = 0 the trim is that of the simple case. Only the thrust direction
    # changes RT: along the keel in place of horizontal.
    p = example()
    a0 = p.beam * math.tan(math.radians(p.deadrise)) / 4
    gen = Planing(**{**p.as_dict(), "vcg": a0})
    s, g = savitsky(p, [40])[0], savitsky(gen, [40])[0]
    assert g.tau == pytest.approx(s.tau, abs=1e-6)
    assert g.rt == pytest.approx(s.rt, rel=0.01)
    # A thrust line below G (f > 0) pushes the bow up: more trim.
    up = savitsky(Planing(**{**p.as_dict(), "vcg": a0, "f": 0.3}), [40])[0]
    assert up.tau > g.tau


def test_notes_and_no_trim():
    rows = savitsky(example(), [8, 40])
    assert any("not planing" in n for n in rows[0].notes)
    far = savitsky(Planing(**{**example().as_dict(), "lcg": 40.0}), [40])[0]
    assert far.tau is None and "no trim" in far.notes[-1]


def test_cli(tmp_path, capsys):
    out = tmp_path / "p.csv"
    assert main(["planing", "--displacement", str(10000 * LB), "--lcg", str(14.4 * FT), "--beam", str(7.8 * FT),
                 "--deadrise", "12.5", "--dcf", "0", "--speeds", "40", "--out", str(out)]) == 0
    head, row = out.read_text().splitlines()[:2]
    assert head.startswith("speed,cv,tau")
    assert float(row.split(",")[2]) == pytest.approx(1.99, abs=0.01)
