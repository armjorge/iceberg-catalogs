import json

from tests.helpers import run_init


def test_outside_trust_change_reports_differs(aws, boto_clients):
    code, payload = run_init(aws, yes=True)
    assert payload["result"] == "created"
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
    code2, payload2 = run_init(aws, yes=True)
    assert code2 == 3
    assert payload2["result"] == "differs"
    assert "iam_github_deploy" in payload2["differs"]


def _boom(*_args):
    raise AssertionError("init must not ask to undo an outside change")


def test_outside_permission_change_reports_differs(aws, boto_clients, monkeypatch, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    iam = boto_clients["iam"]
    policy = iam.get_role_policy(RoleName="iceberg-catalogs-deploy", PolicyName="deploy")["PolicyDocument"]
    policy["Statement"].append({"Effect": "Allow", "Action": "s3:*", "Resource": "*"})
    iam.put_role_policy(RoleName="iceberg-catalogs-deploy", PolicyName="deploy", PolicyDocument=json.dumps(policy))
    monkeypatch.setattr("builtins.input", _boom)
    capsys.readouterr()

    code, payload = run_init(aws)
    assert (code, payload["result"], payload["differs"]) == (3, "differs", ["iam_github_deploy"])
    assert "added allow s3:* on *" in capsys.readouterr().err
    after = iam.get_role_policy(RoleName="iceberg-catalogs-deploy", PolicyName="deploy")["PolicyDocument"]
    assert after == policy


def test_removed_permissions_report_differs(aws, boto_clients):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    boto_clients["iam"].delete_role_policy(RoleName="iceberg-catalogs-check", PolicyName="check")
    code, payload = run_init(aws, yes=True)
    assert (code, payload["differs"]) == (3, ["iam_github_check"])


def test_same_trust_in_another_order_is_connected(aws, boto_clients):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    iam = boto_clients["iam"]
    trust = iam.get_role(RoleName="iceberg-catalogs-check")["Role"]["AssumeRolePolicyDocument"]
    trust["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"].reverse()
    iam.update_assume_role_policy(RoleName="iceberg-catalogs-check", PolicyDocument=json.dumps(trust))
    assert run_init(aws, yes=True)[1]["result"] == "connected"
