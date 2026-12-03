"""A working copy of the distributor's book for one run: open balances move as payments are allocated, the files never do.

Decisions are proposals. Allocating a payment here only changes this in-memory copy so that two payments against the same
bill in one batch see each other; nothing is written back to data/ledger/ (a human posts the books after approval).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import date

from . import config, ledger


@dataclass
class Book:
    today: date
    customers: list[dict]
    invoices: list[dict]
    payments: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls) -> Book:
        """The ledger as of its book date (config [ledger] as_of), deep-copied so the run can move balances."""
        return cls(date.fromisoformat(config.load()["ledger"]["as_of"]), ledger.customers(),
                   copy.deepcopy(ledger.invoices()), ledger.payments())

    def customer(self, cid: str) -> dict:
        return next(c for c in self.customers if c["id"] == cid)

    def invoice(self, ref: str) -> dict | None:
        return next((i for i in self.invoices if i["id"] == ref), None)

    def open_invoices(self, cid: str) -> list[dict]:
        """Unpaid bills of one customer, oldest first (the FIFO order)."""
        return sorted((i for i in self.invoices if i["customer"] == cid and i["outstanding"] > 0),
                      key=lambda i: (i["date"], i["id"]))

    def overdue_days(self, inv: dict) -> int:
        return max(0, (self.today - date.fromisoformat(inv["due"])).days)

    def max_overdue(self, cid: str) -> int:
        return max((self.overdue_days(i) for i in self.open_invoices(cid)), default=0)

    def outstanding(self, cid: str) -> float:
        return sum(i["outstanding"] for i in self.open_invoices(cid))

    def limit(self, cid: str) -> float:
        return self.customer(cid).get("credit_limit_inr") or config.load("rules")["credit"]["default_limit_inr"]

    def history(self, cid: str) -> dict:
        """How this customer has paid before: settled bills, how many on time, average days late on the late ones."""
        settled: dict[str, str] = {}
        for p in self.payments:
            if p["customer"] == cid:
                for a in p.get("allocations", []):
                    settled[a["invoice"]] = max(settled.get(a["invoice"], ""), p["date"])
        due = {i["id"]: i["due"] for i in self.invoices if i["customer"] == cid and i["outstanding"] == 0}
        late = [(date.fromisoformat(settled[k]) - date.fromisoformat(d)).days for k, d in due.items() if k in settled]
        late_only = [d for d in late if d > 0]
        return {"settled": len(late), "on_time": len(late) - len(late_only),
                "avg_days_late": round(sum(late_only) / len(late_only)) if late_only else 0}

    def apply(self, ref: str, amount: float) -> None:
        inv = self.invoice(ref)
        inv["outstanding"] = round(inv["outstanding"] - amount, 2)
