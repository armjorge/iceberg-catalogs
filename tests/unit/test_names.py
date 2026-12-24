import hashlib

from catalog.init.names import resolve_bucket_name, unique_ending


ACCOUNT = "123456789012"


def test_flag_beats_local_and_parameter_store():
    source, name = resolve_bucket_name(
        flag="custom-bucket-name",
        local="local-bucket",
        parameter_store="store-bucket",
        account_id=ACCOUNT,
    )
    assert source == "flag"
    assert name == "custom-bucket-name"


def test_local_beats_parameter_store():
    source, name = resolve_bucket_name(
        flag=None,
        local="local-bucket",
        parameter_store="store-bucket",
        account_id=ACCOUNT,
    )
    assert source == "local"
    assert name == "local-bucket"


def test_parameter_store_beats_default():
    source, name = resolve_bucket_name(
        flag=None,
        local=None,
        parameter_store="store-bucket",
        account_id=ACCOUNT,
    )
    assert source == "parameter_store"
    assert name == "store-bucket"


def test_default_uses_hashed_ending_not_account_number():
    source, name = resolve_bucket_name(
        flag=None,
        local=None,
        parameter_store=None,
        account_id=ACCOUNT,
    )
    ending = hashlib.sha256(ACCOUNT.encode()).hexdigest()[:12]
    assert source == "default"
    assert name == f"iceberg-catalogs-{ending}"
    assert ACCOUNT not in name
    assert unique_ending(ACCOUNT) == ending
    assert len(ending) == 12
