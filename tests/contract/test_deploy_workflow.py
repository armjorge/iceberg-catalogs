import re
from pathlib import Path

import yaml

WORKFLOW = Path("templates/live-repo/.github/workflows/deploy.yml")
TEXT = WORKFLOW.read_text(encoding="utf-8")
FLOW = yaml.safe_load(TEXT)


def _jobs() -> dict:
    return FLOW["jobs"]


def _all_steps() -> list:
    steps = []
    for job in _jobs().values():
        steps.extend(job.get("steps") or [])
    return steps


def _step_text() -> str:
    return "\n".join(str(step) for step in _all_steps())


def test_starts_on_main_and_runs_one_at_a_time():
    # YAML reads the key `on` as true.
    assert set(FLOW[True]) == {"push"}
    assert FLOW[True]["push"]["branches"] == ["main"]
    assert FLOW["permissions"] == {"id-token": "write", "contents": "read", "pull-requests": "read"}
    assert FLOW["concurrency"]["cancel-in-progress"] is False
    assert FLOW["concurrency"]["group"]


def test_unmerged_commit_stops_before_signing_in():
    merge = TEXT.lower()
    assert "merged" in merge
    first_aws = min(
        index
        for index, step in enumerate(_all_steps())
        if "configure-aws-credentials" in str(step) or "iceberg-catalogs-check" in str(step)
    )
    merge_step = next(
        index
        for index, step in enumerate(_all_steps())
        if "merged" in str(step).lower() or "pull request" in str(step).lower()
    )
    assert merge_step < first_aws


def test_check_runs_before_deploy_and_again_after():
    text = _step_text()
    assert "catalog check" in text
    assert text.count("catalog check") >= 2
    assert "iceberg-catalogs-check" in TEXT
    assert "iceberg-catalogs-deploy" in TEXT
    roles = re.findall(r"role/(\S+)", TEXT)
    assert "iceberg-catalogs-check" in roles
    assert "iceberg-catalogs-deploy" in roles
    assert roles.index("iceberg-catalogs-check") < roles.index("iceberg-catalogs-deploy")


def test_image_build_matches_the_contract():
    text = TEXT
    assert "linux/amd64" in text
    assert "linux/arm64" in text
    assert "--provenance=false" in text
    assert "iceberg-catalogs-loader" in text
    assert "ecr" in text.lower()


def test_parameter_store_is_written_last_and_the_plan_is_applied_exactly():
    text = TEXT.lower()
    assert "parameter store" in text or "ssm" in text
    assert "last" in text
    assert "catalog deploy" in TEXT or "terraform apply" in TEXT
    assert "aws_access_key_id" not in TEXT.lower()
    assert "aws_secret_access_key" not in TEXT.lower()
    assert "secrets." not in TEXT


def test_private_values_are_masked_in_logs():
    assert "::add-mask::" in TEXT
    assert "aws_account_id" in TEXT
    assert "alert_email" in TEXT


def _step(words: str) -> dict:
    return next(step for step in _all_steps() if words in str(step.get("run", "")))


def test_deploy_can_ask_github_about_the_merge():
    """`catalog deploy` asks GitHub again. Without the token it always stops."""
    assert _step("catalog deploy")["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert '.base.ref == "main"' in _step("gh api")["run"]


def test_the_last_check_confirms_the_deploy():
    commands = [line.strip() for step in _all_steps() for line in str(step.get("run", "")).splitlines()]
    catalog = [line for line in commands if line.startswith("catalog ")]
    assert [line.split(" --settings")[0] for line in catalog] == [
        "catalog check",
        "catalog deploy",
        "catalog check --after-deploy",
    ]


def test_report_is_uploaded_when_a_deploy_fails():
    upload = next(step for step in _all_steps() if "upload-artifact" in str(step.get("uses", "")))
    assert "!cancelled()" in upload["if"]
