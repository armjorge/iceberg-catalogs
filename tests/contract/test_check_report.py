import json
from pathlib import Path

from catalog.check.report import build_report, write_report


REQUIRED_FIELDS = {
    "schema_version",
    "workflow",
    "result",
    "release",
    "bucket_name",
    "connected",
    "missing",
    "changes",
    "differs",
    "blockers",
    "pending",
    "changed",
    "summary",
}


def test_report_fields_match_the_workflow_contract(tmp_path: Path):
    report = build_report(
        {
            "connected": ["s3_state", "iam_github_oidc", "s3_main"],
            "missing": [],
            "changes": [{"id": "lambda_loader", "action": "update", "detail": "Image v0.1.0 to v0.2.0"}],
            "differs": [],
            "blockers": [],
        },
        workflow="check",
        release="v0.2.0",
        bucket_name="iceberg-catalogs-a1b2c3d4e5f6",
        pending=["Alert email not confirmed yet"],
        changed=False,
    )
    assert set(report) == REQUIRED_FIELDS
    assert report["schema_version"] == 1
    assert report["workflow"] == "check"
    assert report["result"] == "changes"
    assert report["changed"] is False
    assert report["changes"][0]["action"] == "update"
    path = tmp_path / "check-report.json"
    write_report(report, path)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["summary"] == report["summary"]
    assert "123456789012" not in path.read_text(encoding="utf-8")
    assert "alerts@" not in path.read_text(encoding="utf-8")


def test_result_priority_is_blocked_then_differs_then_changes_then_missing_then_connected():
    assert (
        build_report(
            {
                "connected": [],
                "missing": ["s3_main"],
                "changes": [{"id": "lambda_loader", "action": "update", "detail": "x"}],
                "differs": [{"id": "iam_github_deploy", "detail": "trust changed"}],
                "blockers": [{"reason": "bucket_would_be_deleted", "detail": "state bucket"}],
            }
        )["result"]
        == "blocked"
    )
    assert (
        build_report(
            {
                "connected": [],
                "missing": ["s3_main"],
                "changes": [{"id": "lambda_loader", "action": "update", "detail": "x"}],
                "differs": [{"id": "iam_github_deploy", "detail": "trust changed"}],
                "blockers": [],
            }
        )["result"]
        == "differs"
    )
    mixed = build_report(
        {
            "connected": ["s3_state"],
            "missing": ["s3_main"],
            "changes": [{"id": "lambda_loader", "action": "update", "detail": "x"}],
            "differs": [],
            "blockers": [],
        }
    )
    assert mixed["result"] == "changes"
    assert mixed["missing"] == ["s3_main"]
    assert build_report({"connected": [], "missing": ["s3_main"], "changes": [], "differs": [], "blockers": []})[
        "result"
    ] == "missing"
    connected = build_report(
        {"connected": ["s3_state"], "missing": [], "changes": [], "differs": [], "blockers": []}
    )
    assert connected["result"] == "connected"
    assert connected["changed"] is False
