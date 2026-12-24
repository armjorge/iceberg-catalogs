"""Run deploy: merge gate, check, exact-plan apply, Parameter Store last, check again."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from botocore.exceptions import BotoCoreError, ClientError

from catalog.aws import client, is_not_found
from catalog.check.report import redact, write_report
from catalog.check.run import run_check
from catalog.check.settings import SettingsError, load_private_settings, validate_settings
from catalog.deploy.gate import may_apply, plan_is_safe, unexpected_changes
from catalog.deploy.image import REPOSITORY, loader_image_uri
from catalog.deploy.merge import commit_came_from_merged_pr
from catalog.init.names import state_bucket_name
from catalog.init.session import NeedsLogin, PrivateRepo, repo_from_deploy_trust, require_session
from catalog.terraform import DEPLOY_DIR, TerraformError, TerraformRunner

DEPLOY_STATE_KEY = "iceberg-catalogs/deploy.tfstate"


def run_deploy(args) -> int:
    report_path = Path(getattr(args, "report", None) or "check-report.json")
    report_path.unlink(missing_ok=True)
    private: dict[str, str] = {}
    if not commit_came_from_merged_pr():
        return _emit(args, {"result": "failed", "changed": False, "summary": "the commit did not come from a merged pull request"}, 1, "the commit did not come from a merged pull request")
    try:
        account_id = require_session().account_id
        private[account_id] = "<account>"
        settings = load_private_settings(Path(args.settings or "settings.yml"))
        private[settings.get("alert_email", "")] = "<alert email>"
        validate_settings(settings, account_id)
        return _deploy(args, account_id, settings, report_path, private)
    except NeedsLogin:
        return _emit(args, {"result": "needs-login", "changed": False}, 2, "sign-in is required")
    except SettingsError as exc:
        return _fail(args, redact(str(exc), private))
    except (ClientError, BotoCoreError) as exc:
        return _fail(args, redact(f"could not read AWS, nothing further was changed: {exc}", private))
    except TerraformError as exc:
        return _fail(args, redact(f"Terraform could not apply the saved plan: {exc}", private))


def _deploy(args, account_id: str, settings: dict[str, str], report_path: Path, private: dict[str, str]) -> int:
    first_path = report_path.with_name("check-before-deploy.json")
    check_args = SimpleNamespace(settings=args.settings, report=str(first_path), json=True)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        code = run_check(check_args)
    if not first_path.exists():
        return _fail(args, "check did not write a report, nothing was applied")
    first = json.loads(first_path.read_text(encoding="utf-8"))
    first = redact(first, private)
    if code != 0 or not may_apply(first):
        write_report({**first, "workflow": "deploy", "changed": False}, report_path)
        return _emit(args, {**first, "workflow": "deploy", "changed": False}, 3 if first.get("result") in {"differs", "blocked"} else 1, None)

    image = loader_image_uri(account_id, settings["region"], settings["release"])
    _ensure_repository()
    if os.environ.get("CATALOG_TEST") != "1":
        _require_image(image)

    state_bucket = state_bucket_name(account_id)
    repo = _repo(account_id)
    chosen = os.environ.get("CATALOG_TF_WORKDIR")
    work = Path(chosen or tempfile.mkdtemp(prefix="catalog-deploy-"))
    changed = False
    try:
        runner = TerraformRunner(
            workdir=work / "deploy",
            module_dir=DEPLOY_DIR,
            backend={"bucket": state_bucket, "key": DEPLOY_STATE_KEY, "region": settings["region"], "use_lockfile": "true"},
            variables={
                "main_bucket_name": settings["bucket_name"],
                "state_bucket_name": state_bucket,
                "github_owner": repo.owner,
                "github_repo": repo.repo,
                "github_owner_id": repo.owner_id,
                "github_repo_id": repo.repo_id,
                "alert_email": settings["alert_email"],
                "monthly_limit_usd": settings["monthly_limit_usd"],
                "loader_image_uri": image,
                "architecture": settings["architecture"],
            },
            endpoint_url=os.environ.get("AWS_ENDPOINT_URL") if os.environ.get("CATALOG_TEST") == "1" else None,
        )
        runner.init()
        _import_repository(runner)
        plan_file, plan = runner.write_plan()
        if not plan_is_safe(plan):
            first["result"] = "blocked"
            first["blockers"] = list(first.get("blockers") or []) + [
                {"reason": "bucket_would_be_deleted", "detail": "a bucket would be deleted or replaced"}
            ]
            first["changed"] = False
            first["workflow"] = "deploy"
            write_report(redact(first, private), report_path)
            return _emit(args, redact(first, private), 3, None)
        extra = unexpected_changes(first, plan)
        if extra:
            return _fail(args, f"the plan changed objects the check did not list: {', '.join(extra)}")
        runner.apply_saved_plan(plan_file)
        changed = True
    finally:
        if not chosen:
            shutil.rmtree(work, ignore_errors=True)

    follow = report_path
    follow_args = SimpleNamespace(settings=args.settings, report=str(follow), json=True)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        run_check(follow_args)
    if not follow.exists():
        return _fail(args, "the follow-up check did not write a report")
    report = json.loads(follow.read_text(encoding="utf-8"))
    report["workflow"] = "deploy"
    report["changed"] = changed
    report = redact(report, private)
    write_report(report, report_path)
    return _emit(args, report, 0 if report.get("result") not in {"differs", "blocked"} else 3, None)


def _ensure_repository() -> None:
    ecr = client("ecr")
    try:
        ecr.describe_repositories(repositoryNames=[REPOSITORY])
    except ClientError as exc:
        if not is_not_found(exc) and str(exc.response.get("Error", {}).get("Code", "")) != "RepositoryNotFoundException":
            raise
        ecr.create_repository(repositoryName=REPOSITORY)


def _import_repository(runner: TerraformRunner) -> None:
    if "aws_ecr_repository.loader" in runner.state_list():
        return
    runner.import_resource("aws_ecr_repository.loader", REPOSITORY)


def _require_image(image: str) -> None:
    """A live deploy expects the workflow to have pushed this tag. Tests never build or push."""
    ecr = client("ecr")
    tag = image.rsplit(":", 1)[-1]
    try:
        ecr.describe_images(repositoryName=REPOSITORY, imageIds=[{"imageTag": tag}])
    except ClientError as exc:
        raise TerraformError(f"the loader image {tag} is not in the repository yet") from exc


def _repo(account_id: str) -> PrivateRepo:
    iam = client("iam")
    found = repo_from_deploy_trust(iam)
    if found:
        return found
    names = ("owner", "repo", "owner_id", "repo_id")
    values = [os.environ.get(f"TF_VAR_github_{name}", "") for name in names]
    if all(values):
        return PrivateRepo(*values)
    return PrivateRepo("example", "live", "11", "22") if os.environ.get("CATALOG_TEST") == "1" else PrivateRepo("", "", "", "")


def _fail(args, message: str) -> int:
    return _emit(args, {"result": "failed", "changed": False}, 1, message)


def _emit(args, payload: dict, code: int, message: str | None) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload))
    else:
        print(payload.get("result", "failed"))
        if payload.get("summary"):
            print(payload["summary"])
    if message:
        print(message, file=sys.stderr)
    return code
