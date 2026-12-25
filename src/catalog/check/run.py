"""Run the read-only check. Never applies Terraform or writes AWS."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from catalog.aws import client
from catalog.check.blockers import find_blockers
from catalog.check.classify import STEP1_IDS, classify_plans
from catalog.check.inspect import DEPLOY_STATE_KEY, inspect_inventory
from catalog.check.report import build_report, redact, write_report
from catalog.check.settings import SettingsError, load_private_settings, validate_settings
from catalog.deploy.image import existing_repository, loader_image_uri
from catalog.init.inventory import INIT_IDS, STATE_KEY, read_applied
from catalog.init.names import state_bucket_name
from catalog.init.session import NeedsLogin, PrivateRepo, repo_from_deploy_trust, repo_from_trust, require_session
from catalog.terraform import DEPLOY_DIR, INIT_DIR, TerraformError, TerraformRunner

SERVICES = ("s3", "iam", "ssm", "ec2", "sqs", "lambda", "ecs", "ecr", "sns", "logs", "cloudwatch", "budgets", "glue")
NO_REPO = PrivateRepo("", "", "", "")


def run_check(args) -> int:
    report_path = Path(args.report or "check-report.json")
    # An old report must never pass as the result of this run.
    after_deploy = getattr(args, "after_deploy", False)
    deployed = _deploy_changed(report_path) if after_deploy else False
    report_path.unlink(missing_ok=True)
    private: dict[str, str] = {}
    try:
        account_id = require_session().account_id
        private[account_id] = "<account>"
        settings = load_private_settings(Path(args.settings or "settings.yml"))
        private[settings.get("alert_email", "")] = "<alert email>"
        validate_settings(settings, account_id)
        report = redact(_check(account_id, settings), private)
    except NeedsLogin:
        return _emit(args, {"result": "needs-login", "changed": False}, 2, "sign-in is required")
    except SettingsError as exc:
        return _fail(args, redact(str(exc), private))
    except (ClientError, BotoCoreError) as exc:
        return _fail(args, redact(f"could not read AWS, nothing was changed: {exc}", private))
    except TerraformError as exc:
        return _fail(args, redact(f"Terraform could not compare AWS, nothing was changed: {exc}", private))
    if after_deploy:
        report |= {"workflow": "deploy", "changed": deployed}
    write_report(report, report_path)
    if report["result"] in {"differs", "blocked"}:
        return _emit(args, report, 3, None)
    if after_deploy and report["result"] != "connected":
        return _emit(args, report, 1, "the deploy did not finish everything it listed")
    return _emit(args, report, 0, None)


def _deploy_changed(path: Path) -> bool:
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("changed"))
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def _check(account_id: str, settings: dict[str, str]) -> dict:
    main_bucket = settings["bucket_name"]
    state_bucket = state_bucket_name(account_id)
    clients = {service: client(service) for service in SERVICES}
    blockers = find_blockers(
        ec2=clients["ec2"],
        s3=clients["s3"],
        account_id=account_id,
        main_bucket=main_bucket,
        state_bucket=state_bucket,
    )
    foreign = {item["bucket"] for item in blockers if "bucket" in item}
    blockers = [{"reason": item["reason"], "detail": item["detail"]} for item in blockers]

    if state_bucket in foreign:
        # Without our own record there is nothing to compare with.
        inventory = {"blockers": blockers}
    else:
        repo = _expected_repo(clients["s3"], clients["iam"], state_bucket)
        inventory = inspect_inventory(
            clients=clients,
            account_id=account_id,
            main_bucket=main_bucket,
            main_is_foreign=main_bucket in foreign,
            state_bucket=state_bucket,
            repo=repo,
        )
        inventory["blockers"] = blockers
        if "s3_state" not in inventory["missing"]:
            plans = plan_states(
                account_id=account_id,
                settings=settings,
                state_bucket=state_bucket,
                repo=repo,
                # Terraform can't read a bucket of someone else, and deploy is blocked anyway.
                deploy=main_bucket not in foreign,
                imports=existing_repository(clients["ecr"]),
            )
            inventory = merge(inventory, classify_plans(plans))

    return build_report(
        inventory,
        release=settings["release"],
        bucket_name=main_bucket,
        pending=inventory.get("pending"),
    )


def _expected_repo(s3, iam, state_bucket: str) -> PrivateRepo:
    """The identity init last applied. A trust edited outside must not change who we expect."""
    recorded = (read_applied(s3, state_bucket) or {}).get("aws_iam_role.deploy")
    return (recorded and repo_from_trust(recorded)) or repo_from_run() or repo_from_deploy_trust(iam) or NO_REPO


def repo_from_run() -> PrivateRepo | None:
    """The workflow passes the identity of the private repo it runs in."""
    names = ("owner", "repo", "owner_id", "repo_id")
    values = [os.environ.get(f"TF_VAR_github_{name}", "") for name in names]
    return PrivateRepo(*values) if all(values) else None


def plan_states(
    *,
    account_id: str,
    settings: dict[str, str],
    state_bucket: str,
    repo: PrivateRepo,
    deploy: bool = True,
    imports: dict[str, str] | None = None,
) -> list[dict]:
    chosen = os.environ.get("CATALOG_TF_WORKDIR")
    work = Path(chosen or tempfile.mkdtemp(prefix="catalog-check-"))
    shared = {
        "main_bucket_name": settings["bucket_name"],
        "state_bucket_name": state_bucket,
        "github_owner": repo.owner,
        "github_repo": repo.repo,
        "github_owner_id": repo.owner_id,
        "github_repo_id": repo.repo_id,
    }
    region = settings["region"]
    modules = []
    if repo != NO_REPO:
        modules.append((INIT_DIR, STATE_KEY, {}))
    if deploy:
        # The same image address deploy uses, so an image that is already live is not a change.
        image = loader_image_uri(account_id, region, settings["release"])
        extra = {
            "alert_email": settings["alert_email"],
            "monthly_limit_usd": settings["monthly_limit_usd"],
            "loader_image_uri": image,
            "architecture": settings["architecture"],
        }
        modules.append((DEPLOY_DIR, DEPLOY_STATE_KEY, extra))
    try:
        plans = []
        for module, key, extra in modules:
            runner = TerraformRunner(
                workdir=work / module.name,
                module_dir=module,
                backend={"bucket": state_bucket, "key": key, "region": region, "use_lockfile": "true"},
                variables={**shared, **extra},
                imports=imports if module == DEPLOY_DIR else None,
                endpoint_url=os.environ.get("AWS_ENDPOINT_URL") if os.environ.get("CATALOG_TEST") == "1" else None,
            )
            runner.init()
            plans.append(runner.plan_json(lock=False))
        return plans
    finally:
        # Plan files hold private values.
        if not chosen:
            shutil.rmtree(work, ignore_errors=True)


def merge(live: dict, planned: dict) -> dict:
    """Combine live reads with the plans.

    Init rules decide for sign-in objects, so check and `catalog init` always agree.
    For the rest, both count: live reads see what exists, plans see every setting.
    """
    live_differs = {item["id"]: item for item in live["differs"]}
    live_changes = {item["id"]: item for item in live["changes"]}
    plan_differs = {item["id"]: item for item in planned["differs"] if item["id"] not in INIT_IDS}
    plan_changes = {item["id"]: item for item in planned["changes"] if item["id"] not in INIT_IDS}
    result = {**live, "connected": [], "missing": [], "changes": [], "differs": []}
    result["blockers"] = list(live["blockers"])
    result["blockers"] += [item for item in planned["blockers"] if item not in result["blockers"]]
    for object_id in STEP1_IDS:
        if object_id in live_differs or object_id in plan_differs:
            result["differs"].append(live_differs.get(object_id) or plan_differs[object_id])
        elif object_id in live["missing"]:
            result["missing"].append(object_id)
        elif object_id not in INIT_IDS and object_id in planned["missing"]:
            result["differs"].append(
                {"id": object_id, "detail": "it exists in AWS, but deploy has no record of creating it"}
            )
        elif object_id in live_changes or object_id in plan_changes:
            result["changes"].append(live_changes.get(object_id) or plan_changes[object_id])
        elif object_id in live["connected"]:
            result["connected"].append(object_id)
    return result


def _fail(args, message: str) -> int:
    return _emit(args, {"result": "failed", "changed": False}, 1, message)


def _emit(args, payload: dict, code: int, message: str | None) -> int:
    if args.json:
        print(json.dumps(payload))
    else:
        print(payload["result"])
        if payload.get("summary"):
            print(payload["summary"])
    if message:
        print(message, file=sys.stderr)
    return code
