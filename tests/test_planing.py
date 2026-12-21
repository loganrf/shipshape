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


def test_blount_fox_factor():
    """M of Blount and Fox (1976) by hand: LCG/b 1.846, Fn∇ 1.28 and 3.0."""
    from shipshape.planing import blount_fox

    r = 14.4 / 7.8
    hand = 0.98 + 2 * r ** 1.45 * math.exp(-2 * 0.43) - 3 * r * math.exp(-3 * 0.43)
    assert blount_fox(r, 1.28) == pytest.approx(hand) == pytest.approx(1.514, abs=0.002)
    assert blount_fox(r, 3.0) == pytest.approx(1.04, abs=0.01)      # goes to 0.98 at high speed


def test_porpoising_limit():
    """The limit curves at β 0°, 10° and 20° are the cubic fits; between them, quadratic."""
    from shipshape.planing import tau_crit

    x = 0.2
    clb = 2 * x * x
    assert tau_crit(clb, 0) == pytest.approx(-376.37 * x ** 3 + 329.74 * x ** 2 - 38.485 * x + 1.3415)
    assert tau_crit(clb, 10) == pytest.approx(-356.05 * x ** 3 + 314.36 * x ** 2 - 41.674 * x + 3.5786)
    assert tau_crit(clb, 20) == pytest.approx(-254.51 * x ** 3 + 239.65 * x ** 2 - 23.936 * x + 3.0195)
    assert tau_crit(clb, 0) < tau_crit(clb, 12.5) < tau_crit(clb, 20)   # more deadrise, higher limit


def test_hump_and_porpoising_rows():
    """The published example: Fn∇, M, RT B-F and the porpoising check on the rows."""
    p = Planing(displacement=10000 * LB, beam=7.8 * FT, deadrise=12.5, lcg=14.4 * FT, dcf=0.0)
    slow, r20, r40, r60 = savitsky(p, [10, 20, 40, 60])
    assert slow.m_bf == pytest.approx(1.52, abs=0.01) and slow.rt_bf == pytest.approx(slow.m_bf * slow.rt)
    assert slow.tau_crit is None and any("no porpoising check" in n for n in slow.notes)
    assert r20.fnv == pytest.approx(r20.speed * 1852 / 3600 / math.sqrt(9.81 * (p.displacement * 1000 / p.rho) ** (1 / 3)))
    assert r20.porpoising is False and r40.porpoising is False
    assert r60.tau_crit == pytest.approx(2.36, abs=0.02) and r60.porpoising is False
    assert any("extrapolated" in n for n in r60.notes)
    # Move G aft: the trim goes up and passes the limit.
    aft = savitsky(Planing(displacement=10000 * LB, beam=7.8 * FT, deadrise=12.5, lcg=6.0 * FT, dcf=0.0), [40])[0]
    assert aft.tau > r40.tau and aft.porpoising is True
    assert any("porpoising limit" in n for n in aft.notes)


# The dynamic porpoising check (v0.9.0): Faltinsen (2005), section 9.4.1, as coded in OpenPlaning.
# OpenPlaning README (v0.4.9): the Savitsky (1976) example boat, 13.07 m/s, 827 400 N, b 7.315 m,
# LCG 10.67 m, VCG b/7, r_g 6.095 m, β 15°, with its running geometry and its EOM matrices.
OP_M = [[501800.8, 67648.82], [67648.82, 2.046024e+07]]
OP_B = [[447299.8, -8182636], [3078703, 2.909537e+07]]
OP_C = [[1325673, -2390482], [4940227, 5.375431e+07]]


def test_modes_of_the_published_matrices():
    from shipshape.planing import modes
    roots = modes(OP_M, OP_B, OP_C)
    worst = max(r.real for r in roots)
    assert worst < 0
    assert 3 / -worst == pytest.approx(7.097941, rel=1e-5)   # printed: settling time 7.097941 s
    assert sorted(round(abs(r.imag), 6) for r in roots) == pytest.approx([0.830565, 0.830565, 2.504827, 2.504827], abs=1e-5)


def test_added_mass_and_damping_of_the_published_example():
    from shipshape.planing import Row, eom
    p = Planing(displacement=827400 / 9.8066 / 1000, beam=7.315, deadrise=15, lcg=10.67, vcg=7.315 / 7, rho=1025.87,
                r_g=6.095)
    # The printed running state: τ 2.878945°, λ 3.199428, LK 28.69256 m, LC 17.67617 m.
    row = Row(25.4, 0, 0, 0, 2.878945, 3.199428, None, 28.69256, 17.67617, *([None] * 9))
    M, B, _ = eom(p, row, 13.07)
    for got, want in ((M, OP_M), (B, OP_B)):
        for i in range(2):
            for j in range(2):
                assert got[i][j] == pytest.approx(want[i][j], rel=1e-5), (i, j)


def test_dynamic_check():
    p = Planing(**{**example().as_dict(), "vcg": 0.6, "r_g": 0.25 * 32 * FT})
    rows = savitsky(p, [20, 40, 60])
    assert all(r.dyn_stable and r.settling > 0 for r in rows)
    # G far aft: a heave-pitch mode grows at 40 kn, although the trim is below the Day-Haag limit.
    aft = savitsky(Planing(**{**p.as_dict(), "lcg": 10 * FT}), [40])[0]
    assert aft.dyn_stable is False and aft.settling is None and not aft.porpoising
    assert any("grows" in n for n in aft.notes)
    # No VCG (simple case) or a flat bottom: no check, with a note.
    simple = savitsky(Planing(**{**example().as_dict(), "r_g": 2.4}), [40])[0]
    assert simple.dyn_stable is None and any("give the VCG" in n for n in simple.notes)
    flat = savitsky(Planing(**{**p.as_dict(), "deadrise": 2.0}), [40])[0]
    assert flat.dyn_stable is None and any("outside 4° to 40°" in n for n in flat.notes)
    # No radius of gyration: no check and no note.
    assert savitsky(example(), [40])[0].dyn_stable is None
