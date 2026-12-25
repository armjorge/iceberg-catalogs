"""Follow-up load tests: S3/Glue writes, file size, one sheet read, blank rows, and profile schema."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import boto3
import pytest
import yaml
from openpyxl import Workbook

from catalog.cli import main
from catalog.load import match as match_mod
from catalog.load import read as read_mod
from catalog.load import write as write_mod


def _csv(path: Path, headers: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def _xlsx(path: Path, sheets: dict[str, list[list[object]]]) -> Path:
    book = Workbook()
    first = True
    for name, rows in sheets.items():
        ws = book.active if first else book.create_sheet(name)
        first = False
        ws.title = name
        for row in rows:
            ws.append(row)
    book.save(path)
    return path


def _upload(path: Path, rules: Path, dataset: str = "retail_logistics.orders") -> int:
    return main(
        [
            "upload",
            str(path),
            "--dataset",
            dataset,
            "--file-date",
            "2026-12-01",
            "--rules",
            str(rules),
            "--yes",
        ]
    )


@pytest.fixture
def moto_aws(moto_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rules_root: Path):
    monkeypatch.delenv("CATALOG_TEST", raising=False)
    monkeypatch.delenv("CATALOG_WAREHOUSE", raising=False)
    monkeypatch.delenv("CATALOG_SQL_URI", raising=False)
    monkeypatch.delenv("CATALOG_ORIGINALS", raising=False)
    monkeypatch.setenv("AWS_ENDPOINT_URL", moto_server)
    monkeypatch.setenv("CATALOG_AWS_ENDPOINT", moto_server)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"bucket_name": "iceberg-catalogs-testhash"}) + "\n", encoding="utf-8")
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(settings))
    monkeypatch.chdir(tmp_path)
    write_mod._CATALOG = None
    write_mod._PROPS = None
    client = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=moto_server,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    )
    client.create_bucket(Bucket="iceberg-catalogs-testhash")
    return {"endpoint": moto_server, "rules": rules_root, "tmp": tmp_path}


def test_schema_on_write_upload_against_moto_s3_and_glue(
    moto_aws: dict, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(moto_aws["tmp"] / "orders.csv", ["Order ID", "Item code"], [["1", "A"], ["2", "B"]])
    code = _upload(sample, moto_aws["rules"])
    text = capsys.readouterr().out
    assert code == 0, text
    assert "2 rows" in text
    table = write_mod.load_named_table("retail_logistics", "orders")
    assert table.location().startswith("s3://")
    assert table.scan().to_arrow().num_rows == 2
    objects = boto3.client(
        "s3",
        region_name="us-east-1",
        endpoint_url=moto_aws["endpoint"],
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
        aws_session_token="testing",
    ).list_objects_v2(Bucket="iceberg-catalogs-testhash")
    keys = [item["Key"] for item in objects.get("Contents") or []]
    assert any(key.startswith("warehouse/retail/retail_logistics/orders/") for key in keys)
    assert any(key.startswith("originals/retail/retail_logistics/orders/") for key in keys)
    assert not (Path(__file__).resolve().parents[2] / "s3:").exists()


def test_schema_on_read_upload_against_moto_s3_and_glue(
    moto_aws: dict, capsys: pytest.CaptureFixture[str]
):
    rule_path = moto_aws["rules"] / "rules" / "health_demand" / "demand.yml"
    rule_path.parent.mkdir(parents=True, exist_ok=True)
    rule_path.write_text(
        yaml.safe_dump({"dataset": "health_demand.demand", "schema": "read"}, sort_keys=False),
        encoding="utf-8",
    )
    sample = _xlsx(
        moto_aws["tmp"] / "demand.xlsx",
        {"Demand": [["Code", "Qty"], ["001", 4]]},
    )
    code = _upload(sample, moto_aws["rules"], dataset="health_demand.demand")
    text = capsys.readouterr().out
    assert code == 0, text
    table = write_mod.load_named_table("health_demand", "sheet_rows")
    assert table.location().startswith("s3://")
    assert table.scan().to_arrow().num_rows == 2
    assert "2 rows" in text
    assert not (Path(__file__).resolve().parents[2] / "s3:").exists()


def test_table_files_hold_one_hundred_thousand_rows(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    assert write_mod.FILE_ROWS == 100_000
    monkeypatch.setattr(write_mod, "FILE_ROWS", 2)
    sample = _csv(
        tmp_path / "many.csv",
        ["Order ID", "Item code"],
        [["1", "A"], ["2", "B"], ["3", "C"]],
    )
    assert _upload(sample, rules_root) == 0
    parquet = [
        path
        for path in (tmp_path / "warehouse").rglob("*.parquet")
        if "retail_logistics/orders/" in str(path) or "retail_logistics\\orders\\" in str(path)
    ]
    if not parquet:
        parquet = [path for path in (tmp_path / "warehouse").rglob("*.parquet") if "orders" in path.parts]
    assert len(parquet) == 2


def test_column_list_and_header_checks_happen_once_per_file(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    sample = _csv(tmp_path / "once.csv", ["Order ID", "Item code"], [["1", "A"], ["2", "B"]])
    business_calls = {"n": 0}
    date_calls = {"n": 0}
    reads = {"n": 0}
    original_business = write_mod.business_columns
    original_dates = write_mod._date_columns
    original_rows = read_mod.iter_raw_rows

    def count_business(rule):
        if getattr(rule, "_business_columns", None) is None:
            business_calls["n"] += 1
        return original_business(rule)

    def count_dates(rule, version_id):
        cache = getattr(rule, "_date_columns", None) or {}
        if (version_id or "") not in cache:
            date_calls["n"] += 1
        return original_dates(rule, version_id)

    def count_reads(path, sheet):
        reads["n"] += 1
        return original_rows(path, sheet)

    monkeypatch.setattr(write_mod, "business_columns", count_business)
    monkeypatch.setattr(write_mod, "_date_columns", count_dates)
    monkeypatch.setattr(read_mod, "iter_raw_rows", count_reads)
    monkeypatch.setattr(match_mod, "iter_raw_rows", count_reads, raising=False)
    from catalog.load.rules import load_rule
    from catalog.load.match import match_path

    rule = load_rule(rules_root, "retail_logistics.orders")
    reads["n"] = 0
    matched = match_path(sample, rule)
    assert matched.version == "v1"
    assert reads["n"] == 1
    during_write = {"business": 0, "dates": 0}
    original_write = write_mod.write_chunks_then_commit

    def wrapped_write(*args, **kwargs):
        before_business = business_calls["n"]
        before_dates = date_calls["n"]
        result = original_write(*args, **kwargs)
        during_write["business"] = business_calls["n"] - before_business
        during_write["dates"] = date_calls["n"] - before_dates
        return result

    monkeypatch.setattr(write_mod, "write_chunks_then_commit", wrapped_write)
    monkeypatch.setattr("catalog.load.upload.write_chunks_then_commit", wrapped_write)
    assert _upload(sample, rules_root) == 0
    assert during_write["business"] <= 1
    assert during_write["dates"] <= 1
    assert business_calls["n"] == 1
    assert date_calls["n"] <= 1


def test_blank_rows_are_skipped_in_preview_and_load(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(
        tmp_path / "blank.csv",
        ["Order ID", "Item code"],
        [["1", "A"], ["", ""], ["2", "B"]],
    )
    preview = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "retail_logistics.orders",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    preview_text = capsys.readouterr().out
    assert preview == 0
    assert "2 rows" in preview_text
    assert _upload(sample, rules_root) == 0
    load_text = capsys.readouterr().out
    assert "2 rows" in load_text
    table = write_mod.load_named_table("retail_logistics", "orders")
    assert table.scan().to_arrow().num_rows == 2


def test_profile_schema_write_names_columns_and_stops_on_duplicates(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample = _xlsx(
        tmp_path / "profile.xlsx",
        {
            "Orders": [["Código Pedido", "Item code"], ["1", "A"]],
            "Other": [["Ignored"], ["x"]],
        },
    )
    code = main(
        [
            "profile",
            str(sample),
            "--dataset",
            "retail_logistics.draft",
            "--rules",
            str(rules_root),
            "--schema",
            "write",
            "--yes",
        ]
    )
    assert code == 0, capsys.readouterr().out
    saved = yaml.safe_load(
        (rules_root / "rules" / "retail_logistics" / "draft.yml").read_text(encoding="utf-8")
    )
    assert saved["schema"] == "write"
    version = saved["versions"]["v1"]
    assert version["sheets"] == ["Orders"]
    names = [column["name"] for column in version["columns"]]
    headers = [column["headers"][0] for column in version["columns"]]
    assert names == ["codigo_pedido", "item_code"]
    assert headers == ["Código Pedido", "Item code"]

    clash = _xlsx(
        tmp_path / "clash.xlsx",
        {"Orders": [["Order ID", "order-id"], ["1", "2"]]},
    )
    code = main(
        [
            "profile",
            str(clash),
            "--dataset",
            "retail_logistics.clash",
            "--rules",
            str(rules_root),
            "--schema",
            "write",
            "--yes",
        ]
    )
    text = capsys.readouterr().out
    assert code != 0
    assert "Order ID" in text
    assert "order-id" in text
    assert not (rules_root / "rules" / "retail_logistics" / "clash.yml").is_file()
