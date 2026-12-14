"""The plugin's `resistance` entry against `shipshape.resistance` (phase 5, step R2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from shipshape.cad import Cad
from shipshape.frame import AxisMap
from shipshape.hydrostatics import Hull
from shipshape.loading import Loading
from shipshape.resistance import afloat, at_condition, holtrop_mennen, measure
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

from conftest import WIGLEY

pytestmark = pytest.mark.cad

DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"
KEYS = ("L", "B", "volume", "lcb", "cm", "cwp", "S", "at", "abt", "hb", "sapp")
ROW_KEYS = ("fn", "rf", "rapp", "rw", "rb", "rtr", "ra", "rt", "pe")


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def same(got: dict, want, rows: list[dict], want_rows, tf_ta=False) -> None:
    for k in KEYS:
        assert got["used"][k] == pytest.approx(getattr(want, k), rel=1e-6, abs=1e-7), k
    assert got["used"]["ie"] == pytest.approx(want.ie, abs=0.01)
    if tf_ta:
        assert (got["used"]["TF"], got["used"]["TA"]) == pytest.approx((want.TF, want.TA), abs=1e-4)
    for g, w in zip(rows, want_rows):
        for k in ROW_KEYS:
            assert g[k] == pytest.approx(getattr(w, k), rel=1e-4, abs=1e-6), (w.speed, k)


@pytest.fixture(scope="module")
def hull100():
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, PKG]) as c:
        yield c


def test_100ft_at_the_dwl(hull100):
    hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))
    res = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y", draft_mm=1200.0,
                speed_first_kn=5.0, speed_last_kn=12.0, speed_count=8, draw_chart=True, draw_table=True)
    m = measure(hull100, hull, 1.2)
    same(res, m.particulars, res["rows"], holtrop_mennen(m.particulars, [5, 6, 7, 8, 9, 10, 11, 12]))
    assert res["rows"][4]["rt"] == pytest.approx(7.60, abs=0.05)     # docs/resistance.md, 9 kn
    assert res["drawing"]["name"] == "Shipshape resistance"
    assert res["budget"]["host_calls"] < 200


def test_100ft_hull_speed(hull100):
    """hull_speed: the speeds stop at 1.34 √LWL (ft), as `shipshape resistance --hull-speed`."""
    from shipshape.resistance import hull_speed, up_to_hull_speed

    hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))
    res = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y", draft_mm=1200.0,
                speed_first_kn=10.0, speed_last_kn=16.0, speed_count=4, hull_speed=True)
    m = measure(hull100, hull, 1.2)
    speeds, vh, notes = up_to_hull_speed([10, 12, 14, 16], m.particulars.L)
    assert res["hull_speed_kn"] == pytest.approx(round(hull_speed(m.particulars.L), 2))
    assert [r["speed"] for r in res["rows"]] == pytest.approx(speeds)
    assert notes[0] in res["measured"]["notes"]
    same(res, m.particulars, res["rows"], holtrop_mennen(m.particulars, speeds))


def test_100ft_speed_marks_and_hull_speed(hull100):
    """Cruise and top speed marks, as `shipshape resistance --cruise-speed --top-speed`; a top
    speed above the hull speed is left out with a note."""
    res = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y", draft_mm=1200.0,
                speed_first_kn=6, speed_last_kn=12, speed_count=4, cruise_speed_kn=9, top_speed_kn=11.5,
                draw_chart=True)
    assert [r["speed"] for r in res["rows"]] == pytest.approx([6, 8, 9, 10, 11.5, 12])
    cruise, top = res["marked"]
    assert cruise == {"name": "Cruise", "speed": 9, "rt": res["rows"][2]["rt"], "pe": res["rows"][2]["pe"]}
    assert top["speed"] == 11.5 and top["pe"] == res["rows"][4]["pe"]
    cut = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y", draft_mm=1200.0,
                speed_first_kn=6, speed_last_kn=12, speed_count=4, top_speed_kn=15, hull_speed=True)
    assert cut["marked"] == []
    assert "the top speed 15 kn has no result" in cut["measured"]["notes"]


@pytest.fixture(scope="module")
def wigley(cad, workdir):
    (name,) = cad.insert_step(WIGLEY.write_step(workdir / "wigley-r.step"))
    cad.box("Rudder", 1000, 100, 2500, [-1500, -50, 0])
    return name


def test_wigley_with_a_rudder(cad, wigley):
    hull = Hull(bodies=[wigley])
    T = WIGLEY.T / 1000
    res = entry(cad, "resistance", hull=[{"type": "body", "name": wigley}], forward="+X", draft_mm=WIGLEY.T,
                appendages=[{"type": "body", "name": "Rudder"}], k2=1.4, stern="u",
                speed_first_kn=6.0, speed_last_kn=10.0, speed_count=3)
    m = measure(cad, hull, T, cstern=10.0, appendages=["Rudder"], k2=1.4)
    assert m.particulars.sapp == pytest.approx(1.0 * 0.1 + 2 * 1.0 * T + 2 * 0.1 * T, rel=1e-6)
    same(res, m.particulars, res["rows"], holtrop_mennen(m.particulars, [6, 8, 10]))
    assert res["used"]["cstern"] == 10.0 and res["used"]["k2"] == 1.4


def test_formulas_and_errors(cad, wigley):
    res = entry(cad, "resistance", hull=[{"type": "body", "name": wigley}], forward="+X", draft_mm=WIGLEY.T,
                ie_formula=True, s_formula=True, speed_first_kn=8.0, speed_last_kn=8.0, speed_count=1)
    assert res["used"]["ie"] is None and res["used"]["S"] is None
    assert res["measured"]["particulars"]["ie"] > 0
    with pytest.raises(Exception, match="give the draft"):
        entry(cad, "resistance", hull=[{"type": "body", "name": wigley}], forward="+X", draft_mm=0.0)


def test_wigley_loading_condition(cad, wigley):
    """A condition that trims the Wigley hull by the stern: TF and TA from the equilibrium."""
    data = {"items": [{"name": "Load", "group": "deadweight", "mass": 70.0, "lcg": 14.0, "tcg": 0.0, "vcg": 1.0}],
            "tanks": [], "conditions": [{"name": "Trim aft", "items": ["Load"], "fills": {}}]}
    entry(cad, "loading-data", data=json.dumps(data), mode="replace")
    hull = Hull(bodies=[wigley])
    res = entry(cad, "resistance", hull=[{"type": "body", "name": wigley}], forward="+X", condition="Trim aft",
                speed_first_kn=8.0, speed_last_kn=8.0, speed_count=1)
    fl = afloat(cad, hull, Loading.from_json(data), "Trim aft")
    assert fl.trim > 0.01
    for k in ("draft_ap", "draft_fp", "mean"):
        assert res["condition"][k] == pytest.approx(fl.as_dict()[k], abs=2e-4), k
    m = at_condition(cad, hull, fl)
    assert (res["used"]["TA"], res["used"]["TF"]) == pytest.approx((fl.draft_ap, fl.draft_fp), abs=2e-4)
    for k in ("volume", "S", "L", "B"):
        assert res["used"][k] == pytest.approx(getattr(m.particulars, k), rel=2e-3), k
    assert res["rows"][0]["rt"] == pytest.approx(holtrop_mennen(m.particulars, [8])[0].rt, rel=5e-3)


def test_100ft_example_conditions(hull100):
    """The example conditions of the 100 ft hull: tank fills (box tanks down to z = 0, where the
    plane almost touches the keel) and the resistance at "Full load departure"."""
    data = json.loads((Path(__file__).parents[1] / "examples" / "hull-100ft" / "loading.json").read_text())
    entry(hull100, "loading-data", data=json.dumps(data), mode="replace")
    hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))
    loading = Loading.from_json(data)
    rep = entry(hull100, "loading-report", hull=[{"type": "body", "name": "Hull"}], forward="+Y")
    for got in rep["conditions"]:
        want = loading.evaluate(hull100, hull, got["name"])
        for k in ("displacement", "lcg", "tcg", "kg", "fsm"):
            assert got[k] == pytest.approx(getattr(want, k), rel=1e-5, abs=1e-6), (got["name"], k)
    res = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y",
                condition="Full load departure", speed_first_kn=9.0, speed_last_kn=9.0, speed_count=1)
    fl = afloat(hull100, hull, loading, "Full load departure")
    for k in ("draft_ap", "draft_fp"):
        assert res["condition"][k] == pytest.approx(fl.as_dict()[k], abs=2e-4), k
    assert res["rows"][0]["rt"] == pytest.approx(7.44, abs=0.01)     # docs/resistance.md


def test_100ft_example_tanks_and_gz(hull100):
    """`tank-table` and `stab-gz` on the 100 ft example data. These failed in split_body before
    the tank cut split the hull on the centreplane first."""
    data = json.loads((Path(__file__).parents[1] / "examples" / "hull-100ft" / "loading.json").read_text())
    entry(hull100, "loading-data", data=json.dumps(data), mode="replace")
    tt = entry(hull100, "tank-table", hull=[{"type": "body", "name": "Hull"}], forward="+Y", steps=3,
               draw_table=False)
    assert len(tt["tanks"]) == len(data["tanks"])
    gz = entry(hull100, "stab-gz", hull=[{"type": "body", "name": "Hull"}], forward="+Y",
               condition="Full load departure", heel_max_deg=40, heel_step_deg=10)
    assert gz["condition"]["name"] == "Full load departure"


@pytest.mark.parametrize("method", ["dsyhs", "oortmerssen"])
def test_100ft_other_methods(hull100, method):
    """Phase 5, step R4: the plugin's DSYHS and van Oortmerssen rows against Python."""
    from shipshape.resistance import Particulars, resistance

    res = entry(hull100, "resistance", hull=[{"type": "body", "name": "Hull"}], forward="+Y", draft_mm=1200.0,
                method=method, speed_first_kn=4.0, speed_last_kn=14.0, speed_count=6)
    p = Particulars(**{k: res["used"][k] for k in Particulars.__dataclass_fields__})
    want = resistance(p, [4.0, 6.0, 8.0, 10.0, 12.0, 14.0], method)
    for g, w in zip(res["rows"], want, strict=True):
        for k in ROW_KEYS:
            assert g[k] == pytest.approx(getattr(w, k), rel=1e-9, abs=1e-12), (method, w.speed, k)
        assert g["notes"] == w.notes
    py = measure(hull100, Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z")), 1.2)
    assert res["used"]["lcf"] == pytest.approx(py.particulars.lcf, abs=1e-6)
