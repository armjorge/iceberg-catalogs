from tests.helpers import names_for, run_init


def test_decline_creates_nothing(aws, boto_clients, monkeypatch):
    monkeypatch.setenv("CATALOG_ASSUME_NO", "1")
    code, payload = run_init(aws, yes=False)
    assert code == 0
    assert payload["result"] == "declined"
    assert payload["saved_local_setting"] is False
    _acct, main_bucket, state_bucket = names_for(boto_clients)
    buckets = [item["Name"] for item in boto_clients["s3"].list_buckets().get("Buckets", [])]
    assert state_bucket not in buckets
    assert main_bucket not in buckets
    assert not aws["settings"].exists()
