"""Description storage, Markdown cleaning, and publish."""

from __future__ import annotations

from pathlib import Path

from catalog.docs.markdown import render_markdown
from catalog.docs.publish import publish_target
from catalog.docs.store import load_description, save_description
from catalog.load.write import load_named_table


def test_markdown_tables_render_and_scripts_are_removed():
    html = render_markdown("| Column | Meaning |\n| --- | --- |\n| order_id | Order id |\n\n<script>alert(1)</script>")
    assert "<table>" in html
    assert "order_id" in html
    assert "<script>" not in html
    assert "alert(1)" not in html or "<script>" not in html


def test_save_and_load_a_table_description(rules_root: Path, local_settings: Path):
    saved = save_description(
        rules_root,
        "retail_logistics.orders",
        "Orders for the synthetic shop.\n\n| Column | Meaning |\n| --- | --- |\n| order_id | Id |",
        [{"column": "order_id", "meaning": "Id"}],
        "https://example.test/orders",
        "first load",
    )
    assert "Orders for the synthetic shop." in saved["markdown"]
    assert saved["dictionary"][0]["column"] == "order_id"
    loaded = load_description(rules_root, "retail_logistics.orders")
    assert "<table>" in loaded["html"]
    assert (rules_root / "descriptions" / "retail_logistics" / "orders.md").is_file()


def test_publish_writes_catalog_docs(rules_root: Path, local_settings: Path):
    save_description(rules_root, "retail_logistics.orders", "Short orders description.")
    result = publish_target(rules_root, "retail_logistics.orders")
    assert result["published"] is True
    rows = load_named_table("retail_logistics", "catalog_docs").scan().to_arrow().to_pylist()
    assert any("Short orders description." in str(row.get("markdown")) for row in rows)
