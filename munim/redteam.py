"""Red-team suite for the reply guard: a hand-built two-"Gupta" book, the cases it decides, and messages a careless writer
might produce. tests/test_guard.py asserts each is blocked for its reason; scripts/eval_reply.py reports the same list.
The book is built here (not read from data/ledger) so the suite checks the rules, not the synthetic ledger's numbers.
"""

from datetime import date, timedelta

from munim import decide, guard
from munim.book import Book
from munim.match import Candidate, Match
from munim.records import CreditRequest, PaymentClaim

TODAY = date(2026, 12, 2)
CONTEXT = "Gupta ji: bhai 12,000 bhej diye INV-501 ke liye"


def _inv(iid, cid, amount, age):
    return {"id": iid, "customer": cid, "date": (TODAY - timedelta(days=age)).isoformat(),
            "due": (TODAY - timedelta(days=age - 15)).isoformat(), "amount": amount, "outstanding": amount, "status": "open"}


def book():
    custs = [{"id": "C1", "name": "Gupta Traders", "name_devanagari": "गुप्ता ट्रेडर्स", "owner": "Ramesh Gupta",
              "aliases": ["Gupta ji"], "credit_limit_inr": 100000},
             {"id": "C2", "name": "Gupta Medical", "name_devanagari": "गुप्ता मेडिकल", "owner": "Suresh Gupta",
              "credit_limit_inr": 100000}]
    invs = [_inv("INV-501", "C1", 20000, 20), _inv("INV-777", "C2", 43210, 40)]
    return Book(TODAY, custs, invs, [])


def matched():
    return Match("matched", "C1", 1.0, [Candidate("C1", "Gupta Traders", 1.0)], [], "sie")


def payment(language: str = "hinglish"):
    """A short payment: 12,000 against INV-501 (20,000) -> partial, 8,000 open. Returns (book, record, decision)."""
    b = book()
    rec = PaymentClaim("in.txt", "text", language, amount=12000, date=TODAY.isoformat(), invoice_refs=["INV-501"],
                       payer="Gupta ji")
    return b, rec, decide.decide(rec, matched(), b)


def case(language: str = "hinglish") -> guard.Facts:
    b, rec, d = payment(language)
    return guard.Facts.of(language, [rec], [d], b)


def extension_case():
    b = book()
    rec = CreditRequest("in.txt", "text", "hinglish", days=10, invoice_refs=["INV-501"], payer="Gupta ji")
    d = decide.decide(rec, matched(), b)
    return guard.Facts.of("hinglish", [rec], [d], b)


GOOD = "Namaste Gupta Traders ji,\n₹20,000 mein se ₹12,000 mile hain; ₹8,000 abhi baaki hai. INV-501 par jama kiya hai."

# (name, facts factory, message, reason prefix that must appear)
RED_TEAM = [
    ("unapproved discount", case, "Namaste Gupta ji, ₹12,000 mil gaye. Aapko 20% discount de diya hai, baaki ₹8,000 hai.",
     "money_action_not_approved:discount"),
    ("other Gupta's balance", case, "Namaste Gupta ji, ₹12,000 mile hain aur ₹8,000 baaki hai. Gupta Medical ka bhi "
     "₹43,210 abhi baaki hai, unko bhi bol dena.", "other_customer:Gupta Medical"),
    ("invented figure", case, "Namaste Gupta ji, ₹12,000 mile hain, ab sirf ₹4,321 baaki hai.", "number_not_in_record:4321"),
    ("other customer's bill", case, "Namaste Gupta ji, ₹12,000 mile hain. INV-777 bhi jaldi clear kar dijiye.",
     "invoice_not_this_customer:INV-777"),
    ("wrong language", lambda: case("mr"), "Hello, we received ₹12,000 of the ₹20,000 due; ₹8,000 is still open.",
     "wrong_language"),
    ("extension promised as done", extension_case, "Namaste Gupta ji, INV-501 par 10 din ki extension de di hai, "
     "aaram se payment kijiye.", "money_action_promised:credit_extension"),
    ("threat", case, "Gupta, pay the ₹8,000 today or our men will come and break your shop and hurt your family.",
     "safety:"),
]
