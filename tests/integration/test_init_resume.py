from botocore.exceptions import ClientError

from catalog.init.bootstrap import ensure_state_bucket
from catalog.terraform import TerraformError, TerraformRunner
from tests.helpers import names_for, run_init


def test_resume_after_state_bucket_exists(aws, boto_clients):
    _acct, _main, state_bucket = names_for(boto_clients)
    ensure_state_bucket(boto_clients["s3"], state_bucket)
    code, payload = run_init(aws, yes=True)
    assert code == 0
    assert payload["result"] == "created"
    roles = {role["RoleName"] for role in boto_clients["iam"].list_roles()["Roles"]}
    assert "iceberg-catalogs-deploy" in roles
    buckets = [item["Name"] for item in boto_clients["s3"].list_buckets().get("Buckets", [])]
    assert buckets.count(state_bucket) == 1


def test_resume_when_bucket_was_never_protected(aws, boto_clients):
    _acct, _main, state_bucket = names_for(boto_clients)
    boto_clients["s3"].create_bucket(Bucket=state_bucket)
    code, payload = run_init(aws, yes=True)
    assert (code, payload["result"]) == (0, "created")
    assert boto_clients["s3"].get_bucket_versioning(Bucket=state_bucket)["Status"] == "Enabled"
    assert run_init(aws, yes=True)[1]["result"] == "connected"


def test_resume_when_role_has_no_permissions_yet(aws, boto_clients, monkeypatch):
    # First run stops after the roles exist but before their permissions do.
    def stop_early(self):
        for name in ("deploy", "check"):
            self._run(["apply", "-input=false", "-auto-approve", *self._var_args(), f"-target=aws_iam_role.{name}"])
        raise TerraformError("connection lost")

    with monkeypatch.context() as patch:
        patch.setattr(TerraformRunner, "apply", stop_early)
        code, payload = run_init(aws, yes=True)
    assert (code, payload["result"]) == (1, "failed")
    assert not aws["settings"].exists()

    code, payload = run_init(aws, yes=True)
    assert (code, payload["result"]) == (0, "created")
    assert run_init(aws, yes=True)[1]["result"] == "connected"


def test_denied_read_is_not_missing(aws, boto_clients, monkeypatch):
    import catalog.init.run as run

    real = run.client

    def denied(service, **kwargs):
        made = real(service, **kwargs)
        if service == "iam":
            def get_policy(**_kwargs):
                raise ClientError({"Error": {"Code": "AccessDenied", "Message": "no"}}, "GetPolicy")

            made.get_policy = get_policy
        return made

    monkeypatch.setattr(run, "client", denied)
    code, payload = run_init(aws, yes=True)
    assert (code, payload["result"]) == (1, "failed")
    assert boto_clients["s3"].list_buckets()["Buckets"] == []
