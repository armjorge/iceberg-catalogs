"""Sort Terraform plan JSON with the workflow contract rules."""

from __future__ import annotations

import re

from catalog.init.inventory import same_policy

STEP1_IDS = (
    "s3_main",
    "s3_state",
    "glue_catalog",
    "sqs_load",
    "sqs_failed",
    "lambda_loader",
    "ecs_cluster",
    "ecs_task",
    "security_group",
    "ecr_loader",
    "ssm_bucket_name",
    "sns_alerts",
    "cloudwatch_logs",
    "cloudwatch_alarm",
    "budgets_alert",
    "iam_loader",
    "iam_task_exec",
    "iam_github_oidc",
    "iam_github_deploy",
    "iam_github_check",
    "iam_boundary",
)

# The object itself. If Terraform has to create one of these, the object is missing.
MAIN_ADDRESSES = {
    "aws_s3_bucket.main": "s3_main",
    "aws_s3_bucket.state": "s3_state",
    "aws_sqs_queue.load": "sqs_load",
    "aws_sqs_queue.failed": "sqs_failed",
    "aws_lambda_function.loader": "lambda_loader",
    "aws_ecs_cluster.loader": "ecs_cluster",
    "aws_ecs_task_definition.loader": "ecs_task",
    "aws_security_group.loader": "security_group",
    "aws_ecr_repository.loader": "ecr_loader",
    "aws_ssm_parameter.bucket_name": "ssm_bucket_name",
    "aws_sns_topic.alerts": "sns_alerts",
    "aws_cloudwatch_log_group.lambda": "cloudwatch_logs",
    "aws_cloudwatch_log_group.ecs": "cloudwatch_logs",
    "aws_cloudwatch_metric_alarm.load_failed": "cloudwatch_alarm",
    "aws_budgets_budget.monthly": "budgets_alert",
    "aws_iam_role.loader": "iam_loader",
    "aws_iam_role.task_exec": "iam_task_exec",
    "aws_iam_openid_connect_provider.github": "iam_github_oidc",
    "aws_iam_role.deploy": "iam_github_deploy",
    "aws_iam_role.check": "iam_github_check",
    "aws_iam_policy.boundary": "iam_boundary",
}

# Settings of an object that Terraform keeps as resources of their own: type prefix, name, object.
# A name of None means any name.
SUPPORTING = (
    ("aws_s3_bucket_", "main", "s3_main"),
    ("aws_s3_bucket_", "state", "s3_state"),
    ("aws_iam_role_policy", "loader", "iam_loader"),
    ("aws_iam_role_policy", "task_exec", "iam_task_exec"),
    ("aws_iam_role_policy", "deploy", "iam_github_deploy"),
    ("aws_iam_role_policy", "check", "iam_github_check"),
    ("aws_sqs_queue_", "load", "sqs_load"),
    ("aws_sqs_queue_", "failed", "sqs_failed"),
    ("aws_sns_topic_", None, "sns_alerts"),
    ("aws_ecr_", None, "ecr_loader"),
    ("aws_lambda_event_source_mapping", None, "lambda_loader"),
    ("aws_lambda_permission", None, "lambda_loader"),
    ("aws_ecs_cluster_", None, "ecs_cluster"),
    ("aws_vpc_security_group_", None, "security_group"),
    ("aws_security_group_rule", None, "security_group"),
)

BUCKET_ADDRESSES = {"aws_s3_bucket.main", "aws_s3_bucket.state"}
LONG_VALUE = 80


def _plain(address: str) -> str:
    """The address without a count or for_each key."""
    return re.sub(r"\[.*\]$", "", address)


def object_id_for(address: str) -> str | None:
    plain = _plain(address)
    if plain in MAIN_ADDRESSES:
        return MAIN_ADDRESSES[plain]
    kind, _, name = plain.partition(".")
    for prefix, wanted, object_id in SUPPORTING:
        if kind.startswith(prefix) and wanted in (None, name):
            return object_id
    return None


def classify_plans(plans: list[dict]) -> dict:
    missing: set[str] = set()
    differs: dict[str, list[str]] = {}
    changes: dict[str, dict] = {}
    blockers: list[dict] = []
    later: list[str] = []

    for plan in plans:
        planned = _by_address(plan.get("resource_changes"))
        drift = _by_address(plan.get("resource_drift"))
        for address in [*drift, *planned]:
            if object_id_for(address) is None and address not in later:
                later.append(address)

        absent = {
            object_id_for(address)
            for address, change in planned.items()
            if _plain(address) in MAIN_ADDRESSES and change.get("actions") == ["create"]
        }
        missing |= absent - {None}

        for address, change in planned.items():
            object_id = object_id_for(address)
            actions = change.get("actions") or []
            if object_id is None or actions in ([], ["no-op"], ["read"]):
                continue
            if _plain(address) in BUCKET_ADDRESSES and "delete" in actions:
                blockers.append(
                    {"reason": "bucket_would_be_deleted", "detail": f"{object_id} would be deleted or replaced"}
                )
            if object_id in absent:
                continue
            outside = _outside_change(address, drift.get(address), change)
            if outside:
                differs.setdefault(object_id, []).append(outside)
            else:
                _add_change(changes, object_id, address, change)

    for object_id in differs:
        missing.discard(object_id)
        changes.pop(object_id, None)
    differ_list = [
        {"id": object_id, "detail": f"changed outside GitHub: {'; '.join(details)}"}
        for object_id, details in sorted(differs.items())
    ]
    details = {item["id"]: item["detail"] for item in [*differ_list, *changes.values()]}
    status = {
        **{object_id: "connected" for object_id in STEP1_IDS},
        **{object_id: "missing" for object_id in missing},
        **{object_id: "changes" for object_id in changes},
        **{object_id: "differs" for object_id in differs},
    }
    return {
        "objects": [
            {"id": object_id, "status": status[object_id], "detail": details.get(object_id, "")}
            for object_id in STEP1_IDS
        ],
        "connected": sorted(object_id for object_id in STEP1_IDS if status[object_id] == "connected"),
        "missing": sorted(missing),
        "changes": [changes[key] for key in sorted(changes)],
        "differs": differ_list,
        "blockers": blockers,
        "later_step_ignored": later,
    }


def _by_address(items: list[dict] | None) -> dict[str, dict]:
    return {
        item["address"]: item.get("change") or {}
        for item in items or []
        if item.get("address") and not item["address"].startswith("data.")
    }


def _outside_change(address: str, drift: dict | None, change: dict) -> str | None:
    """What someone changed outside GitHub, if deploy would have to undo it.

    Terraform also lists values that AWS fills in by itself. The plan leaves those alone.
    """
    if drift is None:
        return None
    if "delete" in (drift.get("actions") or []):
        return f"{_setting(address)} was deleted"
    drifted, planned = _changed_keys(drift), _changed_keys(change)
    if drifted is None or planned is None:
        return _setting(address)
    shared = sorted(drifted & planned)
    return ", ".join(shared) or None


def _changed_keys(change: dict) -> set[str] | None:
    before, after = change.get("before"), change.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    unknown = change.get("after_unknown") or {}
    keys = {key for key in {*before, *after} if before.get(key) != after.get(key)}
    known = {key for key in keys if unknown.get(key) is not True}
    return known or keys


def _setting(address: str) -> str:
    return _plain(address).partition(".")[0].removeprefix("aws_").replace("_", " ")


def _add_change(changes: dict[str, dict], object_id: str, address: str, change: dict) -> None:
    actions = change["actions"]
    main = _plain(address) in MAIN_ADDRESSES
    if main and "delete" in actions:
        action = "replace" if "create" in actions else "delete"
    else:
        action = "update"
    detail = _describe(address, change)
    if object_id in changes:
        earlier = changes[object_id]
        action = action if earlier["action"] == "update" else earlier["action"]
        detail = f"{earlier['detail']}; {detail}"
    changes[object_id] = {"id": object_id, "action": action, "detail": detail}


def _describe(address: str, change: dict) -> str:
    actions = change["actions"]
    if actions == ["create"]:
        return f"{_setting(address)} is added"
    if actions == ["delete"]:
        return f"{_setting(address)} is removed"
    keys = _changed_keys(change)
    if not keys:
        return f"{_setting(address)} changes"
    before, after = change["before"], change["after"]
    hidden = {
        key
        for marks in (change.get("before_sensitive"), change.get("after_sensitive"), change.get("after_unknown"))
        if isinstance(marks, dict)
        for key, mark in marks.items()
        if mark
    }
    lines = []
    for key in sorted(keys):
        old, new = before.get(key), after.get(key)
        if key not in hidden and _short(old) and _short(new):
            lines.append(f"{key}: {old} to {new}")
        else:
            lines.append(f"{key} changes")
    return ", ".join(lines)


def _short(value) -> bool:
    if isinstance(value, str):
        return 0 < len(value) <= LONG_VALUE and not value.startswith(("{", "["))
    return isinstance(value, (bool, int, float))


def policies_match(left, right) -> bool:
    """List order inside a policy is not a difference."""
    return same_policy(left, right)

