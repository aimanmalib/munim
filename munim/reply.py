"""Customer replies: drafted in the sender's language, checked by guard.check, rewritten once if blocked, otherwise held.

There is one way out: `compose()` builds every message through `guard.check`, and `send()` only queues a message whose guard
verdict is `pass` for exactly that text (sha256). A held message stays on the approval desk for a person to rewrite.

Writers (munim/writers.py): the template writer renders locales/<lang>.json "reply" from the decision's structured reasons;
the Claude writer rewrites that draft naturally with the same figures. Tests use a fake writer; no network.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import config, guard, i18n
from .decide import MONEY, Decision, combine

SKIP = {"history", "history_late", "by_reference", "fifo"}  # internal reasons; the applied-bills line replaces the last two


class Unguarded(RuntimeError):
    """A message reached send() without a passing guard verdict for its exact text."""


def _cfg() -> dict:
    return config.load()["reply"]


def display_name(book, cid: str | None, lang: str) -> str | None:
    if not cid:
        return None
    c = book.customer(cid)
    return c.get("name_devanagari") or c["name"] if lang in ("hi", "mr") else c["name"]


def _line(code: str, lang: str, params: dict) -> str:
    vals = {k: i18n.inr(v) if k in MONEY and isinstance(v, int | float) else v for k, v in params.items()}
    return i18n.text("reply", code, lang, **vals)


def draft(decisions: list[Decision], lang: str, name: str | None) -> str:
    """The template reply: greeting, then one sentence per customer-facing reason, money actions said as pending."""
    greet = _line("greet", lang, {"name": name}) if name else _line("greet_anon", lang, {})
    body: list[str] = []
    for d in decisions:
        for r in d.reasons:
            code, params = r["code"], {k: v for k, v in r.items() if k != "code"}
            if code in SKIP:
                continue
            if code == "dispute":
                params["invoices"] = params.get("invoices") or [i18n.text("reply", "your_bill", lang)]
            body.append(_line(code, lang, params))
        if d.allocations:
            spent = ", ".join(f"{a['invoice']} ₹{i18n.inr(a['amount'])}" for a in d.allocations)
            body.append(_line("applied", lang, {"list": spent}))
        for a in d.approvals:
            if a["action"] == "credit_note":
                body.append(_line("dispute_credit_note", lang, {"amount": a["amount"]}))
    return greet + "\n" + " ".join(dict.fromkeys(body))


def brief(lang: str, decisions: list[Decision], facts: guard.Facts, name: str | None, inbound: str = "") -> dict:
    """Everything a writer may use. The draft is the floor: a writer may rephrase it, never add to it."""
    return {"language": lang, "decision": combine(decisions), "customer_name": name, "draft": draft(decisions, lang, name),
            "pending_actions": sorted(facts.pending), "inbound": inbound[: _cfg()["context_chars"]],
            "max_chars": _cfg()["max_chars"]}


def _fit(text: str, limit: int) -> str:
    text = "\n".join(" ".join(line.split()) for line in text.strip().splitlines() if line.strip())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(c) for c in ".।?!")
    return cut[: end + 1] if end > 0 else cut


def compose(lang: str, decisions: list[Decision], book, recs: list, writer, inbound: str = "", safety_fn=None,
            to: str = "sender") -> dict:
    """One guarded message: {to, language, text, guard, status ready|held, attempts, writer}. Facts = these decisions only."""
    facts = guard.Facts.of(lang, recs, decisions, book)
    b = brief(lang, decisions, facts, display_name(book, facts.customer, lang), inbound)
    feedback: list[str] = []
    attempts = 0
    while attempts <= int(_cfg()["regenerate"]):
        attempts += 1
        text = _fit(writer.write(b, feedback), b["max_chars"])
        verdict = guard.check(text, facts, b["inbound"], safety_fn)
        if verdict["verdict"] == "pass":
            break
        feedback = verdict["reasons"]
    return {"to": to, "language": lang, "text": text, "guard": verdict,
            "status": "ready" if verdict["verdict"] == "pass" else "held", "attempts": attempts,
            "writer": getattr(writer, "name", type(writer).__name__)}


def messages(doc, recs: list, decisions: list[Decision], book, writer, safety_fn=None) -> list[dict]:
    """Replies for one inbound item. A chat item (text, voice, slip) has one sender: one message in the sender's language.
    A bank/UPI export (config reply.statement_formats) is not from a customer: each matched customer gets their own
    message in their ledger language, built from their rows only; unplaced rows stay on the desk as `ask` (no message)."""
    if doc.format not in _cfg()["statement_formats"]:
        return [compose(doc.language, decisions, book, recs, writer, doc.text, safety_fn)]
    groups: dict[str, list] = {}
    for r, d in zip(recs, decisions, strict=True):
        if d.customer:
            groups.setdefault(d.customer, []).append((r, d))
    out = []
    for cid, pairs in groups.items():
        lang = book.customer(cid).get("language") or doc.language
        rs, ds = [p[0] for p in pairs], [p[1] for p in pairs]
        out.append(compose(lang, ds, book, rs, writer, "\n".join(r.raw for r in rs), safety_fn, to=cid))
    return out


def send(message: dict, outbox: Path) -> dict:
    """Queue a ready message (append to a JSON-lines outbox). Nothing leaves without a pass verdict on this exact text."""
    g = message.get("guard") or {}
    if g.get("verdict") != "pass" or not g.get("model") or g.get("sha") != guard.sha(message.get("text", "")):
        raise Unguarded("message has no passing guard verdict for this text; it stays on the approval desk")
    outbox.parent.mkdir(parents=True, exist_ok=True)
    with open(outbox, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(message, ensure_ascii=False) + "\n")
    return message
