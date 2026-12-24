from catalog.check.classify import classify_plans
from catalog.check.report import build_report


def _plan(address: str, actions: list[str]) -> dict:
    return {"resource_changes": [{"address": address, "change": {"actions": actions}}], "resource_drift": []}


def test_delete_or_replace_of_either_bucket_is_blocked():
    for address, object_id in (("aws_s3_bucket.main", "s3_main"), ("aws_s3_bucket.state", "s3_state")):
        for actions in (["delete"], ["delete", "create"]):
            inventory = classify_plans([_plan(address, actions)])
            assert any(item["reason"] == "bucket_would_be_deleted" for item in inventory["blockers"])
            report = build_report(inventory)
            assert report["result"] == "blocked"
            assert any(item["reason"] == "bucket_would_be_deleted" for item in report["blockers"])
            assert object_id
