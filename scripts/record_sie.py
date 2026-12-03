"""Record SIE answers for the inbound corpus (transcription, OCR, PDF parsing, schema extraction) as test fixtures.

Online only (needs state/sie.env): `uv run python scripts/record_sie.py [--extract]`. Already recorded inputs are not re-sent,
so a re-run costs nothing unless an input file or a model in config/munim.toml changed. Spend is logged and capped (munim.sie).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from munim import config, ingest, sie  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="?", default="data/inbound")
    ap.add_argument("--extract", action="store_true", help="also record SIE schema extraction for every message-like item")
    a = ap.parse_args()
    if config.offline():
        print("MUNIM_OFFLINE=1 is set; recording needs SIE", file=sys.stderr)
        return 2
    before = sie.spent_usd()
    files = sorted(p for p in (config.ROOT / a.folder).iterdir() if p.suffix.lower() in ingest.FORMATS)
    for path in files:
        doc = ingest.read(path)
        if a.extract:
            from munim import extract

            extract.extract(doc)
        print(f"{path.name:32s} {doc.language:9s} {doc.text[:70]!r}")
    print(f"SIE spend this run: USD {sie.spent_usd() - before:.4f} (project total {sie.spent_usd():.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
