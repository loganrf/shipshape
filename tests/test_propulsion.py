"""Phase 5, step R3: propulsion (spec RP-04 to RP-06, gate V-06 for w, t, ηR and η0)."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from shipshape.propulsion import (EXAMPLE_1982_PROPELLER, EXAMPLE_1982_PROPULSION, Fuel, Propeller, holtrop_factors,
                                  keller, kt_kq, propulsion, scale_correction)
from shipshape.resistance import EXAMPLE_1982, holtrop_mennen

P = EXAMPLE_1982_PROPULSION
#: docs/propulsion.md: the 100 ft hull at 9 kn, twin screw, both shafts (kW).
PB_100FT_9KN = 58.33


def test_bseries_coefficients():
    """B4-70, P/D 1.0: values of the open-water chart, and the term counts (39 KT, 47 KQ)."""
    from shipshape.propulsion import KQ_TERMS, KT_TERMS

    assert (len(KT_TERMS), len(KQ_TERMS)) == (39, 47)
    kt, kq = kt_kq(0.0, 1.0, 0.70, 4)
    assert kt == pytest.approx(0.4547, abs=1e-4) and 10 * kq == pytest.approx(0.6754, abs=1e-4)
    kt, kq = kt_kq(0.9, 1.0, 0.70, 4)
    assert 0.6 * kt == pytest.approx(0.0483, abs=1e-3)
    assert 0.9 * kt / (2 * math.pi * kq) == pytest.approx(0.681, abs=0.002)


def test_scale_correction_raises_efficiency():
    dkt, dkq = scale_correction(1.0, 0.7, 4, 8.0)
    assert dkt > 0 and dkq > 0 and dkq / 0.0331 > dkt / 0.1878


def test_v06_keller_and_factors():
    """The 1982 example at 25 kn: Keller AE/A0, w, t and ηR."""
    (row,) = holtrop_mennen(EXAMPLE_1982, [25.0])
    ear = keller(P["thrust"], 8.0, 4, 10.0 - 4.2, 0.2)
    assert ear == pytest.approx(0.7393, abs=5e-4)
    f = holtrop_factors(EXAMPLE_1982, row, EXAMPLE_1982_PROPELLER, 1.0, ear)
    assert f.w == pytest.approx(P["w"], rel=0.005)
    assert f.t == pytest.approx(P["t"], abs=1e-4)
    assert f.etar == pytest.approx(P["etar"], abs=1e-4)


def test_v06_operating_point():
    """At the paper's rpm: thrust, η0 and PS within 1 %."""
    rows = holtrop_mennen(EXAMPLE_1982, [25.0])
    r = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=P["n_hz"] * 60))
    (q,) = r.points
    assert r.ear == pytest.approx(0.739, abs=1e-3)
    assert q.thrust == pytest.approx(P["thrust"], rel=0.002)
    assert q.eta0 == pytest.approx(P["eta0"], rel=0.01)
    assert q.ps_kw == pytest.approx(P["ps_kw"], rel=0.01)
    assert q.rpm == pytest.approx(P["n_hz"] * 60, rel=1e-6)
    assert r.notes == [] and q.notes == []


def test_pitch_choices_and_notes():
    rows = holtrop_mennen(EXAMPLE_1982, [15.0, 20.0, 25.0])
    best = propulsion(EXAMPLE_1982, rows, EXAMPLE_1982_PROPELLER)
    at_rpm = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=99.564))
    assert best.points[-1].eta0 >= at_rpm.points[-1].eta0 - 1e-9
    fixed = propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, pd=1.0, ear=0.7))
    assert fixed.pd == 1.0 and fixed.ear == 0.7
    assert "risk of cavitation" in fixed.points[-1].notes[0]
    # A fixed pitch: rpm goes up with speed, J about the same.
    rpm = [q.rpm for q in fixed.points]
    assert rpm == sorted(rpm)
    with pytest.raises(ValueError, match="no P/D"):
        propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, rpm=400.0))
    with pytest.raises(ValueError, match="above the waterline"):
        propulsion(EXAMPLE_1982, rows, replace(EXAMPLE_1982_PROPELLER, hub=11.0))


def test_twin_screw_and_range():
    rows = holtrop_mennen(EXAMPLE_1982, [20.0])
    prop = Propeller(D=6.0, count=2, hub=3.2, rpm=110.0, eta_g=0.97)
    r = propulsion(EXAMPLE_1982, rows, prop, fuel=Fuel(mass=2000.0, sfc=180.0, reserve=10.0, margin=15.0))
    (q,) = r.points
    cb, cp, D = EXAMPLE_1982.cb, EXAMPLE_1982.cp, 6.0
    bt = math.sqrt(EXAMPLE_1982.B * EXAMPLE_1982.T)
    assert q.t == pytest.approx(0.325 * cb - 0.1885 * D / bt, abs=1e-12)
    assert q.etar == pytest.approx(0.9737 + 0.111 * (cp + 0.0225 * 0.75) - 0.06325 * r.pd, abs=1e-12)
    assert q.thrust == pytest.approx(q.rt / (1 - q.t) / 2, rel=1e-9)
    assert q.pb_kw == pytest.approx(q.pe / q.etad / 0.99 / 0.97, rel=1e-9)
    assert q.fuel_kg_h == pytest.approx(q.pb_kw * 1.15 * 0.180, rel=1e-9)
    assert q.range_nm == pytest.approx(2000e3 * 0.9 / q.fuel_kg_h * 20.0, rel=1e-9)
    assert q.rpm == pytest.approx(110.0, rel=1e-6)


@pytest.mark.cad
def test_hull100_command(tmp_path):
    """The 100 ft hull at "Full load departure", twin screw, D 0.9 m, 300 rpm at 9 kn
    (docs/propulsion.md). The fuel comes from the FO tanks of the condition."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    root = Path(__file__).parents[1]
    out = tmp_path / "p.json"
    assert main(["propulsion", str(root / "tests" / "data" / "hull-100ft.sc"), "--hull", "Hull", "--forward", "+Y",
                 "--loading", str(root / "examples" / "hull-100ft" / "loading.json"),
                 "--condition", "Full load departure", "--speeds", "8,9,10", "--D", "0.9", "--hub", "0.55",
                 "--screws", "2", "--rpm", "300", "--design-speed", "9", "--eta-g", "0.92",
                 "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert d["fuel"]["mass"] == pytest.approx(8.108, abs=0.005)
    r = d["result"]
    q = r["points"][1]
    assert q["speed"] == 9 and q["rpm"] == pytest.approx(300.0, rel=1e-6)
    assert q["rt"] == pytest.approx(7.44, abs=0.01)
    assert q["pb_kw"] == pytest.approx(PB_100FT_9KN, rel=0.005)


def test_battery_on_propulsion_points():
    """EL1: the battery path fills endurance and range from marinekit.energy, and leaves PB alone."""
    from marinekit.energy import Battery, Drive

    from shipshape.propulsion import add_battery

    rows = holtrop_mennen(EXAMPLE_1982, [14.0, 16.0, 18.0, 20.0])
    prop = Propeller(D=6.0, count=2, hub=3.2, rpm=110.0)
    r = propulsion(EXAMPLE_1982, rows, prop)
    pb = [q.pb_kw for q in r.points]
    battery = Battery(200_000.0, voltage=1000, dod=80, reserve=0, peukert=1.0, eta_bus=1.0, c_rate=20)
    drive = Drive(motor_eta=0.95, ctrl_eta=0.97, hotel=500.0, margin=15)
    e = add_battery(r, battery, drive, eta_g=0.8)
    for q, want_pb in zip(r.points, pb):
        assert q.pb_kw == want_pb and q.fuel_kg_h is None
        p_draw = q.pb_kw * 1.15 / (0.95 * 0.97) + 500.0
        assert q.endurance_h == pytest.approx(160_000.0 / p_draw, rel=1e-12)
        assert q.range_nm == pytest.approx(q.endurance_h * q.speed, rel=1e-12)
    assert e.best_range["speed_kn"] <= 20.0
    assert any("counted two times" in n for n in r.notes)


@pytest.mark.cad
def test_v11_hull100_battery(tmp_path):
    """V-11: the 100 ft hull with a battery in place of fuel. Range falls with speed above the best-range
    speed, the best-range speed is below the hull speed, and it moves up when the hotel load goes up."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    root = Path(__file__).parents[1]

    def run(hotel, name):
        out = tmp_path / name
        assert main(["propulsion", str(root / "tests" / "data" / "hull-100ft.sc"), "--hull", "Hull", "--forward", "+Y",
                     "--draft", "1.2", "--speeds", "3:11:1", "--D", "0.9", "--hub", "0.55", "--screws", "2",
                     "--rpm", "300", "--design-speed", "9", "--battery-kwh", "2000", "--pack-v", "800",
                     "--motor-rated", "150", "--motor-eta", "10:0.85,25:0.92,50:0.95,100:0.95", "--hotel", str(hotel),
                     "--out", str(out)]) == 0
        return json.loads(out.read_text())

    lo, hi = run(15.0, "lo.json"), run(40.0, "hi.json")
    assert lo["power_source"] == "battery" and lo["fuel"] is None
    b = lo["best_range"]
    assert b["from_fit"] and b["speed_kn"] < lo["hull_speed_kn"]
    assert hi["best_range"]["speed_kn"] > b["speed_kn"]
    pts = lo["result"]["points"]
    after = [q["range_nm"] for q in pts if q["speed"] > b["speed_kn"]]
    assert after == sorted(after, reverse=True)
    e9 = next(q for q in lo["energy"]["points"] if q["speed"] == 9)
    assert e9["current_a"] == pytest.approx(1000 * e9["p_draw_kw"] / 800, rel=1e-12)
    assert e9["eta_motor"] > 0.85


def test_battery_and_fuel_options_conflict():
    from shipshape.cli import main

    with pytest.raises(SystemExit, match="not both"):
        main(["propulsion", "x.sc", "--hull", "Hull", "--D", "1", "--battery-kwh", "10", "--fuel-mass", "1", "--draft", "1"])


# -- thrusters from a data sheet (EL2) ----------------------------------------------------------------

T200 = __import__("pathlib").Path(__file__).parent / "data" / "t200-16v.csv"


def test_thruster_points_with_a_battery():
    """EL2: thruster power from the T200 data goes to the battery as electrical power, with no second margin."""
    from marinekit.energy import Battery, Drive
    from marinekit.thruster import Thruster, thruster_points

    from shipshape.propulsion import add_battery, thruster_notes
    from shipshape.cli import _ThrusterResult

    from shipshape.resistance import Particulars

    usv = Particulars(L=2.0, B=0.3, TF=0.12, TA=0.12, volume=0.032, lcb=-1.0, cm=0.8, cwp=0.7, S=0.7, ie=10.0)
    rows = holtrop_mennen(usv, [1.0, 2.0, 3.0, 4.0])
    th = Thruster.from_csv(T200.read_text(), v_max=7.0, count=2, voltage=16)
    pts = thruster_points(rows, th, margin=15)
    assert [q.speed for q in pts] == [1.0, 2.0, 3.0, 4.0]
    for q, r in zip(pts, rows):
        assert q.thrust == pytest.approx(r.rt * 1.15 / 2, rel=1e-12)
        assert th.thrust_at(r.speed * 1852 / 3600, q.power_w) == pytest.approx(q.thrust * 1e3, rel=1e-6)
        assert q.pb_kw == pytest.approx(2 * q.power_w / 1e3, rel=1e-12)
    battery = Battery(1.0, voltage=16, dod=80, reserve=0, peukert=1.0, eta_bus=1.0, c_rate=5)
    e = add_battery(_ThrusterResult(pts, thruster_notes(th, pts)), battery,
                    Drive(motor_rated=None, hotel=0.01, margin=0.0, electrical=True))
    for q in pts:
        assert q.endurance_h == pytest.approx(0.8 / (q.pb_kw + 0.01), rel=1e-12)
    assert e.points[0].p_draw_kw < e.points[-1].p_draw_kw


@pytest.mark.cad
def test_v12_small_usv_cli(tmp_path):
    """V-12 in Shipshape: a 2 m Wigley USV with two T200 thrusters at 16 V and a 16 V, 1 kWh battery."""
    import json

    from shipshape.cad import Cad
    from shipshape.cli import main
    from shipshape.testbodies import Wigley

    design = tmp_path / "usv.sc"
    with Cad.headless(allow_paths=[tmp_path]) as cad:
        cad.insert_step(Wigley(L=2000, B=300, T=120, D=300).write_step(tmp_path / "usv.step"))
        cad.save(design)
    out, csv = tmp_path / "usv.json", tmp_path / "usv.csv"
    base = ["propulsion", str(design), "--forward", "+X", "--draft", "0.12", "--speeds", "1:4:1",
            "--thruster", str(T200), "--thruster-count", "2", "--thruster-volts", "16"]
    base[2:2] = ["--hull", "Wigley"]
    assert main([*base, "--battery-kwh", "1", "--pack-v", "16", "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["drive"] == "thruster" and data["power_source"] == "battery"
    pts = data["points"]
    assert [q["speed"] for q in pts] == [1, 2, 3, 4]
    powers = [q["power_w"] for q in pts]
    assert all(p is not None for p in powers) and powers == sorted(powers)
    assert data["thruster"]["count"] == 2
    assert any("safe side" in n for n in data["notes"])
    e = {q["speed"]: q for q in data["energy"]["points"]}
    assert e[2]["p_draw_kw"] == pytest.approx(pts[1]["pb_kw"] / 0.98, rel=1e-9)
    assert main([*base, "--out", str(csv)]) == 0
    assert csv.read_text().splitlines()[0].startswith("speed,rt,pe,w,t,thrust,power_w")
    with pytest.raises(SystemExit, match="not both"):
        main([*base, "--D", "0.1", "--out", str(out)])
    with pytest.raises(SystemExit, match="not fuel"):
        main([*base, "--fuel-mass", "0.01", "--out", str(out)])


# -- planing hulls (EL3a) -------------------------------------------------------------------------------


def test_savitsky_rows_give_pb():
    """EL3a: Savitsky rows go through the B-series propeller with w = t = 0 and ηR = 1, so ηD = η0
    and PD = PE / η0; a speed with no Savitsky result has no power and a note."""
    from shipshape.planing import Planing, savitsky
    from shipshape.propulsion import planing_rows
    from shipshape.resistance import Particulars

    FT, LB = 0.3048, 0.45359237e-3
    boat = Planing(displacement=10000 * LB, beam=7.8 * FT, deadrise=12.5, lcg=14.4 * FT, dcf=0.0)
    rows, notes = planing_rows(savitsky(boat, [20.0, 30.0, 40.0]))
    assert [r.speed for r in rows] == [20.0, 30.0, 40.0] and notes == []
    far = Planing(**{**boat.as_dict(), "lcg": 40.0})          # no trim balances the moments
    none, notes = planing_rows(savitsky(far, [40.0]))
    assert none == [] and "no result at 40 kn" in notes[0]
    hull = Particulars(L=9.0, B=2.4, TF=0.5, TA=0.5, volume=4.4, lcb=-5.0, cm=0.8, cwp=0.8, S=20.0, ie=15.0)
    res = propulsion(hull, rows, Propeller(D=0.45, Z=3, count=1, hub=0.1), wake=(0.0, 0.0))
    for q, r in zip(res.points, rows):
        assert (q.w, q.t, q.etar) == (0.0, 0.0, 1.0)
        assert q.etad == pytest.approx(q.eta0, rel=1e-12)
        assert q.pd_kw == pytest.approx(r.pe / q.eta0, rel=1e-12)
        assert q.thrust == pytest.approx(r.rt, rel=1e-12)
    assert not any("SAPP" in n for n in res.notes)
    with pytest.raises(ValueError, match="0 to below 1"):
        propulsion(hull, rows, Propeller(D=0.38, count=1, hub=0.1), wake=(1.0, 0.0))


@pytest.mark.cad
def test_savitsky_propulsion_cli(tmp_path):
    """EL3a on the 100 ft hull: --method savitsky gives PB at each speed and keeps the planing inputs."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    design = Path(__file__).parent / "data" / "hull-100ft.sc"
    out = tmp_path / "s.json"
    assert main(["propulsion", str(design), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2", "--method",
                 "savitsky", "--speeds", "12,16,20", "--D", "0.9", "--hub", "0.55", "--screws", "2",
                 "--battery-kwh", "2000", "--pack-v", "800", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert d["resistance_method"] == "savitsky" and d["planing"]["displacement"] > 50
    pts = d["result"]["points"]
    assert [q["speed"] for q in pts] == [12, 16, 20]
    assert all(q["w"] == 0 and q["t"] == 0 and q["etar"] == 1 for q in pts)
    assert [q["pb_kw"] for q in pts] == sorted(q["pb_kw"] for q in pts)
    assert d["energy"]["points"][0]["range_nm"] > d["energy"]["points"][-1]["range_nm"]


# -- battery sizing (EL3b) ----------------------------------------------------------------------------

SIZING_ARGS = ["--hull", "Hull", "--forward", "+Y", "--speeds", "6:10:1", "--D", "0.9", "--hub", "0.55",
               "--screws", "2", "--design-speed", "9", "--target-range", "300", "--target-speed", "8",
               "--pack-v", "800", "--motor-rated", "150", "--hotel", "10"]


@pytest.mark.cad
def test_v13_sizing_with_condition(tmp_path):
    """V-13 on the 100 ft hull: the sized battery goes into the condition, the run repeats until the mass
    settles (1 %), and the final run with that battery gives the target range."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    root = Path(__file__).parents[1]
    loading = root / "examples" / "hull-100ft" / "loading.json"
    before = loading.read_text()
    out = tmp_path / "z.json"
    assert main(["propulsion", str(root / "tests" / "data" / "hull-100ft.sc"), *SIZING_ARGS, "--loading",
                 str(loading), "--condition", "Full load departure", "--battery-lcg", "12", "--battery-vcg", "1.0",
                 "--out", str(out)]) == 0
    assert loading.read_text() == before                 # the loading file does not change
    d = json.loads(out.read_text())
    reps = d["sizing"]["repeats"]
    assert 2 <= len(reps) <= 6
    assert abs(reps[-1]["mass_t"] - reps[-2]["mass_t"]) <= 0.01 * reps[-2]["mass_t"]
    assert reps[-1]["draft"] > reps[0]["draft"]          # the battery mass sinks the hull
    e8 = next(q for q in d["energy"]["points"] if q["speed"] == 8)
    assert e8["range_nm"] == pytest.approx(300.0, rel=0.01)
    assert d["battery"]["energy"] == pytest.approx(d["sizing"]["sizing"]["energy_kwh"], rel=1e-12)
    assert d["sizing"]["sizing"]["mass_kg"] == pytest.approx(d["battery"]["energy"] / 0.120, rel=1e-9)


@pytest.mark.cad
def test_sizing_at_a_draft_and_errors(tmp_path):
    import json
    from pathlib import Path

    from shipshape.cli import main

    design = str(Path(__file__).parent / "data" / "hull-100ft.sc")
    out = tmp_path / "d.json"
    assert main(["propulsion", design, *SIZING_ARGS, "--draft", "1.2", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert len(d["sizing"]["repeats"]) == 1 and any("--draft" in n for n in d["sizing"]["notes"])
    e8 = next(q for q in d["energy"]["points"] if q["speed"] == 8)
    assert e8["range_nm"] == pytest.approx(300.0, rel=1e-9)
    with pytest.raises(SystemExit, match="target-speed"):
        main(["propulsion", design, *SIZING_ARGS[:-12], "--draft", "1.2", "--target-range", "100", "--out", str(out)])


@pytest.mark.cad
def test_battery_energy_from_items(tmp_path):
    """EL4: with a condition and --specific-energy and no --battery-kwh, the battery energy is the
    mass of the condition's battery items × the specific energy, with a note."""
    import json
    from pathlib import Path

    from shipshape.cli import main

    root = Path(__file__).parents[1]
    data = json.loads((root / "examples" / "hull-100ft" / "loading.json").read_text())
    data["items"].append({"name": "Packs", "group": "lightship", "weight_group": "battery", "mass": 12.0,
                          "lcg": 12.0, "tcg": 0.0, "vcg": 1.0})
    for c in data["conditions"]:
        if c["name"] == "Full load departure":
            c["items"].append("Packs")
    loading = tmp_path / "loading.json"
    loading.write_text(json.dumps(data))
    out = tmp_path / "e.json"
    assert main(["propulsion", str(root / "tests" / "data" / "hull-100ft.sc"), "--hull", "Hull", "--forward", "+Y",
                 "--loading", str(loading), "--condition", "Full load departure", "--speeds", "7,8", "--D", "0.9",
                 "--hub", "0.55", "--screws", "2", "--specific-energy", "150", "--pack-v", "800",
                 "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert d["power_source"] == "battery" and d["battery"]["energy"] == pytest.approx(12.0 * 150, rel=1e-12)
    assert "12 t × 150 Wh/kg = 1800 kWh" in d["battery_note"]


# -- thrust and ventilation checks (v0.9.0) -------------------------------------------------------


def test_drive_checks_by_hand():
    """The trim from the thrust is T·(VCG − z) / (Δ·g·GMl); the tip immersion is T_AP − z − D/2."""
    import math

    from shipshape.propulsion import TIP_LIMIT, TRIM_LIMIT, drive_checks
    from shipshape.resistance import G

    # 1 t craft, 2 kN thrust 0.4 m below G, GMl = 0.3 + 5.0 - 0.5 = 4.8 m.
    out, notes = drive_checks(2000.0, 0.1, 0.3, 0.6, 0.5, 1.0, 0.3, 5.0, vcg=0.5)
    deg = math.degrees(2000.0 * 0.4 / (1000 * G * 4.8))
    assert out["trim_deg"] == pytest.approx(deg, rel=1e-12) and deg < TRIM_LIMIT
    assert out["tip_immersion"] == pytest.approx(0.35) and notes == []
    assert out["thrust_weight"] == pytest.approx(2000.0 / (1000 * G))
    # G at the waterline (no VCG) and a stronger thrust: the trim note.
    out, notes = drive_checks(20000.0, 0.1, 0.3, 0.6, 0.5, 1.0, 0.3, 5.0, vcg=None)
    assert out["g_from"] == "waterline" and out["trim_deg"] > TRIM_LIMIT
    assert len(notes) == 1 and "bow-up" in notes[0]
    # A shallow shaft: the ventilation note; the shaft height in the note gives TIP_LIMIT·D.
    out, notes = drive_checks(200.0, 0.40, 0.3, 0.6, 0.5, 1.0, 0.3, 5.0, vcg=0.5)
    assert out["tip_immersion_d"] == pytest.approx(0.05 / 0.3) and "ventilate" in notes[0]
    assert f"{0.6 - TIP_LIMIT * 0.3 - 0.15:.3f} m" in notes[0]
    # A planing hull: no trim estimate.
    out, _ = drive_checks(2000.0, 0.1, 0.3, 0.6, 0.5, 1.0, 0.3, 5.0, vcg=0.5, trim=False)
    assert out["trim_deg"] is None


@pytest.mark.cad
def test_thruster_checks_cli(tmp_path):
    """The small USV with the thruster shaft height: the trim and the tip immersion from the run's
    own numbers, and a ventilation note for a shallow shaft."""
    import json
    import math

    from shipshape.cad import Cad
    from shipshape.cli import main
    from shipshape.resistance import G
    from shipshape.testbodies import Wigley

    design = tmp_path / "usv.sc"
    with Cad.headless(allow_paths=[tmp_path]) as cad:
        cad.insert_step(Wigley(L=2000, B=300, T=120, D=300).write_step(tmp_path / "usv.step"))
        cad.save(design)
    out = tmp_path / "usv.json"
    base = ["propulsion", str(design), "--hull", "Wigley", "--forward", "+X", "--draft", "0.12", "--speeds", "1:3:1",
            "--thruster", str(T200), "--thruster-count", "2", "--thruster-d", "0.076", "--out", str(out)]
    assert main([*base, "--thruster-z", "0.04"]) == 0
    data = json.loads(out.read_text())
    c = data["drive_check"]
    disp = data["used"]["volume"] * data["used"]["rho"] / 1000
    assert c["thrust_n"] == pytest.approx(max(data["thruster"]["thrust"]) * 2)
    assert c["weight_n"] == pytest.approx(disp * 1000 * G)
    assert c["tip_immersion"] == pytest.approx(0.12 - 0.04 - 0.038)
    assert 0 < c["trim_deg"] < 2 and not any("ventilate" in n or "bow-up" in n for n in data["notes"])
    assert c["g_from"] == "waterline" and c["g_height"] == pytest.approx(0.12)
    assert c["trim_deg"] == pytest.approx(math.degrees(c["thrust_n"] * (0.12 - 0.04) / (c["weight_n"] * c["gml"])))
    assert main([*base, "--thruster-z", "0.07"]) == 0
    data = json.loads(out.read_text())
    assert any("ventilate" in n for n in data["notes"])
    with pytest.raises(SystemExit, match="together"):
        main([*base[:-4], "--out", str(out), "--thruster-z", "0.07"])
    with pytest.raises(SystemExit, match="above the waterline"):
        main([*base, "--thruster-z", "0.2"])
