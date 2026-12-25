"""Command-line entry point."""

from __future__ import annotations

import argparse

from catalog.check.run import run_check
from catalog.deploy.run import run_deploy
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
    check = sub.add_parser("check", help="Read-only comparison of the step 1 inventory")
    check.add_argument("--settings")
    check.add_argument("--report")
    check.add_argument("--json", action="store_true")
    check.add_argument("--after-deploy", action="store_true", help="Confirm a deploy. Fails unless all is connected")
    deploy = sub.add_parser("deploy", help="Apply the listed step 1 change after a merged pull request")
    deploy.add_argument("--settings")
    deploy.add_argument("--report", help="The report `catalog check` just wrote. Deploy updates it")
    deploy.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init":
        return run_init(args)
    if args.command == "check":
        return run_check(args)
    if args.command == "deploy":
        return run_deploy(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
