"""Write originals and one Iceberg commit per file."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import ClientError
from pyiceberg.catalog import load_catalog
from pyiceberg.exceptions import NamespaceAlreadyExistsError, NoSuchTableError
from pyiceberg.expressions import EqualTo
from pyiceberg.schema import Schema
from pyiceberg.types import NestedField, StringType

from catalog.aws import REGION, endpoint_url, session
from catalog.init.settings import read_local_bucket
from catalog.load.rules import DatasetRule, initiative_folder_of, load_rule, split_dataset
from catalog.load.text import to_text

TRACE = ("file_name", "file_date", "loaded_at", "file_id")
READ_ROW_COLUMNS = ("sheet", "row_number", "cells")
READ_INFO_COLUMNS = ("sheet", "kind", "row_number", "details")
NOT_FOUND_CODES = {"404", "NotFound", "NoSuchEntity", "EntityNotFoundException", "NoSuchTable"}

FILE_ROWS = 100_000
_CATALOG = None
_PROPS: dict[str, str] | None = None


def fingerprint_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def business_columns(rule: DatasetRule) -> list[str]:
    cached = getattr(rule, "_business_columns", None)
    if cached is not None:
        return list(cached)
    names: list[str] = []
    for version in rule.versions:
        for column in version.columns:
            if column.name and column.name not in names and column.name != "needs_a_name":
                names.append(column.name)
    for condition in rule.conditions:
        target = str(condition.get("write_column") or condition.get("target") or "")
        if target and target not in names:
            names.append(target)
    rule._business_columns = names
    return list(names)


def _schema_for(names: list[str]) -> Schema:
    return Schema(*[NestedField(i, name, StringType(), required=False) for i, name in enumerate(names, start=1)])


def table_schema(rule: DatasetRule) -> Schema:
    if rule.schema == "read":
        return _schema_for(list(READ_ROW_COLUMNS) + list(TRACE))
    return _schema_for(business_columns(rule) + list(TRACE))


def sheet_info_schema() -> Schema:
    return _schema_for(list(READ_INFO_COLUMNS) + list(TRACE))


def files_schema() -> Schema:
    names = ("file_name", "file_date", "source_url", "notes", "fingerprint", "file_id", "left_out")
    return _schema_for(list(names))


def _table_exists(database: str, table: str) -> bool:
    try:
        load_named_table(database, table)
        return True
    except Exception as exc:
        if is_missing_table(exc):
            return False
        raise


def read_storage(rule: DatasetRule) -> tuple[str, str]:
    database, table = split_dataset(rule.dataset)
    if rule.stored_table:
        info = rule.stored_info or (
            "sheet_info" if rule.stored_table == "sheet_rows" else f"{rule.stored_table}_sheet_info"
        )
        return rule.stored_table, info
    if table == "sheet_rows":
        return "sheet_rows", "sheet_info"
    if _table_exists(database, table):
        return table, f"{table}_sheet_info"
    if _table_exists(database, "sheet_rows") and not rule.stored_table:
        return "sheet_rows", "sheet_info"
    return table, f"{table}_sheet_info"


def iceberg_aws_properties() -> dict[str, str]:
    creds = session().get_credentials()
    if creds is None:
        raise RuntimeError("no current aws login session")
    frozen = creds.get_frozen_credentials()
    props = {
        "glue.region": REGION,
        "glue.access-key-id": frozen.access_key,
        "glue.secret-access-key": frozen.secret_key,
        "s3.region": REGION,
        "s3.access-key-id": frozen.access_key,
        "s3.secret-access-key": frozen.secret_key,
        "s3.session-token": frozen.token or "",
        "client.region": REGION,
        "client.access-key-id": frozen.access_key,
        "client.secret-access-key": frozen.secret_key,
        "client.session-token": frozen.token or "",
    }
    if frozen.token:
        props["glue.session-token"] = frozen.token
    endpoint = endpoint_url()
    if endpoint:
        props["s3.endpoint"] = endpoint
        props["glue.endpoint"] = endpoint
    return props


def refresh_credentials() -> dict[str, str]:
    global _CATALOG, _PROPS
    _PROPS = iceberg_aws_properties()
    _CATALOG = None
    return _PROPS


def main_bucket() -> str:
    name = read_local_bucket()
    if not name:
        raise RuntimeError("the main bucket name is missing from local settings")
    return name


def warehouse_root() -> str:
    if os.environ.get("CATALOG_TEST") == "1":
        warehouse = os.environ["CATALOG_WAREHOUSE"]
        Path(warehouse).mkdir(parents=True, exist_ok=True)
        return Path(warehouse).resolve().as_uri()
    return f"s3://{main_bucket()}/warehouse"


def table_location(database: str, table: str) -> str:
    root = warehouse_root().rstrip("/")
    return f"{root}/{initiative_folder_of(database)}/{database}/{table}"


def catalog():
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    if os.environ.get("CATALOG_TEST") == "1":
        uri = os.environ["CATALOG_SQL_URI"]
        _CATALOG = load_catalog("test", **{"type": "sql", "uri": uri, "warehouse": warehouse_root()})
        return _CATALOG
    props = _PROPS or refresh_credentials()
    _CATALOG = load_catalog(
        "glue",
        **{
            "type": "glue",
            "warehouse": warehouse_root(),
            **props,
        },
    )
    return _CATALOG


def is_missing_table(exc: BaseException) -> bool:
    if isinstance(exc, NoSuchTableError):
        return True
    if isinstance(exc, ClientError):
        code = str(exc.response.get("Error", {}).get("Code", ""))
        return code in NOT_FOUND_CODES
    return False


def _ensure_namespace(database: str) -> None:
    try:
        catalog().create_namespace(database)
    except NamespaceAlreadyExistsError:
        return


def _load_or_create(database: str, table: str, schema: Schema):
    _ensure_namespace(database)
    ident = f"{database}.{table}"
    try:
        loaded = catalog().load_table(ident)
    except Exception as exc:
        if not is_missing_table(exc):
            raise
        loaded = catalog().create_table(ident, schema=schema, location=table_location(database, table))
    return loaded


def ensure_table(rule: DatasetRule):
    database, table = split_dataset(rule.dataset)
    if rule.schema == "read":
        stored, _info = read_storage(rule)
        loaded = _load_or_create(database, stored, table_schema(rule))
        return _evolve(loaded, list(READ_ROW_COLUMNS) + list(TRACE))
    loaded = _load_or_create(database, table, table_schema(rule))
    return _evolve(loaded, business_columns(rule) + list(TRACE))


def _evolve(table, names: list[str]):
    existing = {field.name for field in table.schema().fields}
    missing = [name for name in names if name not in existing]
    if not missing:
        return table
    with table.update_schema() as update:
        for name in missing:
            update.add_column(name, StringType(), required=False)
    ident = table.name()
    if isinstance(ident, tuple):
        ident = ".".join(ident)
    return catalog().load_table(ident)


def ensure_sheet_info(rule: DatasetRule):
    database, _table = split_dataset(rule.dataset)
    _stored, info = read_storage(rule)
    loaded = _load_or_create(database, info, sheet_info_schema())
    return _evolve(loaded, list(READ_INFO_COLUMNS) + list(TRACE))


def ensure_files_table(rule: DatasetRule):
    database, _table = split_dataset(rule.dataset)
    loaded = _load_or_create(database, "files", files_schema())
    return _evolve(loaded, ["file_name", "file_date", "source_url", "notes", "fingerprint", "file_id", "left_out"])


def load_named_table(database: str, table: str):
    return catalog().load_table(f"{database}.{table}")


def load_rule_for_tests(folder: Path, dataset: str) -> DatasetRule:
    return load_rule(folder, dataset)


def _snapshot_props(table) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for snap in table.metadata.snapshots:
        summary = snap.summary
        if summary is None:
            continue
        props = dict(summary.additional_properties)
        if "fingerprint" in summary:
            props["fingerprint"] = summary["fingerprint"]
        if "file_id" in summary:
            props["file_id"] = summary["file_id"]
        found.append(props)
    return found


def already_loaded(rule: DatasetRule, fingerprint: str) -> bool:
    table = ensure_table(rule)
    for props in _snapshot_props(table):
        if props.get("fingerprint") == fingerprint:
            return True
    return False


def originals_root() -> Path | None:
    value = os.environ.get("CATALOG_ORIGINALS")
    return Path(value) if value else None


def original_key(rule: DatasetRule, file_id: str, name: str) -> str:
    database, table = split_dataset(rule.dataset)
    stored_table = read_storage(rule)[0] if rule.schema == "read" else table
    return f"originals/{initiative_folder_of(database)}/{database}/{stored_table}/{file_id}/{name}"


def save_original(path: Path, rule: DatasetRule, file_id: str) -> Path:
    key = original_key(rule, file_id, path.name)
    root = originals_root()
    if root is not None:
        target = root / Path(key).relative_to("originals")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        return target
    from catalog.aws import client

    client("s3").upload_file(str(path), main_bucket(), key)
    return Path(key)


def _date_columns(rule: DatasetRule, version_id: str | None) -> set[str]:
    cache = getattr(rule, "_date_columns", None)
    if cache is None:
        cache = {}
        rule._date_columns = cache
    key = version_id or ""
    if key in cache:
        return set(cache[key])
    names: set[str] = set()
    for version in rule.versions:
        if version_id and version.id != version_id:
            continue
        for column in version.columns:
            if column.date:
                names.add(column.name)
    cache[key] = names
    return set(names)


def _row_dict(
    mapping: dict[str, int],
    raw: list[object],
    names: list[str],
    dates: set[str],
    trim: bool,
    file_name: str,
    file_date: str,
    loaded_at: str,
    file_id: str,
) -> dict[str, str]:
    row = {name: "" for name in names}
    for name, index in mapping.items():
        value = raw[index] if index < len(raw) else ""
        row[name] = to_text(value, trim=trim, as_date=name in dates)
    row["file_name"] = file_name
    row["file_date"] = file_date
    row["loaded_at"] = loaded_at
    row["file_id"] = file_id
    return row


def _write_parquet(table, rows: list[dict[str, str]], names: list[str]) -> str:
    location = table.location().rstrip("/")
    path = f"{location}/data/{uuid.uuid4().hex}.parquet"
    arrays = {name: [row.get(name, "") for row in rows] for name in names}
    sink = pa.BufferOutputStream()
    pq.write_table(pa.table(arrays), sink)
    output = table.io.new_output(path)
    with output.create(overwrite=True) as stream:
        stream.write(sink.getvalue().to_pybytes())
    return path


def _commit_parquet(table, paths: list[str], fingerprint: str, file_id: str, names: list[str]) -> None:
    props = {"fingerprint": fingerprint, "file_id": file_id}
    if paths:
        table.add_files(paths, snapshot_properties=props)
        return
    empty = pa.table({name: pa.array([], type=pa.string()) for name in names})
    table.append(empty, snapshot_properties=props)


def record_files_row(
    rule: DatasetRule,
    file_name: str,
    file_date: str,
    fingerprint: str,
    file_id: str,
    source_url: str = "",
    notes: str = "",
    left_out: str = "",
) -> None:
    files = ensure_files_table(rule)
    files.append(
        pa.table(
            {
                "file_name": [file_name],
                "file_date": [file_date],
                "source_url": [source_url],
                "notes": [notes],
                "fingerprint": [fingerprint],
                "file_id": [file_id],
                "left_out": [left_out],
            }
        )
    )


def write_chunks_then_commit(
    rule: DatasetRule,
    mapping: dict[str, int],
    chunks,
    file_name: str,
    file_date: str,
    file_id: str,
    fingerprint: str,
    version_id: str | None = None,
    source_url: str = "",
    notes: str = "",
    left_out: str = "",
) -> tuple[int, list[str]]:
    loaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    table = ensure_table(rule)
    business = business_columns(rule)
    names = business + list(TRACE)
    dates = _date_columns(rule, version_id)
    trim = rule.ignore_case_and_trim
    parquet_paths: list[str] = []
    pending: list[dict[str, str]] = []
    written = 0
    unmatched: list[str] = []
    mapped = [mapping[name] for name in mapping]
    for _headers, chunk in chunks:
        for raw in chunk:
            if mapped and all(
                (raw[index] in (None, "") or str(raw[index]).strip() == "")
                for index in mapped
                if index < len(raw)
            ):
                continue
            row = _row_dict(mapping, raw, business, dates, trim, file_name, file_date, loaded_at, file_id)
            unmatched.extend(apply_conditions(row, rule, getattr(rule, "_file_values", None)))
            pending.append(row)
            if len(pending) >= FILE_ROWS:
                parquet_paths.append(_write_parquet(table, pending, names))
                written += len(pending)
                pending = []
    if pending:
        parquet_paths.append(_write_parquet(table, pending, names))
        written += len(pending)
    _commit_parquet(table, parquet_paths, fingerprint, file_id, names)
    try:
        record_files_row(rule, file_name, file_date, fingerprint, file_id, source_url, notes, left_out)
    except Exception as exc:
        print(f"{file_name}: files table failed ({exc})")
    unique: list[str] = []
    for item in unmatched:
        if item not in unique:
            unique.append(item)
    return written, unique


def apply_conditions(row: dict[str, str], rule: DatasetRule, file_values: dict[str, str] | None = None) -> list[str]:
    unmatched: list[str] = []
    file_values = file_values or {}
    matched: set[str] = set()
    sources = []
    for condition in rule.conditions:
        source = str(condition.get("column") or "")
        target = str(condition.get("write_column") or condition.get("target") or "")
        when = str(condition.get("when") or condition.get("is") or "")
        write = str(condition.get("write") or condition.get("value") or "")
        scope = str(condition.get("scope") or "row")
        if source and source not in sources:
            sources.append(source)
        if target:
            row.setdefault(target, "")
        current = file_values.get(source, "") if scope == "file" else row.get(source, "")
        if current == when and target:
            row[target] = write
            matched.add(source)
    for source in sources:
        current = row.get(source, "")
        file_current = file_values.get(source, current)
        value = file_current if any(str(item.get("scope") or "row") == "file" and str(item.get("column") or "") == source for item in rule.conditions) else current
        if value and source not in matched:
            unmatched.append(value)
    return unmatched


def write_schema_read(
    rule: DatasetRule,
    path: Path,
    file_date: str,
    file_id: str,
    fingerprint: str,
    sheet_payloads: list[tuple[str, list[tuple[int, dict[str, object]]], list[str], list[int]]],
    source_url: str = "",
    notes: str = "",
) -> int:
    loaded_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    table = ensure_table(rule)
    names = list(READ_ROW_COLUMNS) + list(TRACE)
    parquet_paths: list[str] = []
    written = 0
    chunk_rows: list[dict[str, str]] = []
    for sheet, rows, _merged, _headers in sheet_payloads:
        for row_number, cells in rows:
            converted = {letter: to_text(value, trim=False) for letter, value in cells.items()}
            chunk_rows.append(
                {
                    "sheet": sheet,
                    "row_number": str(row_number),
                    "cells": json.dumps(converted, ensure_ascii=False),
                    "file_name": path.name,
                    "file_date": file_date,
                    "loaded_at": loaded_at,
                    "file_id": file_id,
                }
            )
            if len(chunk_rows) >= FILE_ROWS:
                parquet_paths.append(_write_parquet(table, chunk_rows, names))
                written += len(chunk_rows)
                chunk_rows = []
    if chunk_rows:
        parquet_paths.append(_write_parquet(table, chunk_rows, names))
        written += len(chunk_rows)
        chunk_rows = []
    _commit_parquet(table, parquet_paths, fingerprint, file_id, names)

    info = ensure_sheet_info(rule)
    info_names = list(READ_INFO_COLUMNS) + list(TRACE)
    info_rows: list[dict[str, str]] = []
    for sheet, _rows, merged, header_rows in sheet_payloads:
        for header in header_rows:
            info_rows.append(
                {
                    "sheet": sheet,
                    "kind": "header",
                    "row_number": str(header),
                    "details": json.dumps({"header_row": header}),
                    "file_name": path.name,
                    "file_date": file_date,
                    "loaded_at": loaded_at,
                    "file_id": file_id,
                }
            )
        for item in merged:
            info_rows.append(
                {
                    "sheet": sheet,
                    "kind": "merged",
                    "row_number": "",
                    "details": json.dumps({"range": item}),
                    "file_name": path.name,
                    "file_date": file_date,
                    "loaded_at": loaded_at,
                    "file_id": file_id,
                }
            )
    if info_rows:
        info_path = _write_parquet(info, info_rows, info_names)
        info.add_files([info_path], snapshot_properties={"fingerprint": fingerprint, "file_id": file_id})
    try:
        record_files_row(rule, path.name, file_date, fingerprint, file_id, source_url, notes)
    except Exception as exc:
        print(f"{path.name}: files table failed ({exc})")
    return written


def new_file_id() -> str:
    return uuid.uuid4().hex


def correct_file_date(rule: DatasetRule, file_id: str, file_date: str) -> int:
    from catalog.load.upload import require_file_date

    file_date = require_file_date(file_date)
    table = ensure_table(rule)
    scanned = table.scan(row_filter=EqualTo("file_id", file_id)).to_arrow()
    if scanned.num_rows == 0:
        raise RuntimeError("that file is not in the table")
    index = scanned.schema.get_field_index("file_date")
    updated = scanned.set_column(index, "file_date", pa.array([file_date] * scanned.num_rows))
    table.overwrite(updated, overwrite_filter=EqualTo("file_id", file_id))
    files = ensure_files_table(rule)
    file_rows = files.scan(row_filter=EqualTo("file_id", file_id)).to_arrow()
    if file_rows.num_rows:
        date_index = file_rows.schema.get_field_index("file_date")
        files.overwrite(
            file_rows.set_column(date_index, "file_date", pa.array([file_date] * file_rows.num_rows)),
            overwrite_filter=EqualTo("file_id", file_id),
        )
    return scanned.num_rows


def table_count_for_file(rule: DatasetRule, file_id: str) -> int:
    table = ensure_table(rule)
    total = 0
    scan = table.scan(row_filter=EqualTo("file_id", file_id))
    for batch in scan.to_arrow_batch_reader():
        total += batch.num_rows
    return total
