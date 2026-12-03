"""Record/replay layer over munim.sie: every SIE answer Munim depends on is stored as a JSON fixture.

Live mode calls SIE once per (capability, model, input) and writes the trimmed answer to `sie.fixtures_dir`; later runs and
all offline tests (MUNIM_OFFLINE=1) replay it. A missing fixture offline is an error, never a silent fallback.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import config, sie

DROP = {"request", "gateway_timing", "multivector", "sparse", "document"}  # "document": docling tree; text + markdown kept


class MissingFixture(sie.OfflineError):
    """Offline run needs an SIE answer that was never recorded."""


def fixtures_dir() -> Path:
    return config.ROOT / config.load()["sie"]["fixtures_dir"]


def key(capability: str, model: str, material: bytes, extra: Any = None) -> str:
    h = hashlib.sha256()
    for part in (capability, model, json.dumps(extra, sort_keys=True, ensure_ascii=False)):
        h.update(part.encode() + b"\0")
    h.update(material)
    return h.hexdigest()[:20]


def trim(result: Any) -> Any:
    """Keep the answer, drop billing metadata and large vectors that tests do not need."""
    if isinstance(result, list):
        return [trim(r) for r in result]
    if isinstance(result, dict):
        return {k: trim(v) for k, v in result.items() if k not in DROP}
    if hasattr(result, "__dict__"):
        return trim(vars(result))
    return result


def path_for(capability: str, k: str) -> Path:
    return fixtures_dir() / capability / f"{k}.json"


def _live(thunk: Callable[[str], Any], model: str, tolerate: bool) -> Any:
    """Call SIE with retries (config sie.retries). A request that keeps failing is recorded as {"error": ...} when the caller
    can work without it (tolerate=True), so offline replays take the same degraded path the live run took."""
    retries = int(config.load()["sie"].get("retries", 3))
    for attempt in range(retries):
        try:
            return trim(thunk(model))
        except sie.BudgetExceeded:
            raise
        except Exception as exc:  # SDK raises ServerError / transport errors
            if attempt == retries - 1:
                if not tolerate:
                    raise
                return {"error": f"{type(exc).__name__}: {str(exc)[:160]}"}
            time.sleep(2 ** attempt)
    return None


def cached(capability: str, material: bytes, thunk: Callable[[str], Any], extra: Any = None, label: str = "",
           tolerate: bool = False) -> Any:
    """Return the recorded answer for this input, or call `thunk(model)` live and record it."""
    model = sie.models()[capability]
    k = key(capability, model, material, extra)
    path = path_for(capability, k)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["result"]
    if config.offline():
        raise MissingFixture(f"no recorded SIE answer for {capability} {label or k} (run scripts/record_sie.py online)")
    result = _live(thunk, model, tolerate)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"capability": capability, "model": model, "label": label, "synthetic_input": True, "result": result}
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result
