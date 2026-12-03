"""What should the distributor do with this message? accept | partial | hold | ask, with the reasons written down.

Inputs: one typed record (extract.py), its ledger match (match.py) and the run's working Book. Rules: config/rules.toml.
  * Not sure who sent it (match ambiguous / no_match) or no amount where one is needed -> ask. Munim never guesses a payer.
  * Payment: referenced open bills first, otherwise oldest-first (FIFO). Exact -> accept; short within the rounding
    tolerance -> accept + write-off approval; early-payment discount inside the window -> accept + discount approval;
    otherwise -> partial with the balance left. More than everything owed -> ask what the extra is for.
  * Credit-period extension: any bill overdue past hold_overdue_days -> hold; oldest overdue past extension_max_overdue_days
    -> hold; days within policy -> accept + extension approval; more days than policy -> partial (offer the policy maximum).
  * New goods on credit: badly overdue or over the credit limit -> hold; otherwise accept + dispatch-on-credit approval.
  * Dispute -> ask, and a credit note for the disputed amount waits for approval.
Every money action becomes a `pending` approval row (approvals.py); nothing is executed. Payment history is quoted as a reason.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date

from . import approvals, config, i18n
from .book import Book
from .match import Match
from .records import CreditRequest, Dispute, PaymentClaim, Record

RANK = {"accept": 0, "partial": 1, "hold": 2, "ask": 3}
MONEY = {"amount", "due", "balance", "short", "tolerance", "discount", "extra", "owed", "outstanding", "limit", "after"}


@dataclass
class Decision:
    decision: str  # accept | partial | hold | ask
    customer: str | None
    reasons: list[dict]  # {"code": ..., params}; locales/<lang>.json "decide" renders them
    allocations: list[dict] = field(default_factory=list)  # {"invoice", "amount", "balance"}
    approvals: list[dict] = field(default_factory=list)  # pending rows from approvals.request

    def to_dict(self) -> dict:
        return asdict(self)


def _rules() -> dict:
    return config.load("rules")


def _cfg() -> dict:
    return config.load()["decide"]


def _r(x: float) -> float:
    return round(float(x), 2)


def decide(rec: Record, m: Match, book: Book) -> Decision:
    if m.status != "matched":
        code = "ask_ambiguous" if m.status == "ambiguous" else "ask_no_match"
        return Decision("ask", None, [{"code": code, "names": [c.name for c in m.candidates[:2]]}])
    cid = m.customer
    if isinstance(rec, PaymentClaim):
        return _payment(rec, cid, book)
    if isinstance(rec, CreditRequest):
        return _credit(rec, cid, book)
    if isinstance(rec, Dispute):
        return _dispute(rec, cid, book)
    return Decision("ask", cid, [{"code": "ask_unclear"}])


def _targets(rec: Record, cid: str, book: Book) -> tuple[list[dict], list[dict]]:
    """Bills the payment goes to, plus reasons. Referenced open bills of this customer first; otherwise FIFO."""
    named = [book.invoice(r) for r in rec.invoice_refs]
    usable = [i for i in named if i and i["customer"] == cid and i["outstanding"] > 0]
    reasons = [{"code": "ref_not_open", "invoice": r} for r, i in zip(rec.invoice_refs, named, strict=True) if i not in usable]
    if usable:
        return usable, reasons + [{"code": "by_reference", "invoices": [i["id"] for i in usable]}]
    return book.open_invoices(cid), reasons + [{"code": "fifo"}]


def _early(rec: PaymentClaim, invs: list[dict], due: float) -> bool:
    pay = _rules()["payment"]
    when = date.fromisoformat(rec.date) if rec.date else None
    in_window = when and all((when - date.fromisoformat(i["date"])).days <= pay["early_discount_within_days"] for i in invs)
    return bool(in_window) and abs(rec.amount - due * (1 - pay["early_discount_pct"] / 100)) <= _cfg()["early_discount_slack_inr"]


def _payment(rec: PaymentClaim, cid: str, book: Book) -> Decision:
    if not rec.amount:
        return Decision("ask", cid, [{"code": "ask_amount"}])
    pay, eps = _rules()["payment"], _cfg()["settled_below_inr"]
    invs, reasons = _targets(rec, cid, book)
    if not invs:
        return Decision("ask", cid, [{"code": "nothing_owed", "amount": _r(rec.amount)}])
    left, touched = float(rec.amount), []
    for inv in invs:
        if left < eps:
            break
        take = min(left, inv["outstanding"])
        touched.append((inv, take))
        left -= take
    if left >= eps:
        return Decision("ask", cid, reasons + [{"code": "overpaid", "extra": _r(left), "owed": _r(rec.amount - left)}])
    by_ref = reasons[-1]["code"] == "by_reference"
    short_invs = invs if by_ref else [touched[-1][0]]
    due = sum(i["outstanding"] for i in short_invs)
    short = due - sum(t for i, t in touched if i in short_invs)
    allocs = [{"invoice": i["id"], "amount": _r(t), "balance": _r(i["outstanding"] - t)} for i, t in touched]
    src, out = rec.source, Decision("accept", cid, reasons, allocs)
    tol = min(pay["underpay_tolerance_inr"], due * pay["underpay_tolerance_pct"] / 100)
    if short < eps:
        out.reasons.append({"code": "paid_full", "amount": _r(rec.amount)})
    elif by_ref and _early(rec, short_invs, due):
        out.reasons.append({"code": "early_discount", "discount": _r(short), "pct": pay["early_discount_pct"],
                            "days": pay["early_discount_within_days"]})
        out.approvals.append(approvals.request("discount", short, cid, src, invoice=short_invs[0]["id"],
                                               reason="early_discount"))
    elif short <= tol:
        out.reasons.append({"code": "rounding", "short": _r(short), "tolerance": _r(tol)})
        out.approvals.append(approvals.request("write_off", short, cid, src, invoice=short_invs[-1]["id"], reason="rounding"))
    else:
        out.decision = "partial"
        out.reasons.append({"code": "short", "amount": _r(rec.amount), "due": _r(due), "balance": _r(short)})
        if rec.says_partial:
            out.reasons.append({"code": "balance_promised"})
    for a in allocs:  # a waived rounding / discount stays open on the bill until a person approves it
        book.apply(a["invoice"], a["amount"])
    return out


def _standing(cid: str, book: Book) -> list[dict]:
    h = book.history(cid)
    out = [{"code": "history", "settled": h["settled"], "on_time": h["on_time"], "overdue_days": book.max_overdue(cid),
            "outstanding": _r(book.outstanding(cid)), "limit": _r(book.limit(cid))}]
    return out + ([{"code": "history_late", "days": h["avg_days_late"]}] if h["avg_days_late"] else [])


def _credit(rec: CreditRequest, cid: str, book: Book) -> Decision:
    cred = _rules()["credit"]
    over = book.max_overdue(cid)
    reasons = _standing(cid, book)
    if rec.is_order:
        if not rec.amount:
            return Decision("ask", cid, reasons + [{"code": "ask_amount"}])
        if over > cred["hold_overdue_days"]:
            return Decision("hold", cid, reasons + [{"code": "hold_overdue", "days": over, "max": cred["hold_overdue_days"]}])
        after = book.outstanding(cid) + rec.amount
        if after > book.limit(cid):
            return Decision("hold", cid, reasons + [{"code": "hold_limit", "after": _r(after), "limit": _r(book.limit(cid))}])
        ok = Decision("accept", cid, reasons + [{"code": "order_ok", "amount": _r(rec.amount), "after": _r(after)}])
        ok.approvals.append(approvals.request("dispatch_on_credit", rec.amount, cid, rec.source, reason="order_ok"))
        return ok
    if over > cred["hold_overdue_days"]:
        return Decision("hold", cid, reasons + [{"code": "hold_overdue", "days": over, "max": cred["hold_overdue_days"]}])
    if over > cred["extension_max_overdue_days"]:
        return Decision("hold", cid, reasons + [{"code": "extension_overdue", "days": over,
                                                 "max": cred["extension_max_overdue_days"]}])
    named = [book.invoice(r) for r in rec.invoice_refs]
    bills = [i for i in named if i and i["customer"] == cid and i["outstanding"] > 0] or book.open_invoices(cid)[:1]
    if not bills:
        return Decision("ask", cid, reasons + [{"code": "nothing_owed", "amount": 0}])
    asked = rec.days or cred["extension_max_days"]
    days = min(asked, cred["extension_max_days"])
    status = "accept" if asked <= cred["extension_max_days"] else "partial"
    code = "extension_ok" if status == "accept" else "extension_capped"
    out = Decision(status, cid, reasons + [{"code": code, "asked": rec.days, "days": days, "invoice": bills[0]["id"]}])
    out.approvals.append(approvals.request("credit_extension", bills[0]["outstanding"], cid, rec.source,
                                           invoice=bills[0]["id"], days=days, reason=code))
    return out


def _dispute(rec: Dispute, cid: str, book: Book) -> Decision:
    out = Decision("ask", cid, [{"code": "dispute", "amount": _r(rec.amount or 0), "invoices": rec.invoice_refs}])
    inv = next((book.invoice(r) for r in rec.invoice_refs if book.invoice(r)), None)
    if rec.amount and inv:
        out.approvals.append(approvals.request("credit_note", rec.amount, cid, rec.source, invoice=inv["id"],
                                               reason="dispute"))
    return out


def combine(decisions: list[Decision]) -> str:
    """One inbound item needs the most cautious of its records' decisions (ask > hold > partial > accept)."""
    return max((d.decision for d in decisions), key=RANK.__getitem__, default="ask")


def explain(d: Decision, lang: str = "en") -> list[str]:
    return [i18n.text("decide", r["code"], lang, **{k: i18n.inr(v) if k in MONEY else v for k, v in r.items() if k != "code"})
            for r in d.reasons]
