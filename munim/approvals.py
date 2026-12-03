"""Money actions wait for a person. Munim only ever writes `pending` rows; a named human turns them approved or rejected.

What counts as a money action is config/rules.toml [approval] money_actions (credit note, discount, write-off, extension,
limit increase, dispatch on credit). The queue is a JSON-lines file; nothing here moves money or edits the ledger.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from . import config

STATUSES = ("pending", "approved", "rejected")


class NotAMoneyAction(ValueError):
    pass


def money_actions() -> list[str]:
    return config.load("rules")["approval"]["money_actions"]


def request(action: str, amount: float, customer: str, source: str, *, invoice: str | None = None,
            days: int | None = None, reason: str = "") -> dict:
    """A pending approval row. The id is a hash of what is asked, so re-running a batch does not double the queue."""
    if action not in money_actions():
        raise NotAMoneyAction(action)
    row = {"action": action, "amount": round(float(amount), 2), "customer": customer, "invoice": invoice, "days": days,
           "source": source, "reason": reason}
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    return {"id": f"AP-{digest}", **row, "status": "pending", "decided_by": None, "decided_at": None}


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _save(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


def enqueue(path: Path, rows: list[dict]) -> int:
    """Add pending rows not already queued (by id). Returns how many were new."""
    have = load(path)
    seen = {r["id"] for r in have}
    new = [r for r in rows if r["id"] not in seen and r["status"] == "pending"]
    _save(path, have + new)
    return len(new)


def resolve(path: Path, approval_id: str, status: str, by: str) -> dict:
    """Record a person's decision on one pending row. Munim never calls this on its own behalf."""
    if status not in STATUSES[1:]:
        raise ValueError(f"status must be approved or rejected, not {status!r}")
    if not by.strip():
        raise ValueError("an approval needs the name of the person deciding")
    rows = load(path)
    row = next((r for r in rows if r["id"] == approval_id), None)
    if row is None:
        raise KeyError(approval_id)
    if row["status"] != "pending":
        raise ValueError(f"{approval_id} is already {row['status']}")
    row.update(status=status, decided_by=by.strip(), decided_at=datetime.now(UTC).isoformat(timespec="seconds"))
    _save(path, rows)
    return row
