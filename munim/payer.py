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


def hint_sources(text: str, sender: str | None = None, sie_payer: str = "", heading: bool = False) -> list[tuple[str, str]]:
    """Distinct candidate names, most specific first, each with where it came from: "rule" (introduction, signature,
    chat sender, slip heading), "sie" (GLiNER2's payer span only) or "rule+sie" (both found the same name)."""
    out: list[tuple[str, str]] = []
    for pat in _cfg()["intro_patterns"]:
        for m in re.finditer(pat, text, re.IGNORECASE | re.MULTILINE):
            out += [(m.group(g), "rule") for g in ("firm", "name") if g in m.groupdict() and m.group(g)]
    for pat in _cfg()["signature_patterns"]:
        m = re.search(pat, text.strip(), re.MULTILINE)
        if m:
            out.append((m["name"], "rule"))
    if sender:
        out.append((sender, "rule"))
    if heading and text.strip():
        out.append((text.strip().splitlines()[0], "rule"))
    if sie_payer:
        out.append((sie_payer, "sie"))
    found: dict[str, tuple[str, set[str]]] = {}
    banned = {w.lower() for w in _cfg()["not_names"]}
    for h, src in ((_clean(x), src) for x, src in out):
        if len(h) >= 2 and h.lower() not in banned and re.search(r"[^\W\d_]", h):
            found.setdefault(h.lower(), (h, set()))[1].add(src)
    return [(h, "+".join(sorted(srcs))) for h, srcs in found.values()]


def hints(text: str, sender: str | None = None, sie_payer: str = "", heading: bool = False) -> list[str]:
    """Distinct candidate names, most specific first."""
    return [h for h, _ in hint_sources(text, sender, sie_payer, heading)]
