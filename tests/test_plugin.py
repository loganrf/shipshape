"""The phase 3 plugin (``plugin/shipshape``) against the Python prototype and the closed forms.

The plugin's `hydro-table` must give the same table as ``shipshape.hydrostatics.upright``
(the same method on the same B-rep), and pass V-01 and V-02. `stab-gz` and `kn-table` must give
the results of ``shipshape.stability`` and ``shipshape.criteria``, and pass V-03. Skipped until
the component is built (``plugin/build.sh``).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import BOX, WIGLEY
from shipshape.cad import Cad
from shipshape.frame import AxisMap
from shipshape.hydrostatics import COLUMNS, Hull, upright

pytestmark = pytest.mark.cad

PKG = Path(__file__).resolve().parents[1] / "plugin" / "shipshape"
DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"

if not (PKG / "shipshape.wasm").exists():
    pytest.skip("the plugin component is not built: run plugin/build.sh", allow_module_level=True)


def solidcraft_cli(*args: str) -> subprocess.CompletedProcess:
    cli = shutil.which("solidcraft")
    if cli is None:
        pytest.skip("the solidcraft command is not on PATH")
    return subprocess.run([cli, *args], capture_output=True, text=True, timeout=600)


def test_plugin_check():
    r = solidcraft_cli("plugin", "check", str(PKG))
    assert r.returncode == 0, r.stdout + r.stderr


def test_plugin_cases():
    r = solidcraft_cli("plugin", "test", str(PKG), "--require-cases")
    assert r.returncode == 0, r.stdout + r.stderr


def run(cad: Cad, entry: str, body: str, **params) -> dict:
    """Runs a plugin entry on one hull body, with no note unless asked for."""
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry,
                 params={"hull": [{"type": "body", "name": body}], "note": False, **params})
    return r.get("result", r)


def run_table(cad: Cad, body: str, drafts_mm: list[float], **params) -> dict:
    """Runs `hydro-table` at drafts in equal steps (the plugin takes first, last and count)."""
    return run(cad, "hydro-table", body, first_mm=drafts_mm[0], last_mm=drafts_mm[-1], count=len(drafts_mm), **params)


def assert_same(rows: list[dict], expected, rel: float) -> None:
    assert len(rows) == len(expected)
    for got, want in zip(rows, expected):
        for key in COLUMNS:
            w = getattr(want, key)
            assert got[key] == pytest.approx(w, rel=rel, abs=1e-6), f"{key} at {want.draft} m"


def state(cad: Cad):
    return {b.name: b.volume for b in cad.measure().values()}, cad.call("document.revision")


def test_v01_box_barge(cad, bodies):
    """V-01 in the plugin: ∇ within 0.1 %, KB and BM within 1 mm. Same as Python."""
    before = state(cad)
    drafts = [500.0, 1500.0, 2500.0]
    res = run_table(cad, bodies["box"], drafts, forward="+X", midship_mm=BOX.L / 2)
    assert state(cad) == before
    for row, t in zip(res["rows"], drafts):
        ex = BOX.exact(t)
        assert row["volume"] == pytest.approx(ex["volume"], rel=1e-3)
        assert row["kb"] == pytest.approx(ex["kb"], abs=1e-3)
        assert row["bmt"] == pytest.approx(ex["bmt"], abs=1e-3)
        assert row["bml"] == pytest.approx(ex["bml"], abs=1e-3)
        assert row["am"] == pytest.approx(BOX.B * t * 1e-6, rel=1e-9)
    hull = Hull(bodies=[bodies["box"]], midship_x=BOX.L / 2)
    assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)


def test_v02_wigley(cad, bodies):
    """V-02 in the plugin: ∇ within 0.1 %, KB and BM within 0.2 %. Same as Python."""
    drafts = [1000.0, WIGLEY.T]
    res = run_table(cad, bodies["wigley"], drafts, forward="+X", midship_mm=WIGLEY.L / 2)
    for row, t in zip(res["rows"], drafts):
        ex = WIGLEY.exact(t)
        assert row["volume"] == pytest.approx(ex["volume"], rel=1e-3)
        assert row["kb"] == pytest.approx(ex["kb"], rel=2e-3)
        assert row["bmt"] == pytest.approx(ex["bmt"], rel=2e-3)
    hull = Hull(bodies=[bodies["wigley"]], midship_x=WIGLEY.L / 2)
    assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)


def test_100ft_hull_length_along_y():
    """The 100 ft hull (forward +Y): the plugin finds the frame by itself and agrees with Python."""
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, PKG]) as cad:
        drafts = [600.0, 1200.0, 1800.0]
        res = run_table(cad, "Hull", drafts, note=True)
        assert res["frame"]["forward"] == [0.0, 1.0, 0.0]
        assert res["budget"]["host_calls"] < 60
        hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"), midship_x=15240.0)
        assert_same(res["rows"], upright(cad, hull, [t / 1000 for t in drafts]), rel=1e-6)
        # docs/hull-100ft.md, DWL row: BMt 2.787 m, BMl 61.847 m.
        dwl = res["rows"][1]
        assert dwl["bmt"] == pytest.approx(2.787, abs=1e-3)
        assert dwl["bml"] == pytest.approx(61.847, abs=1e-3)
        notes = cad.call("note.list")["notes"]
        assert [n["text"].splitlines()[0][:31] for n in notes] == ["Shipshape: upright hydrostatics"]


# -- step 2: stab-gz and kn-table ---------------------------------------------------------------

RHO = 1.025
FLOATING_KEYS = ("displacement", "volume", "draft", "draft_ap", "draft_fp", "trim", "trim_angle", "heel",
                 "lcb", "tcb", "vcb", "gmt")
POINT_KEYS = ("heel", "gz", "level", "draft", "trim", "trim_angle", "lcb", "tcb", "vcb")


@pytest.mark.parametrize("volume, G", [
    (180.0, (10.0, 0.0, 2.0)),      # upright, even keel
    (180.0, (10.4, -0.08, 2.0)),    # trim and heel to starboard
    (90.0, (9.8, 0.05, 1.2)),       # a light condition
])
def test_v03_equilibrium(cad, bodies, volume, G):
    """V-03 in the plugin: draft within 1 mm, trim and heel within 0.05°. Same as Python."""
    from shipshape.stability import equilibrium

    before = state(cad)
    res = run(cad, "stab-gz", bodies["box"], displacement_t=volume * RHO, lcg_m=G[0], tcg_m=G[1], kg_m=G[2],
              forward="+X", heel_max_deg=10, heel_step_deg=10, criteria="none")
    assert state(cad) == before
    f = res["equilibrium"]
    ex = BOX.equilibrium(volume, G)
    assert f["draft"] == pytest.approx(ex["draft"], abs=1e-6)
    assert f["trim"] == pytest.approx(ex["trim"], abs=1e-6)
    assert f["heel"] == pytest.approx(ex["heel"], abs=1e-5)
    want = equilibrium(cad, Hull(bodies=[bodies["box"]]), volume * RHO, *G).as_dict()
    for k in FLOATING_KEYS:
        assert f[k] == pytest.approx(want[k], abs=1e-6), k


def test_gz_box_and_criteria(cad, bodies):
    """The GZ curve, the flooding angles and the IS Code 2.2 checks agree with Python."""
    from shipshape.criteria import assess
    from shipshape.stability import equilibrium, gz_curve

    pts = {"deck_s": (10.0, -3.0, 3.0), "vent": (15.0, -2.0, 2.2)}
    res = run(cad, "stab-gz", bodies["box"], displacement_t=180.0 * RHO, lcg_m=10.0, kg_m=2.0, forward="+X",
              heel_max_deg=40, heel_step_deg=5,
              flooding="; ".join(f"{k} {x} {y} {z}" for k, (x, y, z) in pts.items()))
    hull = Hull(bodies=[bodies["box"]])
    heels = list(range(0, 45, 5))
    c = gz_curve(cad, hull, 180.0 * RHO, 10.0, 0.0, 2.0, heels, points=pts)
    got = res["curve"]
    assert [p["heel"] for p in got["points"]] == heels
    for g, w in zip(got["points"], c.points):
        for k in POINT_KEYS:
            assert g[k] == pytest.approx(getattr(w, k), abs=1e-6), (k, w.heel)
        for k in pts:
            assert g["heights"][k] == pytest.approx(w.heights[k], abs=1e-6)
    for k in pts:
        assert got["flooding"][k] == pytest.approx(c.flooding[k], abs=1e-6)
    for p in got["points"]:
        if p["heel"] <= 25:
            assert p["gz"] == pytest.approx(BOX.gz_wall_sided(1500, 2.0, p["heel"]), abs=1e-6)
    fl = equilibrium(cad, hull, 180.0 * RHO, 10.0, 0.0, 2.0)
    a = assess(c.heel, c.gz, fl.gmt, "is2008-2.2", c.first_immersion(), displacement=180.0 * RHO, kg_fluid=2.0)
    got_a = res["assessment"]
    assert got_a["passed"] == a.passed
    assert got_a["flooding_angle"] == pytest.approx(a.flooding_angle, abs=1e-6)
    for g, w in zip(got_a["checks"], a.checks):
        assert (g["id"], g["passed"]) == (w.id, w.passed)
        assert g["value"] == pytest.approx(w.value, abs=1e-6), w.id


def test_free_surface_and_default_lcg(cad, bodies):
    """KG grows by FSM / Δ, and a blank LCG is the upright LCB (even keel)."""
    res = run(cad, "stab-gz", bodies["box"], displacement_t=180.0 * RHO, kg_m=1.8, fsm_tm=0.2 * 180.0 * RHO,
              forward="+X", heel_max_deg=10, heel_step_deg=10, criteria="none")
    assert res["curve"]["kg"] == pytest.approx(2.0, abs=1e-12)
    assert res["curve"]["lcg"] == pytest.approx(10.0, abs=1e-6)
    assert res["equilibrium"]["trim"] == pytest.approx(0.0, abs=1e-6)


def test_kn_box(cad, bodies):
    """KN cross curves (ST-02) agree with Python and, wall-sided, with the closed form."""
    from shipshape.stability import kn_table

    res = run(cad, "kn-table", bodies["box"], first_t=180.0 * RHO, last_t=120.0 * RHO, count=2, forward="+X",
              heel_max_deg=20, heel_step_deg=10)
    t = kn_table(cad, Hull(bodies=[bodies["box"]]), [180.0 * RHO, 120.0 * RHO], [0, 10, 20])
    assert res["heels"] == [0, 10, 20]
    for got, want in zip(res["kn"], t.kn.tolist()):
        assert got == pytest.approx(want, abs=1e-6)
    assert res["lcg"] == pytest.approx(t.lcg, abs=1e-6)


def test_100ft_hull_gz():
    """The 100 ft hull at the DWL: the plugin's GZ curve to 80° and the criteria agree with Python."""
    from shipshape.criteria import assess
    from shipshape.stability import equilibrium, gz_curve

    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, PKG]) as cad:
        before = state(cad)
        res = run(cad, "stab-gz", "Hull", displacement_t=113.42, lcg_m=13.9, kg_m=1.6, note=True)
        assert state(cad)[0] == before[0]
        hull = Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z"))
        heels = list(range(0, 85, 5))
        c = gz_curve(cad, hull, 113.42, 13.9, 0.0, 1.6, heels)
        for g, w in zip(res["curve"]["points"], c.points):
            assert g["gz"] == pytest.approx(w.gz, abs=1e-5), w.heel
            assert g["trim"] == pytest.approx(w.trim, abs=1e-5), w.heel
        fl = equilibrium(cad, hull, 113.42, 13.9, 0.0, 1.6)
        assert res["equilibrium"]["gmt"] == pytest.approx(fl.gmt, abs=1e-5)
        a = assess(c.heel, c.gz, fl.gmt)
        assert [ch["passed"] for ch in res["assessment"]["checks"]] == [ch.passed for ch in a.checks]
        notes = cad.call("note.list")["notes"]
        assert [n["text"].splitlines()[0][:20] for n in notes] == ["Shipshape: stability"]


# -- results drawings ---------------------------------------------------------------------------

@pytest.mark.parametrize("entry, params", [
    ("hydro-table", dict(first_mm=500, last_mm=2500, count=5, draw_side=True, side="port", dwl_t=150.0,
                         draw_curves=True, draw_table=True)),
    ("stab-gz", dict(displacement_t=180.0 * RHO, lcg_m=10.0, kg_m=2.0, heel_max_deg=40, flooding="Vent 15 -2 2.2",
                     draw_gz=True, draw_gz_table=True, draw_criteria=True)),
    ("kn-table", dict(first_t=120.0 * RHO, last_t=180.0 * RHO, count=2, heel_max_deg=20, heel_step_deg=10,
                      draw_kn=True, draw_table=True)),
])
def test_results_drawing(cad, bodies, entry, params):
    """Each entry makes its drawing when a drawing box is on, and a new run replaces it."""
    for _ in range(2):
        res = run(cad, entry, bodies["box"], forward="+X", **params)
    d = res["drawing"]
    names = [x["name"] for x in cad.call("drawing.list")["drawings"]]
    assert names.count(d["name"]) == 1
    svg = cad.call("drawing.export", sheet=d["sheet"], format="svg")["svg"]
    assert "<svg" in svg
    off = run(cad, entry, bodies["box"], forward="+X", **{k: v for k, v in params.items() if not k.startswith("draw_")})
    assert off["drawing"] is None


def test_flooding_text_is_checked(cad, bodies):
    with pytest.raises(Exception, match="name x y z"):
        run(cad, "stab-gz", bodies["box"], displacement_t=180.0 * RHO, kg_m=2.0, forward="+X",
            heel_max_deg=10, heel_step_deg=10, criteria="none", flooding="Vent 15 -2")
