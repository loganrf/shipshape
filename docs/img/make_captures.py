"""Makes the plugin sheet captures in docs/img/ (PNG) with a headless SolidCraft.

Run from the repository root after plugin/build.sh, with the test extra installed:

    python docs/img/make_captures.py [--only NAME ...] [--dpi 100]

Each capture is a run of a plugin entry, as in the app, on the 100 ft test hull
(tests/data/hull-100ft.sc) with the example loading data (examples/hull-100ft/loading.json),
or on a new hull from Hull setup and Hull loft. The script exports the sheets that the entry
draws. It does not change the files in tests/ or examples/. Takes about 10 minutes.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from shipshape.cad import Cad

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PKG = ROOT / "plugin" / "shipshape"
DESIGN = ROOT / "tests" / "data" / "hull-100ft.sc"
LOADING = ROOT / "examples" / "hull-100ft" / "loading.json"
HULL = [{"type": "body", "name": "Hull"}]
SHIP = dict(hull=HULL, forward="+Y")


def entry(cad: Cad, name: str, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=name, params=params)
    return r.get("result", r)


def export(cad: Cad, res: dict, stem: str, dpi: int, sheets: int | None = None) -> list[Path]:
    """Exports the sheets of the drawing that an entry made, whole, with the title block."""
    d = res["drawing"]
    # The lines plan, arrangement and tank tables give the drawing's id; the drawing boxes of
    # the analyses give {name, sheet}.
    name = d.get("id", d.get("name")) if isinstance(d, dict) else d
    cad.call("drawing.open", drawing=name)
    info = cad.call("drawing.inspect", drawing=name)["sheets"]
    out = []
    for i, sh in enumerate(info[:sheets] if sheets else info):
        p = OUT / (f"{stem}.png" if len(info) == 1 or sheets == 1 else f"{stem}-{i + 1}.png")
        cad.call("drawing.export", sheet=sh["id"], format="png", path=str(p), dpi=dpi, colour="rgb")
        out.append(p)
    return out


def crop(p: Path, margin: int = 12) -> None:
    """Cuts a pictorial view out of its sheet: keeps the box of the content inside the frame."""
    from PIL import Image, ImageOps

    im = Image.open(p).convert("RGB")
    w, h = im.size
    inner = im.crop((int(0.03 * w), int(0.04 * h), int(0.97 * w), int(0.96 * h)))
    box = ImageOps.invert(inner).getbbox()
    if box:
        x0, y0 = int(0.03 * w), int(0.04 * h)
        im = im.crop((max(0, x0 + box[0] - margin), max(0, y0 + box[1] - margin),
                      min(w, x0 + box[2] + margin), min(h, y0 + box[3] + margin)))
    im.save(p, optimize=True)


def hull_100ft(cad: Cad, dpi: int, only: set[str]) -> None:
    entry(cad, "loading-data", data=LOADING.read_text(), mode="replace", note=False)
    jobs = {
        "sheet-hydrostatics": lambda: entry(cad, "hydro-table", **SHIP, first_mm=300, last_mm=1800, count=6,
                                            draw_side=True, side="port", draw_curves=True, draw_table=True,
                                            dwl_t=113.4, note=False),
        "sheet-stability": lambda: entry(cad, "stab-gz", **SHIP, condition="Full load departure",
                                         criteria="is2008-2.2", heel_max_deg=60, heel_step_deg=5, draw_gz=True,
                                         draw_gz_table=False, draw_criteria=True, note=False),
        "sheet-lines-plan": lambda: entry(cad, "lines-drawing", **SHIP),
        "sheet-arrangement": lambda: entry(cad, "arrangement-drawing", **SHIP, draft_mm=1200),
        "sheet-tank-tables": lambda: entry(cad, "tank-table", **SHIP, steps=10, draw_table=True, note=False),
        "sheet-loading": lambda: entry(cad, "loading-report", **SHIP, draw_table=True, note=False),
        "sheet-resistance": lambda: entry(cad, "resistance", **SHIP, draft_mm=1200, speed_first_kn=5.0,
                                          speed_last_kn=12.0, speed_count=8, draw_chart=True, draw_table=False,
                                          note=False),
    }
    for stem, job in jobs.items():
        if only and stem not in only:
            continue
        t = time.time()
        try:
            res = job()
            files = export(cad, res, stem, dpi, sheets=1)
            print(f"{stem}: {', '.join(f.name for f in files)} ({time.time() - t:.0f} s)")
        except Exception as e:  # keep the other captures
            print(f"{stem}: FAILED: {e}", file=sys.stderr)


def snapshot(cad: Cad, stem: str, dpi: int, view=None) -> None:
    """A shaded pictorial view of the design, on a sheet with no title block."""
    d = cad.call("drawing.create", name=stem, omit_first_sheet_title_block=True)
    sheet = d["sheets"][0]["id"]
    cad.call("drawing.view.base", sheet=sheet, view=view or "iso_front_left", visual_style="shaded_visible")
    cad.call("drawing.export", sheet=sheet, format="png", path=str(OUT / f"{stem}.png"), dpi=dpi, colour="rgb")
    crop(OUT / f"{stem}.png")
    print(f"{stem}: done")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--dpi", type=int, default=100)
    a = ap.parse_args(argv)
    only = set(a.only)
    with tempfile.TemporaryDirectory() as tmp:
        design = Path(tmp) / DESIGN.name
        shutil.copy(DESIGN, design)
        with Cad.headless(design=design, allow_paths=[tmp, OUT]) as cad:
            if not only or "hull-100ft-iso" in only:
                # Seen from below, so that the underwater form shows.
                snapshot(cad, "hull-100ft-iso", a.dpi, view={"direction": [1, -1, 0.5], "up": [0, 0, 1]})
            hull_100ft(cad, a.dpi, only)
        if not only or "hull-setup-loft" in only:
            with Cad.headless(allow_paths=[tmp, OUT]) as cad:
                res = entry(cad, "hull-setup", loa_m=24.0, lwl_m=22.0, lbp_m=22.0, beam_m=6.0, bwl_m=5.6,
                            depth_m=3.0, draft_m=1.4, stations=10, section="round-bilge", note=False)
                json.dumps(res)
                entry(cad, "hull-loft", note=False)
                snapshot(cad, "hull-setup-loft", a.dpi, view={"direction": [-1, -1, 0.5], "up": [0, 0, 1]})


if __name__ == "__main__":
    main()
