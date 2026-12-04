"""Capture real approval-desk regions for the video (real UI only, no mock-ups). Run after `munim desk docs/evidence/demo`.

    python3 video/tangkap.py        → video/assets/<scene>.png (device scale 3 for case columns, see ZOOM)

Pattern adapted from the author's BrokenSince video tooling (Apache-2.0, ADR 0009). The SCENES table is the only place to
change what the video shows.
"""
import pathlib
import sys

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "video" / "assets"

# scene id → (page, CSS selector of the element to frame). One case, one column, so the text stays legible in the video:
# the "What came in" column for the voice note that is played, "What Munim read" for each case, the reply for approvals.
SCENES = {
    "apa": ("index.html", "header.top"),
    "sie": ("index.html", "#in-029 section.col-in"),
    "kes1": ("index.html", "#in-031 section.col-read"),
    "kes2": ("index.html", "#in-012 section.col-read"),
    "kes3": ("index.html", "#in-029 section.col-read"),
    "kes4": ("index.html", "#in-026 section.col-read"),
    "kes5": ("index.html", "#in-040 section.col-read"),
    "lulus": ("index.html", "#in-015 section.col-out"),
}
# The desk caps a column at about 440 CSS px; device scale 3 turns that into ~1330 video px (3x zoom: body text ~45 px tall in
# the 1080p frame). The header is wide, so it keeps scale 2 and is fitted to the frame.
SCALE = {"apa": 2}
ZOOM, WIDTH = 3, 1600


def trim_bottom(path: pathlib.Path, pad: int) -> None:
    """A column stretches to its row's height; drop the empty paper below its last line so the video doesn't pan into blank."""
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, im.getpixel((im.width - 1, im.height - 1)))
    box = ImageChops.difference(im, bg).getbbox()
    if box and box[3] + pad < im.height:
        im.crop((0, 0, im.width, box[3] + pad)).save(path)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for scene, (page, sel) in SCENES.items():
            pg = b.new_page(viewport={"width": WIDTH, "height": 900}, device_scale_factor=SCALE.get(scene, ZOOM),
                            color_scheme="light")
            pg.goto(f"file://{SITE / page}")
            pg.evaluate("document.fonts.ready")
            el = pg.locator(sel).first
            el.screenshot(path=str(OUT / f"{scene}.png"), animations="disabled")
            trim_bottom(OUT / f"{scene}.png", 16 * SCALE.get(scene, ZOOM))
            box = el.bounding_box() or {"width": 0, "height": 0}
            print(scene, page, round(box["width"]), "x", round(box["height"]))
            pg.close()
        b.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
