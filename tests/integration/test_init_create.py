from botocore.exceptions import ClientError

from tests.helpers import names_for, run_init


def test_init_creates_only_sign_in_objects(aws, boto_clients):
    code, payload = run_init(aws, yes=True)
    assert code == 0
    assert payload["result"] == "created"
    assert payload["saved_local_setting"] is True
    _acct, main_bucket, state_bucket = names_for(boto_clients)
    boto_clients["s3"].head_bucket(Bucket=state_bucket)
    buckets = [item["Name"] for item in boto_clients["s3"].list_buckets().get("Buckets", [])]
    assert state_bucket in buckets
    assert main_bucket not in buckets
    roles = {role["RoleName"] for role in boto_clients["iam"].list_roles()["Roles"]}
    assert "iceberg-catalogs-deploy" in roles
    assert "iceberg-catalogs-check" in roles
    assert "iceberg-catalogs-loader" not in roles
    policies = {p["PolicyName"] for p in boto_clients["iam"].list_policies(Scope="Local")["Policies"]}
    assert "iceberg-catalogs-boundary" in policies
    providers = boto_clients["iam"].list_open_id_connect_providers()["OpenIDConnectProviderList"]
    assert providers
    try:
        boto_clients["ssm"].get_parameter(Name="/iceberg-catalogs/bucket-name")
        raise AssertionError("init must not write Parameter Store")
    except ClientError:
        pass
