"""The distributor's book (synthetic): customers with their names in both scripts, UPI handles and phones; invoices."""

from __future__ import annotations

import re
from functools import lru_cache

from . import config


@lru_cache(maxsize=1)
def customers() -> list[dict]:
    return config.load_json("data/ledger/customers.json")


@lru_cache(maxsize=1)
def invoices() -> list[dict]:
    return config.load_json("data/ledger/invoices.json")


def customer(cid: str) -> dict:
    return next(c for c in customers() if c["id"] == cid)


@lru_cache(maxsize=1)
def invoice_owner() -> dict[str, str]:
    return {i["id"]: i["customer"] for i in invoices()}


def surfaces(c: dict) -> list[str]:
    """Every way the book writes this customer: firm and owner in Latin and Devanagari, plus nicknames."""
    return [s for s in (c["name"], c.get("name_devanagari"), c["owner"], c.get("owner_devanagari"), *c.get("aliases", [])) if s]


def profile(c: dict) -> str:
    """One-line description used for SIE encode/rerank (no balances: matching must not leak money facts)."""
    nick = ", ".join(c.get("aliases", []))
    return (f"{c['owner']} ({c.get('owner_devanagari', '')}), owner of {c['name']} ({c.get('name_devanagari', '')}); "
            f"also called {nick}")


def digits(phone: str | None) -> str:
    """Last ten digits of an Indian mobile number, or ''."""
    d = re.sub(r"\D", "", phone or "")
    return d[-10:] if len(d) >= 10 else ""


def profile_names(c: dict) -> str:
    """Names only, both scripts (the text bge-m3 embeds for cross-script recall)."""
    return " / ".join(s for s in (c["name"], c.get("name_devanagari"), c["owner"], c.get("owner_devanagari")) if s)


@lru_cache(maxsize=1)
def payments() -> list[dict]:
    return config.load_json("data/ledger/payments.json")
