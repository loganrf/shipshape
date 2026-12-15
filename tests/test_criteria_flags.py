"""The criteria flags (v0.5.2 review of a small-body GZ report): no positive GZ, and a largest GZ
at the last heel. Pure Python, no CAD."""

import math

import numpy as np

from shipshape.criteria import assess


def _check(a, cid):
    return next(c for c in a.checks if c.id == cid)


def test_zero_gz_has_no_angle_of_max():
    # A circular section with G at its centre: GZ is 0 (with noise) at all heels.
    heels = np.arange(0, 81, 5.0)
    gz = np.where(np.arange(len(heels)) % 2, 3e-9, 0.0)
    a = assess(heels, gz, 0.0)
    c = _check(a, "2.2.3")
    assert c.flag == "undefined"
    assert math.isnan(c.value)
    assert not c.passed and not a.passed
    assert "not defined" in c.detail


def test_maximum_at_the_last_heel_is_flagged():
    # G 0.050 m below the centre of a circular section: GZ = 0.05 sin φ, largest at 90°.
    def run(end):
        heels = np.arange(0, end + 1, 5.0)
        return assess(heels, 0.05 * np.sin(np.radians(heels)), 0.05)

    a = run(80)
    assert _check(a, "2.2.2").flag == "edge"
    c = _check(a, "2.2.3")
    assert c.flag == "edge" and abs(c.value - 80) < 1e-3 and c.passed
    a = run(180)
    assert _check(a, "2.2.2").flag == ""
    c = _check(a, "2.2.3")
    assert c.flag == "" and abs(c.value - 90) < 0.2
    # The values of the GZ check: 0.05 sin φ (the review's table).
    assert abs(_check(a, "2.2.2").value - 0.05) < 1e-4
    assert abs(_check(a, "2.2.1.1").value - 0.05 * (1 - math.cos(math.radians(30)))) < 1e-5
