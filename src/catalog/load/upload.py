"""Computer upload and preview. Preview never needs AWS."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
import re
from datetime import datetime
from pathlib import Path

from catalog.init.session import NeedsLogin, require_session
from catalog.load.match import match_path
from catalog.load.read import (
    SUPPORTED,
    ReadError,
    count_mapped_rows,
    count_sheet_rows,
    iter_data_chunks,
    iter_raw_rows,
    iter_sheet_rows,
    leftover_cells,
    list_sheets,
    merged_cells,
    skip_name,
    suffix_of,
)
from catalog.load.text import normalize_header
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
    leftovers: list[dict] = field(default_factory=list)
    ignored_headers: list[str] = field(default_factory=list)
    unmatched_conditions: list[str] = field(default_factory=list)
    unused_sheets: list[str] = field(default_factory=list)
    matching_sheet: str | None = None
    fix: str | None = None
    suggested_date: str | None = None
    rows_loaded: int | None = None


UNREADABLE_EXCEL = "This file can't be opened as Excel. Open it, save it again as .xlsx, and add it again"


def file_opens(path: Path) -> bool:
    try:
        if suffix_of(path) not in SUPPORTED:
            return True
        list_sheets(path)
        if suffix_of(path) == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                handle.read(1)
        return True
    except Exception:
        return False


def unreadable_outcome(path: Path) -> FileOutcome:
    return FileOutcome(
        file_name=path.name,
        status="rejected",
        reason=UNREADABLE_EXCEL,
        fix=UNREADABLE_EXCEL,
        row_count=0,
        messages=[f"{path.name}: {UNREADABLE_EXCEL}"],
    )


STORED_FILE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
MONTHS = {
    "jan": 1, "january": 1, "ene": 1, "enero": 1,
    "feb": 2, "february": 2, "febrero": 2,
    "mar": 3, "march": 3, "marzo": 3,
    "apr": 4, "april": 4, "abr": 4, "abril": 4,
    "may": 5, "mayo": 5,
    "jun": 6, "june": 6, "junio": 6,
    "jul": 7, "july": 7, "julio": 7,
    "aug": 8, "august": 8, "ago": 8, "agosto": 8,
    "sep": 9, "sept": 9, "september": 9, "septiembre": 9,
    "oct": 10, "october": 10, "octubre": 10,
    "nov": 11, "november": 11, "noviembre": 11,
    "dec": 12, "december": 12, "dic": 12, "diciembre": 12,
}


def parse_file_date(value: str | None) -> str:
    if not value:
        raise ValueError("missing --file-date")
    if value == "now":
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = value.strip()
    if len(text) == 10:
        return require_file_date(f"{text} 00:00:00")
    return require_file_date(text)


def require_file_date(value: str | None) -> str:
    text = "" if value is None else str(value).strip()
    if not STORED_FILE_DATE.fullmatch(text):
        raise ValueError("file date must be YYYY-MM-DD HH:MM:SS")
    datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    return text


def suggest_file_date(file_name: str) -> str:
    stem = Path(file_name).stem
    match = re.search(
        r"(?:AL\s+)?(\d{1,2})\s+([A-Za-zÁÉÍÓÚáéíóú]+)\s+(\d{4})",
        stem,
        flags=re.IGNORECASE,
    )
    now = datetime.now()
    if match:
        day = int(match.group(1))
        month = MONTHS.get(match.group(2).casefold())
        year = int(match.group(3))
        if month:
            try:
                return datetime(year, month, day, now.hour, now.minute, now.second).strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
    iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", stem)
    if iso:
        try:
            found = datetime(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)), now.hour, now.minute, now.second)
            return found.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            pass
    return now.strftime("%Y-%m-%d %H:%M:%S")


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


def preview_file(path: Path, rule: DatasetRule, *, leave_out: bool = False) -> FileOutcome:
    if suffix_of(path) not in SUPPORTED:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason="not xlsx, xlsb, or csv",
            messages=[f"{path.name}: not xlsx, xlsb, or csv"],
        )
    suggested = suggest_file_date(path.name)
    if not file_opens(path):
        outcome = unreadable_outcome(path)
        outcome.suggested_date = suggested
        return outcome
    if rule.schema == "write" and not any(version.columns for version in rule.versions):
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason="Needs columns",
            fix="Add columns on the Schema screen before uploading",
            suggested_date=suggested,
            messages=[f"{path.name}: Needs columns"],
        )
    if rule.schema == "read":
        try:
            sheets = list_sheets(path)
        except Exception:
            outcome = unreadable_outcome(path)
            outcome.suggested_date = suggested
            return outcome
        sheet_info = [{"sheet": sheet, "row_count": count_sheet_rows(path, sheet)} for sheet in sheets]
        messages = [f"{path.name}: {item['sheet']}, {item['row_count']} rows" for item in sheet_info]
        total = sum(item["row_count"] for item in sheet_info)
        return FileOutcome(
            file_name=path.name,
            status="previewed",
            row_count=total,
            sheets=sheet_info,
            suggested_date=suggested,
            messages=messages,
        )
    try:
        matched = match_path(path, rule)
    except Exception:
        outcome = unreadable_outcome(path)
        outcome.suggested_date = suggested
        return outcome
    unused = []
    matching_sheet = None
    if suffix_of(path) != ".csv":
        try:
            present = list_sheets(path)
        except Exception:
            outcome = unreadable_outcome(path)
            outcome.suggested_date = suggested
            return outcome
        accepted = {name for version in rule.versions for name in version.sheets}
        unused = [name for name in present if name not in accepted]
        if not matched.version:
            matching_sheet = _sheet_with_matching_columns(path, rule)
    if not matched.version:
        reason = matched.reason or "matches no version"
        fix = "Open Schema and add the unknown header, another sheet name, or leave the header out"
        if matching_sheet:
            reason = f"columns match, but the sheet name is different: {matching_sheet}"
            fix = "Add a version for that sheet"
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=reason,
            unknown_headers=list(matched.unknown_headers),
            missing_required=list(matched.missing_required),
            row_count=matched.row_count,
            unused_sheets=unused,
            matching_sheet=matching_sheet,
            ignored_headers=list(rule.ignored_headers),
            suggested_date=suggested,
            fix=fix,
            messages=[f"{path.name}: {reason}"],
        )
    version = _version_by_id(rule, matched.version)
    leftovers = leftover_cells(path, version, matched.mapping, rule.ignored_headers, rule.ignore_case_and_trim)
    row_count = count_mapped_rows(path, version, matched.mapping)
    unmatched = unmatched_condition_values(path, rule, version, matched.mapping)
    messages = [f"{path.name}: version {matched.version}, {row_count} rows"]
    if leftovers:
        messages.append(f"{path.name}: notes sit outside the table")
        messages.extend(f"{path.name}: {item['cell']} {item['value']}" for item in leftovers)
    return FileOutcome(
        file_name=path.name,
        status="previewed",
        version=matched.version,
        row_count=row_count,
        unknown_headers=list(matched.unknown_headers),
        missing_required=list(matched.missing_required),
        leftovers=leftovers,
        unused_sheets=unused,
        ignored_headers=list(rule.ignored_headers),
        unmatched_conditions=unmatched,
        suggested_date=suggested,
        fix="Leave these cells out for this file" if leftovers and not leave_out else None,
        messages=messages,
    )


def unmatched_condition_values(path: Path, rule: DatasetRule, version: LayoutVersion, mapping: dict[str, int]) -> list[str]:
    if not rule.conditions:
        return []
    from catalog.load.read import iter_data_chunks
    from catalog.load.text import to_text

    covered = {
        (str(item.get("column") or ""), str(item.get("when") or item.get("is") or ""))
        for item in rule.conditions
    }
    found: list[str] = []
    seen: set[str] = set()
    for _headers, chunk in iter_data_chunks(path, rule, version):
        for raw in chunk:
            for column, when in {(item[0], item[1]) for item in covered}:
                index = mapping.get(column)
                if index is None or index >= len(raw):
                    continue
                value = to_text(raw[index], trim=rule.ignore_case_and_trim)
                if value and (column, value) not in covered and value not in seen:
                    found.append(value)
                    seen.add(value)
    return found


def file_condition_values(path: Path, rule: DatasetRule, version: LayoutVersion, mapping: dict[str, int]) -> dict[str, str]:
    from catalog.load.read import iter_data_chunks
    from catalog.load.text import to_text

    values: dict[str, str] = {}
    wanted = {
        str(item.get("column") or "")
        for item in rule.conditions
        if str(item.get("scope") or "row") == "file"
    }
    if not wanted:
        return values
    for _headers, chunk in iter_data_chunks(path, rule, version):
        for raw in chunk:
            for column in wanted:
                if column in values:
                    continue
                index = mapping.get(column)
                if index is None or index >= len(raw):
                    continue
                value = to_text(raw[index], trim=rule.ignore_case_and_trim)
                if value:
                    values[column] = value
            if len(values) == len(wanted):
                return values
    return values


def _sheet_with_matching_columns(path: Path, rule: DatasetRule) -> str | None:
    from catalog.load.match import match_file
    from catalog.load.read import choose_sheet_for_version

    present = list_sheets(path)
    for version in rule.versions:
        for sheet in present:
            if sheet in version.sheets:
                continue
            trial = LayoutVersion(version.id, [sheet], version.header_row, version.columns)
            try:
                headers, _count, rows = scan_for_sheet(path, trial)
            except Exception:
                continue
            result = match_file(rule, headers, rows)
            if result.version:
                return sheet
            _ = choose_sheet_for_version
    return None


def scan_for_sheet(path: Path, version: LayoutVersion):
    from catalog.load.read import scan_version

    return scan_version(path, version)


def load_file(
    path: Path,
    rule: DatasetRule,
    file_date: str,
    *,
    yes: bool = False,
    source_url: str = "",
    notes: str = "",
    leave_out: bool = False,
) -> FileOutcome:
    try:
        file_date = require_file_date(file_date)
    except ValueError as exc:
        return FileOutcome(
            file_name=path.name,
            status="rejected",
            reason=str(exc),
            fix="Use a date and time in the form YYYY-MM-DD HH:MM:SS",
            messages=[f"{path.name}: {exc}"],
        )
    preview = preview_file(path, rule, leave_out=leave_out)
    if preview.status == "rejected":
        return preview
    if preview.leftovers and not leave_out:
        preview.status = "needs_leave_out"
        preview.reason = "notes or calculations sit outside the table"
        preview.fix = "Leave these cells out for this file"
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
            rule._file_values = file_condition_values(path, rule, version, matched.mapping)
            written, unmatched = write_chunks_then_commit(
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
                json_left_out(preview),
            )
            preview.unmatched_conditions = unmatched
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
        row_count=preview.row_count,
        rows_loaded=written,
        table_rows=table_rows,
        sheets=preview.sheets,
        leftovers=preview.leftovers,
        ignored_headers=preview.ignored_headers,
        unmatched_conditions=preview.unmatched_conditions,
        unused_sheets=preview.unused_sheets,
        suggested_date=preview.suggested_date,
        messages=messages,
    )


def json_left_out(preview: FileOutcome) -> str:
    import json

    payload = {
        "headers": preview.ignored_headers,
        "cells": preview.leftovers,
    }
    if not payload["headers"] and not payload["cells"]:
        return ""
    return json.dumps(payload, ensure_ascii=False)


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
        if outcome.status in {"rejected", "already_loaded", "needs_leave_out"}:
            failed = True
            if outcome.reason and outcome.reason not in " ".join(outcome.messages):
                print(f"{outcome.file_name}: {outcome.reason}")
    return 1 if failed else 0


def run_upload(args) -> int:
    return preview_or_load(args)
