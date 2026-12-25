"""Local page API: token, preview, isolation, and no partial loads."""

from __future__ import annotations

import csv
from pathlib import Path

from fastapi.testclient import TestClient

from catalog.load.write import is_missing_table, load_named_table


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
            data={"dataset": "retail_logistics.orders", "confirm": "true", "payload": '[{"file_date":"now"}]'},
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
                "payload": '[{"file_date":"now"},{"file_date":"now"}]',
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
        json={"dataset": "retail_logistics.orders", "confirm": False, "files": [{"path": str(sample), "file_date": "now"}]},
    )
    assert refused.status_code == 400
    try:
        load_named_table("retail_logistics", "orders")
        created = True
    except Exception as exc:
        created = False
        assert is_missing_table(exc)
    assert created is False
