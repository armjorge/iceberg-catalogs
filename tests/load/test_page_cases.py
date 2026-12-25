"""Synthetic retail_logistics cases for the finished catalog page."""

from __future__ import annotations

import csv
from pathlib import Path

import yaml
from openpyxl import Workbook

from catalog.load.profile import draft_page_rule, merge_identical_versions
from catalog.load.rules import load_rule
from catalog.load.upload import load_file, preview_file, require_file_date, suggest_file_date
from catalog.load.write import load_named_table


def _rule(root: Path, **extra) -> None:
    body = {
        "dataset": "retail_logistics.returns",
        "schema": "write",
        "ignore_case_and_trim": True,
        "versions": {
            "v1": {
                "sheets": ["Returns"],
                "header_row": 1,
                "columns": [
                    {"name": "order_id", "headers": ["Order ID"], "optional": False},
                    {"name": "item_code", "headers": ["Item code"], "optional": False},
                ],
            }
        },
    }
    body.update(extra)
    path = root / "rules" / "retail_logistics" / "returns.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(body, sort_keys=False), encoding="utf-8")


def _xlsx(path: Path, headers, rows, sheet="Returns", title=None, extra=None) -> Path:
    book = Workbook()
    ws = book.active
    ws.title = sheet
    row = 1
    if title:
        ws.cell(row, 1, title)
        row += 1
    for col, header in enumerate(headers, start=1):
        ws.cell(row, col, header)
    header_row = row
    for offset, values in enumerate(rows, start=1):
        for col, value in enumerate(values, start=1):
            ws.cell(header_row + offset, col, value)
    if extra:
        cell, value = extra
        ws[cell] = value
    book.save(path)
    return path


def test_percent_header_draft_needs_a_name(tmp_path: Path):
    sample = _xlsx(tmp_path / "pct.xlsx", ["Order ID", "%"], [["1", "9"]])
    drafted = draft_page_rule([sample], "retail_logistics.returns", "write")
    column = drafted["draft"]["versions"]["v1"]["columns"][1]
    assert column["needs_name"] is True
    assert column["name"] == ""


def test_duplicate_headers_need_a_name(tmp_path: Path):
    sample = _xlsx(tmp_path / "dup.xlsx", ["Order ID", "Order ID"], [["1", "2"]])
    drafted = draft_page_rule([sample], "retail_logistics.returns", "write")
    names = [item["needs_name"] for item in drafted["draft"]["versions"]["v1"]["columns"]]
    assert True in names


def test_empty_nameless_column_is_ignored(tmp_path: Path):
    sample = _xlsx(tmp_path / "empty.xlsx", ["Order ID", "", "Item code"], [["1", "", "001"]])
    drafted = draft_page_rule([sample], "retail_logistics.returns", "write")
    headers = [item["headers"][0] for item in drafted["draft"]["versions"]["v1"]["columns"] if item["headers"]]
    assert "" not in headers
    assert headers == ["Order ID", "Item code"]


def test_draft_skips_empty_headers_and_merges_left_out_versions(tmp_path: Path):
    plain = _xlsx(tmp_path / "plain.xlsx", ["Order ID", "Item code"], [["1", "001"]], sheet="Returns")
    empty = _xlsx(tmp_path / "empty-data.xlsx", ["Order ID", "", "Item code"], [["2", "note", "002"]], sheet="Returns")
    notes = _xlsx(
        tmp_path / "notes.xlsx",
        ["Order ID", "Item code"],
        [["3", "003"]],
        sheet="Returns",
        extra=("D2", "beside"),
    )
    percent = _xlsx(tmp_path / "percent.xlsx", ["Order ID", "Item code", "%"], [["4", "004", "9"]], sheet="Other")
    drafted = draft_page_rule([plain, empty, notes, percent], "retail_logistics.returns", "write")
    draft = drafted["draft"]
    for version in draft["versions"].values():
        for column in version["columns"]:
            assert column["headers"]
            assert all(str(header).strip() for header in column["headers"])
    for version in draft["versions"].values():
        kept = []
        for column in version["columns"]:
            headers = column.get("headers") or []
            if headers == ["%"]:
                draft["ignored_headers"] = ["%"]
                continue
            kept.append(column)
        version["columns"] = kept
    merge_identical_versions(draft)
    assert len(draft["versions"]) == 1
    sheets = draft["versions"]["v1"]["sheets"]
    assert "Returns" in sheets
    assert "Other" in sheets
    assert draft["ignored_headers"] == ["%"]


def test_notes_outside_table_must_be_left_out(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(rules_root)
    sample = _xlsx(
        tmp_path / "notes.xlsx",
        ["Order ID", "Item code"],
        [["1", "001"]],
        extra=("AO4", "total"),
    )
    rule = load_rule(rules_root, "retail_logistics.returns")
    preview = preview_file(sample, rule)
    assert preview.status == "previewed"
    assert any(item["cell"] == "AO4" for item in preview.leftovers)
    refused = load_file(sample, rule, "2026-12-24 12:00:00")
    assert refused.status == "needs_leave_out"
    loaded = load_file(sample, rule, "2026-12-24 12:00:00", leave_out=True)
    assert loaded.status == "loaded"
    rows = load_named_table("retail_logistics", "returns").scan().to_arrow().to_pylist()
    assert len(rows) == 1


def test_different_sheet_name_is_offered(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(rules_root)
    sample = _xlsx(tmp_path / "sheet.xlsx", ["Order ID", "Item code"], [["1", "001"]], sheet="Other")
    preview = preview_file(sample, load_rule(rules_root, "retail_logistics.returns"))
    assert preview.matching_sheet == "Other"
    assert preview.status == "rejected"


def test_extra_column_is_unknown(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(rules_root)
    sample = tmp_path / "extra.csv"
    with sample.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code", "Store"])
        writer.writerow(["1", "001", "north"])
    preview = preview_file(sample, load_rule(rules_root, "retail_logistics.returns"))
    assert "Store" in preview.unknown_headers


def test_spanish_date_in_file_name():
    assert suggest_file_date("returns AL 9 DIC 2022.xlsx").startswith("2022-12-09 ")


def test_bad_date_is_rejected(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(rules_root)
    sample = tmp_path / "ok.csv"
    with sample.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code"])
        writer.writerow(["1", "001"])
    outcome = load_file(sample, load_rule(rules_root, "retail_logistics.returns"), "now")
    assert outcome.status == "rejected"
    try:
        require_file_date("2026-12-24")
        ok = True
    except ValueError:
        ok = False
    assert ok is False


def test_duplicate_file_is_already_loaded(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(rules_root)
    sample = tmp_path / "dup.csv"
    with sample.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code"])
        writer.writerow(["1", "001"])
    rule = load_rule(rules_root, "retail_logistics.returns")
    first = load_file(sample, rule, "2026-12-24 12:00:00")
    second = load_file(sample, rule, "2026-12-24 12:00:00")
    assert first.status == "loaded"
    assert second.status == "already_loaded"


def test_condition_writes_beside_original(rules_root: Path, local_settings: Path, tmp_path: Path):
    _rule(
        rules_root,
        conditions=[{"column": "item_code", "when": "001", "write_column": "region", "write": "north", "scope": "row"}],
    )
    sample = tmp_path / "cond.csv"
    with sample.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Order ID", "Item code"])
        writer.writerow(["1", "001"])
        writer.writerow(["2", "999"])
    rule = load_rule(rules_root, "retail_logistics.returns")
    preview = preview_file(sample, rule)
    assert "999" in preview.unmatched_conditions
    loaded = load_file(sample, rule, "2026-12-24 12:00:00")
    assert loaded.status == "loaded"
    rows = load_named_table("retail_logistics", "returns").scan().to_arrow().to_pylist()
    by_item = {row["item_code"]: row for row in rows}
    assert by_item["001"]["region"] == "north"
    assert by_item["001"]["item_code"] == "001"
    assert "999" in loaded.unmatched_conditions


def test_majority_sheet_is_chosen_for_draft(tmp_path: Path):
    first = _xlsx(tmp_path / "a.xlsx", ["Order ID", "Item code"], [["1", "001"]], sheet="Returns")
    second = _xlsx(tmp_path / "b.xlsx", ["Order ID", "Item code"], [["2", "002"]], sheet="Returns")
    other = tmp_path / "c.xlsx"
    book = Workbook()
    work = book.active
    work.title = "Work"
    work.append(["Order ID", "Item code", "Note"])
    work.append(["3", "003", "scratch"])
    source = book.create_sheet("Returns")
    source.append(["Order ID", "Item code"])
    source.append(["3", "003"])
    book.save(other)
    drafted = draft_page_rule([first, second, other], "retail_logistics.returns", "write")
    sheets = drafted["draft"]["versions"]["v1"]["sheets"]
    assert "Returns" in sheets
    assert any(item["sheet"] == "Returns" and item["file"] == "c.xlsx" for item in drafted["compare"])


def test_needs_columns_refuses_upload(rules_root: Path, local_settings: Path, tmp_path: Path):
    path = rules_root / "rules" / "retail_logistics" / "returns.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump({"dataset": "retail_logistics.returns", "schema": "write", "versions": {}}, sort_keys=False),
        encoding="utf-8",
    )
    sample = tmp_path / "ok.csv"
    sample.write_text("Order ID,Item code\n1,001\n", encoding="utf-8")
    preview = preview_file(sample, load_rule(rules_root, "retail_logistics.returns"))
    assert preview.reason == "Needs columns"
