#!/usr/bin/env bash
# Fast mechanical checks run before every commit and by CI: shell syntax, lint, byte-compile.
set -euo pipefail
cd "$(dirname "$0")/.."
UV=${UV:-uv}
command -v "$UV" >/dev/null 2>&1 || UV="$HOME/.local/bin/uv"
for f in scripts/*.sh; do bash -n "$f"; done
"$UV" run --frozen ruff check munim scripts tests
"$UV" run --frozen python -m compileall -q munim scripts tests
echo "gerbang-ujian OK"
