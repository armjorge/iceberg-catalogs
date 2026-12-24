import json
from pathlib import Path

from catalog.policies import extract_contract_policies, load_policy_file


INIT = Path("infra/terraform/init/policies")


def test_trust_policies_still_match_the_iam_contract():
    contract = extract_contract_policies()
    deploy = load_policy_file(INIT / "deploy-trust.json")
    check = load_policy_file(INIT / "check-trust.json")
    assert deploy == contract["deploy-trust"]
    assert check == contract["check-trust"]
    deploy_sub = deploy["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"]
    check_sub = check["Statement"][0]["Condition"]["StringEquals"]["token.actions.githubusercontent.com:sub"]
    assert deploy_sub == "repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main"
    assert check_sub == [
        "repo:<owner>@<owner-id>/<repo>@<repo-id>:ref:refs/heads/main",
        "repo:<owner>@<owner-id>/<repo>@<repo-id>:pull_request",
    ]
    raw_deploy = json.loads((INIT / "deploy-trust.json").read_text(encoding="utf-8"))
    raw_check = json.loads((INIT / "check-trust.json").read_text(encoding="utf-8"))
    assert raw_deploy == deploy
    assert raw_check == check
