"""v0.5.0, step B1: the stability booklet (``loading-report`` with ``booklet``) on the barge.

The booklet is one drawing with a sheet for each part, written as one PDF by the plugin. The
checks: the PDF is there and has one page for each part; the numbers of the cover agree with
the ``stab-gz`` and ``damage-stability`` entries run alone; the booklet changes nothing in
the model and leaves no other drawings."""

from __future__ import annotations

import re
import zlib

import pytest

from shipshape.cad import Cad
from test_plugin import PKG
from test_plugin_export import home, install, package  # noqa: F401 (fixtures)

pytestmark = pytest.mark.cad

HULL = [{"type": "body", "name": "Hull"}]
DESIGN = PKG / "tests" / "barge-damage.sc"


def pdf_pages(data: bytes) -> list[bytes]:
    """The content streams of the pages, unpacked."""
    pages = re.findall(rb"/Type /Page /Parent .*?/Contents (\d+) 0 R", data)
    out = []
    for n in pages:
        m = re.search(rb"\n" + n + rb" 0 obj\n<<[^>]*/Length (\d+) /Filter /FlateDecode >>\nstream\n", data)
        start = m.end()
        out.append(zlib.decompress(data[start:start + int(m.group(1))]))
    return out


def test_booklet(home, package, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(design=DESIGN, allow_paths=[DESIGN.parent, package.parent, out, home, PKG, tmp_path]) as cad:
        plug = install(cad, package, out)
        before = cad.call("drawing.list")["drawings"]
        # EL4: a battery item in no condition (the stability does not change) goes in the cover's table.
        plug.run("loading-item", kind="weight", name="Packs", group="lightship", battery=True, chemistry="lfp",
                 energy_kwh=20.0, mass_t=0.2, lcg_m=5.0, tcg_m=0.0, vcg_m=0.4)
        res = plug.run("loading-report", hull=HULL, forward="+X", booklet=True, booklet_damage=True, name="barge-book",
                       standards="ABS Rules, Part 4, Chapter 8")
        bk = res["booklet"]
        assert bk["battery"] == [{"name": "Packs", "mass": 0.2, "lcg": 5.0, "vcg": 0.4, "chemistry": "lfp",
                                  "energy_kwh": 20.0}]
        assert bk["standards"] == "ABS Rules, Part 4, Chapter 8"
        assert bk["written"] and bk["file"] == "barge-book.pdf"
        assert bk["parts"] == ["Cover and particulars", "Hydrostatic table", "KN table", "Tank tables",
                               "Loading conditions", "Condition Departure", "Condition Loaded", "Damage cases"]
        data = (out / "barge-book.pdf").read_bytes()
        assert data.startswith(b"%PDF-1.4") and len(data) == bk["bytes"] < 1 << 20
        pages = pdf_pages(data)
        assert len(pages) == bk["pages"] == len(bk["sheets"]) == len(bk["parts"])
        # Each page draws its sheet (lines) and its notes and tables as PDF text.
        for p in pages:
            assert b"\nS\n" in p and b"BT" in p and b" Tf" in p
        assert any(b"Departure" in p for p in pages)
        # The cover agrees with the entries run alone.
        for c in bk["conditions"]:
            alone = plug.run("stab-gz", hull=HULL, forward="+X", condition=c["condition"])
            fl = alone["equilibrium"]
            assert c["draft"] == pytest.approx(fl["draft"], abs=1e-9)
            assert c["gmt"] == pytest.approx(fl["gmt"], abs=1e-9)
            assert c["displacement"] == pytest.approx(alone["curve"]["displacement"], abs=1e-9)
            assert c["passed"] == alone["assessment"]["passed"]
        (d,) = bk["damage"]
        alone = plug.run("damage-stability", hull=HULL, forward="+X", condition=d["condition"], case=d["case"],
                         heel_max_deg=40, heel_step_deg=5)
        assert d["draft"] == pytest.approx(alone["floating"]["draft"], abs=1e-9)
        assert d["passed"] == alone["criteria"]["passed"]
        # One booklet drawing, and the hull is as it was.
        after = {x["name"] for x in cad.call("drawing.list")["drawings"]} - {x["name"] for x in before}
        assert after == {"Shipshape stability booklet"}
        assert sorted(cad.measure()) == ["Hull"]
