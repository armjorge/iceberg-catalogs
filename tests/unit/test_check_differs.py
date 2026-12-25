import json

from tests.helpers import run_check, run_init


def test_outside_change_is_differs_and_changed_stays_false(aws, boto_clients, tmp_path, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    trust = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Federated": "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"},
                "Action": "sts:AssumeRoleWithWebIdentity",
                "Condition": {
                    "StringEquals": {
                        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
                        "token.actions.githubusercontent.com:sub": "repo:other@1/live@2:ref:refs/heads/main",
                    }
                },
            }
        ],
    }
    boto_clients["iam"].update_assume_role_policy(
        RoleName="iceberg-catalogs-deploy",
        PolicyDocument=json.dumps(trust),
    )
    capsys.readouterr()
    code, report = run_check(aws, tmp_path)
    assert report["result"] == "differs"
    assert report["changed"] is False
    assert any(item["id"] == "iam_github_deploy" and item["detail"] for item in report["differs"])
    assert code == 3
    after = boto_clients["iam"].get_role(RoleName="iceberg-catalogs-deploy")["Role"]["AssumeRolePolicyDocument"]
    assert after == trust or after["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"].startswith(
        "repo:other"
    )


def test_reversed_policy_list_is_not_differs(aws, boto_clients, tmp_path):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    iam = boto_clients["iam"]
    trust = iam.get_role(RoleName="iceberg-catalogs-check")["Role"]["AssumeRolePolicyDocument"]
    trust["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"].reverse()
    iam.update_assume_role_policy(RoleName="iceberg-catalogs-check", PolicyDocument=json.dumps(trust))
    _code, report = run_check(aws, tmp_path)
    assert report["result"] != "differs"
    assert not any(item["id"] == "iam_github_check" for item in report["differs"])
