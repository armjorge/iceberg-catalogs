from pathlib import Path


def test_public_ci_has_no_aws_sign_in():
    text = Path(".github/workflows/test.yml").read_text(encoding="utf-8")
    assert "id-token: write" not in text
    assert "iceberg-catalogs-check" not in text
    assert "iceberg-catalogs-deploy" not in text
    assert "role-to-assume" not in text
    assert "configure-aws-credentials" not in text
    assert "pytest" in text
