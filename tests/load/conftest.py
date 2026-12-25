"""Fixtures for load and upload tests. Does not change the setup harness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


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
        },
        "v2": {
            "sheets": ["Orders"],
            "header_row": 1,
            "columns": [
                {"name": "order_id", "headers": ["Order ID"], "optional": False},
                {"name": "item_code", "headers": ["Item code"], "optional": False},
                {"name": "units", "headers": ["UNITS_JAN"], "optional": True},
                {"name": "store", "headers": ["Store"], "optional": False},
            ],
        },
    },
}


@pytest.fixture
def rules_root(tmp_path: Path) -> Path:
    root = tmp_path / "private"
    rule_path = root / "rules" / "retail_logistics" / "orders.yml"
    rule_path.parent.mkdir(parents=True)
    import yaml

    rule_path.write_text(yaml.safe_dump(ORDERS_RULE, sort_keys=False), encoding="utf-8")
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
    return path
