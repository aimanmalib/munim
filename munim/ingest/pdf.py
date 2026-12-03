"""Bank statement PDF -> text through SIE document parsing (docling), recorded as a fixture; rows parsed from the text."""

from __future__ import annotations

from pathlib import Path

from .. import sie, sie_cache
from . import Document
from .statement import rows_from_text


def read(path: Path) -> Document:
    def live(model: str):
        from sie_sdk.types import Item

        return sie.call("document", "extract", Item(document=path), model=model)

    result = sie_cache.cached("document", path.read_bytes(), live, label=path.name)
    data = (result or {}).get("data") or {}
    text = data.get("markdown") or data.get("text") or ""
    return Document(source=str(path), format="pdf", text=text, rows=rows_from_text(text), via="sie:" + sie.models()["document"],
                    language="en")
