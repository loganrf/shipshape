"""The checks of `hydro-table` from a review of the table of a 0.6 m drone hull (14 Dec 2026):
decimal places for small values, drafts too shallow to use, a table that goes past the widest
waterplane, and the definition of Cwp (docs/validity.md, "Hydrostatic table")."""

from __future__ import annotations

import pytest

from conftest import WIGLEY
from shipshape.cad import Cad
from test_plugin import PKG, run_table
from test_plugin_drawings import _text_boxes

pytestmark = pytest.mark.cad


def test_box_and_ship_drafts_have_no_notes(cad, bodies):
    res = run_table(cad, bodies["box"], [500.0, 1500.0, 2500.0], forward="+X")
    assert res["notes"] == []


def test_wigley_cwp_and_shallow_draft(cad, bodies):
    """Cwp is Awp / (LWL × BWL), with LWL and BWL the extents of the waterplane: 2/3 for the
    Wigley hull at each draft. A first draft at 1.7 % of the depth gives a note."""
    res = run_table(cad, bodies["wigley"], [50.0, 1000.0, WIGLEY.T], forward="+X", midship_mm=WIGLEY.L / 2)
    for row in res["rows"][1:]:
        assert row["cwp"] == pytest.approx(2 / 3, rel=2e-3)
        assert row["lwl"] == pytest.approx(WIGLEY.L / 1000, rel=1e-3)
    assert len(res["notes"]) == 1
    assert res["notes"][0].startswith("T 0.0500 m is 1.7 % of the hull depth above the keel.")
    assert "approximately 0.150 m (5 % of the depth)" in res["notes"][0]


def test_small_craft_past_widest_waterplane(workdir):
    """A 0.5 m craft that is narrower above 150 mm: Awp is largest below 150 mm. The drawing
    shows small values with 3 significant figures, not 0.00."""
    with Cad.headless(allow_paths=[workdir, PKG]) as cad:
        cad.box("Lower", 500.0, 400.0, 150.0, [0.0, -200.0, 0.0])
        cad.box("Upper", 450.0, 300.0, 100.0, [25.0, -150.0, 150.0])
        approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
        r = cad.call("plugin.run", path=str(PKG), approval=approval, entry="hydro-table", params={
            "hull": [{"type": "body", "name": "Lower"}, {"type": "body", "name": "Upper"}], "forward": "+X",
            "first_mm": 1.0, "last_mm": 201.0, "count": 5, "note": True, "draw_table": True, "draw_curves": True,
            "draw_side": True, "dwl_t": 0.025})
        res = r.get("result", r)
        notes = res["notes"]
        assert len(notes) == 2, notes
        assert notes[0].startswith("T 0.00100 m is 0.4 % of the hull depth")
        assert notes[1].startswith("Awp is largest at T 0.101 m (0.2000 m²)")
        text = cad.call("note.list")["notes"][0]["text"]
        assert "Note: Awp is largest" in text
        # Δ at 0.201 m: 0.5 × 0.4 × 0.15 + 0.45 × 0.3 × 0.051 = 0.036885 m³ → 0.0378 t (ρ 1.025).
        assert "0.0378" in text
        texts = "\n".join(t for t, _ in _text_boxes(cad, res["drawing"]["sheet"]))
        assert "Check: Awp is largest at T 0.101 m (0.2000 m²) and is smaller at the deeper drafts." in texts
        # The Δ and MCT columns were 0.00 and 0.000 with the fixed decimal places.
        assert "Δ (t)\n0.00020\n0.01045\n0.02071\n0.03089\n0.03781\n" in texts
        assert "MCT (t·m/cm)\n0.000085\n" in texts
        assert "MCT (max 0.000085 t·m/cm)" in texts
        # BMt at 0.001 m (13.3 m) is not in the curves: their scale comes from the other drafts.
        assert "BMt (max 0.261 m)" in texts
        # The DWL (25 kg, 0.0244 m³) is at approximately 0.122 m, above the wall sides.
        assert "The DWL is above the widest waterplane (T 0.101 m)." in texts
        assert "freeboard to the top of the hull 0.12" in texts
