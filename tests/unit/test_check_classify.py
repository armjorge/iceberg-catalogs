from catalog.check.classify import classify_plans, policies_match


def _change(address: str, actions: list[str]) -> dict:
    return {"address": address, "change": {"actions": actions}}


def test_no_op_plan_is_connected():
    inventory = classify_plans(
        [{"resource_changes": [_change("aws_s3_bucket.state", ["no-op"])], "resource_drift": []}]
    )
    state = next(item for item in inventory["objects"] if item["id"] == "s3_state")
    assert state["status"] == "connected"
    assert "s3_state" in inventory["connected"]
    assert inventory["missing"] == []
    assert inventory["changes"] == []
    assert inventory["differs"] == []


def test_create_plan_is_missing():
    inventory = classify_plans(
        [{"resource_changes": [_change("aws_s3_bucket.main", ["create"])], "resource_drift": []}]
    )
    main = next(item for item in inventory["objects"] if item["id"] == "s3_main")
    assert main["status"] == "missing"
    assert "s3_main" in inventory["missing"]


def test_resource_changes_without_drift_are_changes():
    inventory = classify_plans(
        [{"resource_changes": [_change("aws_lambda_function.loader", ["update"])], "resource_drift": []}]
    )
    loader = next(item for item in inventory["objects"] if item["id"] == "lambda_loader")
    assert loader["status"] == "changes"
    assert loader["detail"]
    assert inventory["changes"][0]["id"] == "lambda_loader"
    assert inventory["changes"][0]["action"] == "update"
    assert inventory["differs"] == []


def test_resource_drift_while_object_exists_is_differs():
    inventory = classify_plans(
        [
            {
                "resource_changes": [_change("aws_iam_role.deploy", ["update"])],
                "resource_drift": [_change("aws_iam_role.deploy", ["update"])],
            }
        ]
    )
    deploy = next(item for item in inventory["objects"] if item["id"] == "iam_github_deploy")
    assert deploy["status"] == "differs"
    assert deploy["detail"]
    assert inventory["differs"][0]["id"] == "iam_github_deploy"
    assert inventory["changes"] == []


def test_deleted_object_is_missing_not_differs():
    inventory = classify_plans(
        [
            {
                "resource_changes": [_change("aws_sqs_queue.load", ["create"])],
                "resource_drift": [_change("aws_sqs_queue.load", ["delete"])],
            }
        ]
    )
    assert "sqs_load" in inventory["missing"]
    assert inventory["differs"] == []


def test_policy_list_order_is_not_a_difference():
    left = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": ["b", "a"], "Resource": "*"}],
    }
    right = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": ["a", "b"], "Resource": "*"}],
    }
    assert policies_match(left, right)
