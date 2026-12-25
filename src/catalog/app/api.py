"""Page API functions. The server only maps HTTP to these calls."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from catalog.app.github_save import GitHubSaveError, preview_save, save_to_github
from catalog.docs.markdown import render_markdown
from catalog.docs.publish import publish_target
from catalog.docs.store import DocsError, load_description, save_description
from catalog.docs.tags import (
    all_known_tags,
    delete_tag,
    rename_tag,
    set_database_tags,
    set_table_tags,
    table_tags,
    usage_count,
)
from catalog.init.session import NeedsLogin, require_session
from catalog.load.match import match_path
from catalog.load.profile import ProfileError, draft_from_file, save_draft
from catalog.load.read import (
    count_sheet_rows,
    iter_raw_rows,
    list_sheets,
    suffix_of,
)
from catalog.load.rules import (
    RuleError,
    initiative_of,
    list_rule_datasets,
    load_rule,
    load_rule_document,
    save_rule,
    split_dataset,
)
from catalog.load.settings import read_rules_folder, save_rules_folder
from catalog.load.upload import load_file, login_error, parse_file_date, preview_file
from catalog.load.write import _snapshot_props, catalog, is_missing_table, load_named_table

HIDDEN_TABLES = {"files", "catalog_docs", "sheet_info"}


def rules_folder() -> Path:
    saved = read_rules_folder()
    if saved is None or not saved.is_dir():
        raise RuleError(
            "the rules folder was not found; expected "
            "catalog upload <file> --dataset <database.table> --rules <folder> --preview"
        )
    return saved


def status() -> dict:
    issues = []
    if os.environ.get("CATALOG_TEST") != "1":
        try:
            require_session()
        except (NeedsLogin, Exception):
            issues.append(
                {
                    "kind": "login",
                    "message": "the aws login session has expired or is missing",
                    "fix": "aws login",
                }
            )
    saved = read_rules_folder()
    if saved is None or not saved.is_dir():
        issues.append(
            {
                "kind": "rules",
                "message": "the rules folder is missing",
                "fix": "catalog upload <file> --dataset <database.table> --rules <folder> --preview",
            }
        )
    return {"ok": not issues, "issues": issues, "rules_folder": str(saved) if saved else None}


def remember_rules(folder: str) -> dict:
    path = Path(folder)
    if not path.is_dir():
        raise RuleError(f"the rules folder was not found; expected {path}")
    save_rules_folder(path)
    return status()


def catalog_list(initiative: str | None = None, search: str = "", tags: list[str] | None = None, mode: str = "all") -> dict:
    folder = rules_folder()
    rows = _dataset_rows(folder)
    initiatives = sorted({row["initiative"] for row in rows})
    grouped: dict[str, dict] = {}
    for row in rows:
        grouped.setdefault(
            row["database"],
            {"database": row["database"], "initiative": row["initiative"], "tags": row["database_tags"], "tables": []},
        )
        grouped[row["database"]]["tables"].append(row)
    return {
        "initiatives": initiatives,
        "databases": list(grouped.values()),
        "tables": rows,
        "tags": all_known_tags(folder),
        "initiative": initiative,
        "search": search,
        "selected_tags": tags or [],
        "mode": mode,
    }


def table_detail(dataset: str) -> dict:
    folder = rules_folder()
    database, table = split_dataset(dataset)
    rule = None
    document = None
    try:
        rule = load_rule(folder, dataset)
        document = load_rule_document(folder, dataset)
    except RuleError:
        rule = None
    stored_table = "sheet_rows" if rule and rule.schema == "read" else table
    columns: list[str] = []
    rows: list[dict] = []
    files: list[dict] = []
    row_count = 0
    file_ids: set[str] = set()
    error = None
    try:
        loaded = load_named_table(database, stored_table)
        columns = [field.name for field in loaded.schema().fields]
        scanned = loaded.scan(limit=50).to_arrow().to_pylist()
        rows = [{key: "" if value is None else str(value) for key, value in item.items()} for item in scanned]
        row_count = _snapshot_row_count(loaded)
        file_ids = _snapshot_file_ids(loaded)
    except Exception as exc:
        if not is_missing_table(exc):
            error = str(exc)
    try:
        files = _files_for_ids(database, file_ids)
    except Exception as exc:
        if not is_missing_table(exc):
            error = error or str(exc)
    description = load_description(folder, dataset)
    return {
        "dataset": dataset,
        "database": database,
        "table": table,
        "schema": rule.schema if rule else None,
        "rule": document,
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "files": files,
        "description": description,
        "tags": table_tags(folder, database, table),
        "error": error,
    }


def preview_uploads(dataset: str, paths: list[Path]) -> dict:
    folder = rules_folder()
    rule = load_rule(folder, dataset)
    database, _table = split_dataset(dataset)
    results = [_outcome_dict(preview_file(path, rule)) for path in paths]
    return {
        "dataset": dataset,
        "initiative": initiative_of(database),
        "database": database,
        "results": results,
    }


def load_uploads(dataset: str, items: list[dict], *, confirm: bool) -> dict:
    if not confirm:
        raise RuleError("load only after confirm")
    problem = login_error()
    if problem:
        raise RuleError(problem)
    folder = rules_folder()
    rule = load_rule(folder, dataset)
    database, _table = split_dataset(dataset)
    results = []
    for item in items:
        path = Path(item["path"])
        file_date = parse_file_date(item.get("file_date") or "now")
        outcome = load_file(
            path,
            rule,
            file_date,
            yes=bool(item.get("yes")),
            source_url=item.get("source_url") or "",
            notes=item.get("notes") or "",
        )
        results.append(_outcome_dict(outcome))
    return {
        "dataset": dataset,
        "initiative": initiative_of(database),
        "results": results,
    }


def draft_dataset(path: Path, dataset: str, schema: str) -> dict:
    try:
        draft = draft_from_file(path, dataset, schema)
    except ProfileError as exc:
        raise RuleError(str(exc)) from exc
    extra = {}
    if schema == "read":
        extra = inspect_read_file(path)
    return {"draft": draft, "inspect": extra}


def save_dataset_rule(dataset: str, draft: dict, *, confirm: bool) -> dict:
    if not confirm:
        raise RuleError("save only after confirm")
    folder = rules_folder()
    saved = save_draft(folder, dataset, draft)
    return {"saved": str(saved), "rule": draft}


def save_rule_document(dataset: str, document: dict, *, confirm: bool) -> dict:
    if not confirm:
        raise RuleError("save only after confirm")
    folder = rules_folder()
    document = dict(document)
    document["dataset"] = dataset
    saved = save_rule(folder, dataset, document)
    return {"saved": str(saved), "rule": load_rule_document(folder, dataset)}


def test_rule_file(dataset: str, path: Path, document: dict | None = None) -> dict:
    folder = rules_folder()
    if document:
        from catalog.load.rules import DatasetRule, LayoutVersion, RuleColumn

        versions = []
        for version_id, body in (document.get("versions") or {}).items():
            columns = [
                RuleColumn(
                    name=item["name"],
                    headers=list(item.get("headers") or [item["name"]]),
                    optional=bool(item.get("optional", False)),
                    date=bool(item.get("date", False)),
                )
                for item in body.get("columns") or []
            ]
            versions.append(
                LayoutVersion(
                    id=str(version_id),
                    sheets=list(body.get("sheets") or []),
                    header_row=int(body.get("header_row") or 1),
                    columns=columns,
                )
            )
        rule = DatasetRule(
            dataset=dataset,
            schema=str(document.get("schema") or "write"),
            ignore_case_and_trim=True if document.get("ignore_case_and_trim") is None else bool(document.get("ignore_case_and_trim")),
            versions=versions,
        )
    else:
        rule = load_rule(folder, dataset)
    if rule.schema == "read":
        return inspect_read_file(path)
    matched = match_path(path, rule)
    return {
        "version": matched.version,
        "reason": matched.reason,
        "row_count": matched.row_count,
        "unknown_headers": matched.unknown_headers,
        "missing_required": matched.missing_required,
    }


def inspect_read_file(path: Path) -> dict:
    sheets = []
    for sheet in list_sheets(path):
        chosen = None if suffix_of(path) == ".csv" else sheet
        first_rows = []
        letters: list[str] = []
        for index, row in enumerate(iter_raw_rows(path, chosen), start=1):
            if index <= 8:
                first_rows.append(["" if cell is None else str(cell) for cell in row])
            for col, cell in enumerate(row, start=1):
                from openpyxl.utils import get_column_letter

                letter = get_column_letter(col)
                if letter not in letters:
                    letters.append(letter)
            if index >= 8 and letters:
                break
        sheets.append(
            {
                "sheet": sheet,
                "row_count": count_sheet_rows(path, sheet),
                "first_rows": first_rows,
                "columns": letters,
            }
        )
    return {"sheets": sheets}


def render(text: str) -> dict:
    return {"html": render_markdown(text)}


def get_description(target: str) -> dict:
    return load_description(rules_folder(), target)


def put_description(target: str, payload: dict) -> dict:
    return save_description(
        rules_folder(),
        target,
        payload.get("markdown") or "",
        payload.get("dictionary"),
        payload.get("source_url") or "",
        payload.get("notes") or "",
    )


def put_database_tags(database: str, tags: list[str]) -> dict:
    return set_database_tags(rules_folder(), database, tags)


def put_table_tags(dataset: str, tags: list[str]) -> dict:
    database, table = split_dataset(dataset)
    return set_table_tags(rules_folder(), database, table, tags)


def tag_usage(tag: str) -> dict:
    return {"tag": tag, "count": usage_count(rules_folder(), tag)}


def rename_one_tag(old: str, new: str) -> dict:
    count = rename_tag(rules_folder(), old, new)
    return {"count": count, "tag": new}


def delete_one_tag(tag: str) -> dict:
    count = delete_tag(rules_folder(), tag)
    return {"count": count, "tag": tag}


def github_preview() -> dict:
    return preview_save(rules_folder())


def github_save(files: list[str] | None = None) -> dict:
    try:
        return save_to_github(rules_folder(), files)
    except GitHubSaveError as exc:
        raise RuleError(str(exc)) from exc


def publish_description(target: str, *, confirm: bool) -> dict:
    if not confirm:
        raise RuleError("publish only after confirm")
    return publish_target(rules_folder(), target)


def _outcome_dict(outcome) -> dict:
    return {
        "file_name": outcome.file_name,
        "status": outcome.status,
        "reason": outcome.reason,
        "version": outcome.version,
        "row_count": outcome.row_count,
        "table_rows": outcome.table_rows,
        "sheets": outcome.sheets,
        "unknown_headers": outcome.unknown_headers,
        "missing_required": outcome.missing_required,
    }


def _dataset_rows(folder: Path) -> list[dict]:
    found: dict[str, dict] = {}
    for dataset in list_rule_datasets(folder):
        database, table = split_dataset(dataset)
        try:
            rule = load_rule(folder, dataset)
            schema = rule.schema
        except RuleError as exc:
            schema = None
            found[dataset] = _empty_row(folder, dataset, schema, error=str(exc))
            continue
        stored = "sheet_rows" if schema == "read" else table
        description = load_description(folder, dataset)
        found[dataset] = {
            "dataset": dataset,
            "database": database,
            "table": table,
            "stored_table": stored,
            "initiative": initiative_of(database),
            "schema": schema,
            "has_table": False,
            "row_count": 0,
            "last_file": "",
            "description": description.get("markdown") or "",
            "database_tags": description.get("database_tags") or [],
            "tags": table_tags(folder, database, table),
            "error": None,
        }
    glue_tables = _list_glue_tables()
    for database, table in glue_tables:
        dataset = f"{database}.{table if table != 'sheet_rows' else _read_dataset_name(folder, database, table)}"
        if table == "sheet_rows" and dataset not in found:
            dataset = f"{database}.sheet_rows"
        if dataset not in found:
            found[dataset] = {
                "dataset": dataset,
                "database": database,
                "table": table,
                "stored_table": table,
                "initiative": initiative_of(database),
                "schema": "read" if table == "sheet_rows" else "write",
                "has_table": True,
                "row_count": 0,
                "last_file": "",
                "description": "",
                "database_tags": [],
                "tags": table_tags(folder, database, table),
                "error": None,
            }
        else:
            found[dataset]["has_table"] = True
            found[dataset]["stored_table"] = table if table == "sheet_rows" or found[dataset]["schema"] != "read" else "sheet_rows"
    _fill_table_stats(found)
    for row in found.values():
        row.pop("stored_table", None)
    return sorted(found.values(), key=lambda item: item["dataset"])


def _empty_row(folder: Path, dataset: str, schema: str | None, error: str | None = None) -> dict:
    database, table = split_dataset(dataset)
    description = load_description(folder, dataset)
    return {
        "dataset": dataset,
        "database": database,
        "table": table,
        "stored_table": table,
        "initiative": initiative_of(database),
        "schema": schema,
        "has_table": False,
        "row_count": 0,
        "last_file": "",
        "description": description.get("markdown") or "",
        "database_tags": description.get("database_tags") or [],
        "tags": table_tags(folder, database, table),
        "error": error,
    }


def _list_glue_tables() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for namespace in catalog().list_namespaces():
        database = namespace[0] if isinstance(namespace, tuple) else str(namespace)
        for ident in catalog().list_tables(database):
            table = ident[-1] if isinstance(ident, tuple) else str(ident).split(".")[-1]
            if table in HIDDEN_TABLES:
                continue
            found.append((database, table))
    return found


def _fill_table_stats(found: dict[str, dict]) -> None:
    catalog()
    databases = sorted({row["database"] for row in found.values()})
    files_by_db: dict[str, list[dict] | Exception] = {}

    def load_files(database: str):
        try:
            return database, _scan_files_table(database)
        except Exception as exc:
            return database, exc

    def load_table(dataset: str, database: str, stored: str):
        try:
            loaded = load_named_table(database, stored)
            return dataset, {
                "has_table": True,
                "row_count": _snapshot_row_count(loaded),
                "file_ids": _snapshot_file_ids(loaded),
                "error": None,
            }
        except Exception as exc:
            if is_missing_table(exc):
                return dataset, {"has_table": False, "row_count": 0, "file_ids": set(), "error": None}
            return dataset, {"has_table": False, "row_count": 0, "file_ids": set(), "error": str(exc)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        file_futures = [pool.submit(load_files, database) for database in databases]
        table_futures = [
            pool.submit(load_table, row["dataset"], row["database"], row.get("stored_table") or row["table"])
            for row in found.values()
        ]
        for future in file_futures:
            database, payload = future.result()
            files_by_db[database] = payload
        for future in table_futures:
            dataset, payload = future.result()
            row = found[dataset]
            row["has_table"] = payload["has_table"]
            row["row_count"] = payload["row_count"]
            row["error"] = payload["error"]
            files = files_by_db.get(row["database"])
            if isinstance(files, Exception):
                if not is_missing_table(files):
                    row["error"] = row["error"] or str(files)
                row["last_file"] = ""
            else:
                row["last_file"] = _last_file_name(files or [], payload["file_ids"])


def _scan_files_table(database: str) -> list[dict]:
    rows = load_named_table(database, "files").scan().to_arrow().to_pylist()
    return [{key: "" if value is None else str(value) for key, value in item.items()} for item in rows]


def _files_for_ids(database: str, file_ids: set[str]) -> list[dict]:
    if not file_ids:
        return []
    return [row for row in _scan_files_table(database) if row.get("file_id") in file_ids]


def _last_file_name(files: list[dict], file_ids: set[str]) -> str:
    matched = [row for row in files if row.get("file_id") in file_ids]
    if not matched:
        return ""
    latest = max(matched, key=lambda item: str(item.get("file_date") or ""))
    return str(latest.get("file_name") or "")


def _snapshot_row_count(table) -> int:
    snapshot = table.current_snapshot()
    if snapshot is None or snapshot.summary is None:
        return 0
    value = snapshot.summary.get("total-records")
    if value is None:
        value = snapshot.summary.additional_properties.get("total-records") if hasattr(snapshot.summary, "additional_properties") else None
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _snapshot_file_ids(table) -> set[str]:
    return {props["file_id"] for props in _snapshot_props(table) if props.get("file_id")}


def _read_dataset_name(folder: Path, database: str, table: str) -> str:
    for dataset in list_rule_datasets(folder):
        db, name = split_dataset(dataset)
        if db != database:
            continue
        try:
            rule = load_rule(folder, dataset)
        except RuleError:
            continue
        if rule.schema == "read":
            return name
    return table
