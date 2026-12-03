"""Inbound file -> Document (plain text plus, for tabular exports, rows). One module per format; SIE does audio, images, PDFs."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import config

FORMATS = {".txt": "text", ".mp3": "voice", ".wav": "voice", ".ogg": "voice", ".m4a": "voice",
           ".jpg": "image", ".jpeg": "image", ".png": "image", ".csv": "upi_csv", ".pdf": "pdf"}


@dataclass
class Document:
    source: str
    format: str
    text: str
    language: str = ""
    sent_on: str | None = None  # ISO date the message/statement says it was sent (WhatsApp stamp, slip date)
    sender: str | None = None
    rows: list[dict] = field(default_factory=list)  # one dict per UPI / statement line
    via: str = ""  # which reader produced the text ("whatsapp", SIE model id, "csv")
    synthetic: bool = False  # the file carries the synthetic-data label (all demo inputs do)


def format_of(path: Path) -> str:
    try:
        return FORMATS[path.suffix.lower()]
    except KeyError as exc:
        raise ValueError(f"unsupported inbound file type: {path.name}") from exc


def read(path: str | Path) -> Document:
    """Read one inbound file into a Document with its language detected."""
    from . import audio, image, lang, pdf, text, upi_csv

    path = Path(path)
    if not path.is_absolute():
        path = config.ROOT / path
    readers = {"text": text.read, "voice": audio.read, "image": image.read, "upi_csv": upi_csv.read, "pdf": pdf.read}
    fmt = format_of(path)
    doc = readers[fmt](path)
    doc.source = str(path.relative_to(config.ROOT)) if path.is_relative_to(config.ROOT) else path.name
    doc.format = fmt
    label = config.load("lexicon")["ocr"]["synthetic_label"].lower()
    kept = [ln for ln in doc.text.splitlines() if label not in ln.lower()]
    doc.synthetic = (len(kept) != len(doc.text.splitlines()) or "synthetic" in path.read_bytes()[:400].decode("latin-1").lower()
                     or _generated_voice(path))
    doc.text = "\n".join(kept).strip()
    if not doc.language:
        doc.language = lang.detect(doc.text)
    return doc


def _generated_voice(path: Path) -> bool:
    """True for a voice note the synthetic-data generator rendered (named in config [synth] voice_manifest)."""
    manifest = config.ROOT / config.load()["synth"]["voice_manifest"]
    inbound = config.ROOT / "data" / "inbound"
    return path.parent == inbound and manifest.exists() and path.name in json.loads(manifest.read_text(encoding="utf-8"))
