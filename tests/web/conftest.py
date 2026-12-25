"""Fixtures for the local catalog page."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from catalog.app.server import create_app
from catalog.load.settings import save_rules_folder

ORDERS_RULE = {
    "dataset": "retail_logistics.orders",
    "schema": "write",
    "ignore_case_and_trim": True,
    "versions": {
        "v1": {
            "sheets": ["Orders"],
            "header_row": 1,
            "columns": [
                {"name": "order_id", "headers": ["Order ID", "order_id"], "optional": False},
                {"name": "item_code", "headers": ["Item code", "ITEM CODE"], "optional": False},
                {"name": "units", "headers": ["UNITS JAN", "UNITS_JAN"], "optional": True},
            ],
        }
    },
}

OTHER_RULE = {
    "dataset": "other_sample.orders",
    "schema": "write",
    "ignore_case_and_trim": True,
    "versions": {
        "v1": {
            "sheets": ["Orders"],
            "header_row": 1,
            "columns": [
                {"name": "order_id", "headers": ["Order ID"], "optional": False},
                {"name": "item_code", "headers": ["Item code"], "optional": False},
            ],
        }
    },
}


@pytest.fixture
def rules_root(tmp_path: Path) -> Path:
    root = tmp_path / "private"
    for dataset, rule in (("retail_logistics/orders.yml", ORDERS_RULE), ("other_sample/orders.yml", OTHER_RULE)):
        path = root / "rules" / dataset
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    return root


@pytest.fixture
def local_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"bucket_name": "iceberg-catalogs-testhash"}, indent=2) + "\n", encoding="utf-8")
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(path))
    monkeypatch.setenv("CATALOG_TEST", "1")
    monkeypatch.setenv("CATALOG_WAREHOUSE", str(tmp_path / "warehouse"))
    monkeypatch.setenv("CATALOG_SQL_URI", f"sqlite:///{tmp_path / 'iceberg.db'}")
    monkeypatch.setenv("CATALOG_ORIGINALS", str(tmp_path / "originals"))
    monkeypatch.setenv("CATALOG_APP_TOKEN", "test-token")
    monkeypatch.setenv("CATALOG_SKIP_GITHUB", "1")
    return path


@pytest.fixture
def client(rules_root: Path, local_settings: Path) -> TestClient:
    save_rules_folder(rules_root)
    from catalog.load import write as write_mod

    write_mod._CATALOG = None
    return TestClient(create_app("test-token"))
