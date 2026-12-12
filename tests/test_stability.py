"""Phase 2 solvers on the box barge: V-03 (equilibrium at trim and heel), the wall-sided GZ
(V-01), KN cross curves and the immersion angle of a point (ST-01 to ST-03, HS-05)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from conftest import BOX
from shipshape.hydrostatics import Hull
from shipshape.stability import deck_edge, equilibrium, gz_curve, kn_table

pytestmark = pytest.mark.cad

RHO = 1.025


@pytest.fixture(scope="module")
def barge(cad, bodies):
    return Hull(bodies=[bodies["box"]])


# -- V-03: draft within 1 mm, trim and heel within 0.05° ---------------------------------------

CASES = [
    # volume (m³), G (m, ship frame): LCG, TCG, KG
    (180.0, (10.0, 0.0, 2.0)),      # upright, even keel
    (180.0, (10.4, 0.0, 2.0)),      # trim by the head
    (180.0, (9.5, 0.0, 1.0)),       # trim by the stern
    (180.0, (10.0, 0.1, 2.0)),      # heel to port
    (180.0, (10.4, -0.08, 2.0)),    # trim and heel to starboard
    (90.0, (9.8, 0.05, 1.2)),       # a light condition
]


@pytest.mark.parametrize("volume, G", CASES)
def test_v03_equilibrium(cad, barge, volume, G):
    f = equilibrium(cad, barge, volume * RHO, *G)
    ex = BOX.equilibrium(volume, G)
    assert abs(f.draft - ex["draft"]) <= 1e-3
    assert abs(f.trim_angle - ex["trim_angle"]) <= 0.05
    assert abs(f.heel - ex["heel"]) <= 0.05
    # Beyond the gate: the solver is as good as the kernel.
    assert f.draft == pytest.approx(ex["draft"], abs=1e-6)
    assert f.trim == pytest.approx(ex["trim"], abs=1e-6)
    assert f.heel == pytest.approx(ex["heel"], abs=1e-5)
    assert f.volume == pytest.approx(volume, rel=1e-7)
    assert (f.lcb, f.tcb, f.vcb) == pytest.approx((ex["lcb"], ex["tcb"], ex["vcb"]), abs=1e-5)


def test_upright_gm(cad, barge):
    """GMt at an upright, even-keel position: KB + BMt − KG."""
    f = equilibrium(cad, barge, 180.0 * RHO, 10.0, 0.0, 2.0)
    T, B = 1.5, BOX.B / 1000
    assert f.gmt == pytest.approx(T / 2 + B**2 / (12 * T) - 2.0, abs=1e-6)


# -- GZ: wall-sided formula within 2 mm (V-01) ----------------------------------------------

HEELS = [0, 5, 10, 15, 20, 25, 30]  # the deck edge goes under at 26.57° at T = 1.5 m


@pytest.fixture(scope="module")
def box_gz(cad, barge):
    return gz_curve(cad, barge, 180.0 * RHO, 10.0, 0.0, 2.0, HEELS,
                    points={"deck_s": (10.0, -3.0, 3.0), "vent": (15.0, -2.0, 2.2), "port_rail": (10.0, 3.0, 3.0)})


def test_v01_gz_wall_sided(box_gz):
    for p in box_gz.points:
        if p.heel > 26.5:
            continue  # the deck edge is under: the formula does not apply
        ex = BOX.gz_wall_sided(1500, 2.0, p.heel)
        assert abs(p.gz - ex) <= 2e-3
        assert p.gz == pytest.approx(ex, abs=1e-6)
        assert p.trim == pytest.approx(0.0, abs=1e-6)


def test_immersion_angles(box_gz):
    """ST-03: a point goes under where the heeled waterplane reaches it."""
    # Wall-sided box: the waterplane turns about the centreline at the draft.
    deck = math.degrees(math.atan((3.0 - 1.5) / 3.0))
    vent = math.degrees(math.atan((2.2 - 1.5) / 2.0))
    assert box_gz.flooding["deck_s"] == pytest.approx(deck, abs=0.05)
    assert box_gz.flooding["vent"] == pytest.approx(vent, abs=0.05)
    assert box_gz.flooding["port_rail"] is None
    assert box_gz.first_immersion() == pytest.approx(vent, abs=0.05)


def test_deck_edge_points(cad, barge):
    pts = deck_edge(cad, barge, n=4)
    assert len(pts) == 10
    for name, (x, y, z) in pts.items():
        assert abs(y) == pytest.approx(3.0, abs=1e-6) and z == pytest.approx(3.0, abs=1e-6)
        assert (y > 0) == name.startswith("deck_p")


# -- KN (ST-02) -------------------------------------------------------------------------------

def test_kn_box(cad, barge):
    t = kn_table(cad, barge, [180.0 * RHO, 120.0 * RHO], [0, 10, 20])
    for i, T in enumerate([1500, 1000]):
        for j, heel in enumerate(t.heels):
            if math.tan(math.radians(heel)) <= min(2 * (3000 - T), 2 * T) / 6000:
                assert t.kn[i, j] == pytest.approx(BOX.gz_wall_sided(T, 0.0, heel), abs=1e-6)
        assert t.lcg[i] == pytest.approx(10.0, abs=1e-9)


def test_design_is_unchanged(cad, bodies, box_gz):
    m = cad.measure()
    assert sorted(m) == ["Barge", "Wigley"]
    assert m["Barge"].volume == pytest.approx(BOX.L * BOX.B * BOX.D)


def test_closed_form_is_consistent():
    """The box's closed-form equilibrium puts B on the vertical through G."""
    from shipshape.stability import up_vector

    G = (10.4, -0.08, 2.0)
    ex = BOX.equilibrium(180.0, G)
    u = up_vector(ex["trim_angle"], ex["heel"])
    d = np.array([ex["lcb"], ex["tcb"], ex["vcb"]]) - G
    assert np.linalg.norm(np.cross(d, u)) < 1e-12
