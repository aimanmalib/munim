"""Command line entry point. Subcommands grow with each build step."""

from __future__ import annotations

import argparse

from . import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="munim", description="Receivables clerk agent for small Indian distributors.")
    parser.add_argument("--version", action="version", version=f"munim {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
