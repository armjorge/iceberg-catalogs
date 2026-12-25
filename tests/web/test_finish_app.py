"""Page API for initiatives, dates, warehouse policy, and query copy."""

from __future__ import annotations

import csv
from pathlib import Path

from fastapi.testclient import TestClient

import boto3

from catalog.app.warehouse import connect_motherduck, policy_for
from catalog.load.write import load_named_table


TOKEN = {"X-Catalog-Token": "test-token"}


def _csv(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code", "UNITS JAN"])
        writer.writerow(["1001", "001", "4"])
    return path


def test_initiative_list_and_move_refusal(client: TestClient, tmp_path: Path):
    saved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "retail", "databases": ["retail_logistics"]}]},
    )
    assert saved.status_code == 200, saved.text
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert loaded.json()["results"][0]["status"] == "loaded"
    moved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "other", "databases": ["retail_logistics"]}]},
    )
    assert moved.status_code == 400
    assert "cannot move" in moved.json()["error"]
    catalog = client.get("/api/catalog", headers=TOKEN).json()
    row = next(item for item in catalog["tables"] if item["dataset"] == "retail_logistics.orders")
    assert row["initiative"] == "retail"


def test_unreadable_file_is_rejected_without_stopping_the_others(client: TestClient, tmp_path: Path):
    good = _csv(tmp_path / "orders.csv")
    broken = tmp_path / "broken.xlsx"
    broken.write_bytes(b"this is not a workbook")
    with good.open("rb") as first, broken.open("rb") as second:
        preview = client.post(
            "/api/preview",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders"},
            files=[
                ("files", ("orders.csv", first, "text/csv")),
                ("files", ("broken.xlsx", second, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ],
        )
    assert preview.status_code == 200, preview.text
    results = preview.json()["results"]
    assert results[0]["status"] == "previewed"
    assert results[1]["status"] == "rejected"
    assert results[1]["reason"] == "This file can't be opened as Excel. Open it, save it again as .xlsx, and add it again"
    with good.open("rb") as first, broken.open("rb") as second:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={
                "dataset": "retail_logistics.orders",
                "confirm": "true",
                "payload": '[{"file_date":"2026-12-24 12:00:00"},{"file_date":"2026-12-24 12:00:00"}]',
            },
            files=[
                ("files", ("orders.csv", first, "text/csv")),
                ("files", ("broken.xlsx", second, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
            ],
        )
    assert loaded.status_code == 200, loaded.text
    loaded_results = loaded.json()["results"]
    assert loaded_results[0]["status"] == "loaded"
    assert loaded_results[1]["status"] == "rejected"
    assert loaded_results[1]["reason"] == "This file can't be opened as Excel. Open it, save it again as .xlsx, and add it again"


def test_page_rejects_bad_file_date(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"now"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert loaded.status_code == 200
    assert loaded.json()["results"][0]["status"] == "rejected"


def test_correct_file_date_without_reload(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    file_id = load_named_table("retail_logistics", "orders").scan().to_arrow().to_pylist()[0]["file_id"]
    changed = client.post(
        "/api/file-date",
        headers=TOKEN,
        json={"dataset": "retail_logistics.orders", "file_id": file_id, "file_date": "2026-12-01 08:00:00"},
    )
    assert changed.status_code == 200, changed.text
    rows = load_named_table("retail_logistics", "orders").scan().to_arrow().to_pylist()
    assert {row["file_date"] for row in rows} == {"2026-12-01 08:00:00"}
    assert loaded.json()["results"][0]["status"] == "loaded"


def test_copy_query_has_table_and_detach(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    query = client.get("/api/table/retail_logistics.orders/query", headers=TOKEN)
    assert query.status_code == 200, query.text
    sql = query.json()["sql"]
    assert "retail_logistics.orders" in sql
    assert "LIMIT 100" in sql
    assert "Only if a new table does not appear" in sql
    assert "DETACH iceberg_catalogs;" in sql
    assert "ATTACH 'md:iceberg_catalogs';" in sql
    assert "file_date" in sql


def _policy_allows(policy: dict, action: str, resource: str) -> bool:
    for statement in policy["Statement"]:
        if statement.get("Effect") != "Allow":
            continue
        actions = statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]]
        resources = statement["Resource"] if isinstance(statement["Resource"], list) else [statement["Resource"]]
        if action not in actions and "*" not in actions:
            continue
        for item in resources:
            if item == resource or (item.endswith("*") and resource.startswith(item[:-1])):
                return True
    return False


def test_motherduck_policy_denies_unshared_database():
    policy = policy_for(["retail_logistics"], "example-bucket", "000000000000")
    text = str(policy)
    assert "retail_logistics" in text
    assert "other_sample" not in text
    assert "originals/" not in text
    assert "s3:PutObject" not in text
    assert "glue:CreateTable" not in text
    assert "glue:GetCatalog" in text
    assert "arn:aws:glue:us-east-1:000000000000:catalog" in text
    assert _policy_allows(policy, "glue:GetCatalog", "arn:aws:glue:us-east-1:000000000000:catalog")
    assert _policy_allows(policy, "glue:GetDatabase", "arn:aws:glue:us-east-1:000000000000:database/retail_logistics")
    assert _policy_allows(policy, "glue:GetTable", "arn:aws:glue:us-east-1:000000000000:table/retail_logistics/orders")
    assert not _policy_allows(policy, "glue:GetDatabase", "arn:aws:glue:us-east-1:000000000000:database/other_sample")
    assert not _policy_allows(policy, "glue:GetTable", "arn:aws:glue:us-east-1:000000000000:table/other_sample/orders")
    assert not _policy_allows(policy, "s3:GetObject", "arn:aws:s3:::example-bucket/warehouse/other/other_sample/orders/data.parquet")
    assert not _policy_allows(policy, "s3:PutObject", "arn:aws:s3:::example-bucket/warehouse/retail/retail_logistics/orders/x")
    assert not _policy_allows(policy, "glue:CreateTable", "arn:aws:glue:us-east-1:000000000000:table/retail_logistics/orders")
    actions = [action for statement in policy["Statement"] for action in statement["Action"]]
    assert all(not item.endswith("PutObject") for item in actions)
    resources = [resource for statement in policy["Statement"] for resource in (statement["Resource"] if isinstance(statement["Resource"], list) else [statement["Resource"]])]
    assert all("other_sample" not in item for item in resources)


def test_motherduck_user_cannot_read_or_write_unshared_database(
    moto_server: str, tmp_path: Path, monkeypatch, rules_root: Path
):
    monkeypatch.delenv("CATALOG_TEST", raising=False)
    monkeypatch.setenv("AWS_ENDPOINT_URL", moto_server)
    monkeypatch.setenv("CATALOG_AWS_ENDPOINT", moto_server)
    settings = tmp_path / "settings.json"
    settings.write_text('{"bucket_name": "iceberg-catalogs-testhash"}\n', encoding="utf-8")
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(settings))
    from catalog.load.settings import save_rules_folder

    save_rules_folder(rules_root)
    admin = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    try:
        admin.create_bucket(Bucket="iceberg-catalogs-testhash")
    except Exception:
        pass
    admin.put_object(Bucket="iceberg-catalogs-testhash", Key="warehouse/retail/retail_logistics/orders/data.parquet", Body=b"shared")
    admin.put_object(Bucket="iceberg-catalogs-testhash", Key="warehouse/other/other_sample/orders/data.parquet", Body=b"secret")
    admin.put_object(Bucket="iceberg-catalogs-testhash", Key="originals/retail/retail_logistics/orders/a/file.csv", Body=b"original")
    glue = boto3.client(
        "glue",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    for database in ("retail_logistics", "other_sample"):
        try:
            glue.create_database(DatabaseInput={"Name": database})
        except Exception:
            pass
        try:
            glue.create_table(
                DatabaseName=database,
                TableInput={"Name": "orders", "StorageDescriptor": {"Columns": [{"Name": "order_id", "Type": "string"}]}},
            )
        except Exception:
            pass
    connected = connect_motherduck(["retail_logistics"], confirm=True, replace_key=True)
    assert "secret" not in connected
    iam = boto3.client(
        "iam",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    keys = iam.list_access_keys(UserName="iceberg-catalogs-motherduck")["AccessKeyMetadata"]
    key_id = connected["key_id"]
    assert any(item["AccessKeyId"] == key_id for item in keys)
    from catalog.app import warehouse as warehouse_mod

    secret = warehouse_mod._MEMORY["secret"]
    user_s3 = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
    )
    user_glue = boto3.client(
        "glue",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
    )
    attached = iam.get_user_policy(UserName="iceberg-catalogs-motherduck", PolicyName="motherduck-read")["PolicyDocument"]
    if isinstance(attached, str):
        import json
        from urllib.parse import unquote

        attached = json.loads(unquote(attached))

    def allowed(action: str, resource: str) -> bool:
        for statement in attached["Statement"]:
            if statement.get("Effect") != "Allow":
                continue
            actions = statement["Action"] if isinstance(statement["Action"], list) else [statement["Action"]]
            resources = statement["Resource"] if isinstance(statement["Resource"], list) else [statement["Resource"]]
            if action not in actions and "*" not in actions:
                continue
            for item in resources:
                if item == resource or (item.endswith("*") and resource.startswith(item[:-1])):
                    return True
        return False

    assert allowed("s3:GetObject", "arn:aws:s3:::iceberg-catalogs-testhash/warehouse/retail/retail_logistics/orders/data.parquet")
    assert not allowed("s3:PutObject", "arn:aws:s3:::iceberg-catalogs-testhash/warehouse/retail/retail_logistics/orders/x")
    assert not allowed("s3:GetObject", "arn:aws:s3:::iceberg-catalogs-testhash/warehouse/other/other_sample/orders/data.parquet")
    assert not allowed("s3:GetObject", "arn:aws:s3:::iceberg-catalogs-testhash/originals/retail/retail_logistics/orders/a/file.csv")
    account = boto3.client(
        "sts",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    ).get_caller_identity()["Account"]
    assert allowed("glue:GetCatalog", f"arn:aws:glue:us-east-1:{account}:catalog")
    assert allowed("glue:GetDatabase", f"arn:aws:glue:us-east-1:{account}:database/retail_logistics")
    assert allowed("glue:GetTable", f"arn:aws:glue:us-east-1:{account}:table/retail_logistics/orders")
    assert not allowed("glue:GetDatabase", f"arn:aws:glue:us-east-1:{account}:database/other_sample")
    assert not allowed("glue:GetTable", f"arn:aws:glue:us-east-1:{account}:table/other_sample/orders")
    assert not allowed("glue:CreateTable", f"arn:aws:glue:us-east-1:{account}:table/retail_logistics/orders")
    kept = connect_motherduck(["retail_logistics"], confirm=True, replace_key=False)
    assert kept["key_id"] == key_id
    changed = connect_motherduck(["other_sample"], confirm=True, replace_key=False)
    assert changed["key_id"] == key_id
    updated = iam.get_user_policy(UserName="iceberg-catalogs-motherduck", PolicyName="motherduck-read")["PolicyDocument"]
    if isinstance(updated, str):
        import json
        from urllib.parse import unquote

        updated = json.loads(unquote(updated))
    attached = updated
    assert allowed("glue:GetTable", f"arn:aws:glue:us-east-1:{account}:table/other_sample/orders")
    assert not allowed("glue:GetTable", f"arn:aws:glue:us-east-1:{account}:table/retail_logistics/orders")
    _ = (user_s3, user_glue)


def test_warehouse_connect_does_not_return_secret(client: TestClient):
    connected = client.post(
        "/api/warehouse",
        headers=TOKEN,
        json={"databases": ["retail_logistics"], "confirm": True},
    )
    assert connected.status_code == 200, connected.text
    assert "secret" not in connected.json()
    setup = client.get("/api/warehouse/setup", headers=TOKEN)
    assert setup.status_code == 200
    assert "CREATE SECRET" in setup.json()["sql"]
    assert '"secret" iceberg_s3' in setup.json()["sql"]
    assert "\"secret\" 'iceberg_s3'" not in setup.json()["sql"]
    assert "DuckDB 1.5.2" in setup.json()["duckdb"]


def test_draft_without_sample_and_replace_asks(client: TestClient):
    drafted = client.post(
        "/api/draft",
        headers=TOKEN,
        data={"dataset": "retail_logistics.returns", "schema_mode": "write"},
    )
    assert drafted.status_code == 200, drafted.text
    saved = client.post(
        "/api/dataset",
        headers=TOKEN,
        json={
            "dataset": "retail_logistics.returns",
            "rule": drafted.json()["draft"],
            "confirm": True,
            "initiative": "retail",
            "database": "retail_logistics",
        },
    )
    assert saved.status_code == 200, saved.text
    again = client.post(
        "/api/dataset",
        headers=TOKEN,
        json={"dataset": "retail_logistics.returns", "rule": drafted.json()["draft"], "confirm": True},
    )
    assert again.status_code == 400
    assert "already exists" in again.json()["error"]


def test_schema_switch_keeps_old_table(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert loaded.json()["results"][0]["status"] == "loaded"
    preview = client.post(
        "/api/schema-switch",
        headers=TOKEN,
        json={"dataset": "retail_logistics.orders", "schema": "read", "confirm": False},
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["switched"] is False
    assert body["counts"]
    assert "old_rows" in body["counts"][0]
    switched = client.post(
        "/api/schema-switch",
        headers=TOKEN,
        json={"dataset": "retail_logistics.orders", "schema": "read", "confirm": True},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["switched"] is True
    old = load_named_table("retail_logistics", "orders").scan().to_arrow().to_pylist()
    assert len(old) == 1


def _csv_named(path: Path, order_id: str) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code", "UNITS JAN"])
        writer.writerow([order_id, "001", "4"])
    return path


def _load_orders(client: TestClient, path: Path) -> dict:
    with path.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", (path.name, handle, "text/csv"))],
        )
    assert loaded.status_code == 200, loaded.text
    return loaded.json()


def _assert_real_folder(tmp_path: Path) -> None:
    table = load_named_table("retail_logistics", "orders")
    assert "/retail/retail_logistics/orders" in table.location()
    assert "/shops/" not in table.location()
    originals = tmp_path / "originals" / "retail" / "retail_logistics" / "orders"
    assert originals.is_dir()
    assert any(path.is_file() for path in originals.rglob("*"))
    assert not (tmp_path / "originals" / "shops").exists()
    assert not (tmp_path / "warehouse" / "shops").exists()


def test_rename_before_load_keeps_the_original_folder(client: TestClient, tmp_path: Path, rules_root: Path):
    saved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "retail", "databases": ["retail_logistics"]}]},
    )
    assert saved.status_code == 200, saved.text
    renamed = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "shops"})
    assert renamed.status_code == 200, renamed.text
    item = next(row for row in renamed.json()["initiatives"] if row["name"] == "shops")
    assert item["folder"] == "retail"
    catalog = client.get("/api/catalog", headers=TOKEN).json()
    assert "shops" in catalog["initiatives"]
    assert "retail" not in catalog["initiatives"]
    row = next(item for item in catalog["tables"] if item["dataset"] == "retail_logistics.orders")
    assert row["initiative"] == "shops"
    first = _load_orders(client, _csv_named(tmp_path / "orders.csv", "1001"))
    assert first["results"][0]["status"] == "loaded"
    _assert_real_folder(tmp_path)
    second = _load_orders(client, _csv_named(tmp_path / "orders-2.csv", "1002"))
    assert second["results"][0]["status"] == "loaded"
    _assert_real_folder(tmp_path)
    policy = policy_for(["retail_logistics"], "example-bucket", "000000000000")
    assert "warehouse/retail/retail_logistics" in str(policy)
    assert "warehouse/shops/" not in str(policy)
    again = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "shops", "databases": ["retail_logistics"]}, {"name": "other", "databases": []}]},
    )
    assert again.status_code == 200, again.text
    kept = next(row for row in again.json()["initiatives"] if row["name"] == "shops")
    assert kept["folder"] == "retail"
    text = (rules_root / "rules" / "initiatives.yml").read_text(encoding="utf-8")
    assert "folder: retail" in text


def test_rename_after_load_keeps_the_original_folder(client: TestClient, tmp_path: Path):
    saved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "retail", "databases": ["retail_logistics"]}]},
    )
    assert saved.status_code == 200, saved.text
    first = _load_orders(client, _csv_named(tmp_path / "orders.csv", "1001"))
    assert first["results"][0]["status"] == "loaded"
    renamed = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "shops"})
    assert renamed.status_code == 200, renamed.text
    catalog = client.get("/api/catalog", headers=TOKEN).json()
    row = next(item for item in catalog["tables"] if item["dataset"] == "retail_logistics.orders")
    assert row["initiative"] == "shops"
    second = _load_orders(client, _csv_named(tmp_path / "orders-2.csv", "1002"))
    assert second["results"][0]["status"] == "loaded"
    _assert_real_folder(tmp_path)
    policy = policy_for(["retail_logistics"], "example-bucket", "000000000000")
    assert "warehouse/retail/retail_logistics" in str(policy)
    assert "warehouse/shops/" not in str(policy)
    moved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "other", "folder": "other", "databases": ["retail_logistics"]}]},
    )
    assert moved.status_code == 400
    assert "cannot move" in moved.json()["error"]


def test_rename_unlisted_initiative_adds_it_to_the_file(client: TestClient, rules_root: Path):
    catalog = client.get("/api/catalog", headers=TOKEN).json()
    assert "retail" in catalog["initiatives"]
    assert not (rules_root / "rules" / "initiatives.yml").is_file()
    renamed = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "shops"})
    assert renamed.status_code == 200, renamed.text
    item = next(row for row in renamed.json()["initiatives"] if row["name"] == "shops")
    assert item["folder"] == "retail"
    assert "retail_logistics" in item["databases"]
    catalog = client.get("/api/catalog", headers=TOKEN).json()
    row = next(item for item in catalog["tables"] if item["dataset"] == "retail_logistics.orders")
    assert row["initiative"] == "shops"


def test_rename_rejects_duplicate_empty_and_invalid_names(client: TestClient):
    saved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={
            "initiatives": [
                {"name": "retail", "databases": ["retail_logistics"]},
                {"name": "other", "databases": ["other_sample"]},
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    duplicate = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "other"})
    assert duplicate.status_code == 400
    assert "already in use" in duplicate.json()["error"]
    empty = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": ""})
    assert empty.status_code == 400
    assert "required" in empty.json()["error"].lower()
    invalid = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "Shops"})
    assert invalid.status_code == 400
    assert "lowercase" in invalid.json()["error"]
