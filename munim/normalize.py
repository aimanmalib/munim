"""Turn messy money, date and invoice text into typed values: '12.4k' -> 12400.0, 'बारा हजार' -> 12000.0,
'inv 1443' / '#1443' / 'बिल क्र. INV-1443' -> 'INV-1443', 'kal' -> message date - 1. Word lists live in config/lexicon.toml."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from functools import lru_cache

from . import config

DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TOKEN = re.compile(r"[\wऀ-ॿ.]+|[₹#%/]")
NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{2})*,\d{3}|\d+(?:\.\d+)?)(?![\d])")


@lru_cache(maxsize=1)
def lex() -> dict:
    return config.load("lexicon")


def fold(text: str) -> str:
    """NFC, Devanagari digits -> ASCII, nukta dropped, chandrabindu -> anusvara (हज़ार == हजार, पाँच == पांच)."""
    text = unicodedata.normalize("NFC", text or "").translate(DEV_DIGITS)
    text = unicodedata.normalize("NFD", text).replace("़", "")
    return unicodedata.normalize("NFC", text).replace("ँ", "ं")


@lru_cache(maxsize=1)
def _words() -> tuple[dict, dict]:
    nw = lex()["number_words"]
    units = {fold(k).lower(): float(v) for k, v in nw["units"].items()}
    mult = {fold(k).lower(): float(v) for k, v in nw["multipliers"].items()}
    return units, mult


def words_to_number(tokens: list[str]) -> float | None:
    """'बारह हजार पांच सौ' -> 12500. Needs at least one multiplier word, so 'de do' never reads as 2."""
    units, mult = _words()
    total, current, seen_mult = 0.0, 0.0, False
    for tok in tokens:
        t = fold(tok).lower().strip(".,")
        if re.fullmatch(r"\d+(\.\d+)?", t):
            current += float(t)
        elif t in units:
            current += units[t]
        elif t in mult:
            seen_mult = True
            m = mult[t]
            if m == 100:
                current = (current or 1) * 100
            else:
                total += (current or 1) * m
                current = 0.0
        else:
            return None
    return total + current if seen_mult else None


def parse_amount(span: str) -> float | None:
    """One amount span ('₹44,490', 'Rs. 45450', '12.4k', '1.2 lakh', 'पाच हजार') -> rupees, or None."""
    s = fold(span).strip().lower()
    s = re.sub(r"^(₹|rs\.?|inr|रु\.?|रक्कम)\s*\.?\s*", "", s)
    s = re.sub(r"\s*(/-|rupees|rupaye|रुपये|रुपए|रुपयांची|रुपयांचे)$", "", s).strip()
    suffix = {fold(k).lower(): v for k, v in lex()["amounts"]["suffix"].items()}
    m = re.fullmatch(r"(\d[\d,]*(?:\.\d+)?)\s*([^\d\s]*)", s)
    if m:
        value = float(m[1].replace(",", ""))
        if not m[2]:
            return value
        return value * suffix[m[2]] if m[2] in suffix else None
    return words_to_number(s.split())


def _ref_pattern() -> re.Pattern:
    kws = sorted((fold(k).lower() for k in lex()["refs"]["keywords"]), key=len, reverse=True)
    lo, hi = lex()["refs"]["digits"]
    kw = "|".join(re.escape(k) for k in kws)
    fill = "|".join(re.escape(fold(f).lower()) for f in sorted(lex()["refs"]["fillers"], key=len, reverse=True))
    num = rf"(\d{{{lo},{hi}}})(?!\d)"
    return re.compile(rf"(?:[i1l]nv[-\s]?{num})|(?:(?<![\wऀ-ॿ])(?:{kw})\.?\s*(?:(?:{fill})\s*)?[.:#]?\s*"
                      rf"(?:[i1l]nv[-\s]?)?{num})", re.IGNORECASE)


def find_refs(text: str) -> list[tuple[str, int, int]]:
    """Invoice references in reading order as (canonical 'INV-1443', start, end); duplicates dropped."""
    out, seen = [], set()
    folded = fold(text)
    for m in _ref_pattern().finditer(folded):
        ref = lex()["refs"]["prefix"] + (m[1] or m[2])
        if ref not in seen:
            seen.add(ref)
            out.append((ref, m.start(), m.end()))
    return out


def _is_money_context(before: str, after: str) -> tuple[bool, bool]:
    """(has a currency marker, is clearly not money) for the text around a number."""
    a = lex()["amounts"]
    b = before.rstrip(" .").lower()
    marked = any(b.endswith(fold(c).lower().rstrip(".")) for c in a["currency_before"])
    nxt = after.lstrip().lower()
    marked = marked or any(nxt.startswith(fold(c).lower()) for c in a["currency_after"])
    first = (re.match(r"[%\wऀ-ॿ]+", nxt) or [""])[0]
    banned = {fold(w).lower() for w in a["not_money_after"]}
    return marked, first in banned or nxt.startswith("%")


def find_amounts(text: str, skip: list[tuple[int, int]] = ()) -> list[tuple[float, int]]:
    """Money candidates as (rupees, score), best first. Spans in `skip` (invoice refs, dates) are ignored."""
    s = fold(text)
    units, mult = _words()
    cands: list[tuple[float, int, int]] = []
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)(\s*(?:k|lakh|lac|l|हजार|लाख)\b)?", s, re.IGNORECASE):
        if any(a <= m.start() < b for a, b in skip) or re.match(r"\d{1,2}[/:-]\d", s[m.start():m.start() + 4]):
            continue
        if s[max(0, m.start() - 1):m.start()] in "/:-" and m.start() > 0:
            continue
        value = parse_amount(m[0].replace(" ", ""))
        if value is None:
            continue
        marked, banned = _is_money_context(s[:m.start()], s[m.end():])
        if banned or value < lex()["amounts"]["min_inr"]:
            continue
        score = 2 * marked + 2 * bool(m[2]) + ("," in m[1])
        cands.append((value, score, m.start()))
    toks = list(re.finditer(r"[\wऀ-ॿ]+", s))
    i = 0
    while i < len(toks):  # spoken amounts: a run of number words with a multiplier
        j = i
        while j < len(toks) and (fold(toks[j][0]).lower() in units or fold(toks[j][0]).lower() in mult):
            j += 1
        if j > i:
            value = words_to_number([t[0] for t in toks[i:j]])
            if value and value >= lex()["amounts"]["min_inr"]:
                cands.append((value, 3, toks[i].start()))
        i = max(j, i + 1)
    cands.sort(key=lambda c: (-c[1], c[2]))
    return [(v, sc) for v, sc, _ in cands]


def parse_date(span: str, base: date | None = None) -> str | None:
    """'02/12/2026', '02/12/26', '2026-12-02', '2 Dec 2026', 'kal' -> ISO date."""
    s = fold(span).strip().lower().rstrip(".,")
    offsets = {fold(k).lower(): v for k, v in lex()["dates"]["offsets"].items()}
    if s in offsets:
        base = base or date.fromisoformat(config.load()["synth"]["today"])
        return (base + timedelta(days=offsets[s])).isoformat()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d-%m-%y", "%d %b %Y", "%d %B %Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def find_date(text: str, base: date | None = None) -> tuple[str | None, int, int]:
    """First explicit or relative date in the text as (ISO, start, end)."""
    s = fold(text)
    m = re.search(r"\b(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})\b", s)
    if m and (iso := parse_date(m[1], base)):
        return iso, m.start(), m.end()
    for w in re.finditer(r"[\wऀ-ॿ]+", s):
        if (iso := parse_date(w[0], base)) and not w[0].isdigit():
            return iso, w.start(), w.end()
    return None, 0, 0


def find_days(text: str) -> int | None:
    """Days asked for in a credit request: '15 din', '30 दिवस', '10 दिन'."""
    m = re.search(r"(\d{1,3})\s*(din|days?|दिन|दिवस)", fold(text), re.IGNORECASE)
    return int(m[1]) if m else None
