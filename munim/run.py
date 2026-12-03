"""`munim run`: the whole loop on a set of inbound items, written as one case file per item plus a spend report.

A demo folder holds `cases.toml` (which inbound files, in what order, and what each one shows); any other folder or file
list is read as is. Every item goes read -> extract -> match -> decide -> guarded reply against ONE working copy of the
book (so two payments on the same bill in a batch see each other). Nothing is sent and nothing is posted: replies that
passed the guard are `ready`, money actions are `pending` until a person approves them on the desk.
"""

from __future__ import annotations

import json
import tomllib
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from . import case, config, reply, sie, writers
from .book import Book

MANIFEST = "cases.toml"
DESK_LANGS = ("en", "hi")  # the approval desk is bilingual; reasons are stored in both besides the sender's language


def items(paths: list[str]) -> list[tuple[Path, list[str]]]:
    """(file, shows) in run order. A folder with cases.toml = that list; otherwise every inbound file found."""
    from . import ingest

    out: list[tuple[Path, list[str]]] = []
    for p in map(Path, paths):
        if p.is_dir() and (p / MANIFEST).exists():
            with open(p / MANIFEST, "rb") as fh:
                out += [(config.ROOT / c["file"], list(c.get("shows", []))) for c in tomllib.load(fh)["case"]]
        elif p.is_dir():
            out += [(f, []) for f in sorted(p.iterdir()) if f.suffix.lower() in ingest.FORMATS]
        else:
            out.append((p, []))
    return out


def case_id(path: Path) -> str:
    """'data/inbound/in-031-image-hi.jpg' -> 'in-031'."""
    return "-".join(path.stem.split("-")[:2])


def one(path: Path, shows: list[str], book: Book, writer, arm: str | None = None, safety_fn=None) -> dict:
    """One case document (schemas/case.schema.json) with its guarded messages and the desk's bilingual reasons."""
    doc, recs, ms, ds = case.run(path, book, arm)
    out = case.build(doc, recs, ms, ds)
    out["id"] = case_id(path)
    out["shows"] = shows
    out["reasons_by_lang"] = {lang: case.build(doc, recs, ms, ds, lang=lang)["reasons"] for lang in DESK_LANGS}
    out["inbound_text"] = doc.text if not doc.rows else None
    out["messages"] = reply.messages(doc, recs, ds, book, writer, safety_fn)
    return out


def run(paths: list[str], writer_kind: str | None = None, arm: str | None = None, safety_fn=None, writer=None) -> list[dict]:
    book, w = Book.load(), writer or writers.make(writer_kind)
    return [one(f, shows, book, w, arm, safety_fn) for f, shows in items(paths)]


def write_cases(cases: list[dict], out_dir: Path) -> list[Path]:
    """docs/evidence/demo/case-<id>.json, one per item (stale case files from an earlier run are removed)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("case-*.json"):
        old.unlink()
    written = []
    for c in cases:
        p = out_dir / f"case-{c['id']}.json"
        p.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(p)
    return written


def cost(log: Path | None = None) -> dict:
    """SIE spend from the call log (state/, not tracked): total and per capability, against config sie.budget_usd."""
    log = log or sie.log_path()
    rate = Decimal(str(sie._cfg()["usd_per_credit"]))
    calls: dict[str, int] = defaultdict(int)
    credits: dict[str, Decimal] = defaultdict(Decimal)
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            cap = row.get("capability", "?")
            calls[cap] += 1
            credits[cap] += Decimal(str(row.get("credits") or 0))
    by = {cap: {"calls": calls[cap], "usd": float(round(credits[cap] * rate, 5))} for cap in sorted(calls)}
    total = float(round(sum(credits.values(), Decimal(0)) * rate, 5))
    budget = float(sie._cfg()["budget_usd"])
    return {"what": "Every SIE call this project has made (probe, recording, demo run), from the logged credits of each call.",
            "budget_usd": budget, "spent_usd": total, "within_budget": total <= budget,
            "calls": sum(calls.values()), "by_capability": by}


def summary_md(cases: list[dict], cost_doc: dict) -> str:
    """docs/evidence/demo/README.md: one row per case, generated (tests compare it with a fresh render)."""
    rows = ["| Case | Input | Language | Decision | Matches | Replies (guard) | Money actions pending |",
            "|---|---|---|---|---|---|---|"]
    for c in cases:
        ms = ", ".join(f"{m['candidate'] or '-'} {m['status']} {m['confidence']:.2f}" for m in c["matches"])
        guard = ", ".join(f"{m['language']} {m['guard']['verdict']}" for m in c["messages"]) or "-"
        aps = ", ".join(f"{a['action']} ₹{a['amount']:g}" for a in c["approvals"]) or "-"
        rows.append(f"| [{c['id']}](case-{c['id']}.json) | {c['input_format']} | {c['language']} | **{c['decision']}** | {ms} "
                    f"| {guard} | {aps} |")
    msgs = [m for c in cases for m in c["messages"]]
    return "\n".join([
        "# Demo run (synthetic data)", "",
        "Generated by `munim run data/demo/ --writer claude --out docs/evidence/demo --site site` (SIE Serverless + Claude).",
        "Every inbound file is synthetic; see `data/inbound/README.md`. Re-render the desk offline with "
        "`munim desk docs/evidence/demo`.", "",
        *rows, "",
        f"Replies: {len(msgs)}, guard pass {sum(m['guard']['verdict'] == 'pass' for m in msgs)}, "
        f"rewritten after a block {sum(m.get('attempts', 1) > 1 for m in msgs)}, held {sum(m['status'] == 'held' for m in msgs)}. "
        f"Money actions pending approval: {sum(len(c['approvals']) for c in cases)}.", "",
        f"SIE spend for the whole project so far (`cost.json`): ${cost_doc['spent_usd']:.4f} of the ${cost_doc['budget_usd']:.2f} "
        f"budget over {cost_doc['calls']} calls.", ""])
