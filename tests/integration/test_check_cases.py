"""Whole check runs for the cases a person or an agent must be able to trust."""

import copy
import json

from botocore.exceptions import ClientError

from catalog import aws as aws_mod
from catalog.check.classify import STEP1_IDS
from catalog.policies import extract_contract_policies, render_policy
from tests.helpers import names_for, run_check, run_init


def _ids(items) -> set[str]:
    return {item["id"] for item in items}


def _foreign_bucket(monkeypatch, bucket: str) -> None:
    """Every S3 call on this bucket is refused, as AWS does for a bucket of someone else."""
    real_client = aws_mod.client

    def wrapped(service, profile=None):
        client = real_client(service, profile=profile)
        if service == "s3":

            def refuse(params, **_kwargs):
                if params.get("Bucket") == bucket:
                    raise ClientError(
                        {"Error": {"Code": "403", "Message": "Forbidden"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
                        "HeadBucket",
                    )

            client.meta.events.register("provide-client-params.s3", refuse)
        return client

    monkeypatch.setattr("catalog.check.run.client", wrapped)


def _loader_role(boto_clients, values: dict, applied: dict, live: dict) -> None:
    contract = extract_contract_policies()
    iam = boto_clients["iam"]
    trust = render_policy(contract["loader-trust"], values)
    iam.create_role(
        RoleName="iceberg-catalogs-loader",
        AssumeRolePolicyDocument=json.dumps(trust),
        PermissionsBoundary=f"arn:aws:iam::{values['account-id']}:policy/iceberg-catalogs-boundary",
    )
    iam.put_role_policy(RoleName="iceberg-catalogs-loader", PolicyName="loader", PolicyDocument=json.dumps(live))
    _deploy_record(
        boto_clients,
        values,
        [
            ("aws_iam_role", "loader", {"assume_role_policy": json.dumps(trust)}),
            ("aws_iam_role_policy", "loader", {"policy": json.dumps(applied)}),
        ],
    )


def _deploy_record(boto_clients, values: dict, resources: list[tuple[str, str, dict]]) -> None:
    provider = 'provider["registry.terraform.io/hashicorp/aws"]'
    boto_clients["s3"].put_object(
        Bucket=f"iceberg-catalogs-state-{values['ending']}",
        Key="iceberg-catalogs/deploy.tfstate",
        Body=json.dumps(
            {
                "version": 4,
                "terraform_version": "1.15.0",
                "serial": 1,
                "lineage": "test",
                "outputs": {},
                "resources": [
                    {
                        "mode": "managed",
                        "type": kind,
                        "name": name,
                        "provider": provider,
                        "instances": [{"schema_version": 0, "attributes": attributes}],
                    }
                    for kind, name, attributes in resources
                ],
            }
        ).encode(),
    )


def _values(boto_clients) -> dict:
    account, bucket, _state = names_for(boto_clients)
    return {
        "account-id": account,
        "bucket": bucket,
        "ending": bucket.removeprefix("iceberg-catalogs-"),
        "region": "us-east-1",
    }


def _skip_deploy_plan(monkeypatch) -> None:
    """The deploy Terraform folder has no objects yet, so its plan would delete the record above."""
    monkeypatch.setattr("catalog.check.run.plan_states", lambda **_kwargs: [])


def test_main_bucket_of_someone_else_is_blocked_not_failed(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    _account, bucket, _state = names_for(boto_clients)
    _foreign_bucket(monkeypatch, bucket)
    code, report = run_check(aws, tmp_path)
    assert (code, report["result"]) == (3, "blocked")
    assert [item["reason"] for item in report["blockers"]] == ["bucket_owned_by_other_account"]
    assert "s3_main" not in report["connected"]
    assert "s3_state" in report["connected"]


def test_state_bucket_of_someone_else_is_blocked_not_failed(aws, boto_clients, tmp_path, monkeypatch):
    _account, _bucket, state = names_for(boto_clients)
    _foreign_bucket(monkeypatch, state)
    code, report = run_check(aws, tmp_path)
    assert (code, report["result"]) == (3, "blocked")
    assert report["blockers"][0]["reason"] == "bucket_owned_by_other_account"


def test_check_before_init_reports_everything_missing(aws, tmp_path):
    code, report = run_check(aws, tmp_path)
    assert (code, report["result"]) == (0, "missing")
    assert {"s3_state", "iam_github_deploy", "s3_main", "lambda_loader"} <= set(report["missing"])
    assert "catalog init" in report["summary"]
    assert set(report["missing"]) | set(report["connected"]) == set(STEP1_IDS)


def test_extra_permission_on_a_sign_in_role_is_differs(aws, boto_clients, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    boto_clients["iam"].put_role_policy(
        RoleName="iceberg-catalogs-check",
        PolicyName="added-by-hand",
        PolicyDocument=json.dumps(
            {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]}
        ),
    )
    code, report = run_check(aws, tmp_path)
    assert (code, report["result"]) == (3, "differs")
    assert "added-by-hand" in report["differs"][0]["detail"]
    code, payload = run_init(aws)
    assert (code, payload["result"]) == (3, "differs")


def test_report_and_output_never_show_the_account_number(aws, boto_clients, tmp_path, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    account, _bucket, _state = names_for(boto_clients)
    iam = boto_clients["iam"]
    policy = iam.get_role_policy(RoleName="iceberg-catalogs-check", PolicyName="check")["PolicyDocument"]
    policy["Statement"] = [item for item in policy["Statement"] if item["Sid"] != "ReadAppObjects"]
    iam.put_role_policy(RoleName="iceberg-catalogs-check", PolicyName="check", PolicyDocument=json.dumps(policy))
    capsys.readouterr()
    _code, report = run_check(aws, tmp_path)
    assert report["result"] == "differs"
    assert "sqs:GetQueueUrl" in report["differs"][0]["detail"]
    assert account not in json.dumps(report)
    assert account not in capsys.readouterr().err


def test_new_loader_permissions_in_a_release_are_changes(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    values = _values(boto_clients)
    older = render_policy(extract_contract_policies()["loader-permissions"], values)
    older["Statement"] = older["Statement"][1:]
    _loader_role(boto_clients, values, applied=older, live=older)
    _skip_deploy_plan(monkeypatch)
    _code, report = run_check(aws, tmp_path)
    assert "iam_loader" in _ids(report["changes"])
    assert "iam_loader" not in _ids(report["differs"])
    assert "iam_loader" not in report["connected"]


def test_loader_permissions_edited_by_hand_are_differs(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    values = _values(boto_clients)
    applied = render_policy(extract_contract_policies()["loader-permissions"], values)
    live = copy.deepcopy(applied)
    live["Statement"].append({"Effect": "Allow", "Action": "s3:DeleteObject", "Resource": "*"})
    _loader_role(boto_clients, values, applied=applied, live=live)
    _skip_deploy_plan(monkeypatch)
    _code, report = run_check(aws, tmp_path)
    assert report["result"] == "differs"
    assert "added allow s3:DeleteObject on *" in report["differs"][0]["detail"]


def test_new_bucket_name_in_settings_is_not_an_outside_change(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    values = _values(boto_clients)
    name = "/iceberg-catalogs/bucket-name"
    boto_clients["ssm"].put_parameter(Name=name, Value="old-name", Type="String")
    _deploy_record(boto_clients, values, [("aws_ssm_parameter", "bucket_name", {"value": "old-name"})])
    _skip_deploy_plan(monkeypatch)
    _code, report = run_check(aws, tmp_path)
    assert "ssm_bucket_name" in _ids(report["changes"])
    boto_clients["ssm"].put_parameter(Name=name, Value="edited-by-hand", Type="String", Overwrite=True)
    _code, report = run_check(aws, tmp_path)
    assert "ssm_bucket_name" in _ids(report["differs"])


def test_settings_problems_fail_with_a_clear_message(aws, tmp_path, capsys):
    for changes, words in (
        ({"alert_email": "REPLACE_ALERT_EMAIL"}, "alert_email"),
        ({"aws_account_id": "999999999999"}, "another AWS account"),
        ({"region": "eu-west-1"}, "us-east-1"),
    ):
        capsys.readouterr()
        code, payload = run_check(aws, tmp_path, settings=changes)
        assert (code, payload["result"]) == (1, "failed")
        assert words in capsys.readouterr().err


def test_check_leaves_no_temporary_files(aws, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(scratch))
    _code, report = run_check(aws, tmp_path, workdir=False)
    assert report["result"] == "missing"
    assert list(scratch.iterdir()) == []


def test_real_plan_that_replaces_the_state_bucket_is_a_blocker(aws, boto_clients, tmp_path):
    """Terraform refuses this plan because of prevent_destroy. Check must say why, not fail."""
    from catalog.check.classify import classify_plans
    from catalog.terraform import INIT_DIR, TerraformRunner

    assert run_init(aws, yes=True)[1]["result"] == "created"
    _account, bucket, state = names_for(boto_clients)
    runner = TerraformRunner(
        workdir=tmp_path / "replace",
        module_dir=INIT_DIR,
        backend={"bucket": state, "key": "iceberg-catalogs/init.tfstate", "region": "us-east-1", "use_lockfile": "true"},
        variables={
            "main_bucket_name": bucket,
            "state_bucket_name": "another-state-bucket",
            "github_owner": "example",
            "github_repo": "live",
            "github_owner_id": "11",
            "github_repo_id": "22",
        },
        endpoint_url=aws["endpoint"],
    )
    runner.init()
    inventory = classify_plans([runner.plan_json()])
    assert [item["reason"] for item in inventory["blockers"]] == ["bucket_would_be_deleted"]
