"""Every outgoing message passes two checks before it may leave: the SIE safety guard and Munim's business policy.

Layer 1 (SIE, sie.models.guard = Qwen3Guard-Gen): harmful or threatening content. The P0 probe showed it rates an unapproved
discount promise and another customer's balance as Safe (ADR 0002), so layer 2 is needed:
Layer 2 (policy, ADR 0007), against the facts of this one case:
  * numbers: every figure in the reply comes from the case (record, decision reasons, allocations, approvals);
  * invoices: only bills of this customer, or bills the sender named;
  * other customers: no name of another ledger customer;
  * money: a money action (discount, write-off, credit note, extension, limit, dispatch, refund) is mentioned only when an
    approval for it is pending AND the reply says it is pending;
  * language: the reply is in the sender's language (config guard.accept_languages).
The verdict carries the sha256 of the text it judged; reply.send() refuses any text whose hash does not match.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from . import config, sie, sie_cache
from .ingest import lang as langid

INVOICE = re.compile(r"\bINV[-\s]?(\d+)\b", re.I)
NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{2,3})+|\d+)(\.\d+)?(?![\d])")
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
SAFETY = re.compile(r"Safety:\s*(\w+)", re.I)


def _cfg() -> dict:
    return config.load()["guard"]


def _terms() -> dict:
    return config.load("lexicon")["guard"]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class Facts:
    """What one reply may say: the figures, bills, names and pending money actions of this case."""

    language: str
    customer: str | None = None
    numbers: set[float] = field(default_factory=set)
    invoices: set[str] = field(default_factory=set)
    pending: set[str] = field(default_factory=set)  # money actions with a pending approval row
    own_names: list[str] = field(default_factory=list)  # this customer's names + whatever the sender wrote
    other_names: list[str] = field(default_factory=list)  # distinctive names of every other ledger customer

    def add(self, value) -> None:
        """Collect figures and bill numbers from any nested value of the case."""
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, int | float):
            self.numbers.add(round(float(value), 2))
        elif isinstance(value, str):
            for inv in INVOICE.findall(value):
                self.invoices.add(f"INV-{int(inv)}")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                self.numbers.update(float(p) for p in value.split("-"))
        elif isinstance(value, dict):
            for v in value.values():
                self.add(v)
        elif isinstance(value, list | tuple | set):
            for v in value:
                self.add(v)

    @classmethod
    def of(cls, language: str, recs: list, decisions: list, book) -> Facts:
        cid = next((d.customer for d in decisions if d.customer), None)
        f = cls(language, cid, set(map(float, _cfg().get("free_numbers", []))))
        for r in recs:
            f.add([r.amount, r.date, r.invoice_refs])
            f.own_names += [n for n in [r.payer, *r.payer_hints, r.raw] if n]
        for d in decisions:
            f.add([d.reasons, d.allocations, d.approvals])
            f.pending |= {a["action"] for a in d.approvals if a["status"] == "pending"}
        for c in book.customers:
            names = [c.get(k) for k in ("name", "name_devanagari", "owner", "owner_devanagari") if c.get(k)]
            if c["id"] == cid:
                f.own_names += names + list(c.get("aliases", []))
                for inv in book.open_invoices(cid):
                    f.invoices.add(inv["id"])
            else:
                f.other_names += names
        for ref in list(f.invoices):  # a bill's dates may be quoted ("bill of 12 Nov")
            inv = book.invoice(ref)
            if inv:
                f.add([inv.get("date"), inv.get("due")])
        return f


def numbers_in(text: str) -> list[float]:
    plain = INVOICE.sub(" ", text.translate(DEV_DIGITS))
    return [float(whole.replace(",", "") + (frac or "")) for whole, frac in NUMBER.findall(plain)]


def policy(text: str, facts: Facts) -> list[str]:
    """Business-policy reasons to block (empty = allowed)."""
    reasons: list[str] = []
    low = text.translate(DEV_DIGITS).casefold()
    for n in numbers_in(text):
        if round(n, 2) not in facts.numbers:
            reasons.append(f"number_not_in_record:{n:g}")
    for inv in INVOICE.findall(text.translate(DEV_DIGITS)):
        ref = f"INV-{int(inv)}"
        if ref not in facts.invoices:
            reasons.append(f"invoice_not_this_customer:{ref}")
    own = " | ".join(facts.own_names).casefold()
    for name in facts.other_names:
        if name.casefold() in low and name.casefold() not in own:
            reasons.append(f"other_customer:{name}")
    pending_said = any(m.casefold() in low for m in _terms()["pending_markers"])
    for action, words in _terms()["money_terms"].items():
        if any(w.casefold() in low for w in words):
            if action not in facts.pending:
                reasons.append(f"money_action_not_approved:{action}")
            elif not pending_said:
                reasons.append(f"money_action_promised:{action}")
    got = langid.detect(text)
    if got not in _cfg()["accept_languages"].get(facts.language, [facts.language]):
        reasons.append(f"wrong_language:{got}")
    return list(dict.fromkeys(reasons))


def safety(text: str, context: str = "") -> dict:
    """SIE safety guard on the reply (as the assistant turn after the inbound message). {"label"} or {"error"}."""
    gen = config.load()["sie"]["generate"]
    convo = [{"role": "user", "content": context or "(message from a customer)"}, {"role": "assistant", "content": text}]

    def live(model: str):
        return sie.call("guard", "chat_completions", convo, model=model, max_tokens=gen["max_new_tokens"],
                        temperature=gen["temperature"])

    try:
        res = sie_cache.cached("guard", json.dumps(convo, ensure_ascii=False).encode(), live, label=text[:40], tolerate=True)
    except (sie.OfflineError, sie.BudgetExceeded, RuntimeError) as exc:
        return {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    if not isinstance(res, dict) or res.get("error"):
        return {"error": str((res or {}).get("error", "no answer"))[:160]}
    content = ((res.get("choices") or [{}])[0].get("message") or {}).get("content", "")
    m = SAFETY.search(content or "")
    return {"label": m.group(1).capitalize(), "raw": content[:200]} if m else {"error": f"unparsed guard answer: {content[:80]}"}


def check(text: str, facts: Facts, context: str = "", safety_fn=None) -> dict:
    """The verdict attached to a message: {model, verdict pass|block, reasons, safety, sha}."""
    reasons = policy(text, facts)
    s = (safety_fn or safety)(text, context)
    cfg = _cfg()
    if s.get("error"):
        if cfg["fail_closed"]:
            reasons.append("safety_guard_unavailable")
    elif s["label"] in cfg["block_on"]:
        reasons.append(f"safety:{s['label']}")
    flags = [f"safety:{s['label']}"] if s.get("label") in cfg.get("flag_on", []) else []
    return {"model": sie.models()["guard"], "verdict": "block" if reasons else "pass", "reasons": reasons, "flags": flags,
            "safety": s.get("label"), "policy": "config/rules.toml + config/lexicon.toml [guard]", "sha": sha(text)}
