"""site/ is published on its own (GitHub Pages serves it as the root): nothing may point outside it, and the copies, icons and
social card it needs are committed beside the pages."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from munim import config, desk, site_assets

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DEMO = ROOT / "docs" / "evidence" / "demo"
LINK = re.compile(r'(?:href|src|content)="([^"]+)"')


def _local_links(html: str) -> list[str]:
    return [u for u in LINK.findall(html) if not re.match(r"[a-z]+:|#", u) and ("/" in u or "." in u) and " " not in u]


@pytest.mark.parametrize("page", list(desk.PAGES.values()))
def test_pages_link_only_inside_site(page):
    html = (SITE / page).read_text(encoding="utf-8")
    assert 'href="../' not in html and 'src="../' not in html
    links = _local_links(html)
    assert any(u.startswith(site_assets.settings()["media_dir"] + "/") for u in links)
    for u in links:
        assert (SITE / u).is_file(), f"{page} links {u}, which is not in site/"


def test_media_copies_match_the_inbound_files():
    cases = desk.load_cases(DEMO)
    shown = [c for c in cases if c["input_format"] in ("image", "voice")]
    assert {"image", "voice"} <= {c["input_format"] for c in shown}
    folder = SITE / site_assets.settings()["media_dir"]
    assert sorted(p.name for p in folder.iterdir()) == sorted(Path(c["source"]).name for c in shown)
    for c in shown:
        assert (folder / Path(c["source"]).name).read_bytes() == (ROOT / c["source"]).read_bytes()


@pytest.mark.parametrize("page", list(desk.PAGES.values()))
def test_head_has_icons_and_an_absolute_social_card(page):
    html = (SITE / page).read_text(encoding="utf-8")
    og = re.search(r'property="og:image" content="([^"]+)"', html).group(1)
    assert og == site_assets.og_url() and og.startswith("https://")
    for needle in ('property="og:title"', 'property="og:description"', 'name="twitter:card" content="summary_large_image"',
                   'href="favicon.ico"', 'href="favicon.png"'):
        assert needle in html


def test_social_card_size_and_shape():
    from PIL import Image

    s = site_assets.settings()
    card = SITE / "og.png"
    assert card.stat().st_size <= s["og_max_kb"] * 1024
    assert Image.open(card).size == tuple(s["og_size"])
    assert Image.open(SITE / "favicon.png").size == (s["favicon_px"],) * 2


def test_rerender_leaves_site_unchanged(tmp_path):
    """Writing the desk into a fresh folder gives the same pages, media, icons and card as the committed site/."""
    out = tmp_path / "site"
    desk.write(desk.load_cases(DEMO), out)
    from PIL import Image

    for p in out.rglob("*"):
        if not p.is_file():
            continue
        committed = SITE / p.relative_to(out)
        if p.suffix in (".png", ".ico"):  # compare pixels: compressed bytes may differ with the platform's zlib
            a, b = Image.open(p), Image.open(committed)
            assert (a.size, a.convert("RGBA").tobytes()) == (b.size, b.convert("RGBA").tobytes()), p.name
        else:
            assert p.read_bytes() == committed.read_bytes(), p.name


def test_copy_media_drops_stale_files(tmp_path):
    stale = tmp_path / site_assets.settings()["media_dir"] / "old.mp3"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")
    site_assets.copy_media(desk.load_cases(DEMO), tmp_path)
    assert not stale.exists()


def test_workflows_run_offline_tests_and_publish_site():
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    pages = (ROOT / ".github/workflows/pages.yml").read_text()
    assert "uv sync --frozen" in ci and 'MUNIM_OFFLINE: "1"' in ci and "secrets." not in ci
    assert "actions/upload-pages-artifact" in pages and "path: site" in pages and "actions/deploy-pages" in pages
    assert config.load()["site"]["base_url"].endswith("/munim/")
