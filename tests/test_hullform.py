"""Hull form setup (HF-01 to HF-06, HF-11) in a headless SolidCraft."""

from __future__ import annotations

import numpy as np
import pytest

from shipshape.cad import Cad, CadError
from shipshape.frame import AxisMap
from shipshape.hullform import FOLDER, PlaneSet, Principal, setup, sheer_expression, update

DIMS = Principal(loa=30.48, lwl=29.0, lbp=29.0, beam=6.7, bwl=6.0, depth=3.05, draft=1.2, sheer_ap=3.3, sheer_fp=3.8)
PLANES = PlaneSet(n=10, half_ends=True, waterlines=[0.5, 1.0, 2.0], buttocks=[1.0, 2.0])


def test_principal_checks():
    with pytest.raises(ValueError, match="draft must be less than the depth"):
        Principal(loa=10, lwl=9, lbp=9, beam=3, bwl=2.8, depth=1.0, draft=1.2)
    with pytest.raises(ValueError, match="BWL"):
        Principal(loa=10, lwl=9, lbp=9, beam=3, bwl=3.2, depth=2, draft=1)
    p = Principal(loa=10, lwl=9, lbp=9, beam=3, bwl=2.8, depth=2, draft=1)
    assert p.sheer_ap == p.sheer_fp == 2
    values, _ = p.parameters()
    assert values["ss_LBP"] == "9 m" and values["ss_stem_rake"] == "0 deg"


def test_station_names():
    st = PlaneSet(n=10, half_ends=True).stations()
    names = [n for n, _ in st]
    assert names[:3] == ["St00", "St00_5", "St01"]
    assert names[-2:] == ["St09_5", "St10"]
    assert len(st) == 15


def test_sheer_expression_ends():
    assert sheer_expression(0.0) == "(ss_sheer_AP)"
    assert sheer_expression(1.0) == "(ss_sheer_FP)"
    assert sheer_expression(0.5) == "(ss_D)"


def _box_points(cad: Cad, sketch: int) -> np.ndarray:
    si = cad.call("sketch.inspect", sketch=sketch)
    assert si["dof"] == 0
    return np.array([p["world"] for p in si["points"] if p["id"] != "origin"])


@pytest.mark.cad
@pytest.mark.parametrize("frame", [AxisMap(), AxisMap(origin=[100.0, 200.0, 300.0], forward="+Y", up="+Z")],
                         ids=["x-forward", "y-forward-offset"])
def test_setup_and_update(frame):
    with Cad.headless() as cad:
        r = setup(cad, DIMS, PLANES, frame)
        assert {"SS_AP", "SS_FP", "SS_BL", "SS_CL", "SS_DWL", "St00", "St05", "St10", "WL00500", "BL02000"} <= set(r.planes)
        assert len(r.sketches) == 15
        # Station 5 is at LBP/2; its box is half the beam wide and reaches the depth.
        ship = np.array([frame.to_ship(p) for p in _box_points(cad, r.sketches["Box_St05"])])
        assert np.allclose(ship[:, 0], 14500.0)
        assert ship[:, 1].min() == pytest.approx(0) and ship[:, 1].max() == pytest.approx(3350.0)
        assert ship[:, 2].min() == pytest.approx(0) and ship[:, 2].max() == pytest.approx(3050.0)
        assert np.any(np.isclose(ship[:, 2], 1200.0))  # the DWL line
        ship0 = np.array([frame.to_ship(p) for p in _box_points(cad, r.sketches["Box_St00"])])
        assert ship0[:, 2].max() == pytest.approx(3300.0)  # sheer at AP
        # HF-02/HF-04: a parameter change moves stations and boxes with no re-run.
        update(cad, Principal(loa=40, lwl=38, lbp=38, beam=8, bwl=7, depth=4, draft=1.5, sheer_ap=4.2, sheer_fp=4.8))
        ship = np.array([frame.to_ship(p) for p in _box_points(cad, r.sketches["Box_St05"])])
        assert np.allclose(ship[:, 0], 19000.0)
        assert ship[:, 1].max() == pytest.approx(4000.0) and ship[:, 2].max() == pytest.approx(4000.0)
        assert np.any(np.isclose(ship[:, 2], 1500.0))
        # HF-11: everything is in one folder, and nothing fails.
        di = cad.call("document.inspect", bodies=False, timeline="summary")
        folder = [f for f in di["timeline_folders"] if f["name"] == FOLDER]
        assert len(folder) == 1 and len(folder[0]["features"]) == len(r.planes) + len(r.sketches)
        assert not [f for f in di["timeline"] if f.get("error")]
        # A second setup is refused: re-runs that change the plane list come in a later phase.
        with pytest.raises(CadError, match="already has the shipshape planes"):
            setup(cad, DIMS, PLANES, frame)


@pytest.mark.cad
def test_setup_refuses_a_rotated_frame():
    with Cad.headless() as cad:
        with pytest.raises(ValueError, match="axes are model axes"):
            setup(cad, DIMS, PLANES, AxisMap(forward=[1.0, 1.0, 0.0], up="+Z"))
