"""Q-07 / R-03: waterplanes through a chine, through a transom edge, and on a flat bottom;
and the retries when the CAD kernel refuses a cut."""

from __future__ import annotations

import pytest

from conftest import WIGLEY
from shipshape.cad import CadError
from shipshape.hydrostatics import COLUMNS, Hull, upright

pytestmark = pytest.mark.cad


@pytest.fixture(scope="module")
def edge_bodies(cad):
    # Hard-chine prism, 10 m long: keel at the centreline, chines 2 m out at 0.6 m, sides to 2 m.
    sid = cad.sketch("YZ", "Chine")
    cad.call("sketch.line", points=[[0, 0], [2000, 600], [2000, 2000], [-2000, 2000], [-2000, 600]],
             closed=True, sketch=sid)
    cad.finish_sketch()
    cad.call("solid.extrude", sketch=sid, distance=10000, body_name="Chine")
    # Stepped stern: a 10 m x 4 m box with a 2 m overhang aft whose transom edge is at 0.4 m.
    cad.box("Step", 10000, 4000, 2000, [12000, -2000, 0])
    cad.box("StepAft", 2000, 4000, 1600, [10000, -2000, 400])
    cad.call("solid.combine", target="Step", tools=["StepAft"], operation="join")
    return ["Chine", "Step"]


def test_waterplane_through_chine(cad, edge_bodies):
    below, at, above = upright(cad, Hull(bodies=["Chine"]), [0.3, 0.6, 1.0])
    # Below the chine: a V of half-width y = z * 2000/600.
    assert below.volume == pytest.approx(3.0, rel=1e-9) and below.awp == pytest.approx(20.0, rel=1e-9)
    assert below.kb == pytest.approx(0.2, rel=1e-9) and below.bmt == pytest.approx(10 * 2**3 / 12 / 3.0, rel=1e-9)
    # Exactly at the chine edges.
    assert at.volume == pytest.approx(12.0, rel=1e-9) and at.awp == pytest.approx(40.0, rel=1e-9)
    assert at.kb == pytest.approx(0.4, rel=1e-9) and at.bmt == pytest.approx(10 * 4**3 / 12 / 12.0, rel=1e-9)
    assert above.volume == pytest.approx(28.0, rel=1e-9)
    assert not (below.notes or at.notes or above.notes)


def test_waterplane_through_transom_edge(cad, edge_bodies):
    below, at, above = upright(cad, Hull(bodies=["Step"]), [0.2, 0.4, 1.0])
    assert below.volume == pytest.approx(8.0, rel=1e-9)
    # At the transom edge the overhang's flat underside is on the waterplane but not wetted.
    assert at.volume == pytest.approx(16.0, rel=1e-9) and at.awp == pytest.approx(40.0, rel=1e-9)
    assert at.wsa == pytest.approx(40 + 2 * 10 * 0.4 + 2 * 4 * 0.4, rel=1e-9)
    assert above.volume == pytest.approx(44.8, rel=1e-9) and above.awp == pytest.approx(48.0, rel=1e-9)
    assert above.lcb == pytest.approx((40 * 1.0 * 17 + 8 * 0.6 * 11) / 44.8, rel=1e-9)


def test_plane_on_flat_bottom(cad, edge_bodies):
    with cad.scratch():
        with pytest.raises(CadError, match="does not cut"):
            cad.split("Step", [0, 0, 0], [0, 0, 1])
    with cad.scratch():  # the R-03 nudge: 0.01 mm off the bottom cuts a 0.4 litre sliver
        pieces = cad.split("Step", [0, 0, 0.01], [0, 0, 1])
        assert len(pieces) == 2
        sliver = min(cad.measure(pieces).values(), key=lambda b: b.volume)
        assert sliver.volume == pytest.approx(10000 * 4000 * 0.01, rel=1e-6)
    assert sorted(cad.measure()) == ["Chine", "Step"]


# -- R-03, second retry: when the kernel refuses a cut, cut the body in two first ----------

def _refuse_first_cuts(cad, monkeypatch, n: int) -> None:
    """Make the CAD refuse the first ``n`` horizontal cuts, as 0.62 does on the 100 ft hull."""
    real, count = cad.split, [0]

    def split(body, origin, normal):
        if abs(float(normal[2])) > 1 - 1e-9:
            count[0] += 1
            if count[0] <= n:
                raise CadError("solid.split_body: refused by the test")
        return real(body, origin, normal)

    monkeypatch.setattr(cad, "split", split)


@pytest.mark.parametrize("refused, plane", [(3, "the centreplane"), (6, "a transverse plane")])
def test_r03_cut_in_two_first(cad, bodies, edge_bodies, monkeypatch, refused, plane):
    """3 refusals: the cut and both nudges, so the solver cuts on the centreplane first. 6: the
    first half refuses too, so that try is undone and the solver cuts on a transverse plane through the
    middle (here at midship, where the midship section is then the seam face)."""
    hull = Hull(bodies=["Wigley"])
    (plain,) = upright(cad, hull, [1.5])
    _refuse_first_cuts(cad, monkeypatch, refused)
    (row,) = upright(cad, hull, [1.5])
    monkeypatch.undo()
    assert any(f"cut in two on {plane} first (R-03)" in n for n in row.notes), row.notes
    for k in COLUMNS:
        assert getattr(row, k) == pytest.approx(getattr(plain, k), rel=1e-8, abs=1e-9), k
    assert sorted(cad.measure()) == ["Barge", "Chine", "Step", "Wigley"]


def test_r03_cut_in_two_at_every_draft_keeps_the_design(cad, bodies, edge_bodies, monkeypatch):
    """A cut in two at 20 drafts: each try's checkpoint is dropped, so the 16 that SolidCraft keeps do not
    push out the scratch checkpoint, and the design is restored at the end."""
    before = {n: b.volume for n, b in cad.measure().items()}
    real, n0 = cad.split, len(cad.body_names())

    def split(body, origin, normal):  # refuse every cut of a whole body at a waterplane
        if abs(float(normal[2])) > 1 - 1e-9 and len(cad.body_names()) == n0:
            raise CadError("solid.split_body: refused by the test")
        return real(body, origin, normal)

    monkeypatch.setattr(cad, "split", split)
    drafts = [0.2 + 0.08 * i for i in range(20)]
    rows = upright(cad, Hull(bodies=["Wigley"]), drafts)
    monkeypatch.undo()
    assert all(any("cut in two" in n for n in r.notes) for r in rows)
    for r in rows[::6]:
        ex = WIGLEY.exact(r.draft * 1000)
        assert r.volume == pytest.approx(ex["volume"], rel=1e-9) and r.it == pytest.approx(ex["it"], rel=1e-9)
    assert {n: b.volume for n, b in cad.measure().items()} == before
