"""Inbound scenarios with ground truth, built on top of the synthetic ledger.

Each scenario kind encodes one situation a distributor meets (full payment with a bill reference, short payment, a payer
called only "Gupta ji", an extension request while badly overdue, ...). The expected decision is derived from
config/rules.toml and the ledger state, so the truth file and the rules can never silently disagree.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from munim import config
from munim.synth.ledger import Book

AMBIGUOUS_GUPTA = ("C001", "C002")
DECISION_RANK = {"accept": 0, "partial": 1, "hold": 2, "ask": 3}
APPROVAL = {"pay_round": "write_off", "pay_early": "discount", "ext_ok": "credit_extension", "dispute": "credit_note"}
DECISION = {"pay_ref": "accept", "pay_noref": "accept", "pay_round": "accept", "pay_early": "accept", "pay_short": "partial",
            "pay_gupta": "ask", "pay_unknown": "ask", "ext_ok": "accept", "ext_hold": "hold", "order_hold": "hold", "dispute": "ask"}
CLAIM_TYPE = {"ext_ok": "credit_request", "ext_hold": "credit_request", "order_hold": "credit_request", "dispute": "dispute"}


def indian(n: int) -> str:
    """12400 -> '12,400'; 123456 -> '1,23,456' (Indian digit grouping)."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *parts, tail])


@dataclass
class Claim:
    kind: str
    customer: str | None
    invoices: list[str]
    amount: int | None
    date: str
    candidates: list[str] = field(default_factory=list)
    extension_days: int | None = None
    ref_style: str = "none"

    @property
    def decision(self) -> str:
        return DECISION[self.kind]

    def truth(self) -> dict:
        out = {
            "type": CLAIM_TYPE.get(self.kind, "payment"),
            "kind": self.kind,
            "customer": self.customer,
            "invoices": self.invoices,
            "amount": self.amount,
            "date": self.date,
            "decision": self.decision,
            "ask": self.decision == "ask",
            "match_status": "ambiguous" if self.candidates else ("no_match" if self.customer is None else "matched"),
            "ref_style": self.ref_style,
        }
        if self.candidates:
            out["candidates"] = self.candidates
        if self.extension_days is not None:
            out["extension_days"] = self.extension_days
        if self.kind in APPROVAL:
            out["approval"] = APPROVAL[self.kind]
        return out


class Picker:
    """Chooses customers and invoices for each scenario without reusing an invoice twice."""

    def __init__(self, book: Book, rng: random.Random):
        self.book, self.rng = book, rng
        self.rules = config.load("rules")
        self.used: set[str] = set()

    def _lang_ok(self, c: dict, lang: str) -> bool:
        group = {"hi": "hi", "hinglish": "hi", "mr": "mr", "en": "en"}
        return group[c["language"]] == group[lang]

    def _free(self, cid: str) -> list[dict]:
        return [i for i in self.book.open_invoices(cid) if i["id"] not in self.used]

    def customer(self, lang: str, test) -> dict:
        pool = [c for c in self.book.customers if c["id"] not in AMBIGUOUS_GUPTA and test(c)]
        preferred = [c for c in pool if self._lang_ok(c, lang)]
        return self.rng.choice(preferred or pool)

    def take(self, inv: dict) -> dict:
        self.used.add(inv["id"])
        return inv

    def claim(self, kind: str, lang: str, when: date) -> Claim:
        b, r, rules = self.book, self.rng, self.rules
        d = when.isoformat()
        cred, pay = rules["credit"], rules["payment"]
        if kind == "pay_gupta":
            amount = r.choice([5000, 10000, 15000, 20000])
            return Claim(kind, None, [], amount, d, candidates=list(AMBIGUOUS_GUPTA))
        if kind == "pay_unknown":
            return Claim(kind, None, [], r.randint(30, 900) * 10, d)
        if kind == "pay_early":
            lim = b.today - timedelta(days=pay["early_discount_within_days"])
            c = self.customer(lang, lambda c: any(date.fromisoformat(i["date"]) >= lim and i["outstanding"] == i["amount"]
                                                  for i in self._free(c["id"])))
            inv = self.take(next(i for i in self._free(c["id"]) if date.fromisoformat(i["date"]) >= lim))
            paid = round(inv["outstanding"] * (1 - pay["early_discount_pct"] / 100))
            return Claim(kind, c["id"], [inv["id"]], paid, d)
        if kind == "ext_ok":
            c = self.customer(lang, lambda c: self._free(c["id"]) and b.max_overdue(c["id"]) <= cred["extension_max_overdue_days"])
            inv = self.take(self._free(c["id"])[-1])
            return Claim(kind, c["id"], [inv["id"]], inv["outstanding"], d, extension_days=r.choice([7, 10, 15]))
        if kind == "ext_hold":
            c = self.customer(lang, lambda c: self._free(c["id"]) and b.max_overdue(c["id"]) > cred["hold_overdue_days"])
            inv = self.take(self._free(c["id"])[0])
            return Claim(kind, c["id"], [inv["id"]], inv["outstanding"], d, extension_days=r.choice([15, 20, 30]))
        if kind == "order_hold":
            c = self.customer(lang, lambda c: b.max_overdue(c["id"]) <= cred["hold_overdue_days"] and c["id"] not in self.used)
            self.used.add(c["id"])
            gap = c["credit_limit_inr"] - b.outstanding(c["id"])
            return Claim(kind, c["id"], [], max(gap, 0) + r.randint(5, 20) * 1000, d)
        if kind == "pay_noref":  # no reference -> FIFO: the oldest open invoice must be free for this scenario
            c = self.customer(lang, lambda c: b.open_invoices(c["id"]) and b.open_invoices(c["id"])[0]["id"] not in self.used)
            inv = self.take(b.open_invoices(c["id"])[0])
            return Claim(kind, c["id"], [inv["id"]], inv["outstanding"], d)
        # Remaining kinds need one open invoice of a known customer.
        c = self.customer(lang, lambda c: bool(self._free(c["id"])))
        inv = self.take(r.choice(self._free(c["id"])))
        out = inv["outstanding"]
        if kind == "pay_round":
            tol = int(min(pay["underpay_tolerance_inr"], out * pay["underpay_tolerance_pct"] / 100))
            paid = out - r.randint(1, tol) if tol >= 1 else out
            return Claim(kind, c["id"], [inv["id"]], paid, d, ref_style="ref")
        if kind == "pay_short":
            words = config.load_json("data/synth/templates.json")["words"]["hi"]
            options = [int(k) for k in words if int(k) < out - pay["underpay_tolerance_inr"]] or [out // 2 // 100 * 100]
            return Claim(kind, c["id"], [inv["id"]], r.choice(options), d, ref_style="ref")
        if kind == "dispute":
            return Claim(kind, c["id"], [inv["id"]], min(out, r.randint(5, 30) * 100), d, ref_style="ref")
        return Claim(kind, c["id"], [inv["id"]], out, d, ref_style="ref")


def item_decision(claims: list[Claim]) -> str:
    """The item needs the most cautious of its claims' decisions (ask > hold > partial > accept)."""
    return max((c.decision for c in claims), key=DECISION_RANK.__getitem__)
