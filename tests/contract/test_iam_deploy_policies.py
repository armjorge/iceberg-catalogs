from pathlib import Path

from catalog.policies import extract_contract_policies, load_policy_file

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "infra" / "terraform" / "deploy" / "policies"


def test_deploy_policy_files_equal_contract():
    contract = extract_contract_policies()
    mapping = {
        "loader-trust.json": "loader-trust",
        "task-exec-trust.json": "task-exec-trust",
        "loader-permissions.json": "loader-permissions",
        "task-exec-permissions.json": "task-exec-permissions",
    }
    for filename, key in mapping.items():
        assert load_policy_file(DEPLOY / filename) == contract[key]
