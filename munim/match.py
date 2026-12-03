"""Who paid? Resolve a record to one ledger customer with a confidence, or say it is ambiguous / unknown.

Evidence per customer:
  * identifiers: UPI handle on file, phone on file, invoice number that belongs to the customer (config match.id_scores);
  * names: every payer hint against every way the book writes the customer (both scripts), averaged over hints;
  * SIE arm only: bge-m3 vectors widen the candidate list across scripts, Qwen3 reranker reads the shortlist.
Confidence = strongest evidence. Status comes from thresholds tuned on the DEV split (scripts/eval_match.py --tune).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import config, i18n, ledger, names, semantic
from .records import Record

ARMS = ("sie", "baseline", "sie_only")  # weights per arm in config [match.weights]


def _cfg() -> dict:
    return config.load()["match"]


@dataclass
class Candidate:
    customer: str
    name: str
    confidence: float
    evidence: dict = field(default_factory=dict)


@dataclass
class Match:
    status: str  # matched | ambiguous | no_match
    customer: str | None
    confidence: float
    candidates: list[Candidate]
    reasons: list[dict]  # {"code": ..., params}; locales/<lang>.json "match" renders them
    arm: str

    def to_dict(self) -> dict:
        return asdict(self)


def identifiers(rec: Record) -> dict[str, tuple[float, dict]]:
    """Customer -> (score, reason) from exact identifiers in the record."""
    ids, out = _cfg()["id_scores"], {}
    phone = ledger.digits(rec.phone)
    vpa = (rec.vpa or "").lower()
    for c in ledger.customers():
        if vpa and vpa in (v.lower() for v in c.get("vpas", [])):
            out[c["id"]] = (ids["vpa"], {"code": "vpa", "vpa": rec.vpa})
        elif phone and phone == ledger.digits(c.get("phone")):
            out[c["id"]] = (ids["phone"], {"code": "phone", "phone": rec.phone})
    owners = ledger.invoice_owner()
    for ref in rec.invoice_refs:
        cid = owners.get(ref)
        if cid and out.get(cid, (0,))[0] < ids["invoice_ref"]:
            out[cid] = (ids["invoice_ref"], {"code": "invoice_ref", "invoice": ref})
    return out


def lexical(hints: list[str]) -> dict[str, tuple[float, str, str]]:
    """Customer -> (mean over hints of best surface similarity, best hint, best surface)."""
    out = {}
    for c in ledger.customers():
        per_hint = []
        for h in hints:
            same = bool(names.DEVANAGARI.search(h))  # on equal scores show the ledger spelling in the hint's own script
            sims = [(names.similarity(h, s), same == bool(names.DEVANAGARI.search(s)), h, s) for s in ledger.surfaces(c)]
            per_hint.append(max(sims))
        if per_hint:
            best = max(per_hint)
            out[c["id"]] = (round(sum(p[0] for p in per_hint) / len(per_hint), 4), best[2], best[3])
    return out


def _semantic(rec: Record, lex: dict, label: str) -> dict[str, dict]:
    """Shortlist (top lexical + top cosine) read by the reranker, one query per hint.

    Reranker scores are well ordered but not calibrated (a truncated "SACHIN M" tops the list at 0.25), so each hint's scores
    are divided by the best score in the shortlist -- never by less than `rel_floor`, so a shortlist that is uniformly
    unlikely (an unknown sender) stays unlikely. Customer -> {"cosine", "rerank" (raw, best hint), "rerank_rel"}."""
    cfg = _cfg()["sie"]
    custs = ledger.customers()
    cvecs = semantic.encode([ledger.profile_names(c) for c in custs], label="ledger names")
    hvecs = semantic.encode(rec.payer_hints, label=f"hints {label}")
    cos = {c["id"]: max(semantic.cosine(h, v) for h in hvecs) for c, v in zip(custs, cvecs, strict=True)}
    by_lex = sorted(lex, key=lambda k: -lex[k][0])[: cfg["top_k_lexical"]]
    by_cos = sorted(cos, key=lambda k: -cos[k])[: cfg["top_k_cosine"]]
    shortlist = list(dict.fromkeys(by_lex + by_cos))
    docs = {cid: ledger.profile(ledger.customer(cid)) for cid in shortlist}
    template = cfg["query_rows"] if rec.source_format in ("upi_csv", "pdf") else cfg["query"]
    raw = {cid: 0.0 for cid in shortlist}
    rel = {cid: 0.0 for cid in shortlist}
    for h in rec.payer_hints:
        rr = semantic.rerank(template.format(name=h), docs, label=f"rerank {label}")
        top = max(max(rr.values(), default=0.0), float(cfg["rel_floor"]))
        for cid in shortlist:
            raw[cid] = max(raw[cid], rr.get(cid, 0.0))
            rel[cid] += rr.get(cid, 0.0) / top / len(rec.payer_hints)
    return {cid: {"cosine": round(cos[cid], 4), "rerank": raw[cid], "rerank_rel": round(rel[cid], 4)} for cid in shortlist}


def candidates(rec: Record, arm: str | None = None) -> list[Candidate]:
    """Every customer with any evidence, strongest first."""
    arm = arm or _cfg()["arm"]
    lex = lexical(rec.payer_hints) if rec.payer_hints else {}
    w = _cfg()["weights"][arm]
    semantic_arm = w["rerank"] > 0 or w["cosine"] > 0
    sem = _semantic(rec, lex, rec.source) if semantic_arm and rec.payer_hints else {}
    ids = identifiers(rec)
    out = []
    for c in ledger.customers():
        cid, ev = c["id"], {}
        name_score = 0.0
        if cid in lex:
            ev["name"] = {"score": lex[cid][0], "hint": lex[cid][1], "ledger": lex[cid][2]}
            name_score = lex[cid][0]
        if semantic_arm and rec.payer_hints:
            s = sem.get(cid, {"cosine": 0.0, "rerank": 0.0, "rerank_rel": 0.0})
            ev.update(s)
            name_score = w["lexical"] * name_score + w["rerank"] * s["rerank_rel"] + w["cosine"] * s["cosine"]
        id_score = ids[cid][0] if cid in ids else 0.0
        if cid in ids:
            ev["id"] = ids[cid][1]
        elif ids:  # an exact identifier elsewhere outweighs a fuzzy name here
            name_score *= _cfg()["unidentified_factor"]
        conf = round(min(1.0, max(id_score, name_score)), 4)
        if conf > 0:
            out.append(Candidate(cid, c["name"], conf, ev))
    return sorted(out, key=lambda k: (-k.confidence, k.customer))


def status_of(cands: list[Candidate], th: dict) -> str:
    if not cands or cands[0].confidence < th["ambiguous_min"]:
        return "no_match"
    second = cands[1].confidence if len(cands) > 1 else 0.0
    if cands[0].confidence >= th["matched_min"] and cands[0].confidence - second >= th["margin_min"]:
        return "matched"
    return "ambiguous"


def _reasons(status: str, cands: list[Candidate], th: dict) -> list[dict]:
    if status == "no_match":
        return [{"code": "no_match", "best": cands[0].name if cands else None,
                 "confidence": cands[0].confidence if cands else 0.0}]
    top = cands[0]
    if status == "ambiguous":
        close = [c.name for c in cands if top.confidence - c.confidence < th["margin_min"]]
        return [{"code": "ambiguous", "names": close or [top.name], "confidence": top.confidence}]
    out = [top.evidence["id"]] if "id" in top.evidence else []
    if "name" in top.evidence and top.evidence["name"]["score"] >= th["ambiguous_min"]:
        out.append({"code": "name", **top.evidence["name"]})
    if top.evidence.get("rerank_rel", 0.0) >= th["ambiguous_min"]:
        out.append({"code": "rerank", "score": top.evidence["rerank_rel"]})
    return out + [{"code": "matched", "name": top.name, "confidence": top.confidence}]


def explain(m: Match, lang: str = "en") -> list[str]:
    """The match reasons as sentences in the given locale."""
    return [i18n.text("match", r["code"], lang, **{k: v for k, v in r.items() if k != "code"}) for r in m.reasons]


def match(rec: Record, arm: str | None = None, keep: int | None = None) -> Match:
    arm = arm or _cfg()["arm"]
    th = _cfg()["thresholds"][arm]
    cands = candidates(rec, arm)
    status = status_of(cands, th)
    keep = keep or _cfg()["keep_candidates"]
    return Match(status, cands[0].customer if status == "matched" else None, cands[0].confidence if cands else 0.0,
                 cands[:keep], _reasons(status, cands, th), arm)
