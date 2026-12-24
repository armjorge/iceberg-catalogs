from __future__ import annotations

import json
import os
from pathlib import Path

from catalog.cli import main
from catalog.init.names import unique_ending


INIT_ARGS = [
    "init",
    "--private-owner",
    "example",
    "--private-repo",
    "live",
    "--private-owner-id",
    "11",
    "--private-repo-id",
    "22",
    "--json",
]


def run_init(aws: dict, extra: list[str] | None = None, *, yes: bool = False) -> tuple[int, dict]:
    os.environ["CATALOG_TF_WORKDIR"] = str(Path(aws["tmp"]) / "tf")
    args = list(INIT_ARGS)
    if yes:
        args.append("--yes")
    if extra:
        args.extend(extra)
    import io
    import contextlib

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    # With --json, stdout holds the JSON result and nothing else.
    return code, json.loads(buf.getvalue())


def account_id(boto_clients) -> str:
    return boto_clients["sts"].get_caller_identity()["Account"]


def names_for(boto_clients) -> tuple[str, str, str]:
    acct = account_id(boto_clients)
    ending = unique_ending(acct)
    return acct, f"iceberg-catalogs-{ending}", f"iceberg-catalogs-state-{ending}"
