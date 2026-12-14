"""Phase 3, step 5: the plugin's ``hull-setup`` and ``hull-loft`` (HF-01 to HF-07, HF-09 to
HF-12) against ``shipshape.hullform`` and closed forms, and Gate 3: a design that the plugin
made opens and rebuilds in a SolidCraft that does not have the plugin."""

from __future__ import annotations

import json
import zipfile

import numpy as np
import pytest

from shipshape.cad import Cad
from shipshape.frame import AxisMap
from shipshape.hullform import FOLDER, PlaneSet, Principal
from test_plugin import PKG  # skips the module when the plugin is not built

pytestmark = pytest.mark.cad

DIMS = dict(loa_m=30.48, lwl_m=29.0, lbp_m=29.0, beam_m=6.7, bwl_m=6.0, depth_m=3.05, draft_m=1.2,
            sheer_ap_m=3.3, sheer_fp_m=3.8)
BIG = dict(loa_m=40.0, lwl_m=38.0, lbp_m=38.0, beam_m=8.0, bwl_m=7.0, depth_m=4.0, draft_m=1.5,
           sheer_ap_m=4.2, sheer_fp_m=4.8)


def entry(cad: Cad, which: str, **params) -> dict:
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


def timeline(cad: Cad) -> dict:
    di = cad.call("document.inspect", bodies=False, timeline="summary")
    assert not [f for f in di["timeline"] if f.get("error")]
    return di


def names(di: dict) -> list[str]:
    return [f["name"] for f in di["timeline"]]


def folder(di: dict, name: str) -> list[str]:
    (f,) = [f for f in di["timeline_folders"] if f["name"] == name]
    by_id = {t["id"]: t["name"] for t in di["timeline"]}
    return [by_id[i] for i in f["features"]]


def box_points(cad: Cad, sketch: str) -> np.ndarray:
    si = cad.call("sketch.inspect", sketch=sketch)
    assert si["dof"] == 0
    return np.array([p["world"] for p in si["points"] if p["id"] != "origin"])


def volume(cad: Cad, body: str = "Hull") -> float:
    (b,) = cad.call("inspect.measure", bodies=[body])["bodies"]
    assert b["closed"]
    return b["volume_mm3"] * 1e-9


@pytest.mark.parametrize("forward, origin", [("+X", [0.0, 0.0, 0.0]), ("+Y", [100.0, 200.0, 300.0])],
                         ids=["x-forward", "y-forward-offset"])
def test_setup_and_new_dimensions(forward, origin):
    """The same checks as ``test_hullform.test_setup_and_update``, on the plugin."""
    frame = AxisMap(origin=origin, forward=forward, up="+Z")
    where = dict(forward=forward, origin_x_mm=origin[0], origin_y_mm=origin[1], origin_z_mm=origin[2])
    with Cad.headless() as cad:
        r = entry(cad, "hull-setup", **DIMS, stations=10, half_stations=True, waterlines="0.5 1 2", buttocks="1; 2", **where)
        assert r["rerun"] is False and len(r["stations"]) == 15
        assert r["stations"][:3] == ["St00", "St00_5", "St01"] and r["stations"][-2:] == ["St09_5", "St10"]
        assert r["waterlines"] == ["WL00500", "WL01000", "WL02000"] and r["buttocks"] == ["BL01000", "BL02000"]
        python, _ = Principal(loa=30.48, lwl=29.0, lbp=29.0, beam=6.7, bwl=6.0, depth=3.05, draft=1.2,
                              sheer_ap=3.3, sheer_fp=3.8).parameters()
        assert r["parameters"] == python
        di = timeline(cad)
        planes = {"SS_AP", "SS_FP", "SS_BL", "SS_CL", "SS_DWL", "WL00500", "BL02000"} | {n for n, _ in PlaneSet(n=10, half_ends=True).stations()}
        assert planes <= set(names(di))
        # HF-11: all of it is in one folder.
        assert sorted(folder(di, FOLDER)) == sorted(names(di)) and len(names(di)) == 5 + 15 + 3 + 2 + 15
        # Station 5 is at LBP/2; its box is half the beam wide and reaches the depth.
        ship = np.array([frame.to_ship(p) for p in box_points(cad, "Box_St05")])
        assert np.allclose(ship[:, 0], 14500.0)
        assert ship[:, 1].min() == pytest.approx(0) and ship[:, 1].max() == pytest.approx(3350.0)
        assert ship[:, 2].min() == pytest.approx(0) and ship[:, 2].max() == pytest.approx(3050.0)
        assert np.any(np.isclose(ship[:, 2], 1200.0))  # the DWL line
        ship0 = np.array([frame.to_ship(p) for p in box_points(cad, "Box_St00")])
        assert ship0[:, 2].max() == pytest.approx(3300.0)  # sheer at AP
        # The design keeps the dimensions and the frame.
        kept = cad.call("storage.get", plugin="shipshape")["document"]["hull"]
        assert kept["dims"]["lbp"] == 29.0 and kept["frame"]["origin"] == origin
        assert np.allclose(kept["frame"]["forward"], frame.fwd)

        # A second run with new dimensions and the same plane list changes only the parameters.
        r = entry(cad, "hull-setup", **BIG, stations=10, half_stations=True, waterlines="0.5 1 2", buttocks="1; 2")
        assert r["rerun"] is True and r["added"] == r["removed"] == r["renamed"] == []
        assert names(timeline(cad)) == names(di)
        ship = np.array([frame.to_ship(p) for p in box_points(cad, "Box_St05")])
        assert np.allclose(ship[:, 0], 19000.0)
        assert ship[:, 1].max() == pytest.approx(4000.0) and ship[:, 2].max() == pytest.approx(4000.0)
        assert np.any(np.isclose(ship[:, 2], 1500.0))


def test_setup_refuses_bad_dimensions():
    with Cad.headless() as cad:
        with pytest.raises(Exception, match="draft must be less than the depth"):
            entry(cad, "hull-setup", **{**DIMS, "draft_m": 3.2})
        with pytest.raises(Exception, match="BWL must not be more"):
            entry(cad, "hull-setup", **{**DIMS, "bwl_m": 7.0})
        with pytest.raises(Exception, match="2 to 99|at least 2"):
            entry(cad, "hull-setup", **DIMS, stations=1)
        assert names(timeline(cad)) == []


def test_starting_sections_loft_and_new_station_list():
    """HF-07, HF-09, HF-10 and HF-12 on a single-chine hull with a flat bottom."""
    half, depth, draft, lbp = 3.35, 3.05, 1.2, 29.0
    dims = dict(loa_m=30.48, lwl_m=lbp, lbp_m=lbp, beam_m=2 * half, bwl_m=6.0, depth_m=depth, draft_m=draft,
                transom_width_m=5.0, target_cb=0.6)
    with Cad.headless() as cad:
        r = entry(cad, "hull-setup", **dims, stations=4, section="single-chine", waterline_spacing_m=1.0)
        assert r["sections"] == [f"Sec_St0{i}" for i in range(5)]
        di = timeline(cad)
        assert set(r["sections"]) <= set(folder(di, FOLDER))
        r = entry(cad, "hull-loft")
        assert r["mirrored"] is True and r["rerun"] is False and r["below_baseline"] is False
        assert r["sections"] == [f"Sec_St0{i}" for i in range(5)]
        vol = volume(cad)
        assert r["volume"] == pytest.approx(vol, rel=1e-9)
        # With 5 sections the loft is a little wider than the sections between them.
        assert r["length"] == pytest.approx(lbp, abs=1e-6) and r["beam"] == pytest.approx(2 * half, abs=0.1)
        di = timeline(cad)
        assert folder(di, "Shipshape hull") == ["SS_Loft", "SS_Mirror"]
        # HF-10. The midship section is the polygon keel, chine (0.85 b, 0), sheer (b, D): its
        # area below the draft has a closed form.
        c = r["curves"]
        assert c["stations"] == ["St00", "St01", "St02", "St03", "St04"] and c["draft"] == draft
        mid = 2 * (0.85 * half * draft + 0.15 * half * draft**2 / (2 * depth))
        assert c["area"][2] == pytest.approx(mid, rel=1e-6)
        assert c["half_breadth"][2] == pytest.approx(0.85 * half + 0.15 * half * draft / depth, rel=1e-6)
        assert c["targets"] == {"cb": 0.6} and 0.3 < c["cb"] < c["cp"] < 1.0
        # The exact volume at the draft, from the hydrostatics entry: the trapezoid rule on 5
        # stations is within 10 %.
        row = entry(cad, "hydro-table", hull=[{"type": "body", "name": "Hull"}], first_mm=draft * 1000, count=1, forward="+X")["rows"][0]
        assert c["volume"] == pytest.approx(row["volume"], rel=0.10)

        # HF-12: 8 spaces. The 5 stations stay where they are, with new numbers, and the hull
        # does not change. The run is one undo step.
        before = names(di)
        r = entry(cad, "hull-setup", **dims, stations=8, section="none", waterline_spacing_m=0.5)
        assert r["rerun"] is True and r["removed"] == [] and r["sections"] == []
        assert r["renamed"] == [["St01", "St02"], ["St02", "St04"], ["St03", "St06"], ["St04", "St08"]]
        assert r["added"] == ["WL00500", "WL01500", "WL02500", "St01", "St03", "St05", "St07"]
        di = timeline(cad)
        inside = folder(di, FOLDER)
        assert {"St07", "Box_St07", "WL00500", "Sec_St08", "Box_St08"} <= set(inside) and "SS_Loft" not in inside
        assert "Sec_St01" not in names(di) and names(di)[-2:] == ["SS_Loft", "SS_Mirror"]
        assert volume(cad) == pytest.approx(vol, rel=1e-12)
        origin = cad.call("sketch.inspect", sketch="Sec_St04")["plane"]["origin"]
        assert origin[0] == pytest.approx(lbp * 500.0)
        r2 = entry(cad, "hull-loft")  # the loft is there: only its section list is set again
        assert r2["rerun"] is True and r2["sections"] == ["Sec_St00", "Sec_St02", "Sec_St04", "Sec_St06", "Sec_St08"]
        assert volume(cad) == pytest.approx(vol, rel=1e-12)
        cad.call("edit.undo")
        assert cad.call("edit.undo") == {"undone": "Run Plugin"}
        assert names(timeline(cad)) == before

        # A station with a section cannot go: the run fails and changes nothing.
        with pytest.raises(Exception, match="no station at St01, but these features need its plane: Sec_St01"):
            entry(cad, "hull-setup", **dims, stations=3)
        assert names(timeline(cad)) == before
        # New stations get a starting section when the form asks for one.
        r = entry(cad, "hull-setup", **dims, stations=8, section="round-bilge", waterline_spacing_m=1.0)
        assert r["sections"] == ["Sec_St01", "Sec_St03", "Sec_St05", "Sec_St07"]
        r = entry(cad, "hull-loft")
        assert len(r["sections"]) == 9 and volume(cad) == pytest.approx(r["volume"], rel=1e-9)


@pytest.mark.parametrize("kind", ["round-bilge", "double-chine"])
def test_starting_section_kinds(kind):
    dims = {**DIMS, "transom_width_m": 5.0, "transom_height_m": 0.6, "deadrise_deg": 10.0, "keel_rise_m": 0.2}
    with Cad.headless() as cad:
        entry(cad, "hull-setup", **dims, stations=10, section=kind, forward="-Y")
        r = entry(cad, "hull-loft", body_name="Boat")
        assert r["body"] == "Boat" and r["mirrored"] is True
        assert volume(cad, "Boat") == pytest.approx(r["volume"], rel=1e-9)
        assert r["length"] == pytest.approx(29.0, abs=1e-6) and r["beam"] == pytest.approx(6.7, abs=0.02)
        c = r["curves"]
        # Deadrise: the keel is the lowest point, and the section at the draft is inside the box.
        assert max(c["half_breadth"]) <= 3.35 + 1e-6 and 0.3 < c["cb"] < 0.8
        row = entry(cad, "hydro-table", hull=[{"type": "body", "name": "Boat"}], first_mm=1200, count=1, forward="-Y")["rows"][0]
        assert c["volume"] == pytest.approx(row["volume"], rel=0.03)
        assert c["lcb"] == pytest.approx(row["lcb"], abs=0.3)
        timeline(cad)


def test_loft_of_drawn_sections_without_setup():
    """Three full rectangles that the designer drew: a 12 x 4 x 2 m box, and no mirror."""
    with Cad.headless() as cad:
        for i, x in enumerate([0.0, 5000.0, 12000.0]):
            cad.offset_plane(f"P{i}", "YZ", x)
            sid = cad.sketch(f"P{i}", f"Frame_{i}")
            pl = cad.call("sketch.inspect", sketch=sid)["plane"]
            sx, sy = np.array(pl["x_dir"]), np.array(pl["y_dir"])
            uv = lambda y, z: [float(sx @ [0, y, z]), float(sy @ [0, y, z])]  # noqa: E731
            cad.call("sketch.line", points=[uv(-2000, 0), uv(2000, 0), uv(2000, 2000), uv(-2000, 2000)], closed=True, sketch=sid)
            cad.finish_sketch()
        with pytest.raises(Exception, match="2 to 50 section sketches"):
            entry(cad, "hull-loft")
        r = entry(cad, "hull-loft", prefix="Frame_", draft_mm=1000.0)
        assert r["mirrored"] is False and r["volume"] == pytest.approx(96.0, rel=1e-9)
        c = r["curves"]
        assert c["area"] == pytest.approx([4.0, 4.0, 4.0], rel=1e-9) and c["half_breadth"] == pytest.approx([2.0] * 3)
        assert c["volume"] == pytest.approx(48.0) and c["cb"] == pytest.approx(1.0) and c["lcb"] == pytest.approx(6.0)
        assert folder(timeline(cad), "Shipshape hull") == ["SS_Loft"]


def test_keel_rail_keeps_the_keel_on_the_baseline():
    """HF-08: the keel rail. Without it, the loft of a hull with a keel rise goes about 1 mm below
    the baseline between the sections (R-06). With it, the keel follows a monotone curve through
    the keel points, and the hull stays within 0.5 mm of the baseline."""
    dims = {**DIMS, "transom_width_m": 5.0, "transom_height_m": 0.6, "deadrise_deg": 10.0, "keel_rise_m": 0.2}
    with Cad.headless() as cad:
        entry(cad, "hull-setup", **dims, stations=10, section="round-bilge")
        plain = entry(cad, "hull-loft", note=False)
        assert plain["rails"] == [] and plain["lowest"] < -0.0008
        r = entry(cad, "hull-loft", keel_rail=True, note=False)
        assert r["rerun"] is True and r["rails"] == ["Rail_Keel"]
        assert -0.0005 < r["lowest"] <= 0.0 and r["volume"] == pytest.approx(plain["volume"], rel=2e-3)
        assert volume(cad) == pytest.approx(r["volume"], rel=1e-9)
        # The rail sketch goes before the loft; a new run changes the rail in place.
        order = names(timeline(cad))
        assert order.index("Rail_Keel") < order.index("SS_Loft")
        again = entry(cad, "hull-loft", keel_rail=True, note=False)
        assert again["lowest"] == pytest.approx(r["lowest"], abs=1e-9) and names(timeline(cad)) == order
    with Cad.headless() as cad:
        entry(cad, "hull-setup", **dims, stations=10, section="round-bilge")
        r = entry(cad, "hull-loft", keel_rail=True, note=False)
        assert r["rerun"] is False and r["rails"] == ["Rail_Keel"] and r["lowest"] > -0.0005
        assert folder(timeline(cad), "Shipshape hull") == ["Rail_Keel", "SS_Loft", "SS_Mirror"]


def test_loft_follows_a_drawn_rail():
    """HF-08: a rail that the designer drew. Three equal rectangles, and a rail on the bottom
    centreline that dips 300 mm between the first two: the loft follows it, so the volume is
    larger than the box."""
    with Cad.headless() as cad:
        for i, x in enumerate([0.0, 5000.0, 12000.0]):
            cad.offset_plane(f"P{i}", "YZ", x)
            sid = cad.sketch(f"P{i}", f"Frame_{i}")
            pl = cad.call("sketch.inspect", sketch=sid)["plane"]
            sx, sy = np.array(pl["x_dir"]), np.array(pl["y_dir"])
            uv = lambda y, z: [float(sx @ [0, y, z]), float(sy @ [0, y, z])]  # noqa: E731
            cad.call("sketch.line", points=[uv(-2000, 0), uv(2000, 0), uv(2000, 2000), uv(-2000, 2000)], closed=True, sketch=sid)
            cad.finish_sketch()
        sid = cad.sketch("XZ", "Rail_Bottom")
        pl = cad.call("sketch.inspect", sketch=sid)["plane"]
        sx, sy = np.array(pl["x_dir"]), np.array(pl["y_dir"])
        uv = lambda x, z: [float(sx @ [x, 0, z]), float(sy @ [x, 0, z])]  # noqa: E731
        cad.call("sketch.spline.fit_point", points=[uv(0, 0), uv(2500, -300), uv(5000, 0), uv(12000, 0)], sketch=sid)
        cad.finish_sketch()
        r = entry(cad, "hull-loft", prefix="Frame_", note=False, curves=False)
        assert r["rails"] == ["Rail_Bottom"] and r["volume"] > 96.0 * 1.005
        assert r["lowest"] < -0.2


@pytest.fixture
def no_plugins(tmp_path, monkeypatch):
    """A SolidCraft data folder with no installed plugin."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    return data


def test_gate3_design_opens_without_the_plugin(no_plugins, tmp_path):
    """Gate 3. The plugin makes a design: parameters, planes, sketches, a lofted hull, loading
    data, a note and a drawing. A SolidCraft with no plugin opens the file, rebuilds it with no
    error, and a parameter change still drives the hull."""
    path = tmp_path / "gate3.sc"
    data = {"items": [{"name": "Lightship", "group": "lightship", "mass": 90.0, "lcg": 13.5, "tcg": 0.0, "vcg": 1.9}],
            "tanks": [], "conditions": [{"name": "Light", "items": ["Lightship"], "fills": {}}]}
    with Cad.headless(allow_paths=[tmp_path]) as cad:
        entry(cad, "hull-setup", **DIMS, stations=4, section="round-bilge", waterline_spacing_m=1.0, note=True)
        entry(cad, "hull-loft", note=True)
        entry(cad, "loading-data", data=json.dumps(data), mode="replace")
        hull = [{"type": "body", "name": "Hull"}]
        table = entry(cad, "hydro-table", hull=hull, first_mm=600, last_mm=1800, count=3, forward="+X", note=True,
                      draw_curves=True, draw_table=True)
        assert table["drawing"]
        before = names(timeline(cad))
        vol = volume(cad)
        cad.save(path)
    with zipfile.ZipFile(path) as z:
        assert "plugins/shipshape/data.json" in z.namelist()

    with Cad.headless(design=path, allow_paths=[tmp_path], plugin_defaults=False) as cad:
        listed = json.dumps(cad.call("plugin.list"))
        assert "shipshape" not in listed
        di = timeline(cad)  # no feature has an error
        assert names(di) == before
        assert volume(cad) == pytest.approx(vol, rel=1e-12)
        assert {"ss_LBP", "ss_B", "ss_T"} <= set(cad.parameters())
        notes = [n["text"].splitlines()[0] for n in cad.call("note.list")["notes"]]
        assert {"Shipshape: hull setup", "Shipshape: hull loft", "Shipshape: upright hydrostatics (density 1.025 t/m³)"} <= set(notes)
        assert len(cad.call("drawing.list")["drawings"]) == 1
        # The plugin's data stays in the file.
        kept = cad.call("storage.get", plugin="shipshape")["document"]
        assert kept["items"] == data["items"] and kept["hull"]["dims"]["lbp"] == 29.0
        # HF-02 with no plugin: a new LBP moves the stations, and the loft follows.
        cad.call("parameters.change", changes={"ss_LBP": "35 m"})
        timeline(cad)
        (b,) = cad.call("inspect.measure", bodies=["Hull"])["bodies"]
        assert b["closed"] and b["bbox"]["max"][0] - b["bbox"]["min"][0] == pytest.approx(35000.0, abs=1e-6)
        # The loft's shape between the sections changes a little with the spacing.
        assert b["volume_mm3"] * 1e-9 == pytest.approx(vol * 35 / 29, rel=2e-3)
