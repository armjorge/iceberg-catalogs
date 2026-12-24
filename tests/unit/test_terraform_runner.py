import os
from pathlib import Path

from catalog.terraform import INIT_DIR, TerraformRunner


def test_terraform_runner_uses_dummy_keys_and_endpoint(tmp_path: Path, aws: dict, monkeypatch):
    monkeypatch.setenv("AWS_PROFILE", "should-not-be-used")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    runner = TerraformRunner(
        workdir=tmp_path / "tf",
        module_dir=INIT_DIR,
        endpoint_url=aws["endpoint"],
        use_local_state=True,
        variables={
            "main_bucket_name": "iceberg-catalogs-aaaaaaaaaaaa",
            "state_bucket_name": "iceberg-catalogs-state-aaaaaaaaaaaa",
            "github_owner": "example",
            "github_repo": "live",
            "github_owner_id": "11",
            "github_repo_id": "22",
        },
    )
    env = runner._env()
    assert env["AWS_ACCESS_KEY_ID"] == "testing"
    assert env["AWS_SECRET_ACCESS_KEY"] == "testing"
    assert env["AWS_ENDPOINT_URL"] == aws["endpoint"]
    assert "AWS_PROFILE" not in env
    runner.init()
    override = (tmp_path / "tf" / "endpoint_override.tf").read_text(encoding="utf-8")
    assert aws["endpoint"] in override
    # A current login profile on the computer must not leak into the test run.
    assert os.environ.get("AWS_PROFILE") == "should-not-be-used"
