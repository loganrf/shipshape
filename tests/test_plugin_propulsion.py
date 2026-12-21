"""The plugin's `propulsion` entry against `shipshape.propulsion` (phase 5, step R3)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from shipshape.cad import Cad
from shipshape.propulsion import COLUMNS, Fuel, Propeller, propulsion
from shipshape.resistance import Particulars, holtrop_mennen
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"
LOADING_100FT = Path(__file__).parents[1] / "examples" / "hull-100ft" / "loading.json"
HULL = [{"type": "body", "name": "Hull"}]
DRIVE_NOTES = ("the propeller tip is only", "at full thrust")


def entry(cad, which, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=which, params={"note": False, **params})
    return r.get("result", r)


@pytest.fixture(scope="module")
def hull100():
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, PKG]) as c:
        yield c


def particulars(used: dict) -> Particulars:
    return Particulars(**{k: used[k] for k in Particulars.__dataclass_fields__})


def same(got: dict, want) -> None:
    for k in ("pd", "ear", "hub_immersion", "design_speed"):
        assert got[k] == pytest.approx(getattr(want, k), rel=1e-6, abs=1e-9), k
    # The checks of the thrust and the ventilation (v0.9.0) are in the CLI, not in ``propulsion``.
    assert [n for n in got["notes"] if not n.startswith(DRIVE_NOTES)] == want.notes
    for g, w in zip(got["points"], want.points, strict=True):
        for k in COLUMNS:
            if getattr(w, k) is None:
                assert g[k] is None, k
            else:
                assert g[k] == pytest.approx(getattr(w, k), rel=1e-6, abs=1e-9), (w.speed, k)
        assert g["notes"] == w.notes


@pytest.mark.parametrize("params, prop", [
    ({"screws": "twin", "rpm": 300, "design_speed_kn": 9, "eta_g": 0.92},
     Propeller(D=0.9, count=2, hub=0.55, rpm=300, eta_g=0.92)),
    ({"screws": "single", "pitch_ratio": 1.0, "ear": 0.55, "blades": 3, "scale": False},
     Propeller(D=0.9, Z=3, count=1, hub=0.55, pd=1.0, ear=0.55, scale=False)),
    ({"screws": "twin"}, Propeller(D=0.9, count=2, hub=0.55)),
])
def test_100ft_at_the_dwl(hull100, params, prop):
    res = entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=6, speed_last_kn=10,
                speed_count=5, diameter_mm=900, hub_mm=550, fuel_t=8.0, **params)
    p = particulars(res["used"])
    rows = holtrop_mennen(p, [6, 7, 8, 9, 10])
    want = propulsion(p, rows, prop, design_speed=params.get("design_speed_kn"), fuel=Fuel(mass=8.0))
    same(res["result"], want)


def test_100ft_condition_fuel_tanks(hull100):
    """At "Full load departure" the fuel is the mass in FO P and FO S, as `shipshape propulsion`."""
    data = json.loads(LOADING_100FT.read_text())
    entry(hull100, "loading-data", data=json.dumps(data), mode="replace")
    res = entry(hull100, "propulsion", hull=HULL, forward="+Y", condition="Full load departure", speed_first_kn=9,
                speed_last_kn=9, speed_count=1, diameter_mm=900, hub_mm=550, screws="twin", rpm=300, eta_g=0.92)
    assert res["fuel"]["mass"] == pytest.approx(8.108, abs=0.005)
    (q,) = res["result"]["points"]
    assert q["pb_kw"] == pytest.approx(58.33, rel=0.005)     # docs/propulsion.md
    only = entry(hull100, "propulsion", hull=HULL, forward="+Y", condition="Full load departure", speed_first_kn=9,
                 speed_last_kn=9, speed_count=1, diameter_mm=900, hub_mm=550, screws="twin", rpm=300, eta_g=0.92,
                 fuel_tanks="FO P")
    assert only["fuel"]["mass"] == pytest.approx(res["fuel"]["mass"] / 2, rel=1e-3)


def test_100ft_cruise_and_top_speed_marks(hull100):
    """Cruise and top speeds are added to the speeds and given (and marked on the charts)."""
    res = entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=6, speed_last_kn=10,
                speed_count=3, diameter_mm=900, hub_mm=550, fuel_t=8.0, cruise_speed_kn=9, top_speed_kn=11.5,
                draw_chart=True)
    speeds = [q["speed"] for q in res["result"]["points"]]
    assert speeds == pytest.approx([6, 8, 9, 10, 11.5])
    cruise, top = res["marked"]
    assert (cruise["name"], top["name"]) == ("Cruise", "Top")
    q9 = res["result"]["points"][2]
    assert cruise["pb_kw"] == q9["pb_kw"] and cruise["range_nm"] == q9["range_nm"] and cruise["pe"] == q9["pe"]
    assert res["drawing"]["name"] == "Shipshape propulsion"


def units(cad, **params):
    """`drawing-units` (it has no note field)."""
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    cad.call("plugin.run", path=str(PKG), approval=approval, entry="drawing-units", params={"design_units": "keep", **params})


def test_100ft_note_in_watts(hull100):
    """Drawing units "N and W": the note and the drawing give PB in W, also for a large craft. The
    installed power in W is the same check as in kW."""
    units(hull100, power="W")
    try:
        res = entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=8, speed_last_kn=10,
                    speed_count=2, diameter_mm=900, hub_mm=550, screws="twin", note=True, draw_table=True,
                    max_power_kw=60000.0, power_unit="W")
        # The reply stays in kW.
        pb = res["result"]["points"][-1]["pb_kw"]
        assert pb > 60.0
        assert any("above the installed power 60.000 kW" in n for n in res["result"]["points"][-1]["notes"])
        text = next(n["text"] for n in hull100.call("note.list")["notes"] if "PB (W)" in n["text"])
        assert f"{pb * 1e3:7.1f}" in text
        assert res["drawing"]["name"] == "Shipshape propulsion"
    finally:
        units(hull100, power="auto")


def test_errors(hull100):
    with pytest.raises(Exception, match="no P/D"):
        entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=9, speed_last_kn=9,
              speed_count=1, diameter_mm=900, hub_mm=550, screws="twin", rpm=2000)
    with pytest.raises(Exception, match="above the waterline"):
        entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=9, speed_last_kn=9,
              speed_count=1, diameter_mm=900, hub_mm=1500)


def test_100ft_battery_matches_python(hull100):
    """EL1: the plugin's battery path gives the same result as Python `add_battery` (marinekit.energy)."""
    from marinekit.energy import Battery, Drive

    from shipshape.propulsion import add_battery

    params = dict(hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=4, speed_last_kn=10, speed_count=7,
                  diameter_mm=900, hub_mm=550, screws="twin", rpm=300, design_speed_kn=9, power_source="battery",
                  battery_kwh=2000.0, pack_v=800.0, chemistry="nmc", motor_rated_kw=150.0,
                  motor_eta="10:0.85, 25:0.92, 50:0.95, 100:0.95", hotel_kw=15.0, draw_chart=True, draw_table=True,
                  cruise_speed_kn=7)
    res = entry(hull100, "propulsion", **params)
    assert res["power_source"] == "battery" and res["fuel"] is None
    p = particulars(res["used"])
    rows = holtrop_mennen(p, [4, 5, 6, 7, 8, 9, 10])
    want = propulsion(p, rows, Propeller(D=0.9, count=2, hub=0.55, rpm=300), design_speed=9)
    e = add_battery(want, Battery(2000.0, voltage=800.0, chemistry="nmc"),
                    Drive(motor_rated=150.0, motor_eta="10:0.85, 25:0.92, 50:0.95, 100:0.95", hotel=15.0))
    same(res["result"], want)
    for g, w in zip(res["energy"]["points"], e.points, strict=True):
        for k in ("p_draw_kw", "current_a", "c_rate", "endurance_h", "range_nm", "energy_per_nm", "eta_motor"):
            assert g[k] == pytest.approx(getattr(w, k), rel=1e-9), (w.speed, k)
        assert g["notes"] == w.notes
    for k in ("speed_kn", "range_nm", "energy_per_nm"):
        assert res["best_range"][k] == pytest.approx(e.best_range[k], rel=1e-9)
    assert res["battery"]["defaults"] == ["dod", "c_rate", "peukert", "rated_hours"]
    (cruise,) = res["energy"]["marked"]
    assert cruise["speed"] == 7 and cruise["p_draw_kw"] > 0
    assert res["drawing"]["name"] == "Shipshape propulsion"


def test_battery_errors(hull100):
    base = dict(hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=8, speed_last_kn=9, speed_count=2,
                diameter_mm=900, hub_mm=550, screws="twin", power_source="battery")
    with pytest.raises(Exception, match="battery energy"):
        entry(hull100, "propulsion", **base)
    with pytest.raises(Exception, match="rated power"):
        entry(hull100, "propulsion", battery_kwh=100.0, motor_eta="10:0.8, 50:0.9", **base)
    with pytest.raises(Exception, match="at least 50"):
        entry(hull100, "propulsion", battery_kwh=100.0, soh_pct=20.0, **base)


# -- thrusters from a data sheet (EL2) ----------------------------------------------------------------

T200 = Path(__file__).parent / "data" / "t200-16v.csv"


@pytest.fixture(scope="module")
def usv(tmp_path_factory):
    """A 2 m Wigley hull: a small USV."""
    from shipshape.testbodies import Wigley

    d = tmp_path_factory.mktemp("usv")
    design = d / "usv.sc"
    with Cad.headless(allow_paths=[d]) as c:
        c.insert_step(Wigley(L=2000, B=300, T=120, D=300).write_step(d / "usv.step"))
        c.save(design)
    with Cad.headless(design=design, allow_paths=[d, PKG]) as c:
        yield c, design


def test_thrusters_match_python(usv, tmp_path):
    """EL2: the built-in T200 table with two thrusters and a battery gives the numbers of the CLI."""
    from shipshape.cli import main

    cad, design = usv
    got = entry(cad, "propulsion", hull=[{"type": "body", "name": "Wigley"}], forward="+X", draft_mm=120.0,
                speed_first_kn=1, speed_last_kn=5, speed_count=5, drive="thruster", thruster_count=2,
                power_source="battery", battery_kwh=1.0, pack_v=16.0, draw_chart=True, draw_table=True)
    out = tmp_path / "usv.json"
    assert main(["propulsion", str(design), "--hull", "Wigley", "--forward", "+X", "--draft", "0.12",
                 "--speeds", "1:5:1", "--thruster", str(T200), "--thruster-count", "2", "--battery-kwh", "1",
                 "--pack-v", "16", "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    assert got["drive"] == "thruster" and got["power_source"] == "battery"
    assert len(got["points"]) == len(want["points"]) == 5
    for g, w in zip(got["points"], want["points"]):
        for k in ("speed", "rt", "thrust", "power_w", "pb_kw", "rpm", "load_pct"):
            if w[k] is None:
                assert g[k] is None, k
            else:
                assert g[k] == pytest.approx(w[k], rel=1e-6), k
    assert got["points"][-1]["power_w"] is None
    for g, w in zip(got["energy"]["points"], want["energy"]["points"]):
        assert g["range_nm"] == pytest.approx(w["range_nm"], rel=1e-6)
    assert set(got["notes"]) == set(want["notes"])
    assert got["drawing"]


def test_drive_checks_match_python(hull100, usv, tmp_path):
    """v0.9.0: the checks of the thrust and the ventilation give the numbers and notes of the CLI,
    for a propeller (100 ft hull, twin screws) and for thrusters with a shaft height (USV)."""
    from shipshape.cli import main

    out = tmp_path / "p.json"
    got = entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, speed_first_kn=6, speed_last_kn=10,
                speed_count=3, diameter_mm=900, hub_mm=550, screws="twin", fuel_t=8.0)
    assert main(["propulsion", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2",
                 "--speeds", "6:10:2", "--D", "0.9", "--hub", "0.55", "--screws", "2", "--fuel-mass", "8",
                 "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    pairs = [(got["drive_check"], want["drive_check"], got["result"]["notes"], want["result"]["notes"])]
    cad, design = usv
    got = entry(cad, "propulsion", hull=[{"type": "body", "name": "Wigley"}], forward="+X", draft_mm=120.0,
                speed_first_kn=1, speed_last_kn=3, speed_count=3, drive="thruster", thruster_count=2,
                thruster_z_mm=70.0, thruster_d_mm=76.0)
    assert main(["propulsion", str(design), "--hull", "Wigley", "--forward", "+X", "--draft", "0.12",
                 "--speeds", "1:3:1", "--thruster", str(T200), "--thruster-count", "2", "--thruster-z", "0.07",
                 "--thruster-d", "0.076", "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    pairs.append((got["drive_check"], want["drive_check"], got["notes"], want["notes"]))
    for g, w, gn, wn in pairs:
        assert g.keys() == w.keys()
        for k, v in w.items():
            assert g[k] == (pytest.approx(v, rel=1e-6) if isinstance(v, float) else v), k
        assert [n for n in gn if n.startswith(DRIVE_NOTES)] == [n for n in wn if n.startswith(DRIVE_NOTES)]
    assert any("ventilate" in n for n in pairs[1][2])
    with pytest.raises(Exception, match="together"):
        entry(cad, "propulsion", hull=[{"type": "body", "name": "Wigley"}], forward="+X", draft_mm=120.0,
              speed_first_kn=1, speed_last_kn=3, speed_count=3, drive="thruster", thruster_z_mm=70.0)


def test_thruster_errors(usv):
    cad, _ = usv
    base = dict(hull=[{"type": "body", "name": "Wigley"}], forward="+X", draft_mm=120.0, speed_first_kn=2,
                speed_last_kn=3, speed_count=2, drive="thruster")
    with pytest.raises(Exception, match="CSV file name"):
        entry(cad, "propulsion", thruster_data="file", **base)
    with pytest.raises(Exception, match="no file|files.read"):  # no export folder granted here
        entry(cad, "propulsion", thruster_data="file", thruster_file="none.csv", **base)
    with pytest.raises(Exception, match="not fuel"):
        entry(cad, "propulsion", fuel_t=0.01, **base)


# -- planing hulls (EL3a) -------------------------------------------------------------------------------


def test_savitsky_matches_python(hull100, tmp_path):
    """EL3a: the method savitsky in the plugin gives the CLI's Savitsky rows and propeller points."""
    from shipshape.cli import main

    got = entry(hull100, "propulsion", hull=HULL, forward="+Y", draft_mm=1200.0, method="savitsky",
                speed_first_kn=12, speed_last_kn=20, speed_count=3, diameter_mm=900, hub_mm=550, screws="twin",
                draw_chart=True, draw_table=True)
    out = tmp_path / "s.json"
    assert main(["propulsion", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2", "--method",
                 "savitsky", "--speeds", "12,16,20", "--D", "0.9", "--hub", "0.55", "--screws", "2",
                 "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    for k in ("displacement", "beam", "deadrise", "lcg"):
        assert got["planing"][k] == pytest.approx(want["planing"][k], rel=1e-5), k
    for g, w in zip(got["result"]["points"], want["result"]["points"], strict=True):
        assert (g["w"], g["t"], g["etar"]) == (0, 0, 1)
        for k in ("speed", "rt", "pe", "eta0", "pb_kw"):
            assert g[k] == pytest.approx(w[k], rel=1e-5), k
    assert got["method"].startswith("given w, t")


# -- battery sizing (EL3b) ----------------------------------------------------------------------------


def test_sizing_matches_python(hull100, tmp_path):
    """EL3b: the plugin sizes the battery as the CLI does, with the condition repeat, and does not change
    the loading data of the design."""
    from shipshape.cli import main

    data = json.loads(LOADING_100FT.read_text())
    entry(hull100, "loading-data", data=json.dumps(data), mode="replace")
    got = entry(hull100, "propulsion", hull=HULL, forward="+Y", condition="Full load departure", speed_first_kn=6,
                speed_last_kn=10, speed_count=5, diameter_mm=900, hub_mm=550, screws="twin", design_speed_kn=9,
                power_source="battery", target_range_nm=300.0, target_speed_kn=8.0, pack_v=800.0,
                motor_rated_kw=150.0, hotel_kw=10.0, battery_lcg_m=12.0, battery_vcg_m=1.0)
    out = tmp_path / "z.json"
    assert main(["propulsion", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--speeds", "6:10:1", "--D", "0.9",
                 "--hub", "0.55", "--screws", "2", "--design-speed", "9", "--target-range", "300", "--target-speed", "8",
                 "--pack-v", "800", "--motor-rated", "150", "--hotel", "10", "--loading", str(LOADING_100FT),
                 "--condition", "Full load departure", "--battery-lcg", "12", "--battery-vcg", "1.0",
                 "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    assert len(got["sizing"]["repeats"]) == len(want["sizing"]["repeats"])
    for k in ("energy_kwh", "mass_kg", "volume_l", "p_draw_kw"):
        assert got["sizing"]["sizing"][k] == pytest.approx(want["sizing"]["sizing"][k], rel=1e-4), k
    e8 = next(q for q in got["energy"]["points"] if q["speed"] == 8)
    assert e8["range_nm"] == pytest.approx(300.0, rel=0.01)


# -- battery energy from the battery items (EL4) ----------------------------------------------------


def test_battery_energy_from_items_matches_python(hull100, tmp_path):
    """EL4: no battery energy, a specific energy and a condition with battery items: the plugin takes
    the energy from the items' mass, as the CLI does. 8 t: with 10 t or 12 t SolidCraft 0.65 fails to
    cut the 100 ft hull at the waterline (solid.split_body, BSplineCurve::trim); not a Shipshape fault."""
    from shipshape.cli import main

    data = json.loads(LOADING_100FT.read_text())
    data["items"].append({"name": "Packs", "group": "lightship", "weight_group": "battery", "mass": 8.0,
                          "lcg": 12.0, "tcg": 0.0, "vcg": 1.0})
    for c in data["conditions"]:
        if c["name"] == "Full load departure":
            c["items"].append("Packs")
    loading = tmp_path / "loading.json"
    loading.write_text(json.dumps(data))
    entry(hull100, "loading-data", data=json.dumps(data), mode="replace")
    got = entry(hull100, "propulsion", hull=HULL, forward="+Y", condition="Full load departure", speed_first_kn=7,
                speed_last_kn=8, speed_count=2, diameter_mm=900, hub_mm=550, screws="twin",
                power_source="battery", specific_energy=150.0, pack_v=800.0)
    out = tmp_path / "e.json"
    assert main(["propulsion", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--loading", str(loading),
                 "--condition", "Full load departure", "--speeds", "7,8", "--D", "0.9", "--hub", "0.55",
                 "--screws", "2", "--specific-energy", "150", "--pack-v", "800", "--out", str(out)]) == 0
    want = json.loads(out.read_text())
    assert got["battery"]["energy"] == pytest.approx(want["battery"]["energy"], rel=1e-12) == 1200.0
    assert got["battery_note"] == want["battery_note"]
    for g, w in zip(got["energy"]["points"], want["energy"]["points"]):
        assert g["range_nm"] == pytest.approx(w["range_nm"], rel=1e-6)
    entry(hull100, "loading-data", data=LOADING_100FT.read_text(), mode="replace")
