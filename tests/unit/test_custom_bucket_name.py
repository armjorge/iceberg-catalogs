from catalog.policies import extract_contract_policies, render_policy


def test_custom_bucket_appears_in_rendered_policies():
    values = {
        "account-id": "123456789012",
        "bucket": "my-custom-main-bucket",
        "ending": "aaaaaaaaaaaa",
        "region": "us-east-1",
        "owner": "example",
        "repo": "live",
        "owner-id": "11",
        "repo-id": "22",
    }
    policies = extract_contract_policies()
    for key in ("check-permissions", "deploy-permissions", "loader-permissions", "boundary"):
        rendered = render_policy(policies[key], values)
        blob = str(rendered)
        assert "my-custom-main-bucket" in blob
        assert "<bucket>" not in blob
    check = str(render_policy(policies["check-permissions"], values))
    deploy = str(render_policy(policies["deploy-permissions"], values))
    assert "iceberg-catalogs-state-aaaaaaaaaaaa" in check
    assert "iceberg-catalogs-state-aaaaaaaaaaaa" in deploy
    assert "my-custom-main-bucket" not in "iceberg-catalogs-state-aaaaaaaaaaaa"
