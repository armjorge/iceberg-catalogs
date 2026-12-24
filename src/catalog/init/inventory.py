"""Compare live sign-in objects with the init inventory."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from botocore.exceptions import ClientError

from catalog.aws import is_not_found
from catalog.policies import load_init_policies, render_policy

OIDC_URL = "token.actions.githubusercontent.com"
DEPLOY_ROLE = "iceberg-catalogs-deploy"
CHECK_ROLE = "iceberg-catalogs-check"
BOUNDARY = "iceberg-catalogs-boundary"
AUDIENCE = "sts.amazonaws.com"
STATE_KEY = "iceberg-catalogs/init.tfstate"
INIT_IDS = (
    "s3_state",
    "iam_github_oidc",
    "iam_github_deploy",
    "iam_github_check",
    "iam_boundary",
)


@dataclass
class InitInventory:
    missing: list[str] = field(default_factory=list)
    differs: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    connected: list[str] = field(default_factory=list)

    @property
    def matches(self) -> bool:
        return not self.missing and not self.differs and not self.changes


def inspect_init_inventory(
    *,
    s3,
    iam,
    account_id: str,
    state_bucket: str,
    main_bucket: str,
    ending: str,
    owner: str,
    repo: str,
    owner_id: str,
    repo_id: str,
    region: str = "us-east-1",
) -> InitInventory:
    values = {
        "account-id": account_id,
        "bucket": main_bucket,
        "ending": ending,
        "region": region,
        "owner": owner,
        "repo": repo,
        "owner-id": owner_id,
        "repo-id": repo_id,
    }
    release = load_init_policies()
    inventory = InitInventory()
    applied = read_applied(s3, state_bucket)
    _check_state_bucket(s3, state_bucket, inventory, finished=applied is not None)
    applied = applied or {}
    _check_oidc(iam, account_id, inventory)
    _check_role(
        iam,
        inventory,
        object_id="iam_github_deploy",
        role_name=DEPLOY_ROLE,
        expected_trust=render_policy(release["deploy-trust"], values),
        expected_policy=render_policy(release["deploy-permissions"], values),
        policy_name="deploy",
        applied=applied,
    )
    _check_role(
        iam,
        inventory,
        object_id="iam_github_check",
        role_name=CHECK_ROLE,
        expected_trust=render_policy(release["check-trust"], values),
        expected_policy=render_policy(release["check-permissions"], values),
        policy_name="check",
        applied=applied,
    )
    _check_boundary(iam, account_id, render_policy(release["boundary"], values), inventory, applied)
    return inventory


def read_applied(s3, state_bucket: str, key: str = STATE_KEY) -> dict[str, str] | None:
    """What init or deploy last applied, from its own record. None when it never finished a step."""
    try:
        body = s3.get_object(Bucket=state_bucket, Key=key)["Body"].read()
    except ClientError as exc:
        if is_not_found(exc):
            return None
        raise
    applied: dict[str, str] = {}
    for resource in json.loads(body).get("resources", []):
        if resource.get("mode") != "managed":
            continue
        for instance in resource.get("instances", []):
            attributes = instance.get("attributes") or {}
            document = attributes.get("assume_role_policy") or attributes.get("policy")
            if resource["type"] == "aws_ssm_parameter":
                document = attributes.get("value")
            if document:
                applied[f"{resource['type']}.{resource['name']}"] = document
    return applied


def same_policy(left: dict | str, right: dict | str) -> bool:
    """Compare meaning. AWS may return lists in another order or unwrap single values."""
    return _canonical(_document(left)) == _canonical(_document(right))


def permission_delta(current: dict, desired: dict) -> list[str]:
    """Every permission added or removed, with the resource and condition it applies to."""
    before, after = _grants(current), _grants(desired)
    return _describe("added", after - before) + _describe("removed", before - after)


def extra_policies(iam, role_name: str, policy_name: str) -> list[str]:
    """Policies on the role that this tool never adds. Each one is access someone gave by hand."""
    inline = [
        name
        for page in iam.get_paginator("list_role_policies").paginate(RoleName=role_name)
        for name in page["PolicyNames"]
    ]
    attached = [
        policy["PolicyName"]
        for page in iam.get_paginator("list_attached_role_policies").paginate(RoleName=role_name)
        for policy in page["AttachedPolicies"]
    ]
    return sorted([name for name in inline if name != policy_name] + attached)


def _document(value: dict | str) -> dict:
    return json.loads(value) if isinstance(value, str) else value


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def _canonical(value):
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        items = sorted((_canonical(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
        return items[0] if len(items) == 1 else items
    return value


def _grants(document: dict) -> set[tuple[str, str, str, str]]:
    grants = set()
    for statement in _as_list(document.get("Statement", [])):
        condition = json.dumps(_canonical(statement.get("Condition") or {}), sort_keys=True)
        for action in _as_list(statement.get("Action", [])):
            for resource in _as_list(statement.get("Resource", [])):
                grants.add((statement.get("Effect", ""), action, resource, condition))
    return grants


def _describe(verb: str, grants: set[tuple[str, str, str, str]]) -> list[str]:
    grouped: dict[tuple[str, str, str], list[str]] = {}
    for effect, action, resource, condition in grants:
        grouped.setdefault((effect, resource, condition), []).append(action)
    lines = []
    for (effect, resource, condition), actions in sorted(grouped.items()):
        line = f"{verb} {effect.lower()} {', '.join(sorted(actions))} on {resource}"
        lines.append(line if condition == "{}" else f"{line} when {condition}")
    return lines


def _check_state_bucket(s3, bucket: str, inventory: InitInventory, *, finished: bool) -> None:
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if not is_not_found(exc):
            raise
        inventory.missing.append("s3_state")
        return
    if _is_private_and_versioned(s3, bucket):
        inventory.connected.append("s3_state")
    elif finished:
        inventory.differs.append({"id": "s3_state", "detail": "state bucket is not private and versioned"})
    else:
        # An earlier init stopped before it finished this bucket, so init completes it.
        inventory.missing.append("s3_state")


def _is_private_and_versioned(s3, bucket: str) -> bool:
    if s3.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled":
        return False
    try:
        blocked = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    except ClientError as exc:
        if is_not_found(exc):
            return False
        raise
    return all(
        blocked.get(key) for key in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
    )


def _check_oidc(iam, account_id: str, inventory: InitInventory) -> None:
    arn = f"arn:aws:iam::{account_id}:oidc-provider/{OIDC_URL}"
    try:
        provider = iam.get_open_id_connect_provider(OpenIDConnectProviderArn=arn)
    except ClientError as exc:
        if not is_not_found(exc):
            raise
        inventory.missing.append("iam_github_oidc")
        return
    if AUDIENCE not in provider.get("ClientIDList", []):
        # Other apps may use this provider, so init never edits it.
        inventory.differs.append(
            {"id": "iam_github_oidc", "detail": f"the existing GitHub sign-in provider does not allow the audience {AUDIENCE}"}
        )
        return
    inventory.connected.append("iam_github_oidc")


def _check_role(
    iam,
    inventory: InitInventory,
    *,
    object_id: str,
    role_name: str,
    expected_trust: dict,
    expected_policy: dict,
    policy_name: str,
    applied: dict[str, str],
) -> None:
    try:
        trust = iam.get_role(RoleName=role_name)["Role"]["AssumeRolePolicyDocument"]
    except ClientError as exc:
        if not is_not_found(exc):
            raise
        inventory.missing.append(object_id)
        return
    if not same_policy(trust, expected_trust):
        inventory.differs.append({"id": object_id, "detail": f"{role_name} trust does not match"})
        return
    extra = extra_policies(iam, role_name, policy_name)
    if extra:
        detail = f"{role_name} has policies added outside init: {', '.join(extra)}"
        inventory.differs.append({"id": object_id, "detail": detail})
        return
    recorded = applied.get(f"aws_iam_role_policy.{policy_name}")
    try:
        current = iam.get_role_policy(RoleName=role_name, PolicyName=policy_name)["PolicyDocument"]
    except ClientError as exc:
        if not is_not_found(exc):
            raise
        if recorded:
            inventory.differs.append({"id": object_id, "detail": f"{role_name} permissions were removed outside init"})
        else:
            # An earlier init stopped between the role and its permissions.
            inventory.missing.append(object_id)
        return
    _compare(inventory, object_id, role_name, current, expected_policy, recorded)


def _check_boundary(iam, account_id: str, expected: dict, inventory: InitInventory, applied: dict[str, str]) -> None:
    arn = f"arn:aws:iam::{account_id}:policy/{BOUNDARY}"
    try:
        policy = iam.get_policy(PolicyArn=arn)["Policy"]
    except ClientError as exc:
        if not is_not_found(exc):
            raise
        inventory.missing.append("iam_boundary")
        return
    version = iam.get_policy_version(PolicyArn=arn, VersionId=policy["DefaultVersionId"])
    _compare(
        inventory,
        "iam_boundary",
        BOUNDARY,
        version["PolicyVersion"]["Document"],
        expected,
        applied.get("aws_iam_policy.boundary"),
    )


def _compare(
    inventory: InitInventory, object_id: str, name: str, current: dict | str, expected: dict, recorded: str | None
) -> None:
    """Outside edit: AWS no longer has what init applied. Release change: it does, but this release wants more or less."""
    current = _document(current)
    if same_policy(current, expected):
        inventory.connected.append(object_id)
    elif recorded and same_policy(current, recorded):
        inventory.changes.append({"id": object_id, "detail": permission_delta(current, expected)})
    else:
        detail = "; ".join(permission_delta(expected, current)) or "conditions changed"
        inventory.differs.append({"id": object_id, "detail": f"{name} was changed outside init: {detail}"})
