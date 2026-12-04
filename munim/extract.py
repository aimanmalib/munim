"""Document -> typed records. SIE schema extraction (GLiNER2) proposes field spans; Munim's normaliser turns them into
numbers, ISO dates and canonical invoice refs, and cross-checks them against rule-found candidates in the same text."""

from __future__ import annotations

import re
from datetime import date

from . import config, normalize, payer, sie, sie_cache
from .ingest import Document
from .records import CreditRequest, Dispute, PaymentClaim, Record

SCHEMA = {"type": "object", "properties": {"payer": {"type": "string"}, "amount": {"type": "string"},
                                           "invoice": {"type": "string"}, "payment method": {"type": "string"}}}
PHONE = re.compile(r"^\+?[\d\s-]{10,}$")


def _has(text: str, phrases: list[str]) -> bool:
    low = normalize.fold(text).lower()
    return any(normalize.fold(p).lower() in low for p in phrases)


def classify(text: str) -> str:
    """payment | credit_request | dispute, from the phrase lists in config/lexicon.toml [intents]."""
    intents = config.load("lexicon")["intents"]
    if _has(text, intents["dispute"]):
        return "dispute"
    if _has(text, intents["credit_request"]):
        return "credit_request"
    return "payment"


def sie_fields(text: str) -> dict:
    """GLiNER2 schema extraction through SIE (recorded fixture offline). Empty strings mean 'not found'."""

    def live(model: str):
        from sie_sdk.types import Item

        return sie.call("extract", "extract", Item(text=text), model=model, output_schema=SCHEMA)

    result = sie_cache.cached("extract", text.encode(), live, extra=SCHEMA, label=text[:40], tolerate=True)
    data = (result or {}).get("data") or {}
    return {k: (v if isinstance(v, str) else "") for k, v in data.items()}


def _amount(text: str, ref_spans: list, refs: list[str], proposed: str) -> tuple[float | None, str]:
    """Pick the money figure. A currency-marked or spoken amount found by rules wins; else SIE's span if it parses and is
    not an invoice number; else the best unmarked rule candidate."""
    cands = normalize.find_amounts(text, skip=ref_spans)
    if cands and cands[0][1] >= 2:
        return cands[0][0], "rule"
    ref_nums = {float(r.split("-")[-1]) for r in refs}
    value = normalize.parse_amount(proposed) if proposed else None
    if value and value >= config.load("lexicon")["amounts"]["min_inr"] and value not in ref_nums:
        return value, "sie"
    return (cands[0][0], "rule") if cands else (None, "")


def _message(doc: Document, use_sie: bool) -> Record:
    text = doc.text
    kind = classify(text)
    proposed = sie_fields(text) if use_sie else {}
    refs = normalize.find_refs(text)
    ref_ids = [r for r, _, _ in refs]
    if not ref_ids and proposed.get("invoice"):
        ref_ids = [r for r, _, _ in normalize.find_refs("bill " + proposed["invoice"])]
    base = date.fromisoformat(doc.sent_on) if doc.sent_on else None
    when, ds, de = normalize.find_date(text, base)
    if kind == "credit_request":  # "kal tak bhej do" names a due date; the request itself is dated by the message
        when = None
    amount, amount_src = _amount(text, [(s, e) for _, s, e in refs] + [(ds, de)], ref_ids, proposed.get("amount", ""))
    sourced = payer.hint_sources(text, doc.sender, proposed.get("payer", ""), heading=doc.format == "image")
    names = [h for h, _ in sourced]
    prov = {"amount": amount_src, "invoice_refs": "rule" if refs else ("sie" if ref_ids else ""),
            "payer": sourced[0][1] if sourced else ""}
    common = dict(source=doc.source, source_format=doc.format, language=doc.language, amount=amount,
                  date=when or doc.sent_on or config.load()["synth"]["today"], invoice_refs=ref_ids, payer=names[0] if names else None,
                  payer_hints=names,
                  phone=doc.sender if doc.sender and PHONE.match(doc.sender) else None, raw=text, provenance=prov)
    flags = config.load("lexicon")["flags"]
    if kind == "dispute":
        return Dispute(**common, reason=text)
    if kind == "credit_request":
        return CreditRequest(**common, days=normalize.find_days(text), is_order=_has(text, config.load("lexicon")["intents"]["order"]))
    return PaymentClaim(**common, method=proposed.get("payment method") or None, says_partial=_has(text, flags["partial"]),
                        early_discount_claimed=_has(text, flags["early_discount"]), says_rounded=_has(text, flags["rounded"]))


def _row(doc: Document, row: dict) -> PaymentClaim:
    remark = row.get("remark", "")
    refs = [r for r, _, _ in normalize.find_refs(remark)]
    method = "UPI" if doc.format == "upi_csv" or row.get("narration", "").upper().startswith("UPI") else \
        (row.get("narration", "").split()[0] if row.get("narration") else None)
    return PaymentClaim(source=doc.source, source_format=doc.format, language=doc.language, amount=row.get("amount") or None,
                        date=row.get("date") or None, invoice_refs=refs, payer=row.get("payer") or None, vpa=row.get("vpa") or None,
                        payer_hints=[row["payer"]] if row.get("payer") else [],
                        utr=row.get("utr") or None, raw=row.get("narration") or remark, method=method, remark=remark,
                        provenance={"amount": "row", "invoice_refs": "rule" if refs else "", "payer": "row"})


def extract(doc: Document, use_sie: bool = True) -> list[Record]:
    """All records in one inbound item: one per statement/UPI row, else one for the message."""
    if doc.format in ("upi_csv", "pdf"):
        return [_row(doc, r) for r in doc.rows]
    return [_message(doc, use_sie)] if doc.text.strip() else []
