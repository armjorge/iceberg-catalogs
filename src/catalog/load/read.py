"""Chunked readers for xlsx, xlsb, and csv."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pyxlsb import open_workbook

from catalog.load.rules import DatasetRule, LayoutVersion

CHUNK = 1000
SUPPORTED = {".xlsx", ".xlsb", ".csv"}


def is_blank_row(row: list[object]) -> bool:
    return not any(cell not in (None, "") and str(cell).strip() for cell in row)


class ReadError(RuntimeError):
    """The file cannot be read with the rule."""


def suffix_of(path: Path) -> str:
    return path.suffix.lower()


def skip_name(name: str) -> bool:
    return name.startswith(".") or name.startswith("~$")


def list_sheets(path: Path) -> list[str]:
    kind = suffix_of(path)
    if kind == ".csv":
        return [path.stem]
    if kind == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            return list(book.sheetnames)
        finally:
            book.close()
    with open_workbook(path) as book:
        return list(book.sheets)


def iter_raw_rows(path: Path, sheet: str | None) -> Iterator[list[object]]:
    kind = suffix_of(path)
    if kind not in SUPPORTED:
        raise ReadError(f"{path.name} is not xlsx, xlsb, or csv")
    if kind == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.reader(handle):
                yield list(row)
        return
    if kind == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet and sheet not in book.sheetnames:
                raise ReadError(f"{path.name} is missing sheet {sheet}")
            ws = book[sheet] if sheet else book.worksheets[0]
            for row in ws.iter_rows(values_only=True):
                yield [("" if cell is None else cell) for cell in row]
        finally:
            book.close()
        return
    with open_workbook(path) as book:
        names = list(book.sheets)
        if sheet and sheet not in names:
            raise ReadError(f"{path.name} is missing sheet {sheet}")
        chosen = sheet or names[0]
        with book.get_sheet(chosen) as ws:
            for row in ws.rows():
                values = [cell.v if cell is not None else "" for cell in row]
                yield values


def choose_sheet_for_version(path: Path, version: LayoutVersion) -> str | None:
    if suffix_of(path) == ".csv":
        return None
    present = list_sheets(path)
    for name in version.sheets:
        if name in present:
            return name
    expected = ", ".join(version.sheets) if version.sheets else "(none)"
    raise ReadError(f"{path.name} is missing sheet {expected}")


def read_headers_and_count(
    path: Path, rule: DatasetRule, version: LayoutVersion | None = None
) -> tuple[list[str], int]:
    chosen = version or (rule.versions[0] if rule.versions else None)
    if chosen is None:
        raise ReadError(f"{path.name} has no layout version")
    sheet = choose_sheet_for_version(path, chosen)
    headers: list[str] = []
    count = 0
    for index, row in enumerate(iter_raw_rows(path, sheet), start=1):
        if index < chosen.header_row:
            continue
        if index == chosen.header_row:
            headers = ["" if cell is None else str(cell) for cell in row]
            continue
        if not is_blank_row(row):
            count += 1
    return headers, count


def iter_data_chunks(
    path: Path, rule: DatasetRule, version: LayoutVersion
) -> Iterator[tuple[list[str], list[list[object]]]]:
    sheet = choose_sheet_for_version(path, version)
    headers: list[str] = []
    chunk: list[list[object]] = []
    for index, row in enumerate(iter_raw_rows(path, sheet), start=1):
        if index < version.header_row:
            continue
        if index == version.header_row:
            headers = ["" if cell is None else str(cell) for cell in row]
            continue
        if is_blank_row(row):
            continue
        chunk.append(row)
        if len(chunk) >= CHUNK:
            yield headers, chunk
            chunk = []
    if headers:
        yield headers, chunk


def scan_version(path: Path, version: LayoutVersion) -> tuple[list[str], int, list[list[object]]]:
    """Read one sheet once: headers, non-blank row count, and data rows for header checks."""
    sheet = choose_sheet_for_version(path, version)
    headers: list[str] = []
    rows: list[list[object]] = []
    count = 0
    for index, row in enumerate(iter_raw_rows(path, sheet), start=1):
        if index < version.header_row:
            continue
        if index == version.header_row:
            headers = ["" if cell is None else str(cell) for cell in row]
            continue
        rows.append(row)
        if not is_blank_row(row):
            count += 1
    return headers, count, rows


def leftover_cells(
    path: Path,
    version: LayoutVersion,
    mapping: dict[str, int],
    ignored_headers: list[str] | None = None,
    trim: bool = True,
) -> list[dict]:
    from catalog.load.text import normalize_header

    sheet = choose_sheet_for_version(path, version)
    used = set(mapping.values())
    ignored = {normalize_header(item, trim=trim) for item in (ignored_headers or [])}
    found: list[dict] = []
    headers: list[str] = []
    for index, row in enumerate(iter_raw_rows(path, sheet), start=1):
        if index < version.header_row:
            for col, cell in enumerate(row, start=1):
                if cell not in (None, "") and str(cell).strip():
                    found.append(
                        {
                            "cell": f"{get_column_letter(col)}{index}",
                            "value": str(cell),
                        }
                    )
            continue
        if index == version.header_row:
            headers = ["" if cell is None else str(cell) for cell in row]
            continue
        for col, cell in enumerate(row):
            if col in used:
                continue
            if cell in (None, "") or str(cell).strip() == "":
                continue
            header = headers[col] if col < len(headers) else ""
            if str(header).strip() and normalize_header(header, trim=trim) in ignored:
                continue
            if str(header).strip() == "":
                found.append({"cell": f"{get_column_letter(col + 1)}{index}", "value": str(cell)})
            else:
                found.append(
                    {
                        "cell": f"{get_column_letter(col + 1)}{index}",
                        "value": str(cell),
                        "header": str(header).strip(),
                    }
                )
    return found


def count_mapped_rows(path: Path, version: LayoutVersion, mapping: dict[str, int]) -> int:
    sheet = choose_sheet_for_version(path, version)
    count = 0
    indexes = list(mapping.values())
    for index, row in enumerate(iter_raw_rows(path, sheet), start=1):
        if index <= version.header_row:
            continue
        if indexes and all(
            (index_ >= len(row) or row[index_] in (None, "") or str(row[index_]).strip() == "")
            for index_ in indexes
        ):
            continue
        if not indexes and is_blank_row(row):
            continue
        count += 1
    return count


def count_sheet_rows(path: Path, sheet: str) -> int:
    return sum(1 for _ in iter_raw_rows(path, None if suffix_of(path) == ".csv" else sheet))


def iter_sheet_rows(path: Path, sheet: str) -> Iterator[tuple[int, dict[str, object]]]:
    for index, row in enumerate(iter_raw_rows(path, None if suffix_of(path) == ".csv" else sheet), start=1):
        cells = {}
        for col, value in enumerate(row, start=1):
            if value in (None, ""):
                continue
            cells[get_column_letter(col)] = value
        yield index, cells


def merged_cells(path: Path, sheet: str) -> list[str]:
    if suffix_of(path) != ".xlsx":
        return []
    book = load_workbook(path, read_only=False, data_only=True)
    try:
        if sheet not in book.sheetnames:
            return []
        return [str(item) for item in book[sheet].merged_cells.ranges]
    finally:
        book.close()
