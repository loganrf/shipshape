from __future__ import annotations

import numpy as np
import pytest

from shipshape.frame import AxisMap
from shipshape.units import density


def test_identity():
    f = AxisMap()
    assert np.allclose(f.to_model([1, 2, 3]), [1, 2, 3])
    assert np.allclose(f.port, [0, 1, 0])


def test_test_model_axes():
    """The spec's test model: model +Y forward, +Z up, so port is model -X."""
    f = AxisMap(origin=[0, -500, 0], forward="+Y", up="+Z")
    assert np.allclose(f.port, [-1, 0, 0])
    p = f.to_model([1000, 200, 300])
    assert np.allclose(p, [-200, 500, 300])
    assert np.allclose(f.to_ship(p), [1000, 200, 300])


def test_tensor_round_trip():
    f = AxisMap(forward="-X", up="+Z")
    t = np.diag([1.0, 2.0, 3.0])
    s = f.tensor_to_ship(t)
    assert np.allclose(np.diag(s), [1.0, 2.0, 3.0])
    assert np.allclose(f.rotation @ s @ f.rotation.T, t)


def test_bad_axes():
    with pytest.raises(ValueError):
        AxisMap(forward="+X", up="+X")


def test_density():
    assert density("seawater") == 1.025
    assert density("1.0") == 1.0
    with pytest.raises(ValueError):
        density(7.8)
