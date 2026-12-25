"""How check sorts Terraform plans, and how it combines them with live reads."""

from catalog.check.classify import classify_plans, object_id_for
from catalog.check.report import build_report
from catalog.check.run import merge


def _item(address: str, actions: list[str], before=None, after=None, **extra) -> dict:
    return {"address": address, "change": {"actions": actions, "before": before, "after": after, **extra}}


def _live(**lists) -> dict:
    return {"connected": [], "missing": [], "changes": [], "differs": [], "blockers": [], **lists}


def test_supporting_objects_belong_to_their_inventory_object():
    for address, object_id in {
        "aws_s3_bucket_versioning.main": "s3_main",
        "aws_s3_bucket_public_access_block.main": "s3_main",
        "aws_s3_bucket_lifecycle_configuration.main": "s3_main",
        "aws_s3_bucket_versioning.state": "s3_state",
        "aws_iam_role_policy.loader": "iam_loader",
        "aws_iam_role_policy.task_exec": "iam_task_exec",
        "aws_sns_topic_subscription.email": "sns_alerts",
        "aws_ecr_lifecycle_policy.loader": "ecr_loader",
        "aws_lambda_event_source_mapping.load": "lambda_loader",
        'aws_security_group.loader["x"]': "security_group",
    }.items():
        assert object_id_for(address) == object_id, address


def test_versioning_turned_off_outside_is_differs_even_if_the_bucket_exists():
    on, off = {"versioning_configuration": [{"status": "Enabled"}]}, {"versioning_configuration": [{"status": "Suspended"}]}
    planned = classify_plans(
        [
            {
                "resource_drift": [_item("aws_s3_bucket_versioning.main", ["update"], on, off)],
                "resource_changes": [_item("aws_s3_bucket_versioning.main", ["update"], off, on)],
            }
        ]
    )
    merged = merge(_live(connected=["s3_main"]), planned)
    assert merged["connected"] == []
    assert merged["differs"][0]["id"] == "s3_main"
    assert "versioning_configuration" in merged["differs"][0]["detail"]


def test_supporting_object_deleted_outside_is_differs_while_the_bucket_exists():
    planned = classify_plans(
        [
            {
                "resource_drift": [_item("aws_s3_bucket_public_access_block.main", ["delete"], {"bucket": "b"}, None)],
                "resource_changes": [_item("aws_s3_bucket_public_access_block.main", ["create"], None, {"bucket": "b"})],
            }
        ]
    )
    assert [item["id"] for item in planned["differs"]] == ["s3_main"]
    assert planned["missing"] == []


def test_supporting_object_never_created_is_a_change_not_a_missing_bucket():
    planned = classify_plans([{"resource_changes": [_item("aws_s3_bucket_versioning.main", ["create"], None, {})]}])
    assert planned["missing"] == []
    assert planned["changes"][0]["id"] == "s3_main"


def test_values_aws_fills_in_are_not_outside_changes():
    drift = _item("aws_iam_role.loader", ["update"], {"inline_policy": []}, {"inline_policy": [{"name": "loader"}]})
    assert classify_plans([{"resource_drift": [drift], "resource_changes": [_item("aws_iam_role.loader", ["no-op"])]}])[
        "differs"
    ] == []
    release = _item("aws_iam_role.loader", ["update"], {"description": "a"}, {"description": "b"})
    planned = classify_plans([{"resource_drift": [drift], "resource_changes": [release]}])
    assert planned["differs"] == []
    assert planned["changes"][0]["detail"] == "description: a to b"


def test_change_detail_names_the_values_but_hides_sensitive_ones():
    planned = classify_plans(
        [
            {
                "resource_changes": [
                    _item("aws_lambda_function.loader", ["update"], {"image_uri": "x:v1"}, {"image_uri": "x:v2"}),
                    _item(
                        "aws_ssm_parameter.bucket_name",
                        ["update"],
                        {"value": "secret-old"},
                        {"value": "secret-new"},
                        after_sensitive={"value": True},
                    ),
                ]
            }
        ]
    )
    details = {item["id"]: item["detail"] for item in planned["changes"]}
    assert details["lambda_loader"] == "image_uri: x:v1 to x:v2"
    assert details["ssm_bucket_name"] == "value changes"


def test_object_that_exists_without_a_deploy_record_stops():
    planned = classify_plans([{"resource_changes": [_item("aws_sqs_queue.load", ["create"], None, {})]}])
    merged = merge(_live(connected=["sqs_load"]), planned)
    assert merged["missing"] == []
    assert merged["differs"][0]["id"] == "sqs_load"
    assert "no record" in merged["differs"][0]["detail"]


def test_init_rules_decide_for_sign_in_objects():
    """Init would call this connected and never fix it, so check must not block on it."""
    planned = classify_plans(
        [{"resource_changes": [_item("aws_iam_role.deploy", ["update"], {"tags": {"a": "b"}}, {"tags": {}})]}]
    )
    merged = merge(_live(connected=["iam_github_deploy"]), planned)
    assert merged["connected"] == ["iam_github_deploy"]
    assert merged["changes"] == []


def test_removed_object_says_so():
    planned = classify_plans([{"resource_changes": [_item("aws_sqs_queue.failed", ["delete"], {}, None)]}])
    assert planned["changes"][0]["action"] == "delete"


def test_summary_lists_every_object():
    summary = build_report(
        _live(
            missing=["s3_main", "sqs_load"],
            changes=[
                {"id": "lambda_loader", "action": "update", "detail": "image_uri: x:v1 to x:v2"},
                {"id": "iam_boundary", "action": "update", "detail": "added allow x. run `catalog init`"},
            ],
        ),
        pending=["Alert email not confirmed yet"],
    )["summary"]
    for text in ("create 2", "change 1", "s3_main", "sqs_load", "image_uri: x:v1 to x:v2", "catalog init", "Alert email"):
        assert text in summary, text
