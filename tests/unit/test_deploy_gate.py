import pytest

from catalog.deploy.gate import plan_has_work, plan_problems, reason_to_stop

GOOD = {
    "workflow": "check",
    "release": "v1",
    "bucket_name": "b",
    "result": "missing",
    "missing": ["sqs_load"],
    "changes": [],
    "differs": [],
    "blockers": [],
}


def _stop(**changes):
    return reason_to_stop({**GOOD, **changes}, release="v1", bucket_name="b")


def test_a_clean_check_lets_deploy_plan():
    assert _stop() is None
    assert _stop(result="connected", missing=[]) is None
    assert _stop(result="changes", changes=[{"id": "lambda_loader"}]) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"result": "differs"},
        {"result": "blocked"},
        {"result": "failed"},
        {"differs": [{"id": "sqs_load"}]},
        {"blockers": [{"reason": "no_default_network"}]},
        {"workflow": "deploy"},
        {"release": "v2"},
        {"bucket_name": "other"},
    ],
)
def test_anything_else_stops(changes):
    assert _stop(**changes)


def test_deploy_waits_for_init():
    assert "catalog init" in _stop(changes=[{"id": "iam_boundary"}])
    assert "catalog init" in _stop(missing=["iam_github_deploy"])


def _plan(address, actions):
    return {"resource_changes": [{"address": address, "change": {"actions": actions}}]}


@pytest.mark.parametrize("actions", [["delete"], ["delete", "create"], ["create", "delete"]])
def test_deleting_or_replacing_a_bucket_is_a_blocker(actions):
    blockers, _ = plan_problems(GOOD, _plan("aws_s3_bucket.main", actions))
    assert blockers


def test_only_listed_changes_are_applied():
    assert plan_problems(GOOD, _plan("aws_sqs_queue.load", ["create"])) == ([], [])
    assert plan_problems(GOOD, _plan("aws_sns_topic.alerts", ["create"])) == ([], ["sns_alerts"])


def test_a_plan_without_actions_changes_nothing():
    assert not plan_has_work({"resource_changes": []})
    assert not plan_has_work(_plan("aws_sqs_queue.load", ["no-op"]))
    assert plan_has_work(_plan("aws_sqs_queue.load", ["update"]))
