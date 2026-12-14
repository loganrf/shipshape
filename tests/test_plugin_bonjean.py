"""HS-04 in the plugin: the entry `bonjean` against the closed form of the box barge and
`shipshape.hydrostatics.bonjean` (B-rep prisms) on the Wigley hull, and its sheets."""

from __future__ import annotations

import numpy as np
import pytest

from conftest import BOX, WIGLEY
from shipshape.hydrostatics import Hull, bonjean
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params=params)
    return r.get("result", r)


def test_bonjean_box_barge(cad, bodies):
    res = entry(cad, "bonjean", hull=[{"type": "body", "name": bodies["box"]}], forward="+X", stations=5, count=3,
                dwl_mm=1500.0, draw=False, note=False)
    assert res["drawing"] is None and res["station_names"] == ["AP", "1", "2", "3", "FP"]
    assert res["drafts"] == pytest.approx([1.0, 1.5, 2.0, 3.0])
    a = np.array(res["areas"])
    exact = BOX.B / 1000 * np.array(res["drafts"])
    assert a.shape == (5, 4)
    assert np.allclose(a, exact[None, :], rtol=1e-9)
    assert [r["area"] for r in res["sac"]] == pytest.approx([BOX.B / 1000 * 1.5] * 5)


def test_bonjean_wigley_against_python(cad, bodies):
    wig = bodies["wigley"]
    res = entry(cad, "bonjean", hull=[{"type": "body", "name": wig}], forward="+X", stations=7, count=4,
                top_mm=float(WIGLEY.T), chord_mm=0.1, draw=False, note=False)
    xs = [x * 1000 for x in res["stations"]][1:-1]
    want = bonjean(cad, Hull(bodies=[wig]), xs, res["drafts"])
    got = np.array(res["areas"])[1:-1]
    # Mesh outlines at a chord of 0.1 mm against exact B-rep prisms.
    assert np.allclose(got, want, rtol=2e-3, atol=1e-4)


def test_bonjean_sheets(cad, bodies):
    res = entry(cad, "bonjean", hull=[{"type": "body", "name": bodies["box"]}], forward="+X", dwl_mm=1500.0, paper="a3")
    d = res["drawing"]
    assert d["name"] == "Shipshape bonjean" and len(d["sheets"]) == 2 and d["paper"] == "a3"
    sheets = cad.call("drawing.inspect", drawing=d["drawing"])["sheets"]
    cells = {c["name"]: c["text"] for c in sheets[0]["title_block_cells"]}
    assert cells["document_type"] == "Bonjean curves"
    no_table = entry(cad, "bonjean", hull=[{"type": "body", "name": bodies["box"]}], forward="+X", table=False, note=False)
    assert len(no_table["drawing"]["sheets"]) == 1
