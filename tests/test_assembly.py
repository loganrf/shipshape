"""Phase 6, step A1: analysis of a SolidCraft assembly (AS-01 to AS-06, AS-11) and V-10.

V-10: a box barge made as an assembly. A box envelope (BOM type reference), steel plates of
known size, and a mass item placed two times. The lightship mass and centre are checked against
a hand calculation, and the equilibrium draft against the closed form of a box."""

from __future__ import annotations

import json

import numpy as np

import pytest

from shipshape.assembly import PREFIX, make_envelope, read, with_assembly
from shipshape.cad import Cad
from shipshape.cli import main
from shipshape.loading import Loading
from shipshape.stability import equilibrium

pytestmark = pytest.mark.cad

L, B, D, T = 20000.0, 6000.0, 3000.0, 10.0   # mm
STEEL = 7.85                                  # t/m³
SEAWATER = 1.025

# Plates of the barge: name → (size, corner), mm.
PLATES = {
    "Bottom": ((L, B, T), (0.0, -B / 2, 0.0)),
    "Side P": ((L, T, D - 2 * T), (0.0, B / 2 - T, T)),
    "Side S": ((L, T, D - 2 * T), (0.0, -B / 2, T)),
    "Deck": ((L, B, T), (0.0, -B / 2, D - T)),
    "Transom": ((T, B - 2 * T, D - 2 * T), (0.0, -B / 2 + T, T)),
    "Bow": ((T, B - 2 * T, D - 2 * T), (L - T, -B / 2 + T, T)),
    "Bulkhead": ((T, B - 2 * T, D - 2 * T), (L / 2 - T / 2, -B / 2 + T, T)),
}
BATTERY_KG = 1500.0
BATTERY_CG = (500.0, 0.0, 400.0)      # mm, in the component's own axes
BATTERY_AT = (4000.0, 15000.0)       # mm, x of the two placements (symmetric about L/2)


def _plates(cad: Cad, names=None, gap: float = 0.0) -> list[str]:
    out = []
    for n, (size, corner) in PLATES.items():
        if names is not None and n not in names:
            continue
        size = (size[0] - gap, *size[1:]) if n == "Side S" else size
        cad.box(n, *size, list(corner))
        out.append(n)
    return out


def hand_lightship() -> tuple[float, tuple[float, float, float]]:
    """Mass (t) and centre (m) of the plates and the two batteries, by hand."""
    parts = []
    for size, corner in PLATES.values():
        v = size[0] * size[1] * size[2] * 1e-9
        parts.append((v * STEEL, [(corner[i] + size[i] / 2) / 1000 for i in range(3)]))
    for x in BATTERY_AT:
        parts.append((BATTERY_KG / 1000, [(x + BATTERY_CG[0]) / 1000, BATTERY_CG[1] / 1000, BATTERY_CG[2] / 1000]))
    m = sum(p for p, _ in parts)
    c = tuple(sum(p * q[i] for p, q in parts) / m for i in range(3))
    return m, c


@pytest.fixture(scope="module")
def barge(cad):
    env = cad.call("component.create", name="Hull form", activate=True)
    cad.box("Moulded hull", L, B, D, [0.0, -B / 2, 0.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=env["component"], bom_type="reference",
             properties={"shipshape.role": "envelope"})
    st = cad.call("component.create", name="Hull structure", activate=True)
    plates = _plates(cad)
    cad.call("material.assign", bodies=plates, material="Steel")
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=st["component"], properties={"shipshape.role": "weight"})
    el = cad.call("component.create", name="Electronics", activate=True)
    cad.box("Battery", 1000.0, 600.0, 500.0, [0.0, -300.0, 100.0])
    cad.call("component.activate.parent")
    cad.call("component.metadata.set", component=el["component"],
             properties={"shipshape.role": "mass-item", "shipshape.mass_kg": str(BATTERY_KG),
                         "shipshape.cg_mm": ",".join(str(v) for v in BATTERY_CG)})
    cad.call("occurrence.move", occurrence=el["occurrence"], translate=[BATTERY_AT[0], 0.0, 0.0])
    cad.call("occurrence.copy", occurrence=el["occurrence"], translate=[BATTERY_AT[1] - BATTERY_AT[0], 0.0, 0.0])
    return read(cad)


def test_roles_and_hull(barge):
    hull = barge.hull()
    assert hull.bodies == ["Moulded hull"] and hull.openings == []
    assert sorted(barge.with_role("weight")) == sorted(PLATES)
    assert len(barge.with_role("mass-item")) == 2     # the battery, placed two times
    assert barge.warnings == []


def test_v10_lightship_by_hand(barge):
    m, c = hand_lightship()
    tot = barge.total()
    assert tot.mass == pytest.approx(m, rel=1e-3)
    assert (tot.lcg, tot.tcg, tot.vcg) == pytest.approx(c, rel=1e-3, abs=1e-6)
    groups = {g.name: g for g in barge.groups()}
    assert set(groups) == {"Hull structure", "Electronics"}
    assert groups["Electronics"].mass == pytest.approx(2 * BATTERY_KG / 1000)
    assert groups["Electronics"].vcg == pytest.approx(BATTERY_CG[2] / 1000)


def test_v10_equilibrium_draft(cad, barge):
    tot = barge.total()
    f = equilibrium(cad, barge.hull(), tot.mass, tot.lcg, tot.tcg, tot.vcg)
    draft = tot.mass / (SEAWATER * L * B * 1e-6)
    assert f.draft == pytest.approx(draft, abs=1e-3)       # 1 mm
    assert abs(f.trim) < 1e-3


def test_loading_data(barge):
    data = {"items": [{"name": "Estimate: shell plating", "group": "lightship", "mass": 9.0, "lcg": 10, "tcg": 0, "vcg": 1},
                      {"name": "Crew", "group": "deadweight", "mass": 0.3, "lcg": 10, "tcg": 0, "vcg": 3}],
            "conditions": [{"name": "Arrival", "items": ["Estimate: shell plating", "Crew"]}]}
    out = with_assembly(data, barge)
    names = [i["name"] for i in out["items"]]
    assert f"{PREFIX}Hull structure" in names and "Estimate: shell plating" in names
    arrival = next(c for c in out["conditions"] if c["name"] == "Arrival")
    assert arrival["items"] == ["Crew", f"{PREFIX}Hull structure", f"{PREFIX}Electronics"]
    ld = Loading.from_json(out)
    assert {c.name for c in ld.conditions} == {"Arrival", "Lightship (assembly)"}
    again = with_assembly(out, barge)
    assert [i["name"] for i in again["items"]].count(f"{PREFIX}Electronics") == 1


def test_warnings_default_material_and_no_role():
    with Cad.headless() as cad:
        cad.box("Loose", 100.0, 100.0, 100.0, [0.0, 0.0, 0.0])
        c = cad.call("component.create", name="Gear", activate=True)
        cad.box("Winch", 200.0, 200.0, 200.0, [0.0, 0.0, 0.0])
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=c["component"], properties={"shipshape.role": "weight"})
        asm = read(cad)
    text = " | ".join(asm.warnings)
    assert "Loose: no role" in text
    assert "Winch: no material" in text and "Loose: no material" in text


def test_unknown_role_is_refused():
    with Cad.headless() as cad:
        c = cad.call("component.create", name="Gear", activate=True)
        cad.box("Winch", 200.0, 200.0, 200.0, [0.0, 0.0, 0.0])
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=c["component"], properties={"shipshape.role": "ballast"})
        with pytest.raises(ValueError, match="unknown role ballast"):
            read(cad)


@pytest.mark.parametrize("case", ["closed", "open deck", "gap"])
def test_envelope_from_plates(case):
    with Cad.headless() as cad:
        names = None if case != "open deck" else [n for n in PLATES if n != "Deck"]
        plates = _plates(cad, names, gap=30.0 if case == "gap" else 0.0)
        before = set(cad.body_names())
        # With no deck, the sides stop at D - T: the cap must be at or under the top of the sides.
        cap = (D - T) / 1000 if case == "open deck" else None
        env = make_envelope(cad, plates, cap=cap)
        after = set(cad.body_names())
        assert after - before == {"Envelope"}                 # the work bodies are gone
        if case == "gap":
            # The 30 mm gap at the bow end of one side opens the forward compartment.
            assert env.volume < 0.6 * L * B * D * 1e-9
            assert len(env.compartments) == 1 and env.compartments[0]["lcg"] < L / 2000
        else:
            depth = D - T if case == "open deck" else D
            assert env.volume == pytest.approx(L * B * depth * 1e-9, rel=1e-6)
            assert len(env.compartments) == 2
            assert sum(c["volume"] for c in env.compartments) + env.plates == pytest.approx(env.volume, rel=1e-6)
            assert env.notes == []


def test_cli(workdir, barge, cad):
    design = workdir / "barge.sc"
    cad.save(design)
    out = workdir / "asm.json"
    assert main(["assembly", str(design), "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    m, _ = hand_lightship()
    assert data["total"]["mass"] == pytest.approx(m, rel=1e-3)
    assert data["floating"]["draft"] == pytest.approx(m / (SEAWATER * L * B * 1e-6), abs=1e-3)


def test_cli_envelope_from_plates(workdir):
    """A plates-and-frames model with no hull body: the envelope comes from the plates."""
    design = workdir / "plates.sc"
    with Cad.headless(allow_paths=[workdir]) as cad:
        st = cad.call("component.create", name="Hull structure", activate=True)
        plates = _plates(cad)
        cad.call("material.assign", bodies=plates, material="Steel")
        cad.call("component.activate.parent")
        cad.call("component.metadata.set", component=st["component"], properties={"shipshape.role": "weight"})
        cad.save(design)
    out = workdir / "plates.json"
    assert main(["assembly", str(design), "--envelope-from", "Hull structure", "--out", str(out)]) == 0
    data = json.loads(out.read_text())
    m = sum(s[0] * s[1] * s[2] * 1e-9 * STEEL for s, _ in PLATES.values())
    assert data["total"]["mass"] == pytest.approx(m, rel=1e-3)
    assert data["envelope"]["volume"] == pytest.approx(L * B * D * 1e-9, rel=1e-6)
    assert data["hull"]["bodies"] == ["Envelope"]
    assert data["floating"]["draft"] == pytest.approx(m / (SEAWATER * L * B * 1e-6), abs=1e-3)


def hand_inertia() -> tuple[float, list[list[float]]]:
    """The lightship inertia (t·m², about G) of the plates and the two batteries, by hand: a box
    of mass m and sides a, b, c has m/12·(b²+c²) about its x axis."""
    m, g = hand_lightship()
    boxes = [(s[0] * s[1] * s[2] * 1e-9 * STEEL, s, [(c[i] + s[i] / 2) / 1000 for i in range(3)]) for s, c in PLATES.values()]
    for x in BATTERY_AT:
        boxes.append((BATTERY_KG / 1000, (1000.0, 600.0, 500.0), [(x + BATTERY_CG[0]) / 1000, 0.0, BATTERY_CG[2] / 1000]))
    inertia = np.zeros((3, 3))
    for mass, size, c in boxes:
        a, b, h = (v / 1000 for v in size)
        inertia += mass / 12 * np.diag([b * b + h * h, a * a + h * h, a * a + b * b])
        d = np.array(c) - np.array(g)
        inertia += mass * (d @ d * np.eye(3) - np.outer(d, d))
    return m, inertia.tolist()


def test_as07_inertia_by_hand(barge):
    """AS-07: the lightship inertia and radii of gyration against a hand calculation. A mass item
    has the inertia of its body (the 1000 x 600 x 500 mm battery box) with the item's mass, at the
    item's centre (``shipshape.cg_mm``)."""
    m, want = hand_inertia()
    got = barge.inertia()
    assert got.mass == pytest.approx(m, rel=1e-3)
    assert got.point_masses == []
    for i in range(3):
        assert got.inertia[i][i] == pytest.approx(want[i][i], rel=1e-3), i
    assert got.kxx == pytest.approx(np.sqrt(want[0][0] / m), rel=1e-3)
    assert got.roll_period(1.0) == pytest.approx(2 * np.pi * got.kxx / np.sqrt(9.81))
