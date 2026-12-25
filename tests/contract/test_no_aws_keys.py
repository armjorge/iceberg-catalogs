from pathlib import Path

KEY_MARKERS = (
    "AKIA",
    "ASIA",
    "aws_secret_access_key:",
    "aws_access_key_id:",
)


def test_no_saved_aws_keys_in_workflows_or_public_files():
    roots = [
        Path(".github/workflows"),
        Path("templates/live-repo"),
    ]
    files = []
    for root in roots:
        files.extend(path for path in root.rglob("*") if path.is_file())
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for marker in KEY_MARKERS:
            assert marker not in text, f"{path} contains {marker}"
        assert "AWS_SECRET_ACCESS_KEY" not in text
        assert "AWS_ACCESS_KEY_ID" not in text
