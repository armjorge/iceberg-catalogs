"""Command-line entry point."""

from __future__ import annotations

import argparse
import sys

from catalog.init.run import run_init


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="catalog")
    sub = parser.add_subparsers(dest="command")
    init = sub.add_parser("init", help="Create or reconnect GitHub sign-in objects")
    init.add_argument("--bucket-name")
    init.add_argument("--private-owner")
    init.add_argument("--private-repo")
    init.add_argument("--private-owner-id")
    init.add_argument("--private-repo-id")
    init.add_argument("--yes", action="store_true")
    init.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "init":
        parser.print_help()
        return 1
    return run_init(args)


if __name__ == "__main__":
    raise SystemExit(main())
