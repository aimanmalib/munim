"""Typed records Munim produces from one inbound item. Amounts are float rupees, dates ISO strings, refs canonical 'INV-1443'."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Record:
    source: str  # inbound file the record came from
    source_format: str  # text | voice | image | upi_csv | pdf
    language: str  # hi | mr | en | hinglish
    amount: float | None = None
    date: str | None = None
    invoice_refs: list[str] = field(default_factory=list)
    payer: str | None = None  # name as written (matching resolves it against the ledger)
    payer_hints: list[str] = field(default_factory=list)  # every name the item offers, most specific first
    vpa: str | None = None
    phone: str | None = None
    utr: str | None = None
    raw: str = ""  # the text span the record was read from
    provenance: dict[str, str] = field(default_factory=dict)  # field -> "sie" | "rule" | "rule+sie" (payer) | "row"

    type = "record"

    def to_dict(self) -> dict:
        return {"type": self.type, **asdict(self)}


@dataclass
class PaymentClaim(Record):
    method: str | None = None  # UPI, GPay, cash, cheque, NEFT
    says_partial: bool = False  # "baaki next week"
    early_discount_claimed: bool = False  # "deducted 2% early payment discount"
    says_rounded: bool = False  # "chillar adjust kar lena"
    remark: str = ""

    type = "payment"


@dataclass
class CreditRequest(Record):
    days: int | None = None  # extra days asked for an existing bill
    is_order: bool = False  # new goods on credit rather than more time

    type = "credit_request"


@dataclass
class Dispute(Record):
    reason: str = ""

    type = "dispute"


KINDS = {cls.type: cls for cls in (PaymentClaim, CreditRequest, Dispute)}
