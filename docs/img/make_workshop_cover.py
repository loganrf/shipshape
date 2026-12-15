"""Makes docs/img/workshop-cover.png, the cover picture of the SolidCraft Workshop listing.

Run from the repository root (needs Pillow):

    python docs/img/make_workshop_cover.py

The cover is 1600 x 1200 (4:3, the Workshop crops cards to 4:3). It uses only the plugin's own
captures in docs/img/ (make_captures.py makes them with a headless SolidCraft): the 100 ft test
hull, and parts of the lines plan, the stability sheet and the hydrostatics sheet. The text uses
DejaVu Sans (free licence, see ATTRIBUTION.md).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

IMG = Path(__file__).resolve().parent
OUT = IMG / "workshop-cover.png"
W, H = 1600, 1200
NAVY = (22, 44, 77)
PAPER = (246, 247, 249)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def panel(name: str, box: tuple[int, int, int, int], size: tuple[int, int]) -> Image.Image:
    """Crops `box` (pixels of the capture) and fits it in `size`, on white."""
    crop = Image.open(IMG / name).convert("RGB").crop(box)
    crop.thumbnail(size, Image.LANCZOS)
    out = Image.new("RGB", size, "white")
    out.paste(crop, ((size[0] - crop.width) // 2, (size[1] - crop.height) // 2))
    return out


def main() -> None:
    cover = Image.new("RGB", (W, H), PAPER)
    draw = ImageDraw.Draw(cover)

    # Title band with the hull.
    band = 370
    draw.rectangle((0, 0, W, band), fill=NAVY)
    draw.text((60, 40), "Shipshape", font=ImageFont.truetype(BOLD, 100), fill="white")
    sub = ImageFont.truetype(FONT, 36)
    draw.text((64, 170), "Naval architecture for SolidCraft", font=sub, fill=(200, 215, 235))
    small = ImageFont.truetype(FONT, 27)
    lines = ["Hydrostatics, stability and IS Code criteria", "Resistance, propulsion and planing",
             "Lines plan, tank tables and loading drawings"]
    for i, line in enumerate(lines):
        draw.text((66, 232 + 40 * i), line, font=small, fill="white")
    hull = Image.open(IMG / "hull-100ft-iso.png").convert("RGBA")
    hull.thumbnail((640, 270), Image.LANCZOS)
    plate = Image.new("RGBA", (hull.width + 40, hull.height + 40), (255, 255, 255, 255))
    plate.alpha_composite(hull, (20, 20))
    cover.paste(plate.convert("RGB"), (W - plate.width - 50, (band - plate.height) // 2))

    # The lines plan (profile, half-breadth and body plan), then the GZ curve with the IS Code
    # criteria and the hydrostatic curves. Boxes are pixels of the 100 dpi captures.
    def place(p: Image.Image, x: int, y: int) -> None:
        cover.paste(p, (x, y))
        draw.rectangle((x - 1, y - 1, x + p.width, y + p.height), outline=(170, 178, 190), width=2)

    m = 50
    place(panel("sheet-lines-plan.png", (110, 550, 2245, 1140), (W - 2 * m, 380)), m, band + 30)
    y2, h2, w2 = band + 440, H - band - 440 - 30, (W - 2 * m - 30) // 2
    # The GZ curve, with the IS Code table beside it (without the title block of the sheet).
    stab = Image.open(IMG / "sheet-stability.png").convert("RGB")
    gz, table = stab.crop((60, 125, 860, 1110)), stab.crop((880, 125, 1530, 330))
    both = Image.new("RGB", (gz.width + table.width + 20, gz.height), "white")
    both.paste(gz, (0, 0))
    both.paste(table, (gz.width + 20, 20))
    both.thumbnail((w2, h2), Image.LANCZOS)
    p = Image.new("RGB", (w2, h2), "white")
    p.paste(both, ((w2 - both.width) // 2, (h2 - both.height) // 2))
    place(p, m, y2)
    place(panel("sheet-hydrostatics.png", (880, 405, 1610, 850), (w2, h2)), m + w2 + 30, y2)
    cover.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(IMG.parents[1])} ({W} x {H})")


if __name__ == "__main__":
    main()
