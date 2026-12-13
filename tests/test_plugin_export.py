"""Phase 3, step 4: the plugin's exporters. `export-cfd` writes a closed STL, a sidecar JSON and
an OpenFOAM case stub in the folder that the user approved for the plugin.

A plugin writes files only in an approved folder, so these tests install the package (in a
scratch data folder) and approve a scratch export folder, as the app does at Install.
"""

from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

import numpy as np
import pytest

from conftest import BOX, WIGLEY
from shipshape.cad import Cad
from shipshape.hydrostatics import Hull, upright
from test_plugin import DESIGN_100FT, PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad


def read_stl(path: Path) -> np.ndarray:
    """The triangles of a binary STL: an array (n, 4, 3) of normal and three corners."""
    data = path.read_bytes()
    assert not data.startswith(b"solid")
    (n,) = struct.unpack_from("<I", data, 80)
    assert len(data) == 84 + 50 * n
    rec = np.frombuffer(data, dtype=np.dtype([("v", "<f4", (4, 3)), ("a", "<u2")]), count=n, offset=84)
    return rec["v"].astype(float)


def check_closed(tri: np.ndarray) -> float:
    """Checks that the mesh is closed with outward normals, and returns its volume."""
    corners = tri[:, 1:, :]
    keys = {}
    ids = np.array([[keys.setdefault(tuple(p), len(keys)) for p in t] for t in corners.round(6).tolist()])
    edges = {}
    for a, b, c in ids:
        for u, v in ((a, b), (b, c), (c, a)):
            edges[(u, v)] = edges.get((u, v), 0) + 1
    assert all(edges.get((v, u), 0) == n for (u, v), n in edges.items()), "the mesh has open edges"
    a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]
    vol = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
    n = np.cross(b - a, c - a)
    big = np.linalg.norm(n, axis=1) > 1e-9
    unit = n[big] / np.linalg.norm(n[big], axis=1)[:, None]
    assert np.allclose(unit, tri[big, 0, :], atol=2e-3), "the stored normals are not the triangle normals"
    assert vol > 0, "the normals point in"
    return vol


class Installed:
    """The plugin installed with an approved export folder."""

    def __init__(self, cad: Cad, folder: Path, out: Path):
        self.cad, self.folder, self.out = cad, folder, out
        self.approval = cad.call("plugin.inspect", path=str(folder))["approval"]

    def run(self, entry: str, **params) -> dict:
        r = self.cad.call("plugin.run", path=str(self.folder), approval=self.approval, entry=entry,
                          params={"note": False, **params})
        return r.get("result", r)


def install(cad: Cad, package: Path, out: Path) -> Installed:
    dry = cad.call("plugin.install", path=str(package), dry_run=True)
    assert dry["permissions"]["files"] == [{"name": "exports", "read": False, "write": True}]
    cad.call("plugin.install", path=str(package), approval=dry["approval"], archive=dry["archive"], replace=True,
             approve={"folders": [{"name": "exports", "path": str(out), "read": False, "write": True}]})
    return Installed(cad, Path(dry["folder"]), out)


@pytest.fixture(scope="module")
def package(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("package") / "shipshape.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in [PKG / "plugin.json", PKG / "shipshape.wasm", *sorted((PKG / "icons").glob("*.svg"))]:
            z.write(f, f"shipshape/{f.relative_to(PKG)}")
    return path


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """A scratch data folder, so that the test does not change the user's installed plugins."""
    mp = pytest.MonkeyPatch()
    data = tmp_path_factory.mktemp("data")
    mp.setenv("XDG_DATA_HOME", str(data))
    yield data
    mp.undo()


def test_cfd_export_box_and_wigley(home, package, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(allow_paths=[package.parent, out, home, PKG, tmp_path]) as cad:
        cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
        (wig,) = cad.insert_step(WIGLEY.write_step(tmp_path / "wigley.step"))
        plug = install(cad, package, out)
        assert home in plug.folder.parents

        # The box barge in metres, with the sidecar data at a draft of 1.5 m.
        res = plug.run("export-cfd", hull=[{"type": "body", "name": "Barge"}], forward="+X", name="barge", draft_mm=1500.0)
        assert res["files"] == ["barge.stl", "barge.json"] and res["written"] is True
        vol = check_closed(read_stl(out / "barge.stl"))
        assert vol == pytest.approx(BOX.L * BOX.B * BOX.D * 1e-9, rel=1e-6)
        side = json.loads((out / "barge.json").read_text())
        assert side == res["sidecar"]
        assert side["stl"]["closed"] is True and side["stl"]["units"] == "m" and side["stl"]["triangles"] == 12
        assert side["frame"]["reference_point"] == [0.0, 0.0, 0.0]
        (row,) = upright(cad, Hull(bodies=["Barge"]), [1.5])
        fl = side["floating"]
        for k, key in (("draft", "draft"), ("lwl", "lwl"), ("volume", "volume"), ("wetted_surface", "wsa"), ("lcb", "lcb")):
            assert fl[k] == pytest.approx(getattr(row, key), rel=1e-6), k
        assert fl["lcg"] == fl["lcb"] and fl["trim"] == 0.0
        assert sorted(cad.measure()) == ["Barge", wig]

        # The Wigley hull: half hull in mm, model axes, at a chord of 0.5 mm, with the OpenFOAM stub.
        res = plug.run("export-cfd", hull=[{"type": "body", "name": wig}], forward="+X", name="wigley", units="mm", half=True,
                       chord_mm=0.5, openfoam=True, lcg_m=1.0, draft_mm=float(WIGLEY.T))
        tri = read_stl(out / "wigley.stl")
        vol = check_closed(tri)
        whole = cad.measure([wig])[wig].volume
        assert vol == pytest.approx(whole / 2, rel=2e-3)
        assert tri[:, 1:, 1].min() == pytest.approx(0.0, abs=1e-3)      # the half is on y >= 0
        s = res["sidecar"]["stl"]
        assert s["half"] is True and s["chord_mm"] >= 0.5 and s["triangles"] == len(tri) <= 16384
        assert res["sidecar"]["floating"]["lcg"] == 1.0
        case = out / "wigley-openfoam"
        foam = read_stl(case / "constant" / "triSurface" / "wigley.stl")
        assert check_closed(foam) == pytest.approx(vol * 1e-9, rel=1e-5)          # metres
        block = (case / "system" / "blockMeshDict").read_text()
        assert "symmetryPlane" in block and "hex (0 1 2 3 4 5 6 7)" in block
        assert "wigley.stl" in (case / "system" / "snappyHexMeshDict").read_text()
        assert (case / "README.txt").exists()
        assert sorted(cad.measure()) == ["Barge", wig]

        # Only a check: no file.
        res = plug.run("export-cfd", hull=[{"type": "body", "name": "Barge"}], forward="+X", name="dry", write_files=False)
        assert res["written"] is False and not (out / "dry.stl").exists()
        with pytest.raises(Exception, match="file name"):
            plug.run("export-cfd", hull=[{"type": "body", "name": "Barge"}], name="../x")


def test_cfd_export_100ft_hull(home, package, tmp_path):
    """The 100 ft hull (forward +Y): a closed mesh in the ship frame inside the triangle budget."""
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, package.parent, out, home, PKG]) as cad:
        plug = install(cad, package, out)
        res = plug.run("export-cfd", hull=[{"type": "body", "name": "Hull"}], note=True)
        tri = read_stl(out / "hull.stl")
        vol = check_closed(tri)
        body = cad.measure(["Hull"])["Hull"]
        assert vol == pytest.approx(body.volume * 1e-9, rel=2e-3)
        s = res["sidecar"]["stl"]
        assert 4000 < s["triangles"] <= 16384 and 1.0 <= s["chord_mm"] < 10.0
        lo, hi = tri[:, 1:, :].min(axis=(0, 1)), tri[:, 1:, :].max(axis=(0, 1))
        assert hi[0] - lo[0] == pytest.approx(30.48, abs=0.05)          # x is the length
        assert lo[1] == pytest.approx(-hi[1], abs=1e-3)
        notes = [n["text"] for n in cad.call("note.list")["notes"]]
        assert any(n.startswith("Shipshape: CFD export") and "asked 1" in n for n in notes)
