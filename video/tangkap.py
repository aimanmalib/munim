"""Capture real approval-desk regions for the video (real UI only, no mock-ups). Run after `munim desk docs/evidence/demo`.

    python3 video/tangkap.py        → video/assets/<scene>.png (1600 px wide CSS viewport, device scale 2)

Pattern adapted from the author's BrokenSince video tooling (Apache-2.0, ADR 0009). The SCENES table is the only place to
change what the video shows.
"""
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "video" / "assets"

# scene id → (page, CSS selector of the element to frame)
SCENES = {
    "apa": ("index.html", "header.top"),
    "sie": ("index.html", "#in-029 section.col-read"),
    "kes1": ("index.html", "#in-031"),
    "kes2": ("index.html", "#in-012"),
    "kes3": ("index.html", "#in-029"),
    "kes4": ("index.html", "#in-026"),
    "kes5": ("index.html", "#in-040"),
    "lulus": ("index.html", "#in-015 section.col-out"),
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=2, color_scheme="light")
        for scene, (page, sel) in SCENES.items():
            pg.goto(f"file://{SITE / page}")
            pg.evaluate("document.fonts.ready")
            el = pg.locator(sel).first
            el.screenshot(path=str(OUT / f"{scene}.png"), animations="disabled")
            box = el.bounding_box() or {"width": 0, "height": 0}
            print(scene, page, round(box["width"]), "x", round(box["height"]))
        b.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
