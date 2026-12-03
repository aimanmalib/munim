"""Command line entry point. Subcommands grow with each build step."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import __version__


def _read(paths: list[str], offline_rules: bool) -> int:
    from . import ingest
    from .extract import extract

    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(f for f in p.iterdir() if f.suffix.lower() in ingest.FORMATS) if p.is_dir() else [p]
    for f in files:
        doc = ingest.read(f)
        out = {"source": doc.source, "format": doc.format, "language": doc.language, "synthetic": doc.synthetic,
               "text": doc.text if not doc.rows else None, "records": [r.to_dict() for r in extract(doc, use_sie=not offline_rules)]}
        print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="munim", description="Receivables clerk agent for small Indian distributors.")
    parser.add_argument("--version", action="version", version=f"munim {__version__}")
    sub = parser.add_subparsers(dest="cmd")
    rd = sub.add_parser("read", help="read inbound files (text, voice, image, UPI CSV, PDF) into typed records (JSON lines)")
    rd.add_argument("paths", nargs="+")
    rd.add_argument("--rules-only", action="store_true", help="skip SIE schema extraction (normaliser only)")
    a = parser.parse_args(argv)
    if a.cmd == "read":
        return _read(a.paths, a.rules_only)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
