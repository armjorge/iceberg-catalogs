from catalog.check.report import build_report


def test_mix_of_missing_and_differs_reports_differences_not_create_ready():
    report = build_report(
        {
            "connected": ["s3_state"],
            "missing": ["s3_main", "sqs_load"],
            "changes": [],
            "differs": [{"id": "iam_github_deploy", "detail": "trust was changed outside GitHub"}],
            "blockers": [],
        }
    )
    assert report["result"] == "differs"
    assert report["missing"] == ["s3_main", "sqs_load"]
    assert report["differs"][0]["id"] == "iam_github_deploy"
    assert report["changed"] is False
    assert "create" not in report["summary"].lower() or "nothing" in report["summary"].lower()
