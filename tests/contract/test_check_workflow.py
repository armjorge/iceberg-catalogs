import re
from pathlib import Path

import yaml

WORKFLOW = Path("templates/live-repo/.github/workflows/check.yml")
TEXT = WORKFLOW.read_text(encoding="utf-8")
FLOW = yaml.safe_load(TEXT)
STEPS = FLOW["jobs"]["check"]["steps"]


def _position(words: str) -> int:
    return next(index for index, step in enumerate(STEPS) if words in str(step))


def test_starts_and_permissions_match_the_contract():
    # YAML reads the key `on` as true.
    assert set(FLOW[True]) == {"pull_request", "workflow_dispatch"}
    assert FLOW["permissions"] == {"id-token": "write", "contents": "read", "pull-requests": "write"}


def test_uses_only_the_check_role_and_no_saved_keys():
    assert re.findall(r"role/(\S+)", TEXT) == ["iceberg-catalogs-check"]
    assert "aws_access_key_id" not in TEXT.lower()
    assert "aws_secret_access_key" not in TEXT.lower()
    assert "secrets." not in TEXT
    assert "terraform apply" not in TEXT


def test_installs_what_check_needs_before_it_runs():
    """GitHub's Ubuntu image has no Terraform and refuses pip installs into its own Python."""
    check = _position("catalog check")
    assert _position("actions/setup-python") < check
    terraform = STEPS[_position("hashicorp/setup-terraform")]
    assert _position("hashicorp/setup-terraform") < check
    assert terraform["with"]["terraform_wrapper"] is False


def test_report_is_published_even_when_check_finds_a_problem():
    """Check ends with an error on differs and blocked. That is when people need the report."""
    check = _position("catalog check")
    after = STEPS[check + 1 :]
    assert {"summary", "comment", "upload"} == {step["id"] for step in after}
    for step in after:
        assert "!cancelled()" in step["if"], step["name"]
        assert "check-report.json" in step["if"], step["name"]


def test_private_values_are_masked_in_logs():
    assert "::add-mask::" in TEXT
