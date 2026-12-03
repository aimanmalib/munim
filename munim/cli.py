"""Command line entry point. Subcommands grow with each build step."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__


def _files(paths: list[str]) -> list[Path]:
    from . import ingest

    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(f for f in p.iterdir() if f.suffix.lower() in ingest.FORMATS) if p.is_dir() else [p]
    return files


def _read(paths: list[str], offline_rules: bool, arm: str | None = None, lang: str | None = None) -> int:
    """JSON line per inbound file: typed records, plus the ledger match of each record when `arm` is given."""
    from . import ingest, match
    from .extract import extract

    for f in _files(paths):
        doc = ingest.read(f)
        recs = extract(doc, use_sie=not offline_rules)
        out = {"source": doc.source, "format": doc.format, "language": doc.language, "synthetic": doc.synthetic,
               "text": doc.text if not doc.rows else None, "records": [r.to_dict() for r in recs]}
        if arm:
            ms = [match.match(r, arm) for r in recs]
            out["matches"] = [{**m.to_dict(), "explain": match.explain(m, lang or doc.language)} for m in ms]
        print(json.dumps(out, ensure_ascii=False))
    return 0


def _decide(paths: list[str], arm: str | None, lang: str | None, queue: str | None) -> int:
    """JSON line per inbound file: the case document (records, matches, decision, reasons, pending approvals)."""
    from . import approvals, case
    from .book import Book

    book = Book.load()
    for f in _files(paths):
        doc, recs, ms, ds = case.run(f, book, arm)
        out = case.build(doc, recs, ms, ds, lang=lang)
        if queue:
            approvals.enqueue(Path(queue), out["approvals"])
        print(json.dumps(out, ensure_ascii=False))
    return 0


def _reply(paths: list[str], arm: str | None, writer: str | None, queue: str | None, outbox: str | None) -> int:
    """JSON line per inbound file: the case document with its guarded reply. Ready replies go to --outbox; held ones stay."""
    from . import approvals, case, reply, writers
    from .book import Book

    book, w = Book.load(), writers.make(writer)
    for f in _files(paths):
        doc, recs, ms, ds = case.run(f, book, arm)
        out = case.build(doc, recs, ms, ds)
        out["messages"] = reply.messages(doc, recs, ds, book, w)
        if queue:
            approvals.enqueue(Path(queue), out["approvals"])
        for msg in out["messages"] if outbox else []:
            if msg["status"] == "ready":
                reply.send(msg, Path(outbox))
        print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="munim", description="Receivables clerk agent for small Indian distributors.")
    parser.add_argument("--version", action="version", version=f"munim {__version__}")
    sub = parser.add_subparsers(dest="cmd")
    rd = sub.add_parser("read", help="read inbound files (text, voice, image, UPI CSV, PDF) into typed records (JSON lines)")
    rd.add_argument("paths", nargs="+")
    rd.add_argument("--rules-only", action="store_true", help="skip SIE schema extraction (normaliser only)")
    mt = sub.add_parser("match", help="read inbound files and resolve each record to a ledger customer (JSON lines)")
    mt.add_argument("paths", nargs="+")
    mt.add_argument("--arm", default=None, help="sie | baseline | sie_only (default: config match.arm)")
    mt.add_argument("--lang", default=None, help="language of the explanations (default: the message's own)")
    dc = sub.add_parser("decide", help="read, match and decide each inbound file (accept/partial/hold/ask + reasons)")
    dc.add_argument("paths", nargs="+")
    dc.add_argument("--arm", default=None, help="matching arm (default: config match.arm)")
    dc.add_argument("--lang", default=None, help="language of the reasons (default: the message's own)")
    dc.add_argument("--queue", default=None, help="append pending money actions to this JSON-lines approval queue")
    rp = sub.add_parser("reply", help="decide each inbound file and draft a guarded reply in the sender's language")
    rp.add_argument("paths", nargs="+")
    rp.add_argument("--arm", default=None, help="matching arm (default: config match.arm)")
    rp.add_argument("--writer", default=None, help="claude | template (default: config reply.writer; offline: template)")
    rp.add_argument("--queue", default=None, help="append pending money actions to this JSON-lines approval queue")
    rp.add_argument("--outbox", default=None, help="append replies that passed the guard to this JSON-lines outbox")
    a = parser.parse_args(argv)
    if a.cmd == "read":
        return _read(a.paths, a.rules_only)
    if a.cmd == "match":
        from . import config

        return _read(a.paths, False, a.arm or config.load()["match"]["arm"], a.lang)
    if a.cmd == "decide":
        return _decide(a.paths, a.arm, a.lang, a.queue)
    if a.cmd == "reply":
        return _reply(a.paths, a.arm, a.writer, a.queue, a.outbox)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
