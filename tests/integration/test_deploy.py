"""Whole deploys against simulated AWS, in the order the workflow runs them."""

import json

import boto3
from botocore.exceptions import ClientError

from catalog.terraform import TerraformError, TerraformRunner
from tests.helpers import names_for, run_check, run_deploy, run_init

RELEASE = "v0.1.0"


def _client(aws, service):
    return boto3.client(
        service,
        region_name="us-east-1",
        endpoint_url=aws["endpoint"],
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )


def _push_image(aws, tag=RELEASE):
    """What the workflow does between the check and deploy."""
    ecr = _client(aws, "ecr")
    try:
        ecr.create_repository(repositoryName="iceberg-catalogs-loader")
    except ecr.exceptions.RepositoryAlreadyExistsException:
        pass
    media = "application/vnd.docker.distribution.manifest.v2+json"
    config = {"mediaType": "application/vnd.docker.container.image.v1+json", "size": 1, "digest": "sha256:" + "0" * 64}
    manifest = json.dumps({"schemaVersion": 2, "mediaType": media, "config": config, "layers": []})
    ecr.put_image(
        repositoryName="iceberg-catalogs-loader", imageManifest=manifest, imageManifestMediaType=media, imageTag=tag
    )


def _parameter(aws):
    try:
        return _client(aws, "ssm").get_parameter(Name="/iceberg-catalogs/bucket-name")["Parameter"]["Value"]
    except ClientError as exc:
        assert exc.response["Error"]["Code"] == "ParameterNotFound"
        return None


def test_first_deploy_creates_everything_and_a_second_changes_nothing(aws, boto_clients, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    assert run_check(aws, tmp_path)[1]["result"] == "missing"
    _push_image(aws)

    code, report = run_deploy(aws, tmp_path)
    assert code == 0, report
    assert (report["workflow"], report["changed"]) == ("deploy", True)
    code, report = run_check(aws, tmp_path, ["--after-deploy"])
    assert (code, report["result"]) == (0, "connected"), report
    assert (report["workflow"], report["changed"]) == ("deploy", True)

    _, main_bucket, _ = names_for(boto_clients)
    assert _parameter(aws) == main_bucket
    rules = boto_clients["s3"].get_bucket_lifecycle_configuration(Bucket=main_bucket)["Rules"]
    assert {rule["Filter"]["Prefix"] for rule in rules} == {"inbox/", "warehouse/"}
    for rule in rules:
        assert "Expiration" not in rule, "current files must never expire"
        assert rule["NoncurrentVersionExpiration"]["NoncurrentDays"] == 30

    assert run_check(aws, tmp_path)[1]["result"] == "connected"
    code, report = run_deploy(aws, tmp_path)
    assert (code, report["changed"]) == (0, False), report


def test_deploy_continues_after_failing_halfway(aws, boto_clients, tmp_path, monkeypatch):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    run_check(aws, tmp_path)
    _push_image(aws)
    real_apply = TerraformRunner.apply_saved_plan

    def apply_part(self, plan_file):
        targets = ["-target=aws_sqs_queue.load", "-target=aws_ecr_repository.loader"]
        self._run(["apply", "-input=false", "-auto-approve", "-no-color", *targets, *self._var_args()])
        raise TerraformError("AWS refused the next object")

    monkeypatch.setattr(TerraformRunner, "apply_saved_plan", apply_part)
    code, payload = run_deploy(aws, tmp_path)
    assert (code, payload["result"], payload["changed"]) == (1, "failed", True)
    assert _parameter(aws) is None

    monkeypatch.setattr(TerraformRunner, "apply_saved_plan", real_apply)
    code, report = run_check(aws, tmp_path)
    assert code == 0 and not report["differs"], report
    assert run_deploy(aws, tmp_path)[0] == 0
    assert run_check(aws, tmp_path, ["--after-deploy"])[0] == 0


def test_a_repository_left_by_a_failed_image_build_does_not_block(aws, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    _client(aws, "ecr").create_repository(repositoryName="iceberg-catalogs-loader")
    code, report = run_check(aws, tmp_path)
    assert (code, report["result"]) == (0, "changes"), report
    code, payload = run_deploy(aws, tmp_path)
    assert (code, payload["changed"]) == (1, False), "there is no image yet"
    run_check(aws, tmp_path)
    _push_image(aws)
    assert run_deploy(aws, tmp_path)[0] == 0


def test_deploy_needs_a_fresh_check_of_the_same_release(aws, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    _push_image(aws)
    assert run_deploy(aws, tmp_path)[0] == 1
    run_check(aws, tmp_path, settings={"release": "v0.0.9"})
    assert run_deploy(aws, tmp_path)[0] == 1
    assert _parameter(aws) is None


def test_deploy_stops_if_aws_changed_after_the_check(aws, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    run_check(aws, tmp_path)
    _push_image(aws)
    assert run_deploy(aws, tmp_path)[0] == 0
    assert run_check(aws, tmp_path)[1]["result"] == "connected"
    sqs = _client(aws, "sqs")
    url = sqs.get_queue_url(QueueName="iceberg-catalogs-load")["QueueUrl"]
    sqs.set_queue_attributes(QueueUrl=url, Attributes={"VisibilityTimeout": "7"})
    code, payload = run_deploy(aws, tmp_path)
    assert (code, payload["changed"]) == (1, False)
    assert sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]["VisibilityTimeout"] == "7"


def test_after_deploy_fails_unless_everything_is_connected(aws, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    code, report = run_check(aws, tmp_path, ["--after-deploy"])
    assert (code, report["result"]) == (1, "missing")
