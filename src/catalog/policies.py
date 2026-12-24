"""Load and render IAM policy documents."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "specs" / "001-init-infrastructure" / "contracts" / "iam-roles.md"
INIT_POLICIES = REPO_ROOT / "infra" / "terraform" / "init" / "policies"
DEPLOY_POLICIES = REPO_ROOT / "infra" / "terraform" / "deploy" / "policies"

PLACEHOLDERS = (
    "<account-id>",
    "<bucket>",
    "<ending>",
    "<region>",
    "<owner-id>",
    "<repo-id>",
    "<owner>",
    "<repo>",
)


def extract_contract_policies() -> dict[str, dict]:
    text = CONTRACT.read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)```", text, flags=re.S)
    names = [
        "deploy-trust",
        "check-trust",
        "loader-trust",
        "task-exec-trust",
        "check-permissions",
        "deploy-permissions",
        "loader-permissions",
        "task-exec-permissions",
        "boundary",
    ]
    if len(blocks) != len(names):
        raise ValueError(f"expected {len(names)} JSON policies in the IAM contract, found {len(blocks)}")
    return {name: json.loads(block) for name, block in zip(names, blocks, strict=True)}


def load_policy_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_init_policies() -> dict[str, dict]:
    """The policies this release applies, from the same files Terraform uses."""
    names = ("deploy-trust", "check-trust", "check-permissions", "deploy-permissions", "boundary")
    return {name: load_policy_file(INIT_POLICIES / f"{name}.json") for name in names}


def load_deploy_policies() -> dict[str, dict]:
    """Loader and task-execution policies from the files Terraform applies. Never from specs/."""
    names = ("loader-trust", "task-exec-trust", "loader-permissions", "task-exec-permissions")
    return {name: load_policy_file(DEPLOY_POLICIES / f"{name}.json") for name in names}


def render_policy(document: dict | str, values: dict[str, str]) -> dict:
    raw = document if isinstance(document, str) else json.dumps(document)
    for key in PLACEHOLDERS:
        token = key[1:-1]
        if token in values:
            raw = raw.replace(key, values[token])
    return json.loads(raw)


def compact(document: dict) -> str:
    return json.dumps(document, separators=(",", ":"))
