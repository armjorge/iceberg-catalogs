"""Execute catalog init."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from catalog.aws import client, is_not_found
from catalog.init.bootstrap import ensure_state_bucket
from catalog.init.inventory import STATE_KEY, inspect_init_inventory
from catalog.init.names import (
    bucket_belongs_to_other_account,
    resolve_bucket_name,
    state_bucket_name,
    unique_ending,
)
from catalog.init.session import (
    MissingPrivateRepo,
    NeedsLogin,
    lookup_private_repo,
    repo_from_deploy_trust,
    require_session,
)
from catalog.init.settings import read_local_bucket, write_local_bucket
from catalog.terraform import INIT_DIR, TerraformRunner

PARAMETER_NAME = "/iceberg-catalogs/bucket-name"


def run_init(args) -> int:
    try:
        return _run_init(args)
    except (ClientError, BotoCoreError) as exc:
        # A denied or failed read is not the same as a missing object, so stop here.
        payload = {"result": "failed", "bucket_name": None, "missing": [], "differs": [], "saved_local_setting": False}
        return _emit(args, payload, 1, f"could not read AWS, nothing was changed: {exc}")


def _run_init(args) -> int:
    payload = {
        "result": "failed",
        "bucket_name": None,
        "missing": [],
        "differs": [],
        "saved_local_setting": False,
    }
    try:
        sign_in = require_session()
    except NeedsLogin:
        payload["result"] = "needs-login"
        return _emit(args, payload, 2, "sign-in is required")

    s3 = client("s3")
    iam = client("iam")
    ssm = client("ssm")
    account_id = sign_in.account_id
    ending = unique_ending(account_id)
    state_bucket = state_bucket_name(account_id)

    try:
        repo = _resolve_repo(args, iam)
    except MissingPrivateRepo as exc:
        payload["result"] = "failed"
        return _emit(args, payload, 1, str(exc))

    parameter_name = _read_parameter(ssm)
    try:
        _source, main_bucket = resolve_bucket_name(
            flag=args.bucket_name,
            local=read_local_bucket(),
            parameter_store=parameter_name,
            account_id=account_id,
        )
    except ValueError as exc:
        payload["result"] = "failed"
        return _emit(args, payload, 1, str(exc))

    if bucket_belongs_to_other_account(s3, main_bucket, account_id) or bucket_belongs_to_other_account(
        s3, state_bucket, account_id
    ):
        payload["result"] = "failed"
        payload["bucket_name"] = main_bucket
        return _emit(args, payload, 1, "storage name belongs to someone else")

    inventory = inspect_init_inventory(
        s3=s3,
        iam=iam,
        account_id=account_id,
        state_bucket=state_bucket,
        main_bucket=main_bucket,
        ending=ending,
        owner=repo.owner,
        repo=repo.repo,
        owner_id=repo.owner_id,
        repo_id=repo.repo_id,
    )
    payload["bucket_name"] = main_bucket
    payload["missing"] = list(inventory.missing)
    payload["differs"] = [item["id"] for item in inventory.differs]

    if inventory.differs:
        payload["result"] = "differs"
        _print_differs(args, inventory)
        return _emit(args, payload, 3, None)

    if inventory.changes:
        payload["result"] = "changes"
        _print_changes(args, inventory)
        if inventory.missing:
            _say(args, "missing: " + ", ".join(inventory.missing))
        if args.yes:
            return _emit(args, payload, 1, "permission changes need an explicit yes")
        if not _confirm(args, "Apply these sign-in permission changes?"):
            payload["result"] = "declined"
            return _emit(args, payload, 0, "declined")
        try:
            _apply_init(
                account_id=account_id,
                main_bucket=main_bucket,
                state_bucket=state_bucket,
                repo=repo,
                s3=s3,
                iam=iam,
            )
        except Exception as exc:
            payload["result"] = "failed"
            return _emit(args, payload, 1, str(exc))
        write_local_bucket(main_bucket)
        payload["result"] = "updated"
        payload["saved_local_setting"] = True
        _print_settings(args, account_id, main_bucket)
        return _emit(args, payload, 0, None)

    if inventory.missing:
        payload["result"] = "missing"
        _say(args, "missing: " + ", ".join(inventory.missing))
        if not args.yes and not _confirm(args, "Create the missing sign-in objects?"):
            payload["result"] = "declined"
            return _emit(args, payload, 0, "declined")
        try:
            _apply_init(
                account_id=account_id,
                main_bucket=main_bucket,
                state_bucket=state_bucket,
                repo=repo,
                s3=s3,
                iam=iam,
            )
        except Exception as exc:
            payload["result"] = "failed"
            return _emit(args, payload, 1, str(exc))
        write_local_bucket(main_bucket)
        payload["result"] = "created"
        payload["saved_local_setting"] = True
        payload["missing"] = []
        _print_settings(args, account_id, main_bucket)
        return _emit(args, payload, 0, None)

    write_local_bucket(main_bucket)
    payload["result"] = "connected"
    payload["saved_local_setting"] = True
    return _emit(args, payload, 0, None)


def _resolve_repo(args, iam):
    if not args.private_owner and not args.private_repo:
        existing = repo_from_deploy_trust(iam)
        if existing:
            return existing
    return lookup_private_repo(args.private_owner, args.private_repo, args.private_owner_id, args.private_repo_id)


def _read_parameter(ssm) -> str | None:
    try:
        return ssm.get_parameter(Name=PARAMETER_NAME)["Parameter"]["Value"]
    except ClientError as exc:
        if is_not_found(exc):
            return None
        raise


def _apply_init(*, account_id, main_bucket, state_bucket, repo, s3, iam) -> None:
    ensure_state_bucket(s3, state_bucket)
    chosen = os.environ.get("CATALOG_TF_WORKDIR")
    work = Path(chosen or tempfile.mkdtemp(prefix="catalog-init-"))
    endpoint = os.environ.get("AWS_ENDPOINT_URL") or os.environ.get("CATALOG_AWS_ENDPOINT")
    runner = TerraformRunner(
        workdir=work,
        module_dir=INIT_DIR,
        backend={
            "bucket": state_bucket,
            "key": STATE_KEY,
            "region": "us-east-1",
            "use_lockfile": "true",
        },
        variables={
            "main_bucket_name": main_bucket,
            "state_bucket_name": state_bucket,
            "github_owner": repo.owner,
            "github_repo": repo.repo,
            "github_owner_id": repo.owner_id,
            "github_repo_id": repo.repo_id,
        },
        endpoint_url=endpoint if os.environ.get("CATALOG_TEST") == "1" else None,
    )
    try:
        runner.init()
        _import_existing(runner, iam, account_id, state_bucket)
        runner.apply()
    finally:
        if not chosen:
            shutil.rmtree(work, ignore_errors=True)


def _import_existing(runner: TerraformRunner, iam, account_id: str, state_bucket: str) -> None:
    """Record objects that already exist, so Terraform keeps them instead of creating them again."""
    oidc_arn = f"arn:aws:iam::{account_id}:oidc-provider/token.actions.githubusercontent.com"
    boundary_arn = f"arn:aws:iam::{account_id}:policy/iceberg-catalogs-boundary"
    known = runner.state_list()
    for address, resource_id, read in (
        ("aws_s3_bucket.state", state_bucket, None),
        (
            "aws_iam_openid_connect_provider.github",
            oidc_arn,
            lambda: iam.get_open_id_connect_provider(OpenIDConnectProviderArn=oidc_arn),
        ),
        ("aws_iam_role.deploy", "iceberg-catalogs-deploy", lambda: iam.get_role(RoleName="iceberg-catalogs-deploy")),
        ("aws_iam_role.check", "iceberg-catalogs-check", lambda: iam.get_role(RoleName="iceberg-catalogs-check")),
        ("aws_iam_policy.boundary", boundary_arn, lambda: iam.get_policy(PolicyArn=boundary_arn)),
    ):
        if address in known:
            continue
        try:
            if read:
                read()
        except ClientError as exc:
            if is_not_found(exc):
                continue
            raise
        runner.import_resource(address, resource_id)


def _say(args, text: str) -> None:
    """With --json, stdout holds only the JSON result."""
    print(text, file=sys.stderr if args.json else sys.stdout)


def _confirm(args, prompt: str) -> bool:
    if os.environ.get("CATALOG_ASSUME_NO") == "1":
        return False
    _say(args, f"{prompt} [y/N]")
    try:
        answer = input()
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _print_changes(args, inventory) -> None:
    _say(args, "changes:")
    for item in inventory.changes:
        _say(args, f"- {item['id']}")
        for line in item["detail"]:
            _say(args, f"    {line}")


def _print_differs(args, inventory) -> None:
    _say(args, "differs:")
    for item in inventory.differs:
        _say(args, f"- {item['id']}: {item['detail']}")


def _print_settings(args, account_id: str, bucket: str) -> None:
    _say(args, f"aws_account_id: {account_id}")
    _say(args, "region: us-east-1")
    _say(args, f"bucket_name: {bucket}")


def _emit(args, payload: dict, code: int, message: str | None) -> int:
    if args.json:
        print(json.dumps(payload))
    else:
        print(payload["result"])
    if message:
        _say(args, message)
    return code
