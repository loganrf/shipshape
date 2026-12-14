"""The plugin entry cfd, steps case and import (CF-01 to CF-11), give the same case and the same
results as ``shipshape cfd-case`` and ``shipshape cfd-import``."""

import json
import re
import shutil
from pathlib import Path

import pytest

from shipshape import cfd
from shipshape.cad import Cad
from shipshape.cli import main
from test_plugin_export import PKG, home, install, package  # noqa: F401 (fixtures)

DESIGN_100FT = Path(__file__).parent / "data" / "hull-100ft.sc"
HULL = [{"type": "body", "name": "Hull"}]
NUM = re.compile(r"-?\d+\.?\d*(?:e[-+]?\d+)?")


def same_text(a: str, b: str, rel: float = 1e-4) -> None:
    """Same text, the numbers within ``rel`` (the two measurements differ in the last digits)."""
    assert NUM.sub("#", a) == NUM.sub("#", b)
    for x, y in zip(NUM.findall(a), NUM.findall(b)):
        assert float(x) == pytest.approx(float(y), rel=rel, abs=1e-6)


def same_json(a, b, rel: float = 1e-4) -> None:
    if isinstance(a, dict):
        assert set(a) == set(b)
        for k in a:
            same_json(a[k], b[k], rel)
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            same_json(x, y, rel)
    elif isinstance(a, float) or isinstance(b, float):
        assert float(a) == pytest.approx(float(b), rel=rel, abs=1e-9)
    else:
        assert a == b


def forces_file(rx: float, n: int = 200) -> str:
    """A forces.dat as openfoam.org 11 to 13 write it (half hull: Fx pressure and viscous)."""
    lines = ["# Forces", "# CofR          : (14.5 0 0)", "# Time          forces(pressure viscous)\tmoments(pressure viscous)"]
    for i in range(1, n + 1):
        lines.append(f"{i}\t(({-0.4 * rx:.6e} 1.0e+01 2.0e+05) ({-0.6 * rx:.6e} 0 0)) ((0 0 0) (0 0 0))")
    return "\n".join(lines) + "\n"


def test_case_and_import_100ft(home, package, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, package.parent, out, home, PKG]) as cad:
        plug = install(cad, package, out)
        res = plug.run("cfd", step="case", hull=HULL, forward="+Y", draft_mm=1200, speeds="8, 9", name="h100", mesh_study=True,
                       processors=4, note=True)
        assert res["written"] and len(res["runs"]) == 4 and res["setup"]["half"] is True
        notes = [n["text"] for n in cad.call("note.list")["notes"]]
        assert any(n.startswith("Shipshape: OpenFOAM case") for n in notes)
    py = tmp_path / "py"
    assert main(["cfd-case", str(DESIGN_100FT), "--hull", "Hull", "--forward", "+Y", "--draft", "1.2", "--speeds", "8,9",
                 "--out", str(py), "--mesh-study", "--np", "4"]) == 0
    plug_files = sorted(str(p.relative_to(out / "h100")) for p in (out / "h100").rglob("*") if p.is_file())
    py_files = sorted(str(p.relative_to(py)) for p in py.rglob("*") if p.is_file())
    assert plug_files == py_files
    for rel in py_files:
        if rel.endswith(".stl"):
            continue
        a, b = (out / "h100" / rel).read_text(), (py / rel).read_text()
        if rel.endswith(".json"):
            da, db = json.loads(a), json.loads(b)
            da["name"] = db["name"] = da["setup"]["name"] = db["setup"]["name"] = "x"
            same_json(da, db)
        else:
            same_text(a.replace("h100", "py"), b)
    # Results: a forces file in each base run; the import gives the same numbers as Python.
    for kn, rx in (("08.00", 1000.0), ("09.00", 1400.0)):
        for root in (out / "h100", py):
            (root / f"run-{kn}kn" / "forces.dat").write_text(forces_file(rx))
    desc, runs, notes = cfd.read_results(py)
    assert [r.RT for r in runs] == pytest.approx([2.0, 2.8])
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, package.parent, out, home, PKG]) as cad:
        plug = install(cad, package, out)
        imp = plug.run("cfd", step="import", name="h100", hull=HULL, forward="+Y", draft_mm=1200, note=True, draw_chart=True,
                       draw_table=True)
    assert [r["dir"] for r in imp["runs"]] == [r.dir for r in runs]
    for a, b in zip(imp["runs"], runs):
        same_json({k: a[k] for k in ("RT", "RP", "RV", "CT", "CF_ittc", "Fz", "PE", "spread")},
                  {k: getattr(b, k) for k in ("RT", "RP", "RV", "CT", "CF_ittc", "Fz", "PE", "spread")}, rel=1e-6)
    assert imp["notes"] == notes and imp["mesh_study"] is None
    assert [h["speed"] for h in imp["holtrop"]] == [8.0, 9.0] and imp["drawing"]["name"] == "Shipshape CFD"
    shutil.rmtree(out / "h100")
