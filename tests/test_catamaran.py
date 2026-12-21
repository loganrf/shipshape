"""The catamaran test hull (v0.9.0): two Wigley demihulls, 0.8 m apart, with no cross deck.

Hydrostatics and the initial stability have closed forms (``testbodies.Catamaran.exact``: two
demihulls with the parallel-axis term for IT). The resistance of a multihull of equal hulls is
n × the resistance of one demihull, with no interference term (``resistance.demihulls``).
"""

from __future__ import annotations

import json
import math

import pytest

from shipshape.hydrostatics import Hull, upright
from shipshape.resistance import Particulars, demihulls
from shipshape.testbodies import Catamaran, Wigley

CAT = Catamaran(Wigley(L=2000, B=200, T=100, D=300), s=800)
BODIES = ["Port hull", "Starboard hull"]
RHO = 1.025


def test_demihulls_by_hand():
    """Two equal parts: B, volume, S, Am and Awp of one demihull; unequal or touching parts: no change."""
    p = Particulars(L=2.0, B=1.0, TF=0.1, TA=0.1, volume=0.04, lcb=0.0, cm=0.3, cwp=0.25, S=1.2, sapp=0.1, ie=5.0)
    q, notes = demihulls(p, [(0.3, 0.5, 1.0), (-0.5, -0.3, 1.0), (0.32, 0.48, 0.0)])
    assert q.hulls == 2 and q.B == pytest.approx(0.2) and q.volume == pytest.approx(0.02)
    assert q.S == pytest.approx(0.6) and q.sapp == pytest.approx(0.05) and q.ie is None
    assert q.cm * q.B * q.T == pytest.approx(p.cm * p.B * p.T / 2)          # Am of one demihull
    assert q.cwp * q.L * q.B == pytest.approx(p.cwp * p.L * p.B / 2)        # Awp of one demihull
    assert "2 equal hulls (0.800 m apart" in notes[0]
    r, notes = demihulls(p, [(0.3, 0.5, 1.0), (-0.5, -0.3, 1.1)])
    assert r is p and "unequal volumes" in notes[0]
    assert demihulls(p, [(-0.5, 0.0, 1.0), (0.0, 0.5, 1.0)]) == (p, [])


@pytest.fixture(scope="module")
def cat(tmp_path_factory):
    from shipshape.cad import Cad

    d = tmp_path_factory.mktemp("cat")
    design = d / "cat.sc"
    with Cad.headless(allow_paths=[d]) as c:
        for step in CAT.write_steps(d):
            c.insert_step(step)
        c.save(design)
    with Cad.headless(design=design, allow_paths=[d]) as c:
        yield c, design


@pytest.mark.cad
@pytest.mark.parametrize("draft", [0.05, 0.1, 0.2])
def test_hydrostatics(cat, draft):
    """The closed forms, at drafts below, at and above the design draft (wall sides above T)."""
    cad, _ = cat
    (r,) = upright(cad, Hull(bodies=BODIES), [draft])
    ex = CAT.exact(draft * 1000)
    assert r.volume == pytest.approx(ex["volume"], rel=1e-6)
    for k in ("kb", "awp", "lcb", "lcf", "it", "il", "bmt", "bml", "lwl", "bwl", "am", "cb", "cp", "cm", "cwp"):
        assert getattr(r, k) == pytest.approx(ex[k], rel=1e-6), k
    assert r.tcb == pytest.approx(0, abs=1e-9) and not r.notes


@pytest.mark.cad
def test_initial_stability(cat):
    """GMt = KB + BMt − KG upright, and GZ ≈ GMt sin φ at a small heel."""
    from shipshape.stability import equilibrium, gz_curve

    cad, _ = cat
    hull = Hull(bodies=BODIES)
    ex = CAT.exact(100)
    disp, kg = ex["volume"] * RHO, 0.30
    f = equilibrium(cad, hull, disp, 1.0, 0.0, kg)
    assert f.draft_ap == pytest.approx(0.1, abs=1e-6) and f.draft_fp == pytest.approx(0.1, abs=1e-6)
    gm = ex["kb"] + ex["bmt"] - kg
    assert f.gmt == pytest.approx(gm, rel=1e-6)
    curve = gz_curve(cad, hull, disp, 1.0, 0.0, kg, [0, 1, 2, 5, 10, 20, 30, 40])
    gz = {p.heel: p.gz for p in curve.points}
    assert gz[0] == pytest.approx(0, abs=1e-9)
    assert gz[1] == pytest.approx(gm * math.sin(math.radians(1)), rel=2e-3)
    # A catamaran: GZ rises to its largest value near the heel where the windward hull comes
    # out (draft 0.1 m at 0.4 m from the centre: atan(0.1/0.4) = 14°), then falls.
    peak = max(gz, key=gz.get)
    assert 10 <= peak <= 20 and gz[40] < gz[peak]


@pytest.mark.cad
def test_resistance_is_two_demihulls(cat, tmp_path):
    """The CLI: the catamaran gives 2 × the rows of one demihull alone, with the multihull note."""
    from shipshape.cli import main

    _, design = cat
    base = ["resistance", str(design), "--forward", "+X", "--draft", "0.1", "--speeds", "1:5:2"]
    one, two = tmp_path / "one.json", tmp_path / "two.json"
    assert main([*base, "--hull", "Port hull", "--ie-formula", "--out", str(one)]) == 0
    assert main([*base, "--hull", *BODIES, "--out", str(two)]) == 0
    a, b = json.loads(one.read_text()), json.loads(two.read_text())
    assert b["used"]["hulls"] == 2 and b["used"]["B"] == pytest.approx(0.2, rel=1e-6)
    for k in ("L", "volume", "cm", "cwp", "S", "ie_formula"):
        assert b["used"][k] == pytest.approx(a["used"][k], rel=1e-9), k
    for x, y in zip(a["rows"], b["rows"], strict=True):
        for k in ("rf", "rw", "rt", "pe"):
            assert y[k] == pytest.approx(2 * x[k], rel=1e-9), k
        assert y["ct"] == pytest.approx(x["ct"], rel=1e-9)
    notes = " | ".join(b["measured"]["notes"])
    assert "a multihull of 2 equal hulls (0.800 m apart" in notes and "does not narrow" not in notes
