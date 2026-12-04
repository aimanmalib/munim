"""Score extraction against data/eval/truth.jsonl (offline: replays recorded SIE answers) -> docs/evidence/extract.{json,md}.

Fields per claim: type, amount (where the sender states one), first invoice ref (or none when the sender gave none), date.
Item level: language. Two arms: `sie` (GLiNER2 spans + normaliser) and `rules` (normaliser only), on dev and frozen eval.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from munim import config, ingest  # noqa: E402
from munim.extract import extract  # noqa: E402

STATED_AMOUNT = {"credit_request": {"order_hold"}}  # credit requests only state an amount when they order goods


def claim_checks(claim: dict, rec: dict | None) -> dict[str, bool | None]:
    if rec is None:
        return {"type": False, "amount": False, "invoice_ref": False, "date": False}
    amount_stated = claim["type"] != "credit_request" or claim["kind"] in STATED_AMOUNT["credit_request"]
    want_ref = claim["invoices"][0] if claim.get("ref_style") not in (None, "none") and claim.get("invoices") else None
    got_ref = rec["invoice_refs"][0] if rec["invoice_refs"] else None
    return {"type": rec["type"] == claim["type"],
            "amount": (rec["amount"] is not None and abs(rec["amount"] - claim["amount"]) < 0.5) if amount_stated else None,
            "invoice_ref": got_ref == want_ref,
            "date": rec["date"] == claim["date"] if claim.get("date") else None}


def score(use_sie: bool) -> dict:
    out: dict = {}
    for line in (config.ROOT / "data/eval/truth.jsonl").read_text().splitlines():
        t = json.loads(line)
        doc = ingest.read(t["file"])
        recs = [r.to_dict() for r in extract(doc, use_sie=use_sie)]
        split = out.setdefault(t["split"], {"items": 0, "claims": 0, "language": 0, "fields": {}, "misses": [], "by_format": {}})
        split["items"] += 1
        split["language"] += doc.language == t["language"]
        fmt = split["by_format"].setdefault(t["format"], {"items": 0, "claims": [0, 0]})
        fmt["items"] += 1
        for i, claim in enumerate(t["claims"]):
            split["claims"] += 1
            clean = True
            for name, ok in claim_checks(claim, recs[i] if i < len(recs) else None).items():
                if ok is None:
                    continue
                f = split["fields"].setdefault(name, [0, 0])
                f[0] += bool(ok)
                f[1] += 1
                if not ok:
                    clean = False
                    split["misses"].append(f"{t['id']}#{i} {name}")
            fmt["claims"][0] += clean
            fmt["claims"][1] += 1
    for split in out.values():
        split["language"] = [split["language"], split["items"]]
    return out


def table(results: dict) -> str:
    lines = ["| Split | Arm | Type | Amount | Invoice ref | Date | Language |", "|---|---|---|---|---|---|---|"]
    for split in ("dev", "eval"):
        for arm, res in results.items():
            s = res[split]
            cell = [f"{s['fields'][k][0]}/{s['fields'][k][1]}" for k in ("type", "amount", "invoice_ref", "date")]
            lines.append(f"| {split} | {arm} | " + " | ".join(cell) + f" | {s['language'][0]}/{s['language'][1]} |")
    return "\n".join(lines)


FORMATS = ("text", "voice", "image", "upi_csv", "pdf")


def format_table(res: dict) -> str:
    """Frozen eval split, sie arm: a claim counts only when every checked field (type, amount, bill, date) is right."""
    lines = ["| Input format | Items | Claims read with every field right |", "|---|---|---|"]
    for name in FORMATS:
        f = res["eval"]["by_format"].get(name)
        if f:
            lines.append(f"| {name} | {f['items']} | {f['claims'][0]}/{f['claims'][1]} |")
    return "\n".join(lines)


MESSAGE_FORMATS = ("text", "voice", "image")  # UPI and statement rows carry the payer as a column, not as text to read


def payer_sources() -> dict:
    """Where the payer name Munim used came from, for every claim read from a message (frozen eval split + demo cases)."""
    counts = {"claims": 0, "sie": 0, "rule+sie": 0, "rule": 0, "none": 0}
    files = [json.loads(ln)["file"] for ln in (config.ROOT / "data/eval/truth.jsonl").read_text().splitlines()
             if json.loads(ln)["split"] == "eval"]
    files += [json.loads(p.read_text(encoding="utf-8"))["source"] for p in sorted((config.ROOT / "docs/evidence/demo").glob("case-*.json"))]
    for f in files:
        doc = ingest.read(f)
        if doc.format not in MESSAGE_FORMATS:
            continue
        for rec in extract(doc, use_sie=True):
            counts["claims"] += 1
            counts[rec.provenance.get("payer") or "none"] += 1
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="docs/evidence/extract")
    a = ap.parse_args()
    results = {"sie": score(True), "rules": score(False)}
    ps = payer_sources()
    doc = {"note": "Extraction accuracy on the synthetic corpus; SIE answers replayed from tests/fixtures/sie (recorded live).",
           "models": {k: config.load()["sie"]["models"][k] for k in ("transcribe", "ocr", "document", "extract")}, "results": results,
           "payer_sources": ps}
    out = config.ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = ["# Extraction accuracy (synthetic corpus)", "", "Generated by `scripts/eval_extract.py`; counts are correct/total.", "",
          table(results), "",
          "By input format (frozen eval split, `sie` arm; a claim counts only when type, amount, bill and date are all right):", "",
          format_table(results["sie"]), "",
          "Where the payer name came from (claims read from text, voice and slip messages; frozen eval split plus the demo",
          "cases; the name used is the first hint, and `rule+sie` means GLiNER2 proposed the same name the rules found):", "",
          f"- payer name taken from the SIE span: {ps['sie']} of {ps['claims']} claims",
          f"- found by the rules and also proposed by SIE: {ps['rule+sie']} of {ps['claims']} claims",
          f"- found by the rules only: {ps['rule']} of {ps['claims']} claims; no name at all: {ps['none']} of {ps['claims']} claims", "",
          "Reading the table honestly:", "",
          "- The normaliser's word lists (config/lexicon.toml) were written while looking at the generator's phrasing and the",
          "  dev split, so these numbers are an upper bound; real WhatsApp traffic will be messier.",
          "- The `sie` and `rules` arms agree on every field: money, invoice numbers and dates come from the normaliser either way.",
          "  SIE's contribution here is upstream (Whisper transcripts, LightOnOCR slip text, docling statement tables).",
          "  GLiNER2's payer span is one more name hint; when the rules find no name it is the one used (counted above).",
          "  GLiNER2 returned a server error for some voice transcripts (recorded in the fixtures), which the rules absorb.",
          "- Remaining misses are transcription artefacts: a Marathi invoice number spoken in words, two numbers run together,",
          "  and voice notes that carry no date (Munim falls back to the book's today).", ""]
    out.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    print(table(results))
    print(f"payer name taken from the SIE span: {ps['sie']} of {ps['claims']} claims")
    for split in ("dev", "eval"):
        print(split, "misses (sie):", ", ".join(results["sie"][split]["misses"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
