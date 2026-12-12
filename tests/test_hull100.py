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

from meshcheck import KEYS, hydro, richardson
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
