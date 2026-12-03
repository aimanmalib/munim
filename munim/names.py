"""Cross-script name keys and similarity: 'गुप्ता ट्रेडर्स', 'GUPTA TRADERS' and 'Gupta Tradrs' fold to comparable Latin keys.

Devanagari is transliterated (Harvard-Kyoto) and both scripts pass through the same phonetic fold (long vowels, aspirates,
word-final schwa), so a name typed in Latin compares against the ledger's Devanagari spelling and vice versa. Fold rules
live in config/lexicon.toml [names]; this module only applies them.
"""

from __future__ import annotations

import re
from functools import lru_cache

from indic_transliteration import sanscript
from rapidfuzz import fuzz

from . import config, normalize

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


@lru_cache(maxsize=1)
def _cfg() -> dict:
    return config.load("lexicon")["names"]


@lru_cache(maxsize=4096)
def key(name: str) -> str:
    """Phonetic Latin key: lowercase words, script and spelling variants folded."""
    text = normalize.fold(name or "")
    if DEVANAGARI.search(text):
        text = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.HK)
        for src, dst in _cfg()["hk"].items():  # case-sensitive HK marks (anusvara M, retroflex caps) before lowering
            text = text.replace(src, dst)
    text = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    for src, dst in _cfg()["fold"]:
        text = re.sub(src, dst, text)
    words = [w for w in text.split() if w not in set(_cfg()["drop_words"])]
    return " ".join(w[:-1] if len(w) > 2 and w.endswith("a") else w for w in words)


def _expand_initials(hint: list[str], surface: list[str]) -> list[str]:
    """'rahul s' against 'rahul shinde' -> 'rahul shinde' (bank rows truncate surnames to one letter). Only when every
    spelled-out word already matches the surface word in the same place, so 'sameer p' never becomes 'singh provision'."""
    anchor = float(_cfg()["initial_anchor"]) * 100
    if len(hint) > len(surface) or all(len(w) == 1 for w in hint):
        return hint
    if any(len(w) > 1 and fuzz.ratio(w, surface[i]) < anchor for i, w in enumerate(hint)):
        return hint
    return [surface[i] if len(w) == 1 and surface[i].startswith(w) else w for i, w in enumerate(hint)]


def similarity(hint: str, surface: str) -> float:
    """0..1 similarity of a written name to one ledger surface form (name, owner, alias, either script)."""
    a, b = key(hint).split(), key(surface).split()
    if not a or not b:
        return 0.0
    a = _expand_initials(a, b)
    ja, jb = " ".join(a), " ".join(b)
    full = fuzz.token_sort_ratio(ja, jb)
    # A hint that is a whole-word subset of the surface ("Gupta" in "Gupta Traders") is strong but not perfect evidence.
    subset = fuzz.token_set_ratio(ja, jb) * float(_cfg()["subset_weight"]) if len(a) < len(b) else 0.0
    return round(max(full, subset) / 100.0, 4)
