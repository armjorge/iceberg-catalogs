"""Computer upload and preview. Preview never needs AWS."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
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
from catalog.load.rules import DatasetRule, LayoutVersion, RuleError, load_rule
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


@dataclass
class FileOutcome:
    file_name: str
    status: str
    reason: str | None = None
    version: str | None = None
    row_count: int | None = None
    table_rows: int | None = None
    sheets: list[dict] = field(default_factory=list)
    unknown_headers: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)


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


def login_error() -> str | None:
    if os.environ.get("CATALOG_TEST") == "1":
        return None
    try:
        require_session()
    except NeedsLogin:
        return "no current aws login session"
    except Exception:
        return "no current aws login session"
    return None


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


def preview_file(path: Path, rule: DatasetRule) -> FileOutcome:
    if suffix_of(path) not in SUPPORTED:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason="not xlsx, xlsb, or csv",
            messages=[f"{path.name}: not xlsx, xlsb, or csv"],
        )
    if rule.schema == "read":
        try:
            sheets = list_sheets(path)
        except Exception as exc:
            return FileOutcome(
                file_name=path.name,
                status="rejected",
                reason=str(exc),
                messages=[f"{path.name}: {exc}"],
            )
        sheet_info = [{"sheet": sheet, "row_count": count_sheet_rows(path, sheet)} for sheet in sheets]
        messages = [f"{path.name}: {item['sheet']}, {item['row_count']} rows" for item in sheet_info]
        total = sum(item["row_count"] for item in sheet_info)
        return FileOutcome(
            file_name=path.name,
            status="previewed",
            row_count=total,
            sheets=sheet_info,
            messages=messages,
        )
    try:
        matched = match_path(path, rule)
    except ReadError as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=str(exc),
            messages=[f"{path.name}: {exc}"],
        )
    if not matched.version:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=matched.reason,
            unknown_headers=list(matched.unknown_headers),
            missing_required=list(matched.missing_required),
            row_count=matched.row_count,
            messages=[f"{path.name}: {matched.reason}"],
        )
    return FileOutcome(
        file_name=path.name,
        status="previewed",
        version=matched.version,
        row_count=matched.row_count,
        unknown_headers=list(matched.unknown_headers),
        missing_required=list(matched.missing_required),
        messages=[f"{path.name}: version {matched.version}, {matched.row_count} rows"],
    )


def load_file(
    path: Path,
    rule: DatasetRule,
    file_date: str,
    *,
    yes: bool = False,
    source_url: str = "",
    notes: str = "",
) -> FileOutcome:
    preview = preview_file(path, rule)
    if preview.status == "rejected":
        return preview
    fingerprint = fingerprint_of(path)
    try:
        refresh_credentials()
    except Exception as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=str(exc),
            version=preview.version,
            row_count=preview.row_count,
            sheets=preview.sheets,
            messages=[f"{path.name}: {exc}"],
        )
    try:
        loaded_already = already_loaded(rule, fingerprint)
    except Exception as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=str(exc),
            version=preview.version,
            messages=[f"{path.name}: {exc}"],
        )
    if loaded_already and not yes:
        return FileOutcome(
            file_name=path.name,
            status="already_loaded",
            reason="already loaded; say yes to load it again",
            version=preview.version,
            row_count=preview.row_count,
            messages=[f"{path.name}: already loaded; say yes to load it again"],
        )
    file_id = new_file_id()
    try:
        save_original(path, rule, file_id)
    except Exception as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=f"the original could not be saved ({exc})",
            messages=[f"{path.name}: the original could not be saved ({exc})"],
        )
    try:
        if rule.schema == "read":
            payloads = _schema_read_payload(path)
            written = write_schema_read(
                rule, path, file_date, file_id, fingerprint, payloads, source_url, notes
            )
        else:
            matched = match_path(path, rule)
            version = _version_by_id(rule, matched.version or "")
            written = write_chunks_then_commit(
                rule,
                matched.mapping,
                iter_data_chunks(path, rule, version),
                path.name,
                file_date,
                file_id,
                fingerprint,
                matched.version,
                source_url,
                notes,
            )
    except Exception as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=f"load failed ({exc})",
            messages=[f"{path.name}: load failed ({exc})"],
        )
    table_rows = table_count_for_file(rule, file_id)
    messages = [f"{path.name}: {written} rows, {table_rows} in the table"]
    status = "loaded" if written == table_rows else "rejected"
    reason = None if written == table_rows else "the file row count does not match the table"
    return FileOutcome(
        file_name=path.name,
        status=status,
        reason=reason,
        version=preview.version,
        row_count=written,
        table_rows=table_rows,
        sheets=preview.sheets,
        messages=messages,
    )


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
        problem = login_error()
        if problem:
            print(problem)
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
        if preview:
            outcome = preview_file(path, rule)
        else:
            outcome = load_file(path, rule, file_date, yes=bool(getattr(args, "yes", False)))
        for line in outcome.messages:
            print(line)
        if outcome.status in {"rejected", "already_loaded"}:
            failed = True
    return 1 if failed else 0


def run_upload(args) -> int:
    return preview_or_load(args)
