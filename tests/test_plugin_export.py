"""Phase 3, step 4: the plugin's exporters. `export-cfd` writes a closed STL, a sidecar JSON and
an OpenFOAM case stub in the folder that the user approved for the plugin.

A plugin writes files only in an approved folder, so these tests install the package (in a
scratch data folder) and approve a scratch export folder, as the app does at Install.
"""

from __future__ import annotations

import json
import math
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


def read_dxf(path: Path) -> list[dict]:
    """The entities of an ASCII DXF: {"type", "layer", "points" or "text"}; a POLYLINE has its vertices."""
    lines = path.read_text().split("\n")
    assert lines[-2] == "EOF"
    pairs = [(int(lines[i]), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    start = pairs.index((2, "ENTITIES"))
    out, cur = [], None
    for code, value in pairs[start + 1:]:
        if code == 0:
            if value == "VERTEX":
                cur = {"type": "VERTEX"}
                out[-1]["points"].append(cur)
            elif value in ("SEQEND", "ENDSEC", "EOF"):
                cur = {}
            else:
                cur = {"type": value, "points": []}
                out.append(cur)
        elif cur is not None:
            cur[code] = value
    for e in out:
        e["layer"] = e[8]
        if e["type"] == "POLYLINE":
            e["points"] = [(float(v[10]), float(v[20])) for v in e["points"]]
            e["closed"] = e[70] == "1"
        elif e["type"] == "LINE":
            e["points"] = [(float(e[10]), float(e[20])), (float(e[11]), float(e[21]))]
    return out


def read_offsets(path: Path) -> tuple[list[str], np.ndarray, list[str], np.ndarray]:
    """The two tables of the offsets CSV: (header, rows) for the half-breadths and for the heights."""
    text = path.read_text()
    assert text.startswith("Shipshape table of offsets,mm")
    blocks = text.split("\n\n")
    def table(block):
        rows = block.strip().split("\n")[1:]
        cells = [[float(c) if c else np.nan for c in r.split(",")] for r in rows[1:]]
        return rows[0].split(","), np.array(cells)
    return (*table(blocks[1]), *table(blocks[2]))


def test_lines_export_wigley(home, package, tmp_path):
    """The Wigley hull: the half-breadths of the offsets table and the curves of the DXF agree
    with the closed form, and each line family is on its own layer (EX-01 to EX-04)."""
    out = tmp_path / "out"
    out.mkdir()
    W = WIGLEY
    with Cad.headless(allow_paths=[package.parent, out, home, PKG, tmp_path]) as cad:
        (wig,) = cad.insert_step(W.write_step(tmp_path / "wigley.step"))
        plug = install(cad, package, out)
        res = plug.run("export-lines", hull=[{"type": "body", "name": wig}], forward="+X", name="wigley", stations=11,
                       waterline_spacing_mm=500.0, buttock_spacing_mm=500.0, dwl_mm=float(W.T), chord_mm=0.1)
        assert sorted(cad.measure()) == [wig]
        tol = 2 * res["chord_mm"] + 0.05

        head, hb, head2, hts = read_offsets(out / "wigley-offsets.csv")
        assert head == ["Station", "x", "WL 500", "WL 1000", "WL 1500", f"WL {W.T} (DWL)", "WL 2000", "WL 2500"]
        levels = [500.0, 1000.0, 1500.0, float(W.T), 2000.0, 2500.0]
        for row in hb[1:-1]:
            for z, got in zip(levels, row[2:]):
                assert got == pytest.approx(W.half_breadth(row[1], z), abs=tol), (row[1], z)
        assert np.isnan(hb[0, 2:]).all() and np.isnan(hb[-1, 2:]).all()         # the ends are points
        assert res["offsets"]["half_breadths"][5][0] == pytest.approx(hb[5, 2] / 1000, abs=1e-4)
        # Heights: Keel, Butt 500, Butt 1000, Sheer. At midship the buttock 500 meets the hull where y = 500.
        assert head2 == ["Station", "x", "Keel", "Butt 500", "Butt 1000", "Sheer"]
        mid = hts[5]
        assert mid[2] == pytest.approx(0.0, abs=tol) and mid[5] == pytest.approx(W.D, abs=tol)
        assert W.half_breadth(W.L / 2, mid[3]) == pytest.approx(500.0, abs=3 * tol)

        ents = read_dxf(out / "wigley.dxf")
        layers = {e["layer"] for e in ents}
        assert {"STATIONS", "WATERLINES", "BUTTOCKS", "DWL", "GRID", "PROFILE", "TEXT"} <= layers
        texts = [e[1] for e in ents if e["type"] == "TEXT"]
        assert {"AP", "FP", "5", "DWL", "PROFILE", "BODY PLAN", "HALF-BREADTH PLAN", "WL 500", "B 500"} <= set(texts)
        # The DWL curve of the half-breadth plan: y = y_base - half breadth, with the largest half breadth B/2.
        base = next(e for e in ents if e["type"] == "LINE" and e["layer"] == "GRID" and e["points"][0][1] < -100
                    and e["points"][0][1] == e["points"][1][1])["points"][0][1]
        dwl = [e for e in ents if e["type"] == "POLYLINE" and e["layer"] == "DWL"]
        assert dwl
        for e in dwl:
            for x, y in e["points"]:
                assert base - y == pytest.approx(W.half_breadth(x, W.T), abs=tol)
        assert max(base - y for e in dwl for _, y in e["points"]) == pytest.approx(W.B / 2, abs=tol)
        # The deck edge (y = B/2 f(x) at the deck: the sides are upright above T) and the diagonal
        # from the centreline at the DWL, down and out at 45°, developed above the centreline.
        deck = [p for e in ents if e["type"] == "POLYLINE" and e["layer"] == "DECK" for p in e["points"]]
        assert len(deck) > 20
        for x, y in deck:
            if 0.02 * W.L < x < 0.98 * W.L:
                assert base - y == pytest.approx(W.half_breadth(x, W.D), abs=tol + 2.0), x
        assert res["curves"]["diagonals"] == 1 and res["diagonals"][0]["height"] == pytest.approx(W.T / 1000)
        diag = [p for e in ents if e["type"] == "POLYLINE" and e["layer"] == "DIAGONALS" for p in e["points"]]
        assert len(diag) > 20
        c = math.cos(math.radians(45.0))
        for x, y in diag:
            t = y - base
            assert t > 0 and t * c == pytest.approx(W.half_breadth(x, W.T - t * c), abs=tol + 1.0), x
        # 9 station files (the ends are points): a closed outline at 1:1, with both sides.
        files = sorted(p.name for p in (out / "wigley-stations").iterdir())
        assert files == [f"st{i:02d}.dxf" for i in range(1, 10)]
        st = [e for e in read_dxf(out / "wigley-stations" / "st05.dxf") if e["layer"] == "STATIONS"]
        assert len(st) == 1 and st[0]["closed"]
        ys = [p[0] for p in st[0]["points"]]
        assert max(ys) == pytest.approx(W.B / 2, abs=tol) and min(ys) == pytest.approx(-W.B / 2, abs=tol)

        res = plug.run("export-lines", hull=[{"type": "body", "name": wig}], forward="+X", name="dry", write_files=False)
        assert res["written"] is False and not (out / "dry.dxf").exists()


def test_lines_export_100ft_hull(home, package, tmp_path):
    """The 100 ft hull: the half-breadths agree with the Python offsets (inspect.classify_points)."""
    from shipshape.frame import AxisMap
    from shipshape.offsets import offsets

    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(design=DESIGN_100FT, allow_paths=[DESIGN_100FT.parent, package.parent, out, home, PKG]) as cad:
        plug = install(cad, package, out)
        res = plug.run("export-lines", hull=[{"type": "body", "name": "Hull"}], dwl_mm=1200.0, note=True)
        assert sorted(cad.measure()) == ["Hull"]
        assert res["chord_mm"] < 1.0 and res["budget"]["host_calls"] < 100
        assert res["curves"] == {"stations": 11, "waterlines": 6, "buttocks": 3, "deck_edge_points": 81, "diagonals": 1}
        _, hb, _, _ = read_offsets(out / "lines-offsets.csv")
        xs, zs = hb[2:9, 1], [1000.0, 1200.0, 2000.0]
        ref = offsets(cad, Hull(bodies=["Hull"], frame=AxisMap(forward="+Y", up="+Z")), xs, zs)
        got = hb[2:9][:, [3, 4, 6]]
        assert np.allclose(got, ref.hb, atol=2 * res["chord_mm"] + 0.1)
        assert len(list((out / "lines-stations").iterdir())) == 11
        notes = [n["text"] for n in cad.call("note.list")["notes"]]
        assert any(n.startswith("Shipshape: lines plan export") for n in notes)
