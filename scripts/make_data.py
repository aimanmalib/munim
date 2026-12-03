"""Generate the synthetic ledger, inbound corpus, ground truth and FROZEN eval manifest (fixed seed, deterministic).

    uv run python scripts/make_data.py          # rebuild; reuse committed voice notes
    uv run python scripts/make_data.py --tts    # also synthesise new/changed voice notes with edge-tts (network)
    uv run python scripts/make_data.py --out /tmp/x   # write somewhere else (determinism checks)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from munim import config  # noqa: E402
from munim.synth import build  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=config.ROOT, help="root folder to write data/ under (default: repo)")
    ap.add_argument("--tts", action="store_true", help="allow edge-tts to synthesise missing or changed voice notes")
    a = ap.parse_args()
    out = a.out.resolve()
    build.seed_voice(out)
    print(build.generate(out, allow_tts=a.tts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
