from botocore.exceptions import ClientError

from tests.helpers import run_check, run_init


def _snapshot(boto_clients) -> dict:
    iam = boto_clients["iam"]
    s3 = boto_clients["s3"]
    return {
        "buckets": sorted(item["Name"] for item in s3.list_buckets().get("Buckets", [])),
        "roles": sorted(role["RoleName"] for role in iam.list_roles()["Roles"]),
        "policies": sorted(p["PolicyName"] for p in iam.list_policies(Scope="Local")["Policies"]),
        "deploy_trust": iam.get_role(RoleName="iceberg-catalogs-deploy")["Role"]["AssumeRolePolicyDocument"],
        "check_policy": iam.get_role_policy(RoleName="iceberg-catalogs-check", PolicyName="check")["PolicyDocument"],
    }


def test_check_never_writes_aws_and_changed_is_false(aws, boto_clients, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    before = _snapshot(boto_clients)
    code, report = run_check(aws, tmp_path)
    after = _snapshot(boto_clients)
    assert after == before, report
    assert report.get("result") != "failed", report
    assert report["changed"] is False
    assert report["workflow"] == "check"
    assert "s3_state" in report["connected"]
    assert "s3_main" in report["missing"]
    assert code in {0, 3}


def test_denied_read_is_failed_never_missing(aws, tmp_path, monkeypatch, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    from catalog import aws as aws_mod

    real_client = aws_mod.client

    def wrapped(service, profile=None):
        client = real_client(service, profile=profile)
        if service != "iam":
            return client

        def get_role(**kwargs):
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "denied"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
                "GetRole",
            )

        client.get_role = get_role
        return client

    monkeypatch.setattr("catalog.aws.client", wrapped)
    monkeypatch.setattr("catalog.check.run.client", wrapped)
    monkeypatch.setattr("catalog.init.session.client", wrapped)

    code, payload = run_check(aws, tmp_path)
    assert (code, payload["result"]) == (1, "failed")
    assert "GetRole" in capsys.readouterr().err
    assert not (tmp_path / "check-report.json").exists()
