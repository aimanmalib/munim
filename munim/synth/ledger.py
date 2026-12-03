"""Synthetic ledger: customers (aliases, UPI VPAs, Devanagari names), invoices and payment history.

Everything is driven by a seeded random.Random, so the same seed always yields byte-identical JSON.
All names come from data/synth/pools.json and are fictional.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from munim import config


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


@dataclass
class Book:
    """The generated ledger plus helpers the scenario builder needs (open items, overdue days)."""

    today: date
    customers: list[dict] = field(default_factory=list)
    invoices: list[dict] = field(default_factory=list)
    payments: list[dict] = field(default_factory=list)

    def customer(self, cid: str) -> dict:
        return next(c for c in self.customers if c["id"] == cid)

    def open_invoices(self, cid: str) -> list[dict]:
        return sorted((i for i in self.invoices if i["customer"] == cid and i["outstanding"] > 0), key=lambda i: i["date"])

    def overdue_days(self, inv: dict) -> int:
        return (self.today - date.fromisoformat(inv["due"])).days

    def max_overdue(self, cid: str) -> int:
        return max((self.overdue_days(i) for i in self.open_invoices(cid)), default=0)

    def outstanding(self, cid: str) -> int:
        return sum(i["outstanding"] for i in self.open_invoices(cid))


def _customers(rng: random.Random, pools: dict) -> list[dict]:
    out = []
    banks = pools["banks"]
    for n, p in enumerate(pools["customers"], start=1):
        first = p["owner"].split()[0]
        phone = f"9{rng.randint(100000000, 999999999)}"
        vpas = [f"{_slug(p['name'])[:14]}@{rng.choice(banks)}"]
        if rng.random() < 0.5:
            vpas.append(f"{phone}@{rng.choice(banks)}")  # owner pays from a personal phone VPA
        aliases = [f"{first} ji", f"{p['owner'].split()[-1]} ji", p["name"].split()[0]]
        out.append(
            {
                "id": f"C{n:03d}",
                "name": p["name"],
                "name_devanagari": p["dev"],
                "owner": p["owner"],
                "owner_devanagari": p["owner_dev"],
                "aliases": aliases,
                "vpas": vpas,
                "phone": f"+91{phone}",
                "city": p["city"],
                "language": p["lang"],
                "profile": p["profile"],
                "credit_limit_inr": rng.choice([25000, 50000, 75000, 100000, 150000]),
                "terms_days": rng.choice([15, 30, 30, 45]),
            }
        )
    return out


def _invoices(rng: random.Random, customers: list[dict], start: date, today: date, cfg: dict) -> list[dict]:
    lo, hi = cfg["invoices_per_customer"]
    amin, amax = cfg["invoice_amount_inr"]
    span = (today - start).days
    raw = []
    for c in customers:
        for _ in range(rng.randint(lo, hi)):
            d = start + timedelta(days=rng.randint(0, span - 1))
            raw.append((d, c, rng.randint(amin // 10, amax // 10) * 10))
    raw.sort(key=lambda r: (r[0], r[1]["id"]))
    out = []
    for n, (d, c, amount) in enumerate(raw, start=1201):
        out.append(
            {
                "id": f"INV-{n}",
                "customer": c["id"],
                "date": d.isoformat(),
                "due": (d + timedelta(days=c["terms_days"])).isoformat(),
                "amount": amount,
                "outstanding": amount,
                "status": "open",
            }
        )
    return out


def _payments(rng: random.Random, book: Book, cfg: dict) -> list[dict]:
    """Pay invoices according to each customer's profile; payments in the future stay unpaid."""
    modes = ["upi", "upi", "upi", "neft", "cash", "cheque"]
    out = []
    by_id = {c["id"]: c for c in book.customers}
    for inv in book.invoices:
        c = by_id[inv["customer"]]
        prof = c["profile"]
        if rng.random() > cfg["pay_probability"][prof]:
            continue
        lo, hi = cfg["pay_delay_days"][prof]
        when = date.fromisoformat(inv["date"]) + timedelta(days=rng.randint(lo, hi))
        if when >= book.today - timedelta(days=3):
            continue  # not yet paid; leaves recent invoices open for the inbound scenarios
        amount = inv["amount"]
        if prof != "good" and rng.random() < 0.3:
            amount = (amount // 2 // 100) * 100  # part payment
        mode = rng.choice(modes)
        out.append(
            {
                "id": f"PAY-{len(out) + 1:04d}",
                "customer": c["id"],
                "date": when.isoformat(),
                "amount": amount,
                "mode": mode,
                "reference": f"{rng.randint(10**11, 10**12 - 1)}" if mode in ("upi", "neft") else "",
                "allocations": [{"invoice": inv["id"], "amount": amount}],
            }
        )
        inv["outstanding"] -= amount
        inv["status"] = "paid" if inv["outstanding"] == 0 else "partial"
    out.sort(key=lambda p: (p["date"], p["id"]))
    return out


def build(seed: int | None = None) -> Book:
    cfg = config.load("munim")["synth"]
    pools = config.load_json("data/synth/pools.json")
    rng = random.Random(cfg["seed"] if seed is None else seed)
    today = date.fromisoformat(cfg["today"])
    book = Book(today=today)
    book.customers = _customers(rng, pools)
    book.invoices = _invoices(rng, book.customers, date.fromisoformat(cfg["history_start"]), today, cfg)
    book.payments = _payments(rng, book, cfg)
    return book
