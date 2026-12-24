from tests.helpers import account_id, run_init


def test_oidc_provider_is_reused(aws, boto_clients):
    acct = account_id(boto_clients)
    boto_clients["iam"].create_open_id_connect_provider(
        Url="https://token.actions.githubusercontent.com",
        ClientIDList=["sts.amazonaws.com"],
        ThumbprintList=["6938fd4d98bab03faadb97b34396831e3780aea1"],
    )
    before = boto_clients["iam"].list_open_id_connect_providers()["OpenIDConnectProviderList"]
    code, payload = run_init(aws, yes=True)
    assert code == 0
    assert payload["result"] == "created"
    after = boto_clients["iam"].list_open_id_connect_providers()["OpenIDConnectProviderList"]
    assert len(after) == len(before) == 1
    code2, payload2 = run_init(aws, yes=True)
    assert payload2["result"] == "connected"
    code3, payload3 = run_init(aws, yes=True)
    assert payload3["result"] == "connected"
    final = boto_clients["iam"].list_open_id_connect_providers()["OpenIDConnectProviderList"]
    assert len(final) == 1
    arn = f"arn:aws:iam::{acct}:oidc-provider/token.actions.githubusercontent.com"
    boto_clients["iam"].get_open_id_connect_provider(OpenIDConnectProviderArn=arn)


def test_provider_without_aws_audience_stops(aws, boto_clients):
    boto_clients["iam"].create_open_id_connect_provider(
        Url="https://token.actions.githubusercontent.com",
        ClientIDList=["another-app"],
        ThumbprintList=["6938fd4d98bab03faadb97b34396831e3780aea1"],
    )
    code, payload = run_init(aws, yes=True)
    assert (code, payload["differs"]) == (3, ["iam_github_oidc"])
    assert boto_clients["s3"].list_buckets()["Buckets"] == []
