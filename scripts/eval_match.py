"""Score customer matching against data/eval/truth.jsonl -> docs/evidence/match.{json,md}.

Arms: `sie` (lexical + bge-m3 recall + Qwen3 rerank), `baseline` (rapidfuzz on cross-script name keys only) and
`sie_only` (SIE reranker without the lexical score).
Conditions: `full` (records as extracted: UPI handle, phone, invoice number all usable) and `names_only` (identifiers hidden,
so only the written name decides -- the case where a WhatsApp message says "Gupta ji" and nothing else).
Metrics per split: top1 = truth-matched claims resolved to the right customer with status matched; wrong = any claim matched
to a customer that is not the truth; abstain = truth ambiguous/no_match claims given exactly that status.
`--tune` grid-searches thresholds per arm on the DEV split only and prints them (copy into config/munim.toml [match.thresholds]).
Offline (MUNIM_OFFLINE=1) every SIE answer is replayed; online, missing answers are recorded once.
"""

from __future__ import annotations

import argparse
import dataclasses
import itertools
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from munim import config, ingest, match  # noqa: E402
from munim.extract import extract  # noqa: E402

CONDITIONS = ("full", "names_only")
GRID = {"matched_min": [x / 100 for x in range(50, 100, 5)], "margin_min": [x / 100 for x in range(2, 32, 2)],
        "ambiguous_min": [x / 100 for x in range(30, 95, 5)]}


def hide_ids(rec):
    return dataclasses.replace(rec, vpa=None, phone=None, invoice_refs=[])


def claims() -> list[tuple[dict, dict, object]]:
    """(item truth, claim truth, record) for every claim, records aligned by position as extract emits them."""
    out = []
    for line in (config.ROOT / "data/eval/truth.jsonl").read_text().splitlines():
        t = json.loads(line)
        recs = extract(ingest.read(t["file"]))
        out += [(t, c, recs[i] if i < len(recs) else None) for i, c in enumerate(t["claims"])]
    return out


def ranked(rows, arm: str, condition: str) -> list[list]:
    return [match.candidates(hide_ids(r) if condition == "names_only" else r, arm) if r else [] for _, _, r in rows]


def verdict(claim: dict, status: str, cands) -> str:
    """right | wrong | abstain_ok | abstain_bad | missed (truth matched but we abstained)."""
    top = cands[0].customer if cands else None
    if claim["match_status"] == "matched":
        if status != "matched":
            return "missed"
        return "right" if top == claim["customer"] else "wrong"
    if status == "matched":
        return "wrong"
    return "abstain_ok" if status == claim["match_status"] else "abstain_bad"


def score(rows, ranks, th: dict) -> dict:
    out: dict = {}
    for (t, c, _), cands in zip(rows, ranks, strict=True):
        s = out.setdefault(t["split"], {"matched_claims": 0, "top1": 0, "abstain_claims": 0, "abstain": 0, "wrong": 0,
                                        "missed": 0, "misses": []})
        v = verdict(c, match.status_of(cands, th), cands)
        if c["match_status"] == "matched":
            s["matched_claims"] += 1
            s["top1"] += v == "right"
        else:
            s["abstain_claims"] += 1
            s["abstain"] += v == "abstain_ok"
        s["wrong"] += v == "wrong"
        s["missed"] += v == "missed"
        if v not in ("right", "abstain_ok"):
            s["misses"].append(f"{t['id']} {c['kind']} -> {v}")
    return out


def objective(res: dict) -> tuple:
    d = res["dev"]
    # Correct answers first; among ties prefer fewer wrong matches (a wrong match moves money to the wrong shop).
    return (d["top1"] + d["abstain"], -d["wrong"])


def tune(rows, ranks_by_cond: dict) -> dict:
    """Thresholds on DEV only, pooled over both conditions. Many triples tie on a small dev split, so pick the optimal triple
    nearest the per-parameter median of all optimal triples (the middle of the plateau, not its cautious or eager edge)."""
    scored = []
    for mm, mg, am in itertools.product(GRID["matched_min"], GRID["margin_min"], GRID["ambiguous_min"]):
        if am > mm:
            continue
        th = {"matched_min": mm, "margin_min": mg, "ambiguous_min": am}
        dev = [score(rows, ranks_by_cond[c], th) for c in CONDITIONS]
        scored.append((tuple(sum(x) for x in zip(*(objective(d) for d in dev), strict=True)), th))
    best = max(k for k, _ in scored)
    optimal = [th for k, th in scored if k == best]
    mid = {p: statistics.median(th[p] for th in optimal) for p in GRID}
    choice = min(optimal, key=lambda th: (sum(abs(th[p] - mid[p]) for p in GRID), -th["matched_min"]))
    return {**choice, "dev_correct": best[0], "dev_wrong": -best[1], "optimal_triples": len(optimal)}


def table(results: dict) -> str:
    lines = ["| Condition | Split | Arm | Top-1 (matched) | Abstain correct (ask / no match) | Wrong customer |",
             "|---|---|---|---|---|---|"]
    for cond in CONDITIONS:
        for split in ("dev", "eval"):
            for arm in match.ARMS:
                s = results[arm][cond][split]
                lines.append(f"| {cond} | {split} | {arm} | {s['top1']}/{s['matched_claims']} | "
                             f"{s['abstain']}/{s['abstain_claims']} | {s['wrong']} |")
    return "\n".join(lines)


def headline(results: dict) -> dict:
    """Per arm, the frozen eval split as rates: top1 and abstain under `full`, plus the same under `names_only`."""
    def rates(s: dict) -> dict:
        return {"top1": round(s["top1"] / s["matched_claims"], 4), "abstain": round(s["abstain"] / s["abstain_claims"], 4),
                "wrong": s["wrong"], "counts": {"top1": [s["top1"], s["matched_claims"]],
                                                "abstain": [s["abstain"], s["abstain_claims"]]}}
    return {arm: {"split": "eval", **rates(results[arm]["full"]["eval"]),
                  "names_only": rates(results[arm]["names_only"]["eval"])} for arm in match.ARMS}


def reading(results: dict) -> list[str]:
    """Plain-language notes; every number is taken from `results`."""
    wrong = sum(s["wrong"] for arm in results.values() for cond in arm.values() for s in cond.values())
    ev = {arm: results[arm]["names_only"]["eval"] for arm in match.ARMS}
    misses = sorted({m for arm in match.ARMS for cond in CONDITIONS for m in results[arm][cond]["eval"]["misses"]})
    return ["Reading the table honestly:", "",
            f"- Wrong-customer matches across every arm, condition and split: {wrong}. When unsure, Munim asks.",
            "- Exact identifiers (UPI handle, phone, invoice number) settle most items, so `full` is easy for every arm.",
            f"- Names alone on the frozen eval: sie {ev['sie']['top1']}/{ev['sie']['matched_claims']}, baseline "
            f"{ev['baseline']['top1']}/{ev['baseline']['matched_claims']}, sie_only {ev['sie_only']['top1']}/"
            f"{ev['sie_only']['matched_claims']}. The baseline is not naive: it folds Devanagari and Latin into one phonetic "
            "key and expands bank-row initials, which is most of the work on this corpus.",
            "- `sie_only` shows what the reranker does by itself: it ranks well but is unsure on surnames cut to one letter "
            "(\"SACHIN M\"); combined with the lexical score it is as good as the baseline, not better, on this synthetic set.",
            "- Ambiguous and no-match both make Munim ask the sender; the label differs, the action does not.",
            "- Design iterations (reranker query, profile text, initial anchor) were made after looking at misses on both "
            "splits; thresholds were then tuned on dev only. The eval split is synthetic and small: read it as a sanity "
            "check, not a benchmark.", "", "Eval misses (any arm):", "", *[f"- {m}" for m in misses], ""]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="docs/evidence/match")
    ap.add_argument("--tune", action="store_true", help="print DEV-tuned thresholds per arm and exit")
    a = ap.parse_args()
    rows = claims()
    ranks = {arm: {c: ranked(rows, arm, c) for c in CONDITIONS} for arm in match.ARMS}
    if a.tune:
        print(json.dumps({arm: tune(rows, ranks[arm]) for arm in match.ARMS}, indent=1))
        return 0
    cfg = config.load()["match"]
    results = {arm: {c: score(rows, ranks[arm][c], cfg["thresholds"][arm]) for c in CONDITIONS} for arm in match.ARMS}
    doc = {"note": "Customer matching on the synthetic corpus; SIE answers replayed from tests/fixtures/sie (recorded live). "
                   "Thresholds tuned on the dev split only; eval is the frozen split (data/eval/FROZEN.json).",
           "models": {k: config.load()["sie"]["models"][k] for k in ("encode", "score")},
           "thresholds": cfg["thresholds"], "weights": cfg["weights"], "arms": headline(results), "results": results}
    out = config.ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# Customer matching (synthetic corpus)", "", "Generated by `scripts/eval_match.py`; counts are correct/total.",
          "`full` = records as read (UPI handle, phone, invoice number usable); `names_only` = those hidden, the written "
          "name alone decides.", "", table(results), "",
          f"Models: encode `{doc['models']['encode']}`, rerank `{doc['models']['score']}`. Thresholds per arm "
          "(tuned on dev only): " + json.dumps(cfg["thresholds"]) + ".", "", *reading(results)]
    out.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    print(table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
