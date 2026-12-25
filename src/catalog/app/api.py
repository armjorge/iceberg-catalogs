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
    initiative_folder_of,
    initiative_of,
    list_rule_datasets,
    load_rule,
    load_rule_document,
    save_rule,
    split_dataset,
)
from catalog.load.settings import read_rules_folder, save_rules_folder
from catalog.load.upload import load_file, login_error, preview_file, require_file_date, suggest_file_date
from catalog.load.write import (
    _snapshot_props,
    catalog,
    correct_file_date,
    is_missing_table,
    load_named_table,
    read_storage,
)
from catalog.load.initiatives import (
    add_database,
    item_folder,
    keep_saved_folders,
    load_initiatives,
    rename_initiative,
    save_initiatives,
)
from catalog.load.profile import draft_page_rule, merge_identical_versions
from catalog.app.warehouse import connect_motherduck, setup_sql, table_query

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
    listed = [item["name"] for item in load_initiatives(folder)]
    initiatives = sorted(set(listed) | {row["initiative"] for row in rows})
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
    stored_table = read_storage(rule)[0] if rule and rule.schema == "read" else table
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
        "initiative": initiative_of(database),
        "stored_table": stored_table,
        "rule": document,
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "files": files,
        "description": description,
        "tags": table_tags(folder, database, table),
        "error": error,
    }


def preview_uploads(dataset: str, paths: list[Path], leave_out: list[bool] | None = None) -> dict:
    folder = rules_folder()
    rule = load_rule(folder, dataset)
    database, table = split_dataset(dataset)
    flags = leave_out or [False] * len(paths)
    results = []
    for index, path in enumerate(paths):
        try:
            outcome = preview_file(path, rule, leave_out=bool(flags[index] if index < len(flags) else False))
        except Exception:
            from catalog.load.upload import unreadable_outcome

            outcome = unreadable_outcome(path)
        results.append(_outcome_dict(outcome))
    stored = read_storage(rule)[0] if rule.schema == "read" else table
    needs_columns = rule.schema == "write" and not any(version.columns for version in rule.versions)
    return {
        "dataset": dataset,
        "initiative": initiative_of(database),
        "database": database,
        "table": stored,
        "schema": rule.schema,
        "needs_columns": needs_columns,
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
        try:
            file_date = require_file_date(item.get("file_date"))
        except ValueError as exc:
            results.append(
                {
                    "file_name": Path(item.get("path") or "").name,
                    "status": "rejected",
                    "reason": str(exc),
                    "fix": "Use a date and time in the form YYYY-MM-DD HH:MM:SS",
                    "row_count": 0,
                    "rows_loaded": 0,
                }
            )
            continue
        try:
            outcome = load_file(
                path,
                rule,
                file_date,
                yes=bool(item.get("yes")),
                source_url=item.get("source_url") or "",
                notes=item.get("notes") or "",
                leave_out=bool(item.get("leave_out")),
            )
        except Exception:
            from catalog.load.upload import unreadable_outcome

            outcome = unreadable_outcome(path)
        results.append(_outcome_dict(outcome))
    stored = read_storage(rule)[0] if rule.schema == "read" else split_dataset(dataset)[1]
    return {
        "dataset": dataset,
        "initiative": initiative_of(database),
        "database": database,
        "table": stored,
        "results": results,
    }


def draft_dataset(path: Path, dataset: str, schema: str) -> dict:
    try:
        drafted = draft_page_rule([path], dataset, schema)
    except ProfileError as exc:
        raise RuleError(str(exc)) from exc
    extra = {}
    if schema == "read":
        extra = inspect_read_file(path)
    return {"draft": drafted["draft"], "inspect": extra, "compare": drafted.get("compare") or []}


def draft_many(paths: list[Path], dataset: str, schema: str) -> dict:
    drafted = draft_page_rule(paths, dataset, schema)
    inspect = inspect_read_file(paths[0]) if paths and schema == "read" else {}
    return {"draft": drafted["draft"], "inspect": inspect, "compare": drafted.get("compare") or []}


def save_dataset_rule(dataset: str, draft: dict, *, confirm: bool, replace: bool = False, initiative: str = "", database: str = "") -> dict:
    if not confirm:
        raise RuleError("save only after confirm")
    folder = rules_folder()
    path = folder / "rules" / split_dataset(dataset)[0] / f"{split_dataset(dataset)[1]}.yml"
    if path.is_file() and not replace:
        raise RuleError("this dataset already exists; confirm to replace its rule")
    db, table = split_dataset(dataset)
    from catalog.load.initiatives import valid_name

    if not valid_name(db) or not valid_name(table):
        raise RuleError("database and table names use lowercase letters, numbers and underscores")
    if initiative:
        if not valid_name(initiative):
            raise RuleError("initiative names use lowercase letters, numbers and underscores")
        add_database(folder, initiative, db)
    elif database:
        add_database(folder, initiative_of(db), db)
    draft = dict(draft)
    draft["dataset"] = dataset
    if str(draft.get("schema") or "") == "write":
        draft = merge_identical_versions(draft)
    if str(draft.get("schema") or "") == "read" and not draft.get("stored_table"):
        draft["stored_table"] = table
        draft["stored_info"] = f"{table}_sheet_info"
    _require_named_columns(draft)
    saved = save_draft(folder, dataset, draft)
    return {"saved": str(saved), "rule": draft}


def _require_named_columns(document: dict) -> None:
    if str(document.get("schema") or "") != "write":
        return
    for version in (document.get("versions") or {}).values():
        for column in version.get("columns") or []:
            if not str(column.get("name") or "").strip() or column.get("needs_name"):
                raise RuleError("every column needs a name before the rule can be saved")


def save_rule_document(dataset: str, document: dict, *, confirm: bool) -> dict:
    if not confirm:
        raise RuleError("save only after confirm")
    folder = rules_folder()
    document = dict(document)
    document["dataset"] = dataset
    if str(document.get("schema") or "") == "write":
        document = merge_identical_versions(document)
    _require_named_columns(document)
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
            if index <= 20:
                first_rows.append(["" if cell is None else str(cell) for cell in row])
            for col, cell in enumerate(row, start=1):
                from openpyxl.utils import get_column_letter

                letter = get_column_letter(col)
                if letter not in letters:
                    letters.append(letter)
            if index >= 20 and letters:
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
        "leftovers": outcome.leftovers,
        "ignored_headers": outcome.ignored_headers,
        "unmatched_conditions": outcome.unmatched_conditions,
        "unused_sheets": outcome.unused_sheets,
        "matching_sheet": outcome.matching_sheet,
        "fix": outcome.fix,
        "suggested_date": outcome.suggested_date or suggest_file_date(outcome.file_name),
        "rows_loaded": outcome.rows_loaded,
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
        stored = read_storage(rule)[0] if schema == "read" else table
        description = load_description(folder, dataset)
        needs_columns = schema == "write" and not any(version.columns for version in rule.versions)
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
            "needs_columns": needs_columns,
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
            if table in HIDDEN_TABLES or table.endswith("_sheet_info"):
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
                row["last_file_date"] = _last_file_date(files or [], payload["file_ids"])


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


def _last_file_date(files: list[dict], file_ids: set[str]) -> str:
    matched = [row for row in files if row.get("file_id") in file_ids]
    if not matched:
        return ""
    latest = max(matched, key=lambda item: str(item.get("file_date") or ""))
    return str(latest.get("file_date") or "")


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


def list_saved_initiatives() -> dict:
    folder = rules_folder()
    return {"initiatives": load_initiatives(folder)}


def save_initiative_list(items: list[dict]) -> dict:
    folder = rules_folder()
    current_items = load_initiatives(folder)
    items = keep_saved_folders(items, current_items)
    current = {db: item_folder(item) for item in current_items for db in item["databases"]}
    incoming = {db: item_folder(item) for item in items for db in item.get("databases") or []}
    for database, owner in incoming.items():
        previous = current.get(database)
        if previous and previous != owner and _database_has_tables(database):
            raise RuleError(
                f"{database} already has tables, so it cannot move to another initiative. "
                "Existing tables and originals stay where they are."
            )
    save_initiatives(folder, items)
    return list_saved_initiatives()


def rename_saved_initiative(old: str, new: str) -> dict:
    folder = rules_folder()
    old = str(old or "").strip()
    new = str(new or "").strip()
    if not new:
        raise RuleError("Initiative is required")
    shown = set(catalog_list()["initiatives"])
    listed = {item["name"] for item in load_initiatives(folder)}
    if old not in shown and old not in listed:
        raise RuleError("that initiative was not found")
    if new != old and (new in shown or new in listed):
        raise RuleError("that initiative name is already in use")
    databases = _databases_for_initiative(folder, old)
    rename_initiative(folder, old, new, databases)
    return list_saved_initiatives()


def _databases_for_initiative(folder: Path, name: str) -> list[str]:
    found: list[str] = []
    for item in load_initiatives(folder):
        if item["name"] == name:
            return list(item["databases"])
    for dataset in list_rule_datasets(folder):
        database, _table = split_dataset(dataset)
        if initiative_of(database) == name and database not in found:
            found.append(database)
    for database, _table in _list_glue_tables():
        if initiative_of(database) == name and database not in found:
            found.append(database)
    return found


def _database_has_tables(database: str) -> bool:
    try:
        tables = catalog().list_tables(database)
    except Exception as exc:
        if is_missing_table(exc):
            return False
        raise
    return any(
        (ident[-1] if isinstance(ident, tuple) else str(ident).split(".")[-1]) not in HIDDEN_TABLES
        for ident in tables
    )


def correct_loaded_date(dataset: str, file_id: str, file_date: str) -> dict:
    rule = load_rule(rules_folder(), dataset)
    changed = correct_file_date(rule, file_id, file_date)
    return {"ok": True, "rows": changed, "file_date": file_date}


def warehouse_connect(databases: list[str], *, confirm: bool, replace_key: bool = False) -> dict:
    return connect_motherduck(databases, confirm=confirm, replace_key=replace_key)


def warehouse_setup() -> dict:
    return setup_sql()


def copy_table_query(dataset: str) -> dict:
    detail = table_detail(dataset)
    stored = detail["table"]
    rule = None
    try:
        rule = load_rule(rules_folder(), dataset)
    except RuleError:
        rule = None
    if rule and rule.schema == "read":
        stored = read_storage(rule)[0]
    full = f"{detail['database']}.{stored}"
    return {"sql": table_query(full, detail.get("columns") or []), "table": full}


def switch_schema(dataset: str, schema: str, *, confirm: bool) -> dict:
    folder = rules_folder()
    rule_doc = load_rule_document(folder, dataset)
    old = load_rule(folder, dataset)
    database, table = split_dataset(dataset)
    old_table = read_storage(old)[0] if old.schema == "read" else table
    new_table = f"{table}_from_{schema}"
    trial = dict(rule_doc)
    trial["schema"] = schema
    trial["stored_table"] = new_table
    if schema == "read":
        trial["stored_info"] = f"{new_table}_sheet_info"
    from catalog.load.rules import DatasetRule, LayoutVersion, RuleColumn

    versions = []
    for version_id, body in (trial.get("versions") or {}).items():
        versions.append(
            LayoutVersion(
                id=str(version_id),
                sheets=list(body.get("sheets") or []),
                header_row=int(body.get("header_row") or 1),
                columns=[
                    RuleColumn(
                        name=item["name"],
                        headers=list(item.get("headers") or [item["name"]]),
                        optional=bool(item.get("optional", False)),
                        date=bool(item.get("date", False)),
                    )
                    for item in body.get("columns") or []
                ],
            )
        )
    new_rule = DatasetRule(
        dataset=dataset,
        schema=schema,
        ignore_case_and_trim=True if trial.get("ignore_case_and_trim") is None else bool(trial.get("ignore_case_and_trim")),
        versions=versions,
        ignored_headers=[str(item) for item in (trial.get("ignored_headers") or [])],
        conditions=list(trial.get("conditions") or []),
        tables=list(trial.get("tables") or []),
        stored_table=new_table,
        stored_info=trial.get("stored_info"),
    )
    originals = _dataset_originals(old)
    dates = _file_dates_by_name(database)
    old_counts = _rows_by_file_name(database, old_table)
    counts = []
    for path in originals:
        file_date = dates.get(path.name) or "2026-01-01 00:00:00"
        try:
            file_date = require_file_date(file_date)
        except ValueError:
            file_date = file_date[:10] + " 00:00:00" if len(file_date) >= 10 else "2026-01-01 00:00:00"
        outcome = load_file(path, new_rule, file_date, yes=False, leave_out=True)
        if outcome.status == "already_loaded":
            outcome.status = "loaded"
        new_rows = _rows_by_file_name(database, new_table).get(path.name)
        if new_rows is None:
            new_rows = outcome.rows_loaded if outcome.rows_loaded is not None else outcome.row_count
        counts.append(
            {
                "file": path.name,
                "old_rows": old_counts.get(path.name, 0),
                "new_rows": new_rows or 0,
                "status": outcome.status,
                "reason": outcome.reason,
            }
        )
    result = {
        "ok": True,
        "old_table": f"{database}.{old_table}",
        "new_table": f"{database}.{new_table}",
        "counts": counts,
        "note": "The old table was kept.",
        "switched": False,
    }
    if confirm:
        save_rule(folder, dataset, trial)
        result["switched"] = True
    return result


def _rows_by_file_name(database: str, table: str) -> dict[str, int]:
    try:
        rows = load_named_table(database, table).scan().to_arrow().to_pylist()
    except Exception as exc:
        if is_missing_table(exc):
            return {}
        raise
    counts: dict[str, int] = {}
    for row in rows:
        name = str(row.get("file_name") or "")
        if name:
            counts[name] = counts.get(name, 0) + 1
    return counts


def _dataset_originals(rule) -> list[Path]:
    database, table = split_dataset(rule.dataset)
    stored = read_storage(rule)[0] if rule.schema == "read" else table
    root = Path(os.environ["CATALOG_ORIGINALS"]) if os.environ.get("CATALOG_ORIGINALS") else None
    if root is not None and root.is_dir():
        folder = root / initiative_folder_of(database) / database / stored
        if folder.is_dir():
            return [path for path in folder.rglob("*") if path.is_file()]
        return []
    if os.environ.get("CATALOG_TEST") == "1":
        return []
    import tempfile

    from catalog.aws import client
    from catalog.load.write import main_bucket

    prefix = f"originals/{initiative_folder_of(database)}/{database}/{stored}/"
    dest = Path(tempfile.mkdtemp(prefix="catalog-originals-"))
    s3 = client("s3")
    token = None
    found: list[Path] = []
    while True:
        kwargs = {"Bucket": main_bucket(), "Prefix": prefix}
        if token:
            kwargs["ContinuationToken"] = token
        page = s3.list_objects_v2(**kwargs)
        for item in page.get("Contents") or []:
            key = item["Key"]
            if key.endswith("/"):
                continue
            target = dest / Path(key).name
            if target.exists():
                target = dest / key.replace("/", "_")
            s3.download_file(main_bucket(), key, str(target))
            found.append(target)
        if not page.get("IsTruncated"):
            break
        token = page.get("NextContinuationToken")
    return found


def _file_dates_by_name(database: str) -> dict[str, str]:
    try:
        rows = _scan_files_table(database)
    except Exception:
        return {}
    found = {}
    for row in rows:
        found[str(row.get("file_name") or "")] = str(row.get("file_date") or "")
    return found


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
