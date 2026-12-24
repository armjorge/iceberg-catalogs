import pytest
from botocore.exceptions import ClientError

from catalog.terraform import TerraformError, TerraformRunner
from tests.helpers import run_deploy, run_init


def test_failed_deploy_leaves_parameter_store_absent(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"

    def fail_before_apply(self, plan_file):
        raise TerraformError("forced failure before Parameter Store")

    monkeypatch.setattr(TerraformRunner, "apply_saved_plan", fail_before_apply)
    code, payload = run_deploy(aws, tmp_path)
    assert code != 0
    assert payload.get("changed") is False
    with pytest.raises(ClientError) as caught:
        boto_clients["ssm"].get_parameter(Name="/iceberg-catalogs/bucket-name")
    assert caught.value.response["Error"]["Code"] == "ParameterNotFound"
