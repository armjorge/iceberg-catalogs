from tests.helpers import names_for, run_init


def test_reconnect_without_local_setting_uses_parameter_store(aws, boto_clients):
    code, payload = run_init(aws, extra=["--bucket-name", "my-own-bucket"], yes=True)
    assert payload["result"] == "created"
    boto_clients["ssm"].put_parameter(Name="/iceberg-catalogs/bucket-name", Value="my-own-bucket", Type="String")
    aws["settings"].unlink()
    code2, payload2 = run_init(aws, yes=True)
    assert code2 == 0
    assert payload2["result"] == "connected"
    assert payload2["bucket_name"] == "my-own-bucket"


def test_reconnect_reads_trust_and_parameter_store(aws, boto_clients):
    from catalog.cli import main
    import io, json, contextlib, os
    from pathlib import Path

    code, payload = run_init(aws, yes=True)
    assert payload["result"] == "created"
    _acct, main_bucket, _state = names_for(boto_clients)
    boto_clients["ssm"].put_parameter(
        Name="/iceberg-catalogs/bucket-name",
        Value=main_bucket,
        Type="String",
        Overwrite=True,
    )
    if aws["settings"].exists():
        aws["settings"].unlink()
    os.environ["CATALOG_TF_WORKDIR"] = str(Path(aws["tmp"]) / "tf")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code2 = main(["init", "--json"])
    payload2 = json.loads(buf.getvalue().strip().splitlines()[-1])
    assert code2 == 0
    assert payload2["result"] == "connected"
    assert payload2["bucket_name"] == main_bucket
