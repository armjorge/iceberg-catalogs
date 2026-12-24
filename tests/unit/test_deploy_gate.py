from catalog.deploy.gate import may_apply, plan_is_safe


def test_deploy_does_not_apply_when_check_is_differs_or_blocked():
    assert may_apply({"result": "differs", "blockers": []}) is False
    assert may_apply({"result": "blocked", "blockers": [{"reason": "no_default_network"}]}) is False
    assert may_apply({"result": "missing", "blockers": []}) is True
    assert may_apply({"result": "changes", "blockers": []}) is True
    assert may_apply({"result": "connected", "blockers": []}) is True


def test_deploy_does_not_apply_when_the_plan_deletes_or_replaces_a_bucket():
    safe = {
        "resource_changes": [
            {"address": "aws_sqs_queue.load", "change": {"actions": ["create"]}},
            {"address": "aws_s3_bucket.main", "change": {"actions": ["create"]}},
        ]
    }
    assert plan_is_safe(safe) is True
    for actions in (["delete"], ["delete", "create"], ["create", "delete"]):
        plan = {
            "resource_changes": [
                {"address": "aws_s3_bucket.main", "change": {"actions": actions}},
            ]
        }
        assert plan_is_safe(plan) is False
        plan["resource_changes"][0]["address"] = "aws_s3_bucket.state"
        assert plan_is_safe(plan) is False
