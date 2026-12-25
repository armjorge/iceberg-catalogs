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
