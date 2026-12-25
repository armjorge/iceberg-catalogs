from pathlib import Path

from catalog.policies import extract_contract_policies, load_policy_file

ROOT = Path(__file__).resolve().parents[2]
INIT = ROOT / "infra" / "terraform" / "init" / "policies"


def test_init_policy_files_equal_contract():
    contract = extract_contract_policies()
    mapping = {
        "deploy-trust.json": "deploy-trust",
        "check-trust.json": "check-trust",
        "check-permissions.json": "check-permissions",
        "deploy-permissions.json": "deploy-permissions",
        "boundary.json": "boundary",
    }
    for filename, key in mapping.items():
        assert load_policy_file(INIT / filename) == contract[key]
