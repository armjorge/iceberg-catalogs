from catalog.init.inventory import INIT_IDS


def test_init_inventory_ids_match_contract():
    assert INIT_IDS == (
        "s3_state",
        "iam_github_oidc",
        "iam_github_deploy",
        "iam_github_check",
        "iam_boundary",
    )
