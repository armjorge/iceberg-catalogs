"""Read-only inventory inspection. Reuses init comparison rules."""

from __future__ import annotations

from botocore.exceptions import ClientError

from catalog.aws import REGION, is_not_found
from catalog.init.inventory import (
    BOUNDARY,
    extra_policies,
    inspect_init_inventory,
    permission_delta,
    read_applied,
    same_policy,
)
from catalog.init.names import unique_ending
from catalog.init.session import PrivateRepo
from catalog.policies import extract_contract_policies, render_policy

DEPLOY_STATE_KEY = "iceberg-catalogs/deploy.tfstate"
MISSING_CODES = {
    "QueueDoesNotExist",
    "AWS.SimpleQueueService.NonExistentQueue",
    "ResourceNotFoundException",
    "RepositoryNotFoundException",
    "ClusterNotFoundException",
    "ClusterNotFound",
    "NotFoundException",
    "NoSuchEntity",
    "NotFound",
}


def inspect_inventory(
    *, clients: dict, account_id: str, main_bucket: str, main_is_foreign: bool, state_bucket: str, repo: PrivateRepo
) -> dict:
    ending = unique_ending(account_id)
    init_inventory = inspect_init_inventory(
        s3=clients["s3"],
        iam=clients["iam"],
        account_id=account_id,
        state_bucket=state_bucket,
        main_bucket=main_bucket,
        ending=ending,
        owner=repo.owner,
        repo=repo.repo,
        owner_id=repo.owner_id,
        repo_id=repo.repo_id,
    )
    connected = list(init_inventory.connected)
    missing = list(init_inventory.missing)
    differs = list(init_inventory.differs)
    changes = [
        {"id": item["id"], "action": "update", "detail": f"{'; '.join(item['detail'])}. Run `catalog init`"}
        for item in init_inventory.changes
    ]
    values = {"account-id": account_id, "bucket": main_bucket, "ending": ending, "region": REGION}
    applied = read_applied(clients["s3"], state_bucket, DEPLOY_STATE_KEY) or {}
    pending: list[str] = []
    if main_is_foreign:
        missing.append("s3_main")
    else:
        _exists_or_missing(clients["s3"], "head_bucket", {"Bucket": main_bucket}, "s3_main", connected, missing)
    _inspect_deploy_objects(clients, values, applied, connected, missing, changes, differs, pending)
    _confirm_glue(clients, connected, missing)
    return {
        "connected": sorted(connected),
        "missing": sorted(missing),
        "changes": changes,
        "differs": differs,
        "blockers": [],
        "pending": pending,
    }


def _inspect_deploy_objects(clients, values, applied, connected, missing, changes, differs, pending) -> None:
    _exists_or_missing(clients["sqs"], "get_queue_url", {"QueueName": "iceberg-catalogs-load"}, "sqs_load", connected, missing)
    _exists_or_missing(
        clients["sqs"], "get_queue_url", {"QueueName": "iceberg-catalogs-load-failed"}, "sqs_failed", connected, missing
    )
    _exists_or_missing(
        clients["lambda"], "get_function", {"FunctionName": "iceberg-catalogs-loader"}, "lambda_loader", connected, missing
    )
    _exists_or_missing(
        clients["ecs"],
        "describe_clusters",
        {"clusters": ["iceberg-catalogs"]},
        "ecs_cluster",
        connected,
        missing,
        empty_key="clusters",
    )
    _exists_or_missing(
        clients["ecs"],
        "describe_task_definition",
        {"taskDefinition": "iceberg-catalogs-loader"},
        "ecs_task",
        connected,
        missing,
    )
    _exists_or_missing(
        clients["ecr"],
        "describe_repositories",
        {"repositoryNames": ["iceberg-catalogs-loader"]},
        "ecr_loader",
        connected,
        missing,
    )
    _exists_or_missing(
        clients["sns"], "get_topic_attributes", {"TopicArn": _topic_arn(values)}, "sns_alerts", connected, missing
    )
    _check_logs(clients, connected, missing)
    _exists_or_missing(
        clients["cloudwatch"],
        "describe_alarms",
        {"AlarmNames": ["iceberg-catalogs-load-failed"]},
        "cloudwatch_alarm",
        connected,
        missing,
        empty_key="MetricAlarms",
    )
    _check_budget(clients, values, connected, missing)
    _check_ssm(clients, values, applied, connected, missing, changes, differs)
    _check_security_group(clients, connected, missing, differs)
    _check_loader_roles(clients, values, applied, connected, missing, changes, differs)
    _pending_email(clients, values, pending)


def _is_missing(exc: ClientError) -> bool:
    error = exc.response.get("Error", {})
    code = str(error.get("Code", ""))
    message = str(error.get("Message", "")).lower()
    status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    if code == "ClientException" and "unable to describe task definition" in message:
        return True
    return is_not_found(exc) or code in MISSING_CODES or status == 404


def _exists_or_missing(
    client, method: str, kwargs: dict, object_id: str, connected, missing, empty_key: str | None = None
) -> None:
    try:
        result = getattr(client, method)(**kwargs)
    except ClientError as exc:
        if _is_missing(exc):
            missing.append(object_id)
            return
        raise
    if empty_key is not None:
        items = result.get(empty_key) or []
        if not items or (isinstance(items[0], dict) and items[0].get("status") == "INACTIVE"):
            missing.append(object_id)
            return
    connected.append(object_id)


def _topic_arn(values: dict) -> str:
    return f"arn:aws:sns:{values['region']}:{values['account-id']}:iceberg-catalogs-alerts"


def _check_logs(clients, connected, missing) -> None:
    groups = clients["logs"].describe_log_groups(logGroupNamePrefix="/aws/lambda/iceberg-catalogs-loader")
    ecs = clients["logs"].describe_log_groups(logGroupNamePrefix="/ecs/iceberg-catalogs-loader")
    names = {item.get("logGroupName") for item in (groups.get("logGroups") or []) + (ecs.get("logGroups") or [])}
    if "/aws/lambda/iceberg-catalogs-loader" in names and "/ecs/iceberg-catalogs-loader" in names:
        connected.append("cloudwatch_logs")
    else:
        missing.append("cloudwatch_logs")


def _check_budget(clients, values, connected, missing) -> None:
    try:
        clients["budgets"].describe_budget(AccountId=values["account-id"], BudgetName="iceberg-catalogs-monthly")
    except ClientError as exc:
        if _is_missing(exc):
            missing.append("budgets_alert")
            return
        raise
    connected.append("budgets_alert")


def _check_ssm(clients, values, applied, connected, missing, changes, differs) -> None:
    try:
        value = clients["ssm"].get_parameter(Name="/iceberg-catalogs/bucket-name")["Parameter"]["Value"]
    except ClientError as exc:
        if is_not_found(exc):
            missing.append("ssm_bucket_name")
            return
        raise
    if value == values["bucket"]:
        connected.append("ssm_bucket_name")
    elif value == applied.get("aws_ssm_parameter.bucket_name"):
        changes.append(
            {"id": "ssm_bucket_name", "action": "update", "detail": f"bucket name: {value} to {values['bucket']}"}
        )
    else:
        differs.append({"id": "ssm_bucket_name", "detail": "Parameter Store names a different bucket"})


def _check_security_group(clients, connected, missing, differs) -> None:
    groups = (
        clients["ec2"].describe_security_groups(Filters=[{"Name": "tag:app", "Values": ["iceberg-catalogs"]}]).get(
            "SecurityGroups"
        )
        or []
    )
    if not groups:
        missing.append("security_group")
        return
    if any(group.get("IpPermissions") for group in groups):
        differs.append({"id": "security_group", "detail": "security group allows inbound traffic"})
        return
    connected.append("security_group")


def _check_loader_roles(clients, values, applied, connected, missing, changes, differs) -> None:
    contract = extract_contract_policies()
    iam = clients["iam"]
    for role_name, object_id, policy_name, resource in (
        ("iceberg-catalogs-loader", "iam_loader", "loader", "loader"),
        ("iceberg-catalogs-task-exec", "iam_task_exec", "task-exec", "task_exec"),
    ):
        try:
            role = iam.get_role(RoleName=role_name)["Role"]
        except ClientError as exc:
            if _is_missing(exc):
                missing.append(object_id)
                continue
            raise
        recorded = applied.get(f"aws_iam_role_policy.{resource}")
        try:
            policy = iam.get_role_policy(RoleName=role_name, PolicyName=policy_name)["PolicyDocument"]
        except ClientError as exc:
            if not is_not_found(exc):
                raise
            if recorded:
                detail = f"{role_name} permissions were removed outside GitHub"
                differs.append({"id": object_id, "detail": detail})
            else:
                # An earlier deploy stopped between the role and its permissions.
                missing.append(object_id)
            continue

        outside, requested = [], []
        trust = role["AssumeRolePolicyDocument"]
        if not same_policy(trust, render_policy(contract[f"{policy_name}-trust"], values)):
            unchanged = same_policy(trust, applied.get(f"aws_iam_role.{resource}") or {})
            (requested if unchanged else outside).append("trust changes" if unchanged else "trust does not match")
        boundary = (role.get("PermissionsBoundary") or {}).get("PermissionsBoundaryArn", "")
        if not boundary.endswith(f":policy/{BOUNDARY}"):
            outside.append("the permissions boundary is missing")
        extra = extra_policies(iam, role_name, policy_name)
        if extra:
            outside.append(f"has policies added outside GitHub: {', '.join(extra)}")
        expected = render_policy(contract[f"{policy_name}-permissions"], values)
        if not same_policy(policy, expected):
            if recorded and same_policy(policy, recorded):
                requested += permission_delta(policy, expected) or ["conditions change"]
            else:
                outside += permission_delta(expected, policy) or ["conditions changed"]

        if outside:
            differs.append({"id": object_id, "detail": f"{role_name} was changed outside GitHub: {'; '.join(outside)}"})
        elif requested:
            changes.append({"id": object_id, "action": "update", "detail": "; ".join(requested)})
        else:
            connected.append(object_id)


def _pending_email(clients, values, pending) -> None:
    try:
        subs = clients["sns"].list_subscriptions_by_topic(TopicArn=_topic_arn(values)).get("Subscriptions") or []
    except ClientError as exc:
        if _is_missing(exc):
            return
        raise
    if any(item.get("SubscriptionArn") == "PendingConfirmation" for item in subs):
        pending.append("Alert email not confirmed yet")


def _confirm_glue(clients, connected, missing) -> None:
    try:
        clients["glue"].get_databases()
    except ClientError as exc:
        if _is_missing(exc):
            missing.append("glue_catalog")
            return
        raise
    connected.append("glue_catalog")
