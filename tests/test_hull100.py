"""Q-07 on the real 100 ft hull (``tests/data/hull-100ft.sc``), checked against a clipped mesh.

The hull is a loft through 11 station sketches: one smooth spline face for the bottom and sides
(no chine edges), a flat transom whose lowest point is 1050 mm above the baseline, a flat deck at
3048 mm and a small flat at the bow. The DWL is 1200 mm. Model axes: forward +Y, up +Z, with
the transom at Y = 0.

At 0.1 m, SolidCraft 0.62's kernel refuses the waterplane cut, also 0.01 mm off it (R-03); the
solver cuts the hull in two on the centreplane first (R-03, second retry). At 1.05 m the waterplane touches the
transom at one point.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from shipshape.meshcheck import KEYS, hydro, richardson
from shipshape.cad import Cad
from shipshape.frame import AxisMap
from shipshape.hydrostatics import Hull, upright

pytestmark = pytest.mark.cad

DESIGN = Path(__file__).parent / "data" / "hull-100ft.sc"
HULL = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))


@pytest.fixture(scope="module")
def hull_cad():
    with Cad.headless(design=DESIGN, allow_paths=[DESIGN.parent]) as c:
        yield c


def test_hull_shape(hull_cad):
    (b,) = hull_cad.measure().values()
    assert b.name == "Hull" and b.closed
    assert np.allclose(b.bbox_max - b.bbox_min, [6705.7, 30480, 3050.1], atol=0.5)
    assert sorted(f.name for f in hull_cad.faces("Hull")) == ["F12:end", "F12:side:l1", "F12:side:s1", "F12:start"]
    assert hull_cad.parameters()["DWL"]["value"] == 1200.0


# The largest difference (%) from the mesh check found at each draft, rounded up.
TOLERANCE = {0.1: 0.5, 1.05: 0.1, 1.2: 0.1}


def test_against_mesh(hull_cad):
    before = {n: b.volume for n, b in hull_cad.measure().items()}
    rows = upright(hull_cad, HULL, list(TOLERANCE))
    assert {n: b.volume for n, b in hull_cad.measure().items()} == before  # the scratch work is undone
    assert any("cut in two" in n for n in rows[0].notes) or not rows[0].notes
    meshes = []
    for tol in (2.0, 4.0):
        m = hull_cad.call("model.mesh", body="Hull", tolerance=tol)
        meshes.append((np.array(m["positions"], dtype=float), np.array(m["triangles"])))
    for row in rows:
        T = row.draft * 1000
        ref = richardson(hydro(*meshes[0], T), hydro(*meshes[1], T))
        for k in KEYS:
            assert getattr(row, k) == pytest.approx(ref[k], rel=TOLERANCE[row.draft] / 100), (row.draft, k)
        assert abs(row.tcb) < 1e-6 and abs(row.tcf) < 1e-6


def test_dwl_values(hull_cad):
    """The table at the DWL, for the report. These are B-rep values; the mesh agrees to 0.07 %."""
    (r,) = upright(hull_cad, HULL, [1.2])
    assert r.displacement == pytest.approx(113.42, abs=0.01)  # t, seawater 1.025 t/m³
    assert r.lcb == pytest.approx(13.898, abs=1e-3)           # m from the transom
    assert r.kb == pytest.approx(0.729, abs=1e-3)
    assert r.kmt == pytest.approx(3.516, abs=1e-3)
    assert r.tpc == pytest.approx(1.379, abs=1e-3)
    assert r.lwl == pytest.approx(29.024, abs=1e-3) and r.bwl == pytest.approx(5.944, abs=1e-3)
    assert not r.notes


# -- Phase 2: heeled waterplanes on the real hull ---------------------------------------------

def test_gz_against_mesh(hull_cad):
    """ST-01 on the 100 ft hull: a GZ curve to 80° with free trim, each heeled waterplane checked
    against a clipped mesh, and the performance target (16 angles in less than 2 min)."""
    from shipshape.meshcheck import submerged
    from shipshape.stability import earth_axes, gz_curve, up_vector

    G = np.array([13.9, 0.0, 1.6])
    heels = list(range(0, 85, 5))
    c = gz_curve(hull_cad, HULL, 113.42, *G, heels)
    assert c.seconds < 120 * len(heels) / 16
    meshes = []
    for tol in (2.0, 4.0):
        m = hull_cad.call("model.mesh", body="Hull", tolerance=tol)
        meshes.append((np.array(m["positions"], dtype=float), np.array(m["triangles"])))
    fr = HULL.frame
    for p in c.points:
        u = up_vector(p.trim_angle, p.heel)
        origin = fr.to_model((np.array([c.x_ref, 0.0, 0.0]) + p.level * u) * 1000)
        (v1, b1), (v2, b2) = (submerged(P, T, origin, fr.dir_to_model(u)) for P, T in meshes)
        V, B = 2 * v1 - v2, fr.to_ship(2 * b1 - b2) / 1000
        _, h = earth_axes(u)
        assert V / 1e9 == pytest.approx(113.42 / 1.025, rel=5e-4), p.heel
        assert float((B - G) @ h) == pytest.approx(p.gz, abs=2e-3), p.heel
    gz = c.gz
    assert gz[0] == pytest.approx(0, abs=1e-6) and gz.max() > 0.5
    assert np.all(gz[1:] > 0)


def test_v04_station_integration(hull_cad):
    """V-04: station integration (Simpson) from a table of offsets agrees with the exact B-rep
    at the DWL: ∇ within 0.5 %, GM within 2 % (KG = 1.6 m)."""
    from shipshape.offsets import offsets, station_grid, station_hydrostatics

    xs, zs = station_grid(hull_cad, HULL, 20, 50.0, 1200.0)
    off = offsets(hull_cad, HULL, xs, zs)
    s = station_hydrostatics(off, 1200.0)
    (r,) = upright(hull_cad, HULL, [1.2])
    assert s.volume == pytest.approx(r.volume, rel=5e-3)
    assert s.kmt - 1.6 == pytest.approx(r.kmt - 1.6, rel=2e-2)
    assert s.lcb == pytest.approx(r.lcb, abs=0.05) and s.kb == pytest.approx(r.kb, abs=5e-3)
    assert off.hb.max() * 2 == pytest.approx(r.bwl * 1000, rel=1e-3)


def test_waterline_range(hull_cad):
    """HS-08 at even keel: each waterline has the upright table's volume, LWL and BWL at its draft."""
    from shipshape.waterlines import waterline_range

    wr = waterline_range(hull_cad, HULL, 80, 120, 40)
    rows = upright(hull_cad, HULL, [r.draft_mid for r in wr.rows])
    for w, u in zip(wr.rows, rows):
        assert w.volume == pytest.approx(u.volume, rel=1e-7)
        assert w.draft_ap == pytest.approx(w.draft_fp, abs=1e-9)
        assert w.lwl == pytest.approx(u.lwl, abs=1e-3)
        assert w.bwl == pytest.approx(u.bwl, abs=1e-3)


def test_nudged_cut(hull_cad):
    """At 47.88 mm, SolidCraft 0.62 refuses the waterplane cut and takes it 0.01 mm higher (R-03).
    The pieces of the moved cut still count as under the waterplane. The volume is the spike
    plugin's (cut in halves first): 0.6911 m³."""
    (row,) = upright(hull_cad, HULL, [0.04788413700318199])
    assert any("R-03" in n for n in row.notes)
    assert row.volume == pytest.approx(0.691113, rel=2e-3)
    assert row.awp > 0
