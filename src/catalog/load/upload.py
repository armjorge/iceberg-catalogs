"""Computer upload and preview. Preview never needs AWS."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from catalog.init.session import NeedsLogin, require_session
from catalog.load.match import match_path
from catalog.load.read import (
    SUPPORTED,
    ReadError,
    count_sheet_rows,
    iter_data_chunks,
    iter_sheet_rows,
    list_sheets,
    merged_cells,
    skip_name,
    suffix_of,
)
from catalog.load.rules import LayoutVersion, RuleError, load_rule
from catalog.load.settings import read_rules_folder, save_rules_folder
from catalog.load.write import (
    already_loaded,
    fingerprint_of,
    new_file_id,
    refresh_credentials,
    save_original,
    table_count_for_file,
    write_chunks_then_commit,
    write_schema_read,
)


def parse_file_date(value: str | None) -> str:
    if not value:
        raise ValueError("missing --file-date")
    if value == "now":
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = value.strip()
    if len(text) == 10:
        return f"{text} 00:00:00"
    return text


def collect_files(target: Path) -> list[Path]:
    if target.is_file():
        if skip_name(target.name):
            return []
        return [target]
    if target.is_dir():
        files = [path for path in sorted(target.iterdir()) if path.is_file() and not skip_name(path.name)]
        return files
    raise FileNotFoundError(str(target))


def resolve_rules_folder(given: str | None) -> Path:
    if given:
        folder = Path(given)
        if folder.is_dir():
            save_rules_folder(folder)
        return folder
    saved = read_rules_folder()
    if saved is None:
        raise RuleError("the rules folder was not found; expected --rules <folder> or a saved rules folder")
    return saved


def _version_by_id(rule, version_id: str) -> LayoutVersion:
    for version in rule.versions:
        if version.id == version_id:
            return version
    raise ReadError(f"unknown version {version_id}")


def _schema_read_payload(path: Path) -> list[tuple[str, list[tuple[int, dict[str, object]]], list[str], list[int]]]:
    payloads = []
    for sheet in list_sheets(path):
        rows = list(iter_sheet_rows(path, sheet))
        header_rows = []
        for row_number, cells in rows:
            if cells:
                header_rows = [row_number]
                break
        payloads.append((sheet, rows, merged_cells(path, sheet), header_rows))
    return payloads


def preview_or_load(args) -> int:
    try:
        folder = resolve_rules_folder(getattr(args, "rules", None))
        rule = load_rule(folder, args.dataset)
    except RuleError as exc:
        print(str(exc))
        return 1

    preview = bool(getattr(args, "preview", False))
    if not preview:
        try:
            file_date = parse_file_date(getattr(args, "file_date", None))
        except ValueError:
            print("missing --file-date; upload writes nothing")
            return 1
        import os

        if os.environ.get("CATALOG_TEST") != "1":
            try:
                require_session()
            except NeedsLogin:
                print("no current aws login session")
                return 1
            except Exception:
                print("no current aws login session")
                return 1
    else:
        file_date = ""

    target = Path(args.path)
    try:
        files = collect_files(target)
    except FileNotFoundError:
        print(f"the path was not found; expected {target}")
        return 1
    if not files:
        print("nothing to load")
        return 0

    failed = False
    for path in files:
        if suffix_of(path) not in SUPPORTED:
            print(f"{path.name}: not xlsx, xlsb, or csv")
            failed = True
            continue
        if rule.schema == "read":
            try:
                sheets = list_sheets(path)
            except Exception as exc:
                print(f"{path.name}: {exc}")
                failed = True
                continue
            if preview:
                for sheet in sheets:
                    print(f"{path.name}: {sheet}, {count_sheet_rows(path, sheet)} rows")
                continue
            fingerprint = fingerprint_of(path)
            try:
                refresh_credentials()
            except Exception as exc:
                print(f"{path.name}: {exc}")
                failed = True
                continue
            try:
                loaded_already = already_loaded(rule, fingerprint)
            except Exception as exc:
                print(f"{path.name}: {exc}")
                failed = True
                continue
            if loaded_already and not getattr(args, "yes", False):
                print(f"{path.name}: already loaded; say yes to load it again")
                failed = True
                continue
            file_id = new_file_id()
            try:
                save_original(path, rule, file_id)
            except Exception as exc:
                print(f"{path.name}: the original could not be saved ({exc})")
                failed = True
                continue
            try:
                payloads = _schema_read_payload(path)
                written = write_schema_read(rule, path, file_date, file_id, fingerprint, payloads)
            except Exception as exc:
                print(f"{path.name}: load failed ({exc})")
                failed = True
                continue
            table_rows = table_count_for_file(rule, file_id)
            print(f"{path.name}: {written} rows, {table_rows} in the table")
            if written != table_rows:
                failed = True
            continue
        try:
            matched = match_path(path, rule)
        except ReadError as exc:
            print(f"{path.name}: {exc}")
            failed = True
            continue
        if not matched.version:
            print(f"{path.name}: {matched.reason}")
            failed = True
            continue
        if preview:
            print(f"{path.name}: version {matched.version}, {matched.row_count} rows")
            continue
        fingerprint = fingerprint_of(path)
        try:
            refresh_credentials()
        except Exception as exc:
            print(f"{path.name}: {exc}")
            failed = True
            continue
        try:
            loaded_already = already_loaded(rule, fingerprint)
        except Exception as exc:
            print(f"{path.name}: {exc}")
            failed = True
            continue
        if loaded_already and not getattr(args, "yes", False):
            print(f"{path.name}: already loaded; say yes to load it again")
            failed = True
            continue
        file_id = new_file_id()
        try:
            save_original(path, rule, file_id)
        except Exception as exc:
            print(f"{path.name}: the original could not be saved ({exc})")
            failed = True
            continue
        try:
            version = _version_by_id(rule, matched.version)
            written = write_chunks_then_commit(
                rule,
                matched.mapping,
                iter_data_chunks(path, rule, version),
                path.name,
                file_date,
                file_id,
                fingerprint,
                matched.version,
            )
        except Exception as exc:
            print(f"{path.name}: load failed ({exc})")
            failed = True
            continue
        table_rows = table_count_for_file(rule, file_id)
        print(f"{path.name}: {written} rows, {table_rows} in the table")
        if written != table_rows:
            failed = True
    return 1 if failed else 0


def run_upload(args) -> int:
    return preview_or_load(args)
