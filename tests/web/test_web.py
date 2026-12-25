"""Local page API: token, preview, isolation, and no partial loads."""

from __future__ import annotations

import csv
from pathlib import Path

from fastapi.testclient import TestClient

from catalog.load.rules import load_rule
from catalog.load.write import is_missing_table, load_named_table, record_files_row


def _csv(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code", "UNITS JAN"])
        writer.writerow(["1001", "001", "4"])
        writer.writerow(["1002", "002", "1"])
    return path


def test_request_without_token_is_refused(client: TestClient):
    refused = client.get("/api/status")
    assert refused.status_code == 403
    allowed = client.get("/api/status", headers={"X-Catalog-Token": "test-token"})
    assert allowed.status_code == 200


def test_preview_writes_nothing(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        response = client.post(
            "/api/preview",
            headers={"X-Catalog-Token": "test-token"},
            data={"dataset": "retail_logistics.orders"},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["status"] == "previewed"
    assert body["results"][0]["row_count"] == 2
    originals = tmp_path / "originals"
    assert not originals.exists() or list(originals.rglob("*")) == []
    try:
        load_named_table("retail_logistics", "orders")
        created = True
    except Exception as exc:
        created = False
        assert is_missing_table(exc)
    assert created is False


def test_file_for_one_initiative_never_reaches_another(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers={"X-Catalog-Token": "test-token"},
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", ("orders.csv", handle, "text/csv"))],
        )
    assert loaded.status_code == 200
    assert loaded.json()["results"][0]["status"] == "loaded"
    rows = load_named_table("retail_logistics", "orders").scan().to_arrow().to_pylist()
    assert len(rows) == 2
    try:
        other = load_named_table("other_sample", "orders").scan().to_arrow().to_pylist()
    except Exception as exc:
        assert is_missing_table(exc)
        other = []
    assert other == []


def test_partial_load_is_impossible(client: TestClient, tmp_path: Path):
    bad = tmp_path / "bad.csv"
    with bad.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Nope", "Item code"])
        writer.writerow(["1", "001"])
    good = _csv(tmp_path / "good.csv")
    with bad.open("rb") as bad_handle, good.open("rb") as good_handle:
        loaded = client.post(
            "/api/stage-load",
            headers={"X-Catalog-Token": "test-token"},
            data={
                "dataset": "retail_logistics.orders",
                "confirm": "true",
                "payload": '[{"file_date":"2026-12-24 12:00:00"},{"file_date":"2026-12-24 12:00:00"}]',
            },
            files=[
                ("files", ("bad.csv", bad_handle, "text/csv")),
                ("files", ("good.csv", good_handle, "text/csv")),
            ],
        )
    assert loaded.status_code == 200
    results = {item["file_name"]: item for item in loaded.json()["results"]}
    assert results["bad.csv"]["status"] == "rejected"
    assert results["good.csv"]["status"] == "loaded"
    rows = load_named_table("retail_logistics", "orders").scan().to_arrow().to_pylist()
    assert len(rows) == 2
    assert all(row["file_name"] == "good.csv" for row in rows)


def test_load_without_confirm_writes_nothing(client: TestClient, tmp_path: Path):
    sample = _csv(tmp_path / "orders.csv")
    refused = client.post(
        "/api/load",
        headers={"X-Catalog-Token": "test-token"},
        json={"dataset": "retail_logistics.orders", "confirm": False, "files": [{"path": str(sample), "file_date": "2026-12-24 12:00:00"}]},
    )
    assert refused.status_code == 400
    try:
        load_named_table("retail_logistics", "orders")
        created = True
    except Exception as exc:
        created = False
        assert is_missing_table(exc)
    assert created is False


def _load_csv(
    client: TestClient,
    tmp_path: Path,
    name: str,
    dataset: str,
    rows: list[list[str]] | None = None,
    headers: list[str] | None = None,
) -> None:
    sample = tmp_path / name
    with sample.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers or ["Order ID", "Item code", "UNITS JAN"])
        writer.writerows(rows or [["1001", "001", "4"], ["1002", "002", "1"]])
    with sample.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers={"X-Catalog-Token": "test-token"},
            data={"dataset": dataset, "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", (name, handle, "text/csv"))],
        )
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["results"][0]["status"] == "loaded"


def test_catalog_uses_snapshot_counts_and_table_files(client: TestClient, tmp_path: Path, rules_root: Path):
    _load_csv(client, tmp_path, "orders.csv", "retail_logistics.orders")
    _load_csv(
        client,
        tmp_path,
        "other.csv",
        "other_sample.orders",
        rows=[["1001", "001"], ["1002", "002"]],
        headers=["Order ID", "Item code"],
    )
    record_files_row(
        load_rule(rules_root, "retail_logistics.orders"),
        "other-table.csv",
        "2026-01-01 00:00:00",
        "deadbeef",
        "other-file-id",
        "",
        "",
    )
    listing = client.get("/api/catalog", headers={"X-Catalog-Token": "test-token"})
    assert listing.status_code == 200, listing.text
    rows = {item["dataset"]: item for item in listing.json()["tables"]}
    assert rows["retail_logistics.orders"]["row_count"] == 2
    assert rows["retail_logistics.orders"]["last_file"] == "orders.csv"
    detail = client.get("/api/table/retail_logistics.orders", headers={"X-Catalog-Token": "test-token"})
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["row_count"] == 2
    names = {item["file_name"] for item in body["files"]}
    assert names == {"orders.csv"}
    assert "other-table.csv" not in names
    assert "other.csv" not in names


def test_one_table_error_stays_on_its_row(client: TestClient, tmp_path: Path, monkeypatch):
    _load_csv(client, tmp_path, "orders.csv", "retail_logistics.orders")
    _load_csv(
        client,
        tmp_path,
        "other.csv",
        "other_sample.orders",
        rows=[["1001", "001"], ["1002", "002"]],
        headers=["Order ID", "Item code"],
    )
    original = load_named_table

    def wrapped(database: str, table: str):
        if database == "other_sample" and table == "orders":
            raise RuntimeError("glue timeout")
        return original(database, table)

    monkeypatch.setattr("catalog.app.api.load_named_table", wrapped)
    listing = client.get("/api/catalog", headers={"X-Catalog-Token": "test-token"})
    assert listing.status_code == 200, listing.text
    rows = {item["dataset"]: item for item in listing.json()["tables"]}
    assert rows["other_sample.orders"]["error"] == "glue timeout"
    assert rows["retail_logistics.orders"]["row_count"] == 2
    assert not rows["retail_logistics.orders"]["error"]


def test_xss_cell_is_escaped_in_the_page(client: TestClient, tmp_path: Path):
    payload = "<img src=x onerror=alert(1)>"
    _load_csv(client, tmp_path, "xss.csv", "retail_logistics.orders", [["1001", payload, "4"]])
    detail = client.get("/api/table/retail_logistics.orders", headers={"X-Catalog-Token": "test-token"})
    assert detail.status_code == 200
    assert any(row.get("item_code") == payload for row in detail.json()["rows"])
    script = client.get("/static/app.js")
    assert script.status_code == 200
    source = script.text
    assert "function esc(" in source
    assert "esc(row[name]" in source
    assert "${row[name]" not in source
    assert payload not in source
