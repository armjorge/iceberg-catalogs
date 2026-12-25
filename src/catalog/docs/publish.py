"""Publish short descriptions to Glue and full text to catalog_docs."""

from __future__ import annotations

import os

import pyarrow as pa
from pyiceberg.schema import Schema
from pyiceberg.types import NestedField, StringType

from catalog.docs.markdown import short_text
from catalog.docs.store import load_description, load_tags
from catalog.docs.tags import table_tags
from catalog.load.write import _load_or_create, catalog


def docs_schema() -> Schema:
    names = ("kind", "name", "description", "dictionary", "tags", "markdown")
    return Schema(*[NestedField(i, name, StringType(), required=False) for i, name in enumerate(names, start=1)])


def publish_target(folder, target: str) -> dict:
    description = load_description(folder, target)
    database = description["database"]
    table = description["table"] or "_database"
    short = short_text(description["markdown"])
    tags = (
        table_tags(folder, database, description["table"])
        if description["table"]
        else list(load_tags(folder, database).get("database") or [])
    )
    _write_glue_description(database, description["table"], short)
    docs = _load_or_create(database, "catalog_docs", docs_schema())
    docs.append(
        pa.table(
            {
                "kind": ["table" if description["table"] else "database"],
                "name": [table],
                "description": [short],
                "dictionary": [str(description.get("dictionary") or [])],
                "tags": [", ".join(tags)],
                "markdown": [description["markdown"]],
            }
        )
    )
    return {"target": target, "short": short, "published": True}


def _write_glue_description(database: str, table: str | None, short: str) -> None:
    if os.environ.get("CATALOG_TEST") == "1":
        if not table:
            return
        try:
            loaded = catalog().load_table(f"{database}.{table}")
            loaded.properties["description"] = short
        except Exception:
            return
        return
    from catalog.aws import client

    glue = client("glue")
    if table:
        current = glue.get_table(DatabaseName=database, Name=table)["Table"]
        allowed = {
            "Name",
            "Description",
            "Owner",
            "LastAccessTime",
            "LastAnalyzedTime",
            "Retention",
            "StorageDescriptor",
            "PartitionKeys",
            "ViewOriginalText",
            "ViewExpandedText",
            "TableType",
            "Parameters",
            "TargetTable",
        }
        table_input = {key: value for key, value in current.items() if key in allowed}
        table_input["Description"] = short
        glue.update_table(DatabaseName=database, TableInput=table_input)
        return
    glue.update_database(Name=database, DatabaseInput={"Name": database, "Description": short})
