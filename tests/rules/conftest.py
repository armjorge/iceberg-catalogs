"""Fixtures for rule tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml


RULE = {
    "dataset": "retail_logistics.orders",
    "schema": "write",
    "versions": {
        "v1": {
            "sheets": ["Orders"],
            "header_row": 1,
            "columns": [
                {"name": "order_id", "headers": ["Order ID", "ID"], "optional": False},
                {"name": "item_code", "headers": ["Item code"], "optional": False},
            ],
        }
    },
}


@pytest.fixture
def rules_root(tmp_path: Path) -> Path:
    root = tmp_path / "live"
    path = root / "rules" / "retail_logistics" / "orders.yml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(RULE, sort_keys=False), encoding="utf-8")
    return root
