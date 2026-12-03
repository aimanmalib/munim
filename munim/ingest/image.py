"""Slip / cheque photo -> text through SIE OCR (LightOnOCR, ADR 0002), recorded as a fixture."""

from __future__ import annotations

import re
from pathlib import Path

from .. import config, sie, sie_cache
from . import Document

SCRIPT_BLOCKS = {"GURMUKHI": (0x0A00, 0x0A7F), "GUJARATI": (0x0A80, 0x0AFF), "BENGALI": (0x0980, 0x09FF)}


LATEX_TEXT = re.compile(r"\$\\text\{(.*?)\}\$")


def to_devanagari(text: str) -> str:
    """OCR sometimes reads Devanagari handwriting as a sister script (Gurmukhi seen on a Marathi slip); map it back."""
    from indic_transliteration import sanscript

    for name in config.load("lexicon")["ocr"]["foreign_scripts"]:
        lo, hi = SCRIPT_BLOCKS[name]
        if any(lo <= ord(ch) <= hi for ch in text):
            text = sanscript.transliterate(text, getattr(sanscript, name), sanscript.DEVANAGARI)
    return text


def ocr_text(result: dict) -> str:
    """OCR models answer with one 'markdown' entity (sometimes LaTeX-wrapped lines); some return data.text instead."""
    parts = [e.get("text", "") for e in (result or {}).get("entities") or [] if e.get("text")]
    if not parts:
        parts = [((result or {}).get("data") or {}).get("text", "")]
    text = "\n".join(p.strip() for p in parts if p and p.strip())
    text = LATEX_TEXT.sub(lambda m: m[1], text)
    return to_devanagari("\n".join(ln.strip() for ln in text.splitlines() if ln.strip()))


def read(path: Path) -> Document:
    def live(model: str):
        from sie_sdk.types import Item

        return sie.call("ocr", "extract", Item(images=[path]), model=model)

    result = sie_cache.cached("ocr", path.read_bytes(), live, label=path.name)
    return Document(source=str(path), format="image", text=ocr_text(result), via="sie:" + sie.models()["ocr"])
