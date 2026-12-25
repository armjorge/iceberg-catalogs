"""Tag rules: at least one database tag, all or any, rename count."""

from __future__ import annotations

from pathlib import Path

import pytest

from catalog.docs.store import DocsError
from catalog.docs.tags import (
    delete_tag,
    filter_tables,
    rename_tag,
    set_database_tags,
    set_table_tags,
    table_tags,
    usage_count,
)


def test_database_without_a_tag_is_refused(rules_root: Path):
    with pytest.raises(DocsError):
        set_database_tags(rules_root, "retail_logistics", [])


def test_filter_all_or_any_across_tables(rules_root: Path):
    set_database_tags(rules_root, "retail_logistics", ["Logistics"])
    set_table_tags(rules_root, "retail_logistics", "orders", ["orders"])
    set_table_tags(rules_root, "retail_logistics", "returns", ["returns"])
    rows = [
        {"dataset": "retail_logistics.orders", "tags": table_tags(rules_root, "retail_logistics", "orders")},
        {"dataset": "retail_logistics.returns", "tags": table_tags(rules_root, "retail_logistics", "returns")},
    ]
    both = filter_tables(rows, ["logistics", "orders"], "all")
    assert [row["dataset"] for row in both] == ["retail_logistics.orders"]
    any_match = filter_tables(rows, ["orders", "returns"], "any")
    assert {row["dataset"] for row in any_match} == {"retail_logistics.orders", "retail_logistics.returns"}


def test_rename_shows_how_many_tables_use_the_tag(rules_root: Path):
    set_database_tags(rules_root, "retail_logistics", ["logistics"])
    set_table_tags(rules_root, "retail_logistics", "orders", ["daily"])
    assert usage_count(rules_root, "daily") == 1
    renamed = rename_tag(rules_root, "daily", "nightly")
    assert renamed == 1
    assert "nightly" in table_tags(rules_root, "retail_logistics", "orders")
    deleted = delete_tag(rules_root, "nightly")
    assert deleted == 1
