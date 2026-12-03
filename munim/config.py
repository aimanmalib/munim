"""Loads config/munim.toml and config/rules.toml. Code reads values; it does not hold them."""

from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


@lru_cache(maxsize=4)
def load(name: str = "munim") -> dict:
    with open(CONFIG_DIR / f"{name}.toml", "rb") as fh:
        return tomllib.load(fh)


def offline() -> bool:
    """True when tests (or the gate) forbid network calls to SIE and Claude."""
    return os.environ.get("MUNIM_OFFLINE") == "1"


def state_dir() -> Path:
    path = ROOT / "state"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


@lru_cache(maxsize=8)
def load_json(relpath: str):
    """Read a JSON data file relative to the repo root (pools, templates)."""
    import json

    with open(ROOT / relpath, encoding="utf-8") as fh:
        return json.load(fh)
