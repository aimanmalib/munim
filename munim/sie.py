"""Thin wrapper over sie-sdk: model names from config, every call logged with its credits, spend capped by budget.

Adapted from the BrokenSince client by the same author (Apache-2.0); see docs/decisions/0001-references-and-licences.md.
"""

from __future__ import annotations

import json
import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import config


class OfflineError(RuntimeError):
    """Raised when code tries to reach SIE while MUNIM_OFFLINE=1 (tests use recorded fixtures instead)."""


class BudgetExceeded(RuntimeError):
    """Raised before a call once the logged spend reaches sie.budget_usd."""


def _cfg() -> dict:
    return config.load()["sie"]


def models() -> dict[str, str]:
    return dict(_cfg()["models"])


def read_key() -> str | None:
    path = config.ROOT / "state" / "sie.env"
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        if line.strip().startswith("SIE_API_KEY="):
            return line.split("=", 1)[1].strip().strip("\"'") or None
    return None


def log_path() -> Path:
    return config.ROOT / _cfg()["call_log"]


def credits_of(result: Any) -> Decimal:
    """Credits the gateway says it debited for one result (or a list of results)."""
    if isinstance(result, list):
        return sum((credits_of(r) for r in result), Decimal(0))
    if not isinstance(result, dict):
        return Decimal(0)
    req = result.get("request") or {}
    raw = req.get("credits_debited_decimal") or (req.get("usage") or {}).get("credits_charged_decimal")
    return Decimal(str(raw)) if raw is not None else Decimal(0)


def spent_usd(path: Path | None = None) -> float:
    path = path or log_path()
    if not path.exists():
        return 0.0
    total = Decimal(0)
    for line in path.read_text().splitlines():
        if line.strip():
            total += Decimal(str(json.loads(line).get("credits", 0)))
    return float(total * Decimal(str(_cfg()["usd_per_credit"])))


@lru_cache(maxsize=1)
def client():
    if config.offline():
        raise OfflineError("MUNIM_OFFLINE=1: SIE calls are disabled; use recorded fixtures")
    key = read_key()
    if not key:
        raise RuntimeError("state/sie.env has no SIE_API_KEY")
    from sie_sdk import SIEClient

    return SIEClient(_cfg()["serverless_url"], api_key=key, timeout_s=_cfg()["timeout_s"])


def call(capability: str, method: str, *args, model: str | None = None, **kwargs) -> Any:
    """Run client().<method>(model, ...) with budget check and a JSONL log line (no inputs, no key)."""
    model = model or models()[capability]
    if spent_usd() >= float(_cfg()["budget_usd"]):
        raise BudgetExceeded(f"SIE spend reached budget_usd={_cfg()['budget_usd']}")
    fn = getattr(client(), method)
    start = time.monotonic()
    ok, result, error = True, None, None
    try:
        result = fn(model, *args, **kwargs)
        return result
    except Exception as exc:
        ok, error = False, f"{type(exc).__name__}: {str(exc)[:200]}"
        raise
    finally:
        entry = {"ts": round(time.time(), 3), "capability": capability, "model": model, "method": method, "ok": ok,
                 "seconds": round(time.monotonic() - start, 3), "credits": str(credits_of(result))}
        if error:
            entry["error"] = error
        path = log_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(path, "a") as fh:
            fh.write(json.dumps(entry) + "\n")
