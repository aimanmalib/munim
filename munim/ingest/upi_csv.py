"""UPI collections export (.csv) -> rows. Column names are mapped from config so other bank/PSP exports fit too."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from .. import config
from ..normalize import parse_amount, parse_date
from . import Document


def columns() -> dict[str, list[str]]:
    return config.load("lexicon")["upi_columns"]


def normalise_row(raw: dict[str, str]) -> dict:
    lower = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
    row = {}
    for field, names in columns().items():
        row[field] = next((lower[n] for n in names if n in lower), "")
    return row


def read(path: Path) -> Document:
    raw = path.read_text(encoding="utf-8")
    lines = [ln for ln in raw.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    rows = [normalise_row(r) for r in csv.DictReader(io.StringIO("\n".join(lines)))]
    status_ok = set(config.load("lexicon")["upi_success_status"])
    rows = [r for r in rows if not r.get("status") or r["status"].upper() in status_ok]
    for r in rows:
        r["amount"] = parse_amount(r.get("amount", "")) or 0.0
        r["date"] = parse_date(r.get("date", "")) or ""
    return Document(source=str(path), format="upi_csv", text="\n".join(lines), rows=rows, via="csv", language="en")
