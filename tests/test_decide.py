"""Decision rules on a tiny hand-built book. Amounts and day counts are derived from config/rules.toml, so the tests check
the rule, not today's numbers in it."""

import copy
from datetime import date, timedelta

import pytest

from munim import config, decide, ledger
from munim.book import Book
from munim.match import Candidate, Match
from munim.records import CreditRequest, Dispute, PaymentClaim

TODAY = date(2026, 12, 2)
RULES = config.load("rules")
CRED, PAY = RULES["credit"], RULES["payment"]


def day(n: int) -> str:
    return (TODAY - timedelta(days=n)).isoformat()


def inv(iid, cid, amount, age, outstanding=None, terms=15):
    return {"id": iid, "customer": cid, "date": day(age), "due": day(age - terms), "amount": amount,
            "outstanding": amount if outstanding is None else outstanding, "status": "open"}


def book(*invoices, limit=100000, payments=()):
    custs = [{"id": "C1", "name": "Shop One", "credit_limit_inr": limit}, {"id": "C2", "name": "Shop Two"}]
    return Book(TODAY, custs, [dict(i) for i in invoices], list(payments))


def matched(cid="C1"):
    return Match("matched", cid, 1.0, [Candidate(cid, "Shop", 1.0)], [], "sie")


def pay(amount, refs=(), **kw):
    return PaymentClaim("in.txt", "text", "en", amount=amount, date=TODAY.isoformat(), invoice_refs=list(refs), **kw)


def ext(days, refs=()):
    return CreditRequest("in.txt", "text", "en", date=TODAY.isoformat(), invoice_refs=list(refs), days=days)


def order(amount):
    return CreditRequest("in.txt", "text", "en", amount=amount, date=TODAY.isoformat(), is_order=True)


def codes(d):
    return [r["code"] for r in d.reasons]


def test_full_payment_by_reference_is_accepted_without_approval():
    b = book(inv("I1", "C1", 10000, 40), inv("I2", "C1", 5000, 20))
    d = decide.decide(pay(5000, ["I2"]), matched(), b)
    assert d.decision == "accept" and d.approvals == []
    assert d.allocations == [{"invoice": "I2", "amount": 5000, "balance": 0}]
    assert b.invoice("I2")["outstanding"] == 0 and b.invoice("I1")["outstanding"] == 10000


def test_payment_without_reference_goes_oldest_first():
    b = book(inv("I2", "C1", 5000, 20), inv("I1", "C1", 10000, 40))
    d = decide.decide(pay(15000), matched(), b)
    assert d.decision == "accept" and "fifo" in codes(d)
    assert [a["invoice"] for a in d.allocations] == ["I1", "I2"]


def test_short_payment_is_partial_and_names_the_balance():
    b = book(inv("I1", "C1", 20000, 10))
    d = decide.decide(pay(8000, ["I1"], says_partial=True), matched(), b)
    assert d.decision == "partial" and d.approvals == []
    short = next(r for r in d.reasons if r["code"] == "short")
    assert short["balance"] == 12000 and "balance_promised" in codes(d)


def test_rounding_short_is_accepted_but_the_write_off_waits():
    due = 40000
    tol = min(PAY["underpay_tolerance_inr"], due * PAY["underpay_tolerance_pct"] / 100)
    b = book(inv("I1", "C1", due, 10 + PAY["early_discount_within_days"]))
    d = decide.decide(pay(due - tol, ["I1"]), matched(), b)
    assert d.decision == "accept"
    assert [(a["action"], a["amount"], a["status"]) for a in d.approvals] == [("write_off", tol, "pending")]


def test_short_just_past_tolerance_is_partial():
    due = 40000
    tol = min(PAY["underpay_tolerance_inr"], due * PAY["underpay_tolerance_pct"] / 100)
    d = decide.decide(pay(due - tol - 1, ["I1"]), matched(), book(inv("I1", "C1", due, 30)))
    assert d.decision == "partial"


def test_early_discount_inside_window_accepts_with_discount_approval():
    due = 30000
    paid = round(due * (1 - PAY["early_discount_pct"] / 100))
    d = decide.decide(pay(paid, ["I1"]), matched(), book(inv("I1", "C1", due, PAY["early_discount_within_days"] - 1)))
    assert d.decision == "accept" and "early_discount" in codes(d)
    assert [a["action"] for a in d.approvals] == ["discount"]


def test_early_discount_after_window_is_just_short():
    due = 30000
    paid = round(due * (1 - PAY["early_discount_pct"] / 100))
    d = decide.decide(pay(paid, ["I1"]), matched(), book(inv("I1", "C1", due, PAY["early_discount_within_days"] + 1)))
    assert d.decision == "partial" and d.approvals == []


def test_overpayment_asks_instead_of_keeping_the_extra():
    d = decide.decide(pay(12000, ["I1"]), matched(), book(inv("I1", "C1", 10000, 10)))
    assert d.decision == "ask" and codes(d)[-1] == "overpaid"


def test_reference_to_a_paid_bill_falls_back_to_fifo():
    b = book(inv("I0", "C1", 3000, 50, outstanding=0), inv("I1", "C1", 3000, 30))
    d = decide.decide(pay(3000, ["I0"]), matched(), b)
    assert codes(d)[:2] == ["ref_not_open", "fifo"] and d.allocations[0]["invoice"] == "I1"


@pytest.mark.parametrize("status", ["ambiguous", "no_match"])
def test_unsure_payer_means_ask_and_nothing_is_booked(status):
    b = book(inv("I1", "C1", 5000, 10))
    m = Match(status, None, 0.6, [Candidate("C1", "Shop One", 0.6), Candidate("C2", "Shop Two", 0.6)], [], "sie")
    d = decide.decide(pay(5000), m, b)
    assert d.decision == "ask" and d.customer is None and d.allocations == [] and d.approvals == []
    assert b.invoice("I1")["outstanding"] == 5000


def test_extension_while_badly_overdue_is_held():
    old = CRED["hold_overdue_days"] + 1
    d = decide.decide(ext(7, ["I2"]), matched(), book(inv("I1", "C1", 9000, old + 15), inv("I2", "C1", 4000, 5)))
    assert d.decision == "hold" and "hold_overdue" in codes(d) and d.approvals == []


def test_extension_between_policy_and_hold_lines_is_held():
    mid = CRED["extension_max_overdue_days"] + 1
    assert mid <= CRED["hold_overdue_days"]
    d = decide.decide(ext(7, ["I1"]), matched(), book(inv("I1", "C1", 9000, mid + 15)))
    assert d.decision == "hold" and "extension_overdue" in codes(d)


def test_extension_within_policy_is_accepted_pending_approval():
    days = CRED["extension_max_days"]
    d = decide.decide(ext(days, ["I1"]), matched(), book(inv("I1", "C1", 9000, 10)))
    assert d.decision == "accept"
    assert [(a["action"], a["days"], a["status"]) for a in d.approvals] == [("credit_extension", days, "pending")]
    assert "history" in codes(d)


def test_extension_longer_than_policy_is_capped():
    d = decide.decide(ext(CRED["extension_max_days"] + 10, ["I1"]), matched(), book(inv("I1", "C1", 9000, 10)))
    assert d.decision == "partial" and d.approvals[0]["days"] == CRED["extension_max_days"]


def test_order_over_the_credit_limit_is_held():
    d = decide.decide(order(30000), matched(), book(inv("I1", "C1", 80000, 10), limit=100000))
    assert d.decision == "hold" and codes(d)[-1] == "hold_limit"


def test_order_inside_limit_waits_for_dispatch_approval():
    d = decide.decide(order(10000), matched(), book(inv("I1", "C1", 20000, 10), limit=100000))
    assert d.decision == "accept" and [a["action"] for a in d.approvals] == ["dispatch_on_credit"]


def test_order_while_badly_overdue_is_held_even_under_limit():
    d = decide.decide(order(1000), matched(), book(inv("I1", "C1", 2000, CRED["hold_overdue_days"] + 20)))
    assert d.decision == "hold" and "hold_overdue" in codes(d)


def test_dispute_asks_and_queues_a_credit_note():
    d = decide.decide(Dispute("in.txt", "text", "en", amount=500, invoice_refs=["I1"]), matched(), book(inv("I1", "C1", 9000, 5)))
    assert d.decision == "ask" and [(a["action"], a["amount"]) for a in d.approvals] == [("credit_note", 500)]


def test_history_counts_on_time_and_late_bills():
    paid = [inv("P1", "C1", 100, 60, outstanding=0), inv("P2", "C1", 100, 60, outstanding=0)]
    pays = [{"customer": "C1", "date": paid[0]["due"], "allocations": [{"invoice": "P1", "amount": 100}]},
            {"customer": "C1", "date": day(60 - 15 - 10), "allocations": [{"invoice": "P2", "amount": 100}]}]
    h = book(*paid, payments=pays).history("C1")
    assert h == {"settled": 2, "on_time": 1, "avg_days_late": 10}


def test_item_takes_the_most_cautious_decision():
    D = decide.Decision
    assert decide.combine([D("accept", "C1", []), D("hold", "C1", []), D("partial", "C1", [])]) == "hold"
    assert decide.combine([D("accept", "C1", []), D("ask", None, [])]) == "ask"


def test_every_reason_code_renders_in_both_locales():
    from munim import i18n

    for lang in ("en", "hi"):
        assert set(i18n.strings(lang)["decide"]) == set(i18n.strings("en")["decide"])
    d = decide.decide(pay(8000, ["I1"], says_partial=True), matched(), book(inv("I1", "C1", 123456, 10)))
    assert "1,23,456" in " ".join(decide.explain(d, "hi"))


def test_the_ledger_files_are_never_changed_by_a_run():
    before = copy.deepcopy(ledger.invoices())
    b = Book.load()
    cid = before[-1]["customer"]
    decide.decide(pay(1), matched(cid), b)
    assert ledger.invoices() == before
    assert b.today.isoformat() == config.load()["ledger"]["as_of"]
