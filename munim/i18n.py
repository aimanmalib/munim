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
    return strings(lang)[section][code].format(**vals)
