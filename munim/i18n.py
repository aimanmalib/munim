"""User-facing text lives in locales/<lang>.json; code passes a key and parameters and gets the sentence back."""

from __future__ import annotations

import json
from functools import lru_cache

from . import config


@lru_cache(maxsize=8)
def strings(lang: str) -> dict:
    path = config.ROOT / "locales" / f"{lang}.json"
    if not path.exists():
        path = config.ROOT / "locales" / f"{config.load()['languages']['fallback_locale']}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def text(section: str, code: str, lang: str = "en", **params) -> str:
    vals = {k: (", ".join(map(str, v)) if isinstance(v, list) else ("-" if v is None else v)) for k, v in params.items()}
    table = strings(lang).get(section, {})
    if code not in table:  # a locale may carry only some sections (mr, hinglish: replies); the rest falls back
        table = strings(config.load()["languages"]["fallback_locale"])[section]
    return table[code].format(**vals)


def inr(x: float) -> str:
    """12400 -> '12,400'; 123456.5 -> '1,23,456.50' (Indian digit grouping; paise only when present)."""
    neg, x = x < 0, abs(round(float(x), 2))
    whole, paise = divmod(round(x * 100), 100)
    s = str(whole)
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    grouped = ",".join(p for p in (head, *parts, tail) if p)
    return ("-" if neg else "") + grouped + (f".{paise:02d}" if paise else "")
