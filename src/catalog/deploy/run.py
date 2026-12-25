"""Apply what the check just listed. The workflow runs check before and after, with the check role."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from catalog.aws import client
from catalog.check.inspect import DEPLOY_STATE_KEY
from catalog.check.report import redact, write_report
from catalog.check.run import NO_REPO, repo_from_run
from catalog.check.settings import SettingsError, load_private_settings, validate_settings
from catalog.deploy.gate import plan_has_work, plan_problems, reason_to_stop
from catalog.deploy.image import existing_repository, image_exists, loader_image_uri
from catalog.deploy.merge import commit_came_from_merged_pr
from catalog.init.names import state_bucket_name
from catalog.init.session import NeedsLogin, require_session
from catalog.terraform import DEPLOY_DIR, TerraformError, TerraformRunner


class DeployStopped(RuntimeError):
    """Deploy found a reason not to continue."""


def run_deploy(args) -> int:
    report_path = Path(args.report or "check-report.json")
    private: dict[str, str] = {}
    if not commit_came_from_merged_pr():
        return _fail(args, "the commit did not come from a merged pull request")
    try:
        account_id = require_session().account_id
        private[account_id] = "<account>"
        settings = load_private_settings(Path(args.settings or "settings.yml"))
        private[settings.get("alert_email", "")] = "<alert email>"
        validate_settings(settings, account_id)
        report = _deploy(account_id, settings, report_path, private)
    except NeedsLogin:
        return _emit(args, {"result": "needs-login", "changed": False}, 2, "sign-in is required")
    except (SettingsError, DeployStopped) as exc:
        return _fail(args, redact(str(exc), private), report_path)
    except (ClientError, BotoCoreError) as exc:
        return _fail(args, redact(f"AWS refused a request: {exc}", private), report_path)
    except TerraformError as exc:
        return _fail(args, redact(f"Terraform stopped: {exc}", private), report_path)
    return _emit(args, report, 3 if report["result"] == "blocked" else 0, None)


def _deploy(account_id: str, settings: dict[str, str], report_path: Path, private: dict[str, str]) -> dict:
    first = _read_check(report_path)
    stop = reason_to_stop(first, release=settings["release"], bucket_name=settings["bucket_name"])
    if stop:
        raise DeployStopped(f"{stop}. Nothing was applied")
    # From here the report belongs to deploy, so it can't start a second deploy.
    report = {**first, "workflow": "deploy", "changed": False}
    write_report(report, report_path)

    ecr = client("ecr")
    if not image_exists(ecr, settings["release"]):
        raise DeployStopped(f"the loader image {settings['release']} is not in the repository yet. Nothing was applied")

    chosen = os.environ.get("CATALOG_TF_WORKDIR")
    work = Path(chosen or tempfile.mkdtemp(prefix="catalog-deploy-"))
    try:
        runner = _runner(work / "deploy", account_id, settings, existing_repository(ecr))
        runner.init()
        plan_file, plan = runner.write_plan()
        blockers, surprises = plan_problems(first, plan)
        if blockers:
            details = ", ".join(item["detail"] for item in blockers)
            report |= {"result": "blocked", "blockers": blockers, "summary": f"Deploy stopped: {details}."}
            report = redact(report, private)
            write_report(report, report_path)
            return report
        if surprises:
            raise DeployStopped(
                f"AWS changed after the check, nothing was applied. Run it again to see: {', '.join(surprises)}"
            )
        before = runner.recorded_objects()
        try:
            runner.apply_saved_plan(plan_file)
        finally:
            # A deploy that fails halfway did change AWS. The next deploy continues from there.
            # Terraform also refreshes its record when it applies nothing, so the plan counts too.
            report["changed"] = plan_has_work(plan) and runner.recorded_objects() != before
            write_report(report, report_path)
        return report
    finally:
        # Plan files hold private values.
        if not chosen:
            shutil.rmtree(work, ignore_errors=True)


def _read_check(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise DeployStopped(f"run `catalog check --report {path.name}` first. Nothing was applied") from exc


def _runner(workdir: Path, account_id: str, settings: dict[str, str], imports: dict[str, str]) -> TerraformRunner:
    state_bucket = state_bucket_name(account_id)
    region = settings["region"]
    repo = repo_from_run() or NO_REPO
    return TerraformRunner(
        workdir=workdir,
        module_dir=DEPLOY_DIR,
        backend={"bucket": state_bucket, "key": DEPLOY_STATE_KEY, "region": region, "use_lockfile": "true"},
        variables={
            "main_bucket_name": settings["bucket_name"],
            "state_bucket_name": state_bucket,
            "github_owner": repo.owner,
            "github_repo": repo.repo,
            "github_owner_id": repo.owner_id,
            "github_repo_id": repo.repo_id,
            "alert_email": settings["alert_email"],
            "monthly_limit_usd": settings["monthly_limit_usd"],
            "loader_image_uri": loader_image_uri(account_id, region, settings["release"]),
            "architecture": settings["architecture"],
        },
        imports=imports,
        endpoint_url=os.environ.get("AWS_ENDPOINT_URL") if os.environ.get("CATALOG_TEST") == "1" else None,
    )


def _fail(args, message: str, report_path: Path | None = None) -> int:
    changed = False
    if report_path and report_path.exists():
        try:
            changed = bool(json.loads(report_path.read_text(encoding="utf-8")).get("changed"))
        except json.JSONDecodeError:
            pass
    return _emit(args, {"result": "failed", "changed": changed}, 1, message)


def _emit(args, payload: dict, code: int, message: str | None) -> int:
    if args.json:
        print(json.dumps(payload))
    elif code == 0:
        print("Applied. Run check again to confirm." if payload["changed"] else "Nothing to apply.")
    else:
        print(payload["result"])
        if payload.get("summary"):
            print(payload["summary"])
    if message:
        print(message, file=sys.stderr)
    return code
