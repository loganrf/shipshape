"""Phase 6, step A4: windage from the assembly (AS-10) and appendages in the resistance.

The V-10 barge gets a steel deckhouse (role weight), a mast off the centreplane (role windage,
no mass) and a rudder below the hull (role appendage)."""

from __future__ import annotations

import json

import pytest

from shipshape.assembly import read
from shipshape.cli import main
from shipshape.frame import AxisMap
from shipshape.loading import Loading
from shipshape.stability import condition_stability
from shipshape.weather import P_WIND, G, silhouette, side_view
from test_assembly import B, D, L, _plates

pytestmark = pytest.mark.cad

HOUSE = ((4000.0, 3000.0, 2000.0), (8000.0, -1500.0, D))        # size, corner (mm)
MAST = ((200.0, 200.0, 3000.0), (9000.0, 2000.0, D + 2000.0))
HOUSE_KG = 6000.0
RUDDER = ((600.0, 40.0, 700.0), (300.0, -20.0, -700.0))   # under the hull, touching it


def _box(cad, name, spec):
    size, corner = spec
    cad.box(name, *size, list(corner))


@pytest.fixture(scope="module")
def ship(cad, workdir):
    env = cad.call("component.create", name="Hull form", activate=True)
    cad.box("Moulded hull", L, B, D, [0.0, -B / 2, 0.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=env["component"], bom_type="reference",
             properties={"shipshape.role": "envelope"})
    parts = [("Hull structure", "weight", lambda: _plates(cad), "Steel"),
             ("Superstructure", "mass-item", lambda: [_box(cad, "House", HOUSE) or "House"], None),
             ("Mast", "windage", lambda: [_box(cad, "Mast pole", MAST) or "Mast pole"], None),
             ("Rudder", "appendage", lambda: [_box(cad, "Rudder blade", RUDDER) or "Rudder blade"], "Steel")]
    for name, role, make, material in parts:
        c = cad.call("component.create", name=name, activate=True)
        bodies = make()
        if material:
            cad.call("material.assign", bodies=bodies, material=material)
        cad.call("component.activate.parent")
        props = {"shipshape.role": role}
        if role == "mass-item":
            props["shipshape.mass_kg"] = str(HOUSE_KG)
        cad.call("component.metadata.set", component=c["component"], properties=props)
    path = workdir / "a4-barge.sc"
    cad.save(path)
    return read(cad), path


def _area(spec, wl):
    """The lateral area (m²) of a box above the level ``wl`` (m), and its centre height."""
    (a, _, h), (_, _, z0) = spec
    lo, hi = max(z0 / 1000, wl), (z0 + h) / 1000
    if hi <= lo:
        return 0.0, 0.0
    return a / 1000 * (hi - lo), (hi + lo) / 2


def test_windage_bodies_and_side_view(ship):
    asm, _ = ship
    assert set(asm.windage_bodies()) == {"Moulded hull", *asm.with_role("weight"), "House", "Mast pole", "Rudder blade"}
    assert side_view(AxisMap()) == "front" and side_view(AxisMap(forward="+Y")) in ("left", "right")


@pytest.mark.parametrize("trim", [0.0, 0.4])
def test_silhouette_by_hand(cad, ship, trim):
    """AS-10: the side silhouette of the hull, the deckhouse and the mast against the boxes. The
    rudder is below the hull (it adds to the area below the waterline)."""
    asm, _ = ship
    ap, fp = 1.2 + trim / 2, 1.2 - trim / 2

    def wl(x):
        return ap + (fp - ap) * x / (L / 1000)

    p = silhouette(cad, asm.windage_bodies(), AxisMap(), wl)
    hull_up = (L / 1000) * (D / 1000 - 1.2)                        # a trapezium: same area as level
    z_hull = (D / 1000 + 1.2) / 2 - trim ** 2 / (24 * (D / 1000 - 1.2))   # its centre, by integration
    parts = [(hull_up, z_hull), _area(HOUSE, 0.0), _area(MAST, 0.0)]
    a = sum(x for x, _ in parts)
    z = sum(x * y for x, y in parts) / a
    # A pixel is about 8.5 mm here: half a pixel on each edge is about 0.5 % of the area.
    assert p.area_above == pytest.approx(a, rel=5e-3)
    assert p.z_above == pytest.approx(z, abs=0.02)
    below = (L / 1000) * 1.2 + RUDDER[0][0] * RUDDER[0][2] * 1e-6
    assert p.area_below == pytest.approx(below, rel=5e-3)


def test_weather_criterion_with_assembly_windage(cad, ship):
    """2.3 with ``windage_from_assembly``: lw1 = P·A·Z / (1000·g·Δ), with A and Z from the
    silhouette, and the same result as typed windage items of those values."""
    asm, _ = ship
    tot = asm.total()
    crew = {"name": "Crew", "group": "deadweight", "mass": 0.3, "lcg": 10.0, "tcg": 0.0, "vcg": 3.0}
    items = [*({"name": f"Assembly: {g.name}", "group": "lightship", "mass": g.mass, "lcg": g.lcg, "tcg": g.tcg,
                "vcg": g.vcg} for g in asm.groups()), crew]
    data = {"items": items, "tanks": [], "conditions": [{"name": "Arrival", "items": [i["name"] for i in items]}],
            "weather": {"windage_from_assembly": True, "deck_edge": False}}
    hull = asm.hull()
    heels = list(range(0, 65, 5))
    cs = condition_stability(cad, hull, Loading.from_json(data), "Arrival", "is2008-general", heels)
    w = cs.assessment.weather[0]
    fl = cs.floating

    def wl(x):
        return fl.draft_ap + (fl.draft_fp - fl.draft_ap) * x / (L / 1000)

    p = silhouette(cad, list(dict.fromkeys(hull.bodies + asm.windage_bodies())), hull.frame, wl)
    z = p.z_above - p.z_below
    assert w.z == pytest.approx(z, rel=1e-6)
    assert w.lw1 == pytest.approx(P_WIND * p.area_above * z / (1000 * G * cs.condition.displacement), rel=1e-6)
    assert tot.mass > 0


def test_resistance_with_assembly_appendages(workdir):
    """With no --hull, the resistance takes the envelope as the hull and the appendage bodies
    for SAPP: the same as --hull and --appendages given by hand. (A Wigley hull: Holtrop-Mennen
    does not take a box.)"""
    from conftest import WIGLEY
    from shipshape.cad import Cad

    design = workdir / "a4-wigley.sc"
    with Cad.headless(allow_paths=[workdir]) as cad:
        env = cad.call("component.create", name="Hull form", activate=True)
        (hull,) = cad.insert_step(WIGLEY.write_step(workdir / "a4-wigley.step"))
        cad.call("component.activate.parent")
        for c in cad.call("component.list", compact=True, bodies=True)["components"]:
            if hull in (c.get("bodies") or []) or c["id"] == env["component"]:
                cad.call("component.metadata.set", component=c["id"], properties={"shipshape.role": "envelope"})
        rud = cad.call("component.create", name="Rudder", activate=True)
        _box(cad, "Rudder blade", RUDDER)
        cad.call("material.assign", bodies=["Rudder blade"], material="Steel")
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=rud["component"], properties={"shipshape.role": "appendage"})
        cad.save(design)
    a, b = workdir / "res-asm.json", workdir / "res-hand.json"
    args = ["--draft", "1.875", "--speeds", "4,6"]
    assert main(["resistance", str(design), *args, "--out", str(a)]) == 0
    assert main(["resistance", str(design), "--hull", hull, "--appendages", "Rudder blade", *args, "--out", str(b)]) == 0
    got, want = json.loads(a.read_text()), json.loads(b.read_text())
    assert got["measured"]["particulars"]["sapp"] == pytest.approx(want["measured"]["particulars"]["sapp"])
    x, t, h = (v / 1000 for v in RUDDER[0])
    sapp = 2 * (x * h + t * h + x * t)          # all of its faces are under the waterline
    assert got["measured"]["particulars"]["sapp"] == pytest.approx(sapp, rel=1e-3)
    assert [r["rt"] for r in got["rows"]] == pytest.approx([r["rt"] for r in want["rows"]])


def test_cli_assembly_prints_inertia(ship, workdir, capsys):
    _, design = ship
    out = workdir / "asm-a4.json"
    assert main(["assembly", str(design), "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["inertia"]["kxx"] > 0 and data["inertia"]["roll_period"] > 0
    assert "radii of gyration" in capsys.readouterr().err


