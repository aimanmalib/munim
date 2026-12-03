"""Voice note -> text through SIE transcription (Whisper large v3 turbo, ADR 0002), recorded as a fixture."""

from __future__ import annotations

from pathlib import Path

from .. import sie, sie_cache
from . import Document


def transcribe(path: Path) -> str:
    from_bytes = path.read_bytes()

    def live(model: str):
        from sie_sdk.types import Item

        return sie.call("transcribe", "extract", Item(audio=path), model=model)

    result = sie_cache.cached("transcribe", from_bytes, live, label=path.name)
    return ((result or {}).get("data") or {}).get("text", "").strip()


def read(path: Path) -> Document:
    return Document(source=str(path), format="voice", text=transcribe(path), via="sie:" + sie.models()["transcribe"])
