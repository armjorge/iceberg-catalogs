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


def write_check_settings(path: Path, bucket_name: str, account: str, changes: dict | None = None) -> Path:
    values = {
        "bucket_name": bucket_name,
        "alert_email": "alerts@example.com",
        "monthly_limit_usd": "10",
        "release": "v0.1.0",
        "architecture": "x86_64",
        "aws_account_id": account,
        "region": "us-east-1",
        **(changes or {}),
    }
    path.write_text("".join(f"{key}: {value}\n" for key, value in values.items()), encoding="utf-8")
    return path


def run_check(
    aws: dict,
    tmp_path: Path,
    extra: list[str] | None = None,
    *,
    settings: dict | None = None,
    workdir: bool = True,
) -> tuple[int, dict]:
    import boto3
    import contextlib
    import io

    if workdir:
        os.environ["CATALOG_TF_WORKDIR"] = str(Path(aws["tmp"]) / "tf-check")
    else:
        os.environ.pop("CATALOG_TF_WORKDIR", None)
    sts = boto3.client(
        "sts",
        region_name="us-east-1",
        endpoint_url=aws["endpoint"],
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    account = sts.get_caller_identity()["Account"]
    ending = unique_ending(account)
    settings_path = write_check_settings(
        Path(tmp_path) / "settings.yml", f"iceberg-catalogs-{ending}", account, settings
    )
    report = Path(tmp_path) / "check-report.json"
    report.unlink(missing_ok=True)
    args = ["check", "--json", "--settings", str(settings_path), "--report", str(report)]
    if extra:
        args.extend(extra)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    payload = json.loads(buf.getvalue())
    if report.exists() and payload.get("result") not in {"failed", "needs-login"}:
        payload = json.loads(report.read_text(encoding="utf-8"))
    return code, payload


def run_deploy(
    aws: dict,
    tmp_path: Path,
    extra: list[str] | None = None,
    *,
    settings: dict | None = None,
) -> tuple[int, dict]:
    import boto3
    import contextlib
    import io

    os.environ["CATALOG_TF_WORKDIR"] = str(Path(aws["tmp"]) / "tf-deploy")
    sts = boto3.client(
        "sts",
        region_name="us-east-1",
        endpoint_url=aws["endpoint"],
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    account = sts.get_caller_identity()["Account"]
    ending = unique_ending(account)
    settings_path = write_check_settings(
        Path(tmp_path) / "settings.yml", f"iceberg-catalogs-{ending}", account, settings
    )
    report = Path(tmp_path) / "check-report.json"
    report.unlink(missing_ok=True)
    args = ["deploy", "--json", "--settings", str(settings_path), "--report", str(report)]
    if extra:
        args.extend(extra)
    buf = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        code = main(args)
    payload = json.loads(buf.getvalue()) if buf.getvalue().strip() else {"result": "failed", "changed": False}
    if report.exists() and payload.get("result") not in {"failed", "needs-login"}:
        payload = json.loads(report.read_text(encoding="utf-8"))
    payload.setdefault("changed", False)
    return code, payload


def account_id(boto_clients) -> str:
    return boto_clients["sts"].get_caller_identity()["Account"]


def names_for(boto_clients) -> tuple[str, str, str]:
    acct = account_id(boto_clients)
    ending = unique_ending(acct)
    return acct, f"iceberg-catalogs-{ending}", f"iceberg-catalogs-state-{ending}"
