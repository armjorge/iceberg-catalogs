"""Draft a dataset rule from one file. Save only after a yes."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from catalog.load.read import count_sheet_rows, iter_raw_rows, list_sheets, suffix_of
from catalog.load.rules import RuleError, load_rule, save_rule, split_dataset
from catalog.load.upload import resolve_rules_folder


class ProfileError(RuntimeError):
    """The draft cannot be built from the file."""


def _first_header_row(path: Path, sheet: str) -> int:
    chosen = None if suffix_of(path) == ".csv" else sheet
    for index, row in enumerate(iter_raw_rows(path, chosen), start=1):
        if any(str(cell).strip() for cell in row if cell not in (None, "")):
            return index
    return 1


def column_name(header: str) -> str:
    decomposed = unicodedata.normalize("NFKD", header)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    slug = re.sub(r"[^a-z0-9]+", "_", without_accents.casefold()).strip("_")
    return slug


def draft_rule(path: Path, dataset: str, schema: str) -> dict:
    sheets = list_sheets(path)
    draft: dict = {"dataset": dataset, "schema": schema}
    if schema == "write":
        headers: list[str] = []
        sheet = sheets[0]
        header_row = _first_header_row(path, sheet)
        chosen = None if suffix_of(path) == ".csv" else sheet
        for index, row in enumerate(iter_raw_rows(path, chosen), start=1):
            if index == header_row:
                headers = [str(cell) for cell in row if str(cell).strip()]
                break
        names: dict[str, str] = {}
        columns = []
        for header in headers:
            name = column_name(header)
            if not name:
                raise ProfileError(f"header {header!r} does not make a column name")
            if name in names:
                raise ProfileError(
                    f"two headers give the same name {name}: {names[name]!r} and {header!r}"
                )
            names[name] = header
            columns.append({"name": name, "headers": [header], "optional": False})
        draft["ignore_case_and_trim"] = True
        draft["versions"] = {
            "v1": {
                "sheets": [sheet],
                "header_row": header_row,
                "columns": columns,
            }
        }
        return draft
    header_rows = {sheet: _first_header_row(path, sheet) for sheet in sheets}
    tables = []
    for sheet in sheets:
        header = header_rows[sheet]
        total = count_sheet_rows(path, sheet)
        tables.append(
            {
                "sheet": sheet,
                "header_rows": [header],
                "data_rows": [header + 1, total] if total > header else [],
            }
        )
    draft["sheets"] = sheets
    draft["header_rows"] = header_rows
    draft["tables"] = tables
    return draft


def draft_from_file(path: Path, dataset: str, schema: str) -> dict:
    return draft_rule(path, dataset, schema)


def _sheet_layout(path: Path, sheet: str) -> tuple[int, list[str], list[bool]]:
    chosen = None if suffix_of(path) == ".csv" else sheet
    rows = list(iter_raw_rows(path, chosen))
    header_row = 1
    best = -1
    for index, row in enumerate(rows[:25], start=1):
        filled = sum(1 for cell in row if cell not in (None, "") and str(cell).strip())
        texty = sum(
            1
            for cell in row
            if cell not in (None, "") and str(cell).strip() and not str(cell).strip().replace(".", "", 1).isdigit()
        )
        score = filled + texty
        if score > best:
            best = score
            header_row = index
    headers: list[str] = []
    data_flags: list[bool] = []
    for index, row in enumerate(rows, start=1):
        if index == header_row:
            headers = ["" if cell is None else str(cell) for cell in row]
            data_flags = [False] * len(headers)
            continue
        if index > header_row:
            if len(row) > len(data_flags):
                data_flags.extend([False] * (len(row) - len(data_flags)))
                headers.extend([""] * (len(row) - len(headers)))
            for col, cell in enumerate(row):
                if col < len(data_flags) and cell not in (None, "") and str(cell).strip():
                    data_flags[col] = True
    return header_row, headers, data_flags


def _kept_headers(path: Path, sheet: str) -> tuple[int, list[str]]:
    header_row, headers, _data_flags = _sheet_layout(path, sheet)
    kept = [header for header in headers if header.strip()]
    return header_row, kept


def _best_sheet(path: Path, preferred: tuple[str, ...] | None = None) -> str:
    sheets = list_sheets(path)
    chosen = sheets[0]
    best = -1
    for sheet in sheets:
        _header_row, kept = _kept_headers(path, sheet)
        key = tuple(item.strip() for item in kept)
        score = 1000 if preferred and key == preferred else 0
        score += sum(1 for header in kept if str(header).strip())
        if score > best:
            best = score
            chosen = sheet
    return chosen


def draft_page_rule(paths: list[Path], dataset: str, schema: str) -> dict:
    if not paths:
        draft = {"dataset": dataset, "schema": schema, "ignore_case_and_trim": True}
        if schema == "write":
            draft["versions"] = {}
        else:
            draft["tables"] = []
            _database, table = split_dataset(dataset)
            draft["stored_table"] = table
            draft["stored_info"] = f"{table}_sheet_info"
        return {"draft": draft, "compare": []}
    if schema == "read":
        draft = draft_rule(paths[0], dataset, schema)
        _database, table = split_dataset(dataset)
        draft["stored_table"] = table
        draft["stored_info"] = f"{table}_sheet_info"
        return {"draft": draft, "compare": [], "inspect_files": [path.name for path in paths]}
    layouts: list[dict] = []
    compare: list[dict] = []
    counts: dict[tuple[str, ...], int] = {}
    for path in paths:
        for sheet in list_sheets(path):
            _header_row, kept = _kept_headers(path, sheet)
            key = tuple(item.strip() for item in kept)
            counts[key] = counts.get(key, 0) + 1
    preferred = max(counts, key=counts.get) if counts else None
    for path in paths:
        sheet = _best_sheet(path, preferred)
        header_row, kept = _kept_headers(path, sheet)
        key = tuple(item.strip() for item in kept)
        found = next((item for item in layouts if item["key"] == key), None)
        if found is None:
            layouts.append({"key": key, "headers": kept, "sheet": sheet, "header_row": header_row, "files": [path.name]})
        else:
            found["files"].append(path.name)
            if sheet not in found.get("sheets", [found["sheet"]]):
                found.setdefault("sheets", [found["sheet"]]).append(sheet)
        compare.append({"file": path.name, "sheet": sheet, "headers": kept})
    versions = {}
    for index, layout in enumerate(layouts, start=1):
        names: dict[str, int] = {}
        columns = []
        for header in layout["headers"]:
            name = column_name(header)
            needs_name = (not name) or (name in names)
            if name:
                names[name] = names.get(name, 0) + 1
            columns.append(
                {
                    "name": "" if needs_name else name,
                    "headers": [header] if header.strip() else [],
                    "optional": False,
                    "needs_name": needs_name or not name,
                }
            )
        versions[f"v{index}"] = {
            "sheets": layout.get("sheets") or [layout["sheet"]],
            "header_row": layout["header_row"],
            "columns": columns,
        }
    draft = {
        "dataset": dataset,
        "schema": "write",
        "ignore_case_and_trim": True,
        "ignored_headers": [],
        "versions": versions,
    }
    return {"draft": merge_identical_versions(draft), "compare": compare}


def merge_identical_versions(draft: dict) -> dict:
    versions = draft.get("versions") or {}
    merged: list[dict] = []
    for version in versions.values():
        key = (
            int(version.get("header_row") or 1),
            tuple(
                tuple(str(header).strip() for header in (column.get("headers") or []) if str(header).strip())
                for column in (version.get("columns") or [])
            ),
        )
        found = next((item for item in merged if item["key"] == key), None)
        if found is None:
            body = dict(version)
            body["sheets"] = list(version.get("sheets") or [])
            merged.append({"key": key, "version": body})
            continue
        for sheet in version.get("sheets") or []:
            if sheet not in found["version"]["sheets"]:
                found["version"]["sheets"].append(sheet)
    draft["versions"] = {f"v{index}": item["version"] for index, item in enumerate(merged, start=1)}
    return draft


def save_draft(folder: Path, dataset: str, draft: dict) -> Path:
    split_dataset(dataset)
    return save_rule(folder, dataset, draft)


def run_profile(args) -> int:
    path = Path(args.path)
    if not path.is_file():
        print(f"the path was not found; expected {path}")
        return 1
    try:
        folder = resolve_rules_folder(getattr(args, "rules", None))
    except RuleError as exc:
        print(str(exc))
        return 1
    if not folder.is_dir():
        print(f"the rules folder was not found; expected {folder}")
        return 1
    schema = getattr(args, "schema", None)
    if not schema:
        try:
            schema = load_rule(folder, args.dataset).schema
        except RuleError:
            schema = "read"
    try:
        draft = draft_from_file(path, args.dataset, schema)
    except ProfileError as exc:
        print(str(exc))
        return 1
    print("draft rule:")
    for key, value in draft.items():
        print(f"  {key}: {value}")
    confirmed = bool(getattr(args, "yes", False))
    if not confirmed:
        answer = input("save this rule? yes/no: ").strip().lower()
        confirmed = answer in {"y", "yes"}
    if not confirmed:
        print("the draft was not saved")
        return 1
    saved = save_draft(folder, args.dataset, draft)
    print(f"saved {saved}")
    return 0
