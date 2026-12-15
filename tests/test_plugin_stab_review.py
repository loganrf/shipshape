"""`stab-gz` on a small body with a circular section (v0.5.2 review of a 5 kg report).

A horizontal cylinder (radius 40 mm, 1 m long) on the model origin: B moves on a circle about
the axis, so GZ = GM sin φ with GM the height of the axis above G. With KG = 0 (G on the axis),
GZ = 0 at all heels. The review found: "max at" and a pass for 2.2.3 with no positive GZ, a
largest GZ at the last heel with no flag, no warning for KG = 0, for a baseline that is not at the
keel or for a small craft under the IS Code.
"""

from __future__ import annotations

import math

import pytest

from test_plugin import run

pytestmark = pytest.mark.cad

R = 40.0       # mm
L = 1000.0     # mm
DISP = 0.0025  # t: about half the cylinder under water


@pytest.fixture(scope="module")
def pipe(cad):
    cad.call("solid.cylinder", radius=R, height=L, axis=[1, 0, 0], center=[0, 0, 0], body_name="Pipe")
    return "Pipe"


def _check(res, cid):
    return next(c for c in res["assessment"]["checks"] if c["id"] == cid)


def test_g_on_the_axis(cad, pipe):
    res = run(cad, "stab-gz", pipe, displacement_t=DISP, kg_m=0.0, forward="+X", heel_max_deg=80, heel_step_deg=10,
              note=True, draw_gz=True, draw_criteria=True)
    gz = [p["gz"] for p in res["curve"]["points"]]
    assert max(abs(g) for g in gz) < 1e-6
    c = _check(res, "2.2.3")
    assert c["flag"] == "undefined"
    assert c["value"] is None and c["passed"] is False
    w = " ".join(res["warnings"])
    assert "KG is 0 (G is on the baseline)" in w
    assert "is 0.040 m above the lowest point of the hull: set Origin to The model's extents (or Given here with origin z -40.0 mm)" in w
    assert "24 m" in w
    assert "angle of maximum GZ is not defined" in w


@pytest.mark.parametrize("last, flagged", [(80, True), (180, False)])
def test_g_below_the_axis(cad, pipe, last, flagged):
    gm = 0.02
    res = run(cad, "stab-gz", pipe, displacement_t=DISP, kg_m=-gm, forward="+X", heel_max_deg=last, heel_step_deg=10)
    for p in res["curve"]["points"]:
        assert p["gz"] == pytest.approx(gm * math.sin(math.radians(p["heel"])), abs=2e-6), p["heel"]
    c = _check(res, "2.2.3")
    edge = " ".join(res["warnings"])
    if flagged:
        assert c["flag"] == "edge" and _check(res, "2.2.2")["flag"] == "edge"
        assert c["value"] == pytest.approx(80, abs=1e-2)
        assert "lower limits" in edge
    else:
        assert c["flag"] == "" and _check(res, "2.2.2")["flag"] == ""
        assert c["value"] == pytest.approx(90, abs=0.5)
        assert "lower limits" not in edge
