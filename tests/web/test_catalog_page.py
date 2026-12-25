"""Catalog grouping, schema-on-read counts, and rename titles."""

from __future__ import annotations

import csv
from pathlib import Path

import yaml
from fastapi.testclient import TestClient
from pyiceberg.schema import Schema
from pyiceberg.types import NestedField, StringType

from catalog.load.write import _ensure_namespace, catalog, load_named_table

TOKEN = {"X-Catalog-Token": "test-token"}
WEB = Path(__file__).resolve().parents[2] / "web"


def _csv(path: Path) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code"])
        writer.writerow(["1001", "001"])
        writer.writerow(["1002", "002"])
    return path


def _load(client: TestClient, path: Path, dataset: str) -> None:
    with path.open("rb") as handle:
        loaded = client.post(
            "/api/stage-load",
            headers=TOKEN,
            data={"dataset": dataset, "confirm": "true", "payload": '[{"file_date":"2026-12-24 12:00:00"}]'},
            files=[("files", (path.name, handle, "text/csv"))],
        )
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["results"][0]["status"] == "loaded"


def test_catalog_groups_by_initiative_and_labels_the_table_page():
    source = (WEB / "app.js").read_text(encoding="utf-8")
    catalog = source.split("function renderCatalog()", 1)[1].split("async function openTable", 1)[0]
    assert "byInitiative" in catalog
    assert "Database:" in catalog
    assert "initiative-section" in catalog
    table = source.split("async function openTable", 1)[1].split("function datasetChoices", 1)[0]
    assert "Initiative" in table
    assert "Database" in table
    assert "Table" in table


def test_schema_on_read_named_table_shows_row_count_and_file_date(
    client: TestClient, tmp_path: Path, rules_root: Path
):
    rule = {
        "dataset": "retail_logistics.visits",
        "schema": "read",
        "stored_table": "visits",
        "stored_info": "visits_sheet_info",
    }
    path = rules_root / "rules" / "retail_logistics" / "visits.yml"
    path.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    sample = _csv(tmp_path / "visits.csv")
    _load(client, sample, "retail_logistics.visits")
    stored = load_named_table("retail_logistics", "visits")
    listing = client.get("/api/catalog", headers=TOKEN)
    assert listing.status_code == 200, listing.text
    row = next(item for item in listing.json()["tables"] if item["dataset"] == "retail_logistics.visits")
    assert row["row_count"] == stored.scan().to_arrow().num_rows
    assert row["row_count"] > 0
    assert row["last_file_date"] == "2026-12-24 12:00:00"
    assert row["last_file"] == "visits.csv"


def test_old_sheet_rows_table_still_shows_row_count_and_file_date(
    client: TestClient, tmp_path: Path, rules_root: Path
):
    rule = {"dataset": "other_sample.legacy", "schema": "read"}
    path = rules_root / "rules" / "other_sample" / "legacy.yml"
    path.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    _ensure_namespace("other_sample")
    names = ("sheet", "row_number", "cells", "file_name", "file_date", "loaded_at", "file_id")
    catalog().create_table(
        "other_sample.sheet_rows",
        schema=Schema(*[NestedField(i, name, StringType(), required=False) for i, name in enumerate(names, start=1)]),
    )
    sample = _csv(tmp_path / "legacy.csv")
    _load(client, sample, "other_sample.legacy")
    stored = load_named_table("other_sample", "sheet_rows")
    listing = client.get("/api/catalog", headers=TOKEN)
    assert listing.status_code == 200, listing.text
    row = next(item for item in listing.json()["tables"] if item["dataset"] == "other_sample.legacy")
    assert row["row_count"] == stored.scan().to_arrow().num_rows
    assert row["row_count"] > 0
    assert row["last_file_date"] == "2026-12-24 12:00:00"
    assert row["last_file"] == "legacy.csv"


def test_catalog_returns_the_new_initiative_name_after_rename(client: TestClient):
    saved = client.post(
        "/api/initiatives",
        headers=TOKEN,
        json={"initiatives": [{"name": "retail", "databases": ["retail_logistics"]}]},
    )
    assert saved.status_code == 200, saved.text
    renamed = client.post("/api/initiatives/rename", headers=TOKEN, json={"old": "retail", "new": "shops"})
    assert renamed.status_code == 200, renamed.text
    listing = client.get("/api/catalog", headers=TOKEN)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert "shops" in body["initiatives"]
    assert "retail" not in body["initiatives"]
    row = next(item for item in body["tables"] if item["dataset"] == "retail_logistics.orders")
    assert row["initiative"] == "shops"
