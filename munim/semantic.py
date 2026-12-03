"""SIE signals for matching: multilingual dense vectors (bge-m3, encode) and a cross-encoder reranker (Qwen3, score).

Both go through sie_cache, so offline runs replay recorded answers. Vectors are stored as base64 float16 to keep fixtures
small; the precision loss (~1e-3) is far below the gaps the matcher's thresholds care about.
"""

from __future__ import annotations

import base64
import json
import math
import struct

from . import sie, sie_cache


def _pack(vec) -> str:
    vals = [float(v) for v in vec]
    return base64.b64encode(struct.pack(f"<{len(vals)}e", *vals)).decode()


def _unpack(b64: str) -> list[float]:
    raw = base64.b64decode(b64)
    return list(struct.unpack(f"<{len(raw) // 2}e", raw))


def encode(texts: list[str], label: str = "") -> list[list[float]]:
    """Dense vectors, one per text (recorded as one fixture per batch)."""

    def live(model: str):
        from sie_sdk.types import Item

        res = sie.call("encode", "encode", [Item(text=t) for t in texts], model=model)
        return [{"dense16": _pack(r["dense"])} for r in res]

    result = sie_cache.cached("encode", json.dumps(texts, ensure_ascii=False).encode(), live, label=label)
    return [_unpack(r["dense16"]) for r in result]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def rerank(query: str, docs: dict[str, str], label: str = "") -> dict[str, float]:
    """Relevance 0..1 of each doc (keyed by id) to the query."""
    if not docs:
        return {}
    ids = list(docs)

    def live(model: str):
        from sie_sdk.types import Item

        res = sie.call("score", "score", Item(text=query), [Item(text=docs[i], id=i) for i in ids], model=model)
        return {"scores": [{"item_id": s["item_id"], "score": float(s["score"])} for s in res["scores"]]}

    material = json.dumps([query, [[i, docs[i]] for i in ids]], ensure_ascii=False).encode()
    result = sie_cache.cached("score", material, live, label=label)
    return {s["item_id"]: round(float(s["score"]), 4) for s in result["scores"]}
