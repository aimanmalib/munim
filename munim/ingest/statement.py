"""Bank statement text (docling markdown table) -> one row per credit line, narration split into UTR / payer / remark."""

from __future__ import annotations

import re

from .. import config
from ..normalize import parse_amount, parse_date


def _cfg() -> dict:
    return config.load("lexicon")["statement"]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _col(header: list[str], names: list[str]) -> int | None:
    low = [h.lower() for h in header]
    return next((i for i, h in enumerate(low) if h in names), None)


def split_narration(narration: str) -> dict:
    for pat in _cfg()["narration_patterns"]:
        m = re.match(pat, narration.strip(), re.IGNORECASE)
        if m:
            g = m.groupdict()
            return {"utr": g.get("utr") or "", "payer": (g.get("payer") or "").strip(), "remark": (g.get("remark") or "").strip()}
    return {"utr": "", "payer": "", "remark": narration.strip()}


def rows_from_text(text: str) -> list[dict]:
    """Credit rows as {date, amount, payer, vpa, utr, remark, narration}; debit lines and balances are skipped."""
    c = _cfg()
    rows, header, cols = [], None, None
    for line in text.splitlines():
        if not line.strip().startswith("|") or re.fullmatch(r"[|\s:-]+", line.strip()):
            continue
        cells = _cells(line)
        if header is None:
            if _col(cells, c["date_headers"]) is not None and _col(cells, c["credit_headers"]) is not None:
                header = cells
                cols = (_col(cells, c["date_headers"]), _col(cells, c["narration_headers"]), _col(cells, c["credit_headers"]))
            continue
        d, n, cr = cols
        if cr >= len(cells) or not cells[cr]:
            continue
        amount = parse_amount(cells[cr])
        if not amount:
            continue
        narration = cells[n] if n is not None and n < len(cells) else ""
        rows.append({"date": parse_date(cells[d]) or "", "amount": amount, "vpa": "", "narration": narration,
                     **split_narration(narration)})
    return rows
