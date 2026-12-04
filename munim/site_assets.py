"""Files the approval desk needs beside its HTML, so site/ is self-contained (it is the root GitHub Pages serves).

- media/: the synthetic inbound files a case shows or plays (slip photo, voice note), copied byte for byte.
- favicon.png + favicon.ico: from the brand logo.
- og.png: the social card, a crop of the real desk screenshot, kept under the size link previews accept.
Sizes, sources and the public base URL live in config/munim.toml [site].
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import config


def settings() -> dict:
    return config.load()["site"]


def media_href(source: str) -> str:
    """Where a case's inbound file lives inside site/ (relative to the page)."""
    return f"{settings()['media_dir']}/{Path(source).name}"


def og_url() -> str:
    s = settings()
    return s["base_url"].rstrip("/") + "/og.png"


def copy_media(cases: list[dict], out: Path) -> list[Path]:
    """Copy every inbound file a desk page links to; drop stale copies so the folder mirrors the cases."""
    folder = out / settings()["media_dir"]
    folder.mkdir(parents=True, exist_ok=True)
    wanted = {Path(c["source"]).name: config.ROOT / c["source"] for c in cases if c["input_format"] in ("image", "voice")}
    for old in folder.iterdir():
        if old.name not in wanted:
            old.unlink()
    written = []
    for name, src in sorted(wanted.items()):
        dst = folder / name
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dst)
        written.append(dst)
    return written


def _save_if_changed(img, dst: Path, **kw) -> None:
    """Write an image only when its bytes differ, so a re-render leaves git clean."""
    import io

    buf = io.BytesIO()
    img.save(buf, **kw)
    data = buf.getvalue()
    if not dst.exists() or dst.read_bytes() != data:
        dst.write_bytes(data)


def icons(out: Path) -> list[Path]:
    from PIL import Image

    s = settings()
    logo = Image.open(config.ROOT / s["logo"]).convert("RGBA")
    png, ico = out / "favicon.png", out / "favicon.ico"
    px = s["favicon_px"]
    _save_if_changed(logo.resize((px, px), Image.LANCZOS), png, format="PNG", optimize=True)
    _save_if_changed(logo, ico, format="ICO", sizes=[(n, n) for n in s["favicon_ico_px"]])
    return [png, ico]


def og_card(out: Path) -> Path:
    """Scale the desk screenshot to the card width and keep the top: the header, tally and the first case."""
    from PIL import Image

    s = settings()
    w, h = s["og_size"]
    shot = Image.open(config.ROOT / s["og_source"]).convert("RGB")
    scaled = shot.resize((w, round(shot.height * w / shot.width)), Image.LANCZOS)
    card = scaled.crop((0, 0, w, h)) if scaled.height >= h else scaled
    dst = out / "og.png"
    _save_if_changed(card.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE), dst,
                     format="PNG", optimize=True)
    return dst


def write(cases: list[dict], out: Path) -> list[Path]:
    return copy_media(cases, out) + icons(out) + [og_card(out)]
