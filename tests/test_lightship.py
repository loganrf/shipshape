"""The early lightship and KG estimate (`shipshape.lightship`) against closed forms on the box
barge, and its invariants on the 100 ft hull."""

from __future__ import annotations

import json

import pytest

from shipshape.cad import Cad
from shipshape.cli import main
from shipshape.hydrostatics import Hull
from shipshape.lightship import PREFIX, Scantlings, estimate, lightship, with_estimate
from shipshape.loading import Loading
from test_hull100 import DESIGN

pytestmark = pytest.mark.cad

STEEL = 7.85
L, B, D = 20.0, 6.0, 3.0


@pytest.fixture(scope="module")
def barge(cad, bodies):
    cad.box("House", 4000.0, 4000.0, 2500.0, [6000.0, -2000.0, 3000.0])
    return Hull(bodies=[bodies["box"]])


def by_name(est):
    return {g.name: g for g in est.groups}


def test_plating_of_a_box(cad, barge):
    est = estimate(cad, barge, Scantlings(shell_mm=8.0, deck_mm=6.0, transom_mm=10.0, framing=0.0, margin=0.0))
    g = by_name(est)
    assert set(g) == {"shell plating", "deck plating", "transom plating"}
    # Shell: the bottom, the two sides and the flat bow.
    shell = g["shell plating"]
    assert shell.area == pytest.approx(L * B + 2 * L * D + B * D)
    assert shell.mass == pytest.approx(shell.area * 0.008 * STEEL)
    assert shell.vcg == pytest.approx((2 * L * D + B * D) * D / 2 / shell.area)
    assert shell.lcg == pytest.approx(((L * B + 2 * L * D) * L / 2 + B * D * L) / shell.area)
    assert shell.tcg == pytest.approx(0.0, abs=1e-9)
    deck = g["deck plating"]
    assert (deck.area, deck.vcg, deck.lcg) == pytest.approx((L * B, D, L / 2))
    assert deck.mass == pytest.approx(L * B * 0.006 * STEEL)
    transom = g["transom plating"]
    assert (transom.area, transom.lcg, transom.vcg) == pytest.approx((B * D, 0.0, D / 2), abs=1e-9)
    assert transom.mass == pytest.approx(B * D * 0.010 * STEEL)
    # All the faces of the body are in the estimate, each one time.
    assert shell.area + deck.area + transom.area == pytest.approx(cad.measure(["Barge"])["Barge"].area * 1e-6)
    assert est.plating == pytest.approx(shell.mass + deck.mass + transom.mass) and est.mass == pytest.approx(est.plating)


def test_bulkheads_inner_decks_and_deckhouse(cad, barge):
    before = sorted(cad.measure())
    sc = Scantlings(bulkheads=[5.0, 15.0], bulkhead_mm=5.0, inner_decks=[1.0], inner_deck_mm=4.0,
                    house_bodies=["House"], house_mm=4.0, framing=0.0, margin=0.0)
    g = by_name(estimate(cad, barge, sc))
    bh = g["bulkheads"]
    assert (bh.area, bh.lcg, bh.vcg) == pytest.approx((2 * B * D, 10.0, D / 2))
    assert bh.mass == pytest.approx(2 * B * D * 0.005 * STEEL)
    inner = g["inner decks"]
    assert (inner.area, inner.lcg, inner.vcg) == pytest.approx((L * B, L / 2, 1.0))
    assert inner.mass == pytest.approx(L * B * 0.004 * STEEL)
    # The deckhouse: four sides and the top. Its bottom is the deck.
    house = g["deckhouse plating"]
    assert house.area == pytest.approx(4 * 4.0 * 2.5 + 4.0 * 4.0)
    assert house.lcg == pytest.approx(8.0) and house.vcg == pytest.approx(3.0 + (40.0 * 1.25 + 16.0 * 2.5) / 56.0)
    assert sorted(cad.measure()) == before, "the estimate left bodies in the design"
    with pytest.raises(ValueError, match="bulkhead at 25.000 m is not inside the hull"):
        estimate(cad, barge, Scantlings(bulkheads=[25.0]))


def test_framing_and_margin(cad, barge):
    plain = estimate(cad, barge, Scantlings(framing=0.0, margin=0.0))
    est = estimate(cad, barge, Scantlings(framing=0.5, margin=0.1))
    g = by_name(est)
    framing, margin = g["framing (50 % of the plating)"], g["margin (10 % of the structure)"]
    assert framing.mass == pytest.approx(0.5 * plain.mass)
    assert margin.mass == pytest.approx(0.1 * 1.5 * plain.mass)
    assert est.mass == pytest.approx(1.5 * 1.1 * plain.mass)
    # The allowances are at the centre of the plating: the centre does not move.
    assert (est.lcg, est.tcg, est.vcg) == pytest.approx((plain.lcg, plain.tcg, plain.vcg), abs=1e-9)
    assert (framing.lcg, framing.vcg) == pytest.approx((plain.lcg, plain.vcg))
    with pytest.raises(ValueError, match="shell_mm must be more than 0"):
        Scantlings(shell_mm=0.0)


def test_lightship_afloat(cad, barge):
    est = estimate(cad, barge, Scantlings())
    data = {"items": [{"name": "Engines", "group": "lightship", "mass": 12.0, "lcg": 4.0, "tcg": 0.0, "vcg": 1.0},
                      {"name": PREFIX + "old", "group": "lightship", "mass": 99.0, "lcg": 0.0, "tcg": 0.0, "vcg": 0.0},
                      {"name": "Cargo", "group": "deadweight", "mass": 50.0, "lcg": 10.0, "tcg": 0.0, "vcg": 2.0}]}
    ls = lightship(cad, barge, est, Loading.from_json(data), kg_margin=0.1, dwl=1.5)
    # The lightship: the structure and the lightship items, not the deadweight or an old estimate.
    assert ls.structure == pytest.approx(est.mass) and ls.other == pytest.approx(12.0)
    assert ls.mass == pytest.approx(est.mass + 12.0)
    assert ls.vcg == pytest.approx((est.mass * est.vcg + 12.0 * 1.0) / ls.mass)
    assert ls.kg == pytest.approx(ls.vcg + 0.1)
    assert [g.name for g in ls.lines][-1] == "Engines"
    # A box barge: T = Δ / (ρ L B), GMt = T/2 + B²/(12 T) − KG.
    T = ls.mass / (1.025 * L * B)
    mean = (ls.floating["draft_ap"] + ls.floating["draft_fp"]) / 2
    assert mean == pytest.approx(T, rel=1e-4)
    assert ls.floating["trim"] > 0, "the engines are aft: the trim is by the stern"
    assert ls.floating["gmt"] == pytest.approx(T / 2 + B ** 2 / (12 * T) - ls.kg, rel=2e-2)
    assert ls.dwl["displacement"] == pytest.approx(1.025 * L * B * 1.5)
    assert ls.dwl["deadweight"] == pytest.approx(1.025 * L * B * 1.5 - ls.mass)


def test_with_estimate_replaces_the_old_items(cad, barge):
    est = estimate(cad, barge, Scantlings())
    data = {"items": [{"name": "Engines", "group": "lightship", "mass": 12.0, "lcg": 4.0, "tcg": 0.0, "vcg": 1.0},
                      {"name": PREFIX + "old", "group": "lightship", "mass": 99.0, "lcg": 0.0, "tcg": 0.0, "vcg": 0.0},
                      {"name": "Cargo", "group": "deadweight", "mass": 50.0, "lcg": 10.0, "tcg": 0.0, "vcg": 2.0}],
            "tanks": [{"name": "Hold", "density": 1.025, "box": {"x": [2.0, 4.0], "z": [0.0, 1.0]}}],
            "conditions": [{"name": "Departure", "items": ["Engines", "Cargo"], "fills": {"Hold": 40}}]}
    new = with_estimate(data, est)
    names = [i["name"] for i in new["items"]]
    assert names[:2] == ["Engines", "Cargo"] and PREFIX + "old" not in names
    assert names[2:] == [PREFIX + g.name for g in est.groups]
    assert data["items"][1]["name"] == PREFIX + "old", "the input must not change"
    cond = new["conditions"][-1]
    assert cond["name"] == "Lightship (estimate)" and "Cargo" not in cond["items"] and "Engines" in cond["items"]
    # The new data is correct loading data: the condition gives the lightship.
    res = Loading.from_json(new).evaluate(cad, barge, "Lightship (estimate)")
    assert res.displacement == pytest.approx(est.mass + 12.0, rel=1e-6)
    # The structure is on board in each condition.
    dep = new["conditions"][0]
    assert dep["name"] == "Departure" and dep["fills"] == {"Hold": 40}
    assert dep["items"] == ["Engines", "Cargo"] + [PREFIX + g.name for g in est.groups]
    assert new["tanks"] == data["tanks"] and data["conditions"][0]["items"] == ["Engines", "Cargo"]
    # A second estimate replaces the first in the items and in the conditions.
    again = with_estimate(new, estimate(cad, barge, Scantlings(framing=0.0, margin=0.0)))
    assert [i["name"] for i in again["items"]][2:] == [PREFIX + n for n in ("shell plating", "deck plating", "transom plating")]
    assert again["conditions"][0]["items"] == ["Engines", "Cargo"] + [i["name"] for i in again["items"]][2:]
    assert [c["name"] for c in again["conditions"]] == ["Departure", "Lightship (estimate)"]


def test_hull_100ft_and_command_line(tmp_path):
    out, loading = tmp_path / "ls.json", tmp_path / "loading.json"
    assert main(["lightship", str(DESIGN), "--hull", "Hull", "--forward", "+Y", "--lpp", "29", "--bulkheads", "3,8,13,19,25",
                 "--inner-decks", "1.0", "--dwl", "1.2", "--out", str(out), "--write-loading", str(loading)]) == 0
    r = json.loads(out.read_text())
    g = {x["name"]: x for x in r["structure"]["groups"]}
    with Cad.headless(design=DESIGN) as cad:
        area = cad.measure(["Hull"])["Hull"].area * 1e-6
    assert g["shell plating"]["area"] + g["deck plating"]["area"] + g["transom plating"]["area"] == pytest.approx(area)
    assert g["deck plating"]["vcg"] == pytest.approx(3.048) and g["transom plating"]["lcg"] == pytest.approx(0.0, abs=1e-6)
    assert g["inner decks"]["vcg"] == pytest.approx(1.0) and g["bulkheads"]["area"] > 50.0
    ls = r["lightship"]
    assert ls["mass"] == pytest.approx(r["structure"]["mass"]) and 0.3 < ls["floating"]["draft"] < 1.2
    assert ls["dwl"]["deadweight"] == pytest.approx(ls["dwl"]["displacement"] - ls["mass"])
    items = json.loads(loading.read_text())["items"]
    assert sum(i["mass"] for i in items) == pytest.approx(ls["mass"], rel=1e-6)
