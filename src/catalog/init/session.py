"""Operator sign-in and private-repo identity."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

from botocore.exceptions import ClientError

from catalog.aws import client, is_not_found


class NeedsLogin(Exception):
    """Current AWS sign-in is missing or expired."""


class MissingPrivateRepo(Exception):
    """The private GitHub project does not exist."""


@dataclass
class OperatorSignIn:
    profile: str | None
    login_session: str | None
    account_id: str
    region: str = "us-east-1"


@dataclass
class PrivateRepo:
    owner: str
    repo: str
    owner_id: str
    repo_id: str


def require_session(profile: str | None = None) -> OperatorSignIn:
    sts = client("sts", profile=profile)
    try:
        ident = sts.get_caller_identity()
    except Exception as exc:
        raise NeedsLogin("sign-in is required") from exc
    account_id = ident.get("Account")
    if not account_id:
        raise NeedsLogin("sign-in is required")
    login_session = os.environ.get("CATALOG_LOGIN_SESSION") or "present"
    return OperatorSignIn(
        profile=profile or os.environ.get("AWS_PROFILE"),
        login_session=login_session,
        account_id=str(account_id),
    )


def lookup_private_repo(
    owner: str | None,
    repo: str | None,
    owner_id: str | None,
    repo_id: str | None,
) -> PrivateRepo:
    if not owner or not repo:
        raise MissingPrivateRepo("private project owner and repo are required")
    data = _gh_repo(owner, repo)
    if not data.get("private"):
        raise MissingPrivateRepo(f"{owner}/{repo} is public; init only connects a private project")
    # AWS compares the name letter by letter, so use GitHub's own spelling.
    found = PrivateRepo(data["owner"]["login"], data["name"], str(data["owner"]["id"]), str(data["id"]))
    if (owner_id and str(owner_id) != found.owner_id) or (repo_id and str(repo_id) != found.repo_id):
        raise MissingPrivateRepo("the ids given do not match the private project on GitHub")
    return found


def repo_from_deploy_trust(iam_client) -> PrivateRepo | None:
    try:
        role = iam_client.get_role(RoleName="iceberg-catalogs-deploy")
    except ClientError as exc:
        if is_not_found(exc):
            return None
        raise
    return repo_from_trust(role["Role"]["AssumeRolePolicyDocument"])


def repo_from_trust(doc: dict | str) -> PrivateRepo | None:
    if isinstance(doc, str):
        doc = json.loads(doc)
    for statement in doc.get("Statement", []):
        condition = statement.get("Condition") or {}
        equals = condition.get("StringEquals") or {}
        subject = equals.get("token.actions.githubusercontent.com:sub")
        if isinstance(subject, list):
            subject = subject[0]
        if not subject:
            continue
        parsed = _parse_subject(str(subject))
        if parsed:
            return parsed
    return None


def _parse_subject(subject: str) -> PrivateRepo | None:
    # repo:OWNER@OWNER-ID/REPO@REPO-ID:ref:refs/heads/main
    if not subject.startswith("repo:"):
        return None
    body = subject[5:]
    left, _, _rest = body.partition(":")
    owner_part, _, repo_part = left.partition("/")
    if "@" not in owner_part or "@" not in repo_part:
        return None
    owner, _, owner_id = owner_part.partition("@")
    repo, _, repo_id = repo_part.partition("@")
    if not (owner and repo and owner_id and repo_id):
        return None
    return PrivateRepo(owner, repo, owner_id, repo_id)


def _gh_repo(owner: str, repo: str) -> dict:
    if os.environ.get("CATALOG_SKIP_GITHUB") == "1":
        if os.environ.get("CATALOG_MISSING_PRIVATE_REPO") == "1":
            raise MissingPrivateRepo("private project does not exist")
        return {
            "name": repo,
            "private": True,
            "id": int(os.environ.get("CATALOG_FAKE_REPO_ID", "1")),
            "owner": {"login": owner, "id": int(os.environ.get("CATALOG_FAKE_OWNER_ID", "1"))},
        }
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}"],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise MissingPrivateRepo("GitHub CLI is required to look up the private project") from exc
    if result.returncode != 0:
        if "404" in result.stderr:
            raise MissingPrivateRepo("private project does not exist, or your GitHub sign-in cannot see it")
        raise MissingPrivateRepo("could not ask GitHub about the private project; run `gh auth status`")
    return json.loads(result.stdout)
