from pathlib import Path

from catalog.check.classify import STEP1_IDS, classify_plans


DATA_MODEL_IDS = [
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
]


def test_check_classifies_every_step1_id():
    inventory = classify_plans([{"resource_changes": [], "resource_drift": []}])
    assert list(STEP1_IDS) == DATA_MODEL_IDS
    assert [item["id"] for item in inventory["objects"]] == DATA_MODEL_IDS
    for item in inventory["objects"]:
        assert item["status"] in {"connected", "missing", "changes", "differs"}
        if item["status"] in {"changes", "differs"}:
            assert item["detail"]


def test_later_step_objects_are_ignored():
    inventory = classify_plans(
        [
            {
                "resource_changes": [
                    {
                        "address": "aws_cloudwatch_event_rule.cleanup",
                        "change": {"actions": ["create"]},
                    }
                ],
                "resource_drift": [],
            }
        ]
    )
    assert "aws_cloudwatch_event_rule.cleanup" in inventory["later_step_ignored"]
    assert all(item["id"] in DATA_MODEL_IDS for item in inventory["objects"])


def test_inventory_contract_lists_the_same_ids():
    text = Path("specs/001-init-infrastructure/contracts/inventory-step1.md").read_text(encoding="utf-8")
    for object_id in DATA_MODEL_IDS:
        assert f"`{object_id}`" in text
