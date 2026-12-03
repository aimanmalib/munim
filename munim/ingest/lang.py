"""Language of a message: script first (Devanagari vs Latin), then marker words from config/lexicon.toml."""

from __future__ import annotations

import re

from .. import config

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LATIN = re.compile(r"[A-Za-z]")
WORD = re.compile(r"[\wऀ-ॿ]+")


def _markers() -> dict[str, set[str]]:
    return {k: set(v) for k, v in config.load("lexicon")["language_markers"].items()}


def detect(text: str) -> str:
    """Return one of hi, mr, en, hinglish (config languages.supported)."""
    dev, lat = len(DEVANAGARI.findall(text)), len(LATIN.findall(text))
    words = [w.lower() for w in WORD.findall(text)]
    marks = _markers()
    if dev >= lat or dev > 20:
        mr = sum(w in marks["mr"] for w in words)
        hi = sum(w in marks["hi"] for w in words)
        return "mr" if mr > hi else "hi"
    hinglish = sum(w in marks["hinglish"] for w in words)
    return "hinglish" if hinglish >= 2 else "en"
