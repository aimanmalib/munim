"""Name hints for the sender of a message: self-introduction, signature, chat sender, slip heading, SIE's payer span.
Matching (P3) scores every hint against the ledger; `best` is the one shown when a single name is needed."""

from __future__ import annotations

import re

from . import config


def _cfg() -> dict:
    return config.load("lexicon")["payer"]


def _clean(name: str) -> str:
    words = [w for w in re.split(r"[\s,।.]+", name.strip()) if w]
    strip = {w.lower() for w in _cfg()["strip_words"]}
    while words and words[0].lower() in strip:
        words.pop(0)
    return " ".join(words).strip(" -—,.")


def hints(text: str, sender: str | None = None, sie_payer: str = "", heading: bool = False) -> list[str]:
    """Distinct candidate names, most specific first."""
    out: list[str] = []
    for pat in _cfg()["intro_patterns"]:
        for m in re.finditer(pat, text, re.IGNORECASE | re.MULTILINE):
            out += [m.group(g) for g in ("firm", "name") if g in m.groupdict() and m.group(g)]
    for pat in _cfg()["signature_patterns"]:
        m = re.search(pat, text.strip(), re.MULTILINE)
        if m:
            out.append(m["name"])
    if sender:
        out.append(sender)
    if heading and text.strip():
        out.append(text.strip().splitlines()[0])
    if sie_payer:
        out.append(sie_payer)
    seen, result = set(), []
    banned = {w.lower() for w in _cfg()["not_names"]}
    for h in (_clean(x) for x in out):
        if len(h) >= 2 and h.lower() not in seen and h.lower() not in banned and re.search(r"[^\W\d_]", h):
            seen.add(h.lower())
            result.append(h)
    return result
