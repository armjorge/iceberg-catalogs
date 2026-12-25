"""One test for each P1 load fix."""

from __future__ import annotations

import csv
import json
import struct
import zipfile
from pathlib import Path

import pytest
import yaml
from openpyxl import Workbook
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.table import Table

from catalog.cli import main
from catalog.load import read as read_mod
from catalog.load import write as write_mod


def _csv(path: Path, headers: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def _xlsx(path: Path, sheets: dict[str, list[list[object]]]) -> Path:
    book = Workbook()
    first = True
    for name, rows in sheets.items():
        ws = book.active if first else book.create_sheet(name)
        first = False
        ws.title = name
        for row in rows:
            ws.append(row)
    book.save(path)
    return path


def _biff_id(value: int) -> bytes:
    if value < 0x80:
        return bytes([value])
    return bytes([value & 0xFF, value >> 8])


def _biff_len(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _biff_rec(recid: int, data: bytes) -> bytes:
    return _biff_id(recid) + _biff_len(len(data)) + data


def _biff_str(text: str) -> bytes:
    encoded = text.encode("utf-16-le")
    return struct.pack("<I", len(text)) + encoded


def _write_xlsb(path: Path, headers: list[str], rows: list[list[object]]) -> Path:
    strings = list(headers)
    for row in rows:
        for cell in row:
            if isinstance(cell, str) and cell not in strings:
                strings.append(cell)
    sst = _biff_rec(0x019F, struct.pack("<II", len(strings), len(strings)))
    for text in strings:
        sst += _biff_rec(0x0013, b"\x00" + _biff_str(text))
    sst += _biff_rec(0x01A0, b"")

    sheet = _biff_rec(0x0181, b"")
    last_row = len(rows)
    last_col = max(len(headers) - 1, 0)
    sheet += _biff_rec(0x0194, struct.pack("<IIII", 0, last_row, 0, last_col))
    sheet += _biff_rec(0x0191, b"")
    sheet += _biff_rec(0x0000, struct.pack("<I", 0))
    for col, header in enumerate(headers):
        sheet += _biff_rec(0x0007, struct.pack("<III", col, 0, strings.index(header)))
    for row_index, row in enumerate(rows, start=1):
        sheet += _biff_rec(0x0000, struct.pack("<I", row_index))
        for col, cell in enumerate(row):
            if isinstance(cell, (int, float)) and not isinstance(cell, bool):
                sheet += _biff_rec(0x0005, struct.pack("<II", col, 0) + struct.pack("<d", float(cell)))
            else:
                sheet += _biff_rec(0x0007, struct.pack("<III", col, 0, strings.index(str(cell))))
    sheet += _biff_rec(0x0192, b"")
    sheet += _biff_rec(0x0182, b"")

    workbook = _biff_rec(0x0183, b"")
    workbook += _biff_rec(0x018F, b"")
    workbook += _biff_rec(0x019C, struct.pack("<II", 0, 1) + _biff_str("rId1") + _biff_str("Orders"))
    workbook += _biff_rec(0x0190, b"")
    workbook += _biff_rec(0x0184, b"")
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.bin"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/workbook.bin", workbook)
        zf.writestr("xl/_rels/workbook.bin.rels", rels)
        zf.writestr("xl/sharedStrings.bin", sst)
        zf.writestr("xl/worksheets/sheet1.bin", sheet)
    return path


def _upload(path: Path, rules: Path, dataset: str = "retail_logistics.orders", extra: list[str] | None = None) -> int:
    args = [
        "upload",
        str(path),
        "--dataset",
        dataset,
        "--file-date",
        "2026-12-01",
        "--rules",
        str(rules),
        "--yes",
    ]
    if extra:
        args.extend(extra)
    return main(args)


def test_pyiceberg_gets_boto3_session_credentials(
    rules_root: Path, local_settings: Path, monkeypatch: pytest.MonkeyPatch
):
    props = write_mod.iceberg_aws_properties()
    assert props["glue.access-key-id"] == "testing"
    assert props["glue.secret-access-key"] == "testing"
    assert props["glue.session-token"] == "testing"
    assert props["glue.region"] == "us-east-1"
    assert props["s3.access-key-id"] == "testing"
    assert props["s3.secret-access-key"] == "testing"
    assert props["s3.session-token"] == "testing"
    assert props["s3.region"] == "us-east-1"
    assert props["client.access-key-id"] == "testing"
    assert props["client.region"] == "us-east-1"

    calls: list[int] = []
    original = write_mod.refresh_credentials

    def wrapped() -> dict[str, str]:
        calls.append(1)
        return original()

    monkeypatch.setattr(write_mod, "refresh_credentials", wrapped)
    monkeypatch.setattr("catalog.load.upload.refresh_credentials", wrapped)
    folder = local_settings.parent / "two"
    folder.mkdir()
    _csv(folder / "a.csv", ["Order ID", "Item code"], [["1", "A"]])
    _csv(folder / "b.csv", ["Order ID", "Item code"], [["2", "B"]])
    assert _upload(folder, rules_root) == 0
    assert len(calls) >= 2


def test_chunks_become_parquet_and_one_commit(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(write_mod, "FILE_ROWS", 1)
    sample = _csv(tmp_path / "chunk.csv", ["Order ID", "Item code"], [["1", "A"], ["2", "B"]])
    commits = {"n": 0}
    original = Table.add_files

    def wrapped(self, *args, **kwargs):
        commits["n"] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Table, "add_files", wrapped)
    assert _upload(sample, rules_root) == 0
    parquet = list((tmp_path / "warehouse").rglob("*.parquet"))
    assert len(parquet) >= 2
    assert commits["n"] == 1


def test_original_is_saved_before_rows(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    sample = _csv(tmp_path / "order.csv", ["Order ID", "Item code"], [["1", "A"]])
    blocked = tmp_path / "originals"
    blocked.write_text("not a folder", encoding="utf-8")
    monkeypatch.setenv("CATALOG_ORIGINALS", str(blocked))
    code = _upload(sample, rules_root)
    assert code != 0
    warehouse = tmp_path / "warehouse"
    assert not warehouse.exists() or list(warehouse.rglob("*.parquet")) == []


def test_fingerprint_lives_on_the_table_snapshot(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(tmp_path / "same.csv", ["Order ID", "Item code"], [["1", "A"]])
    assert _upload(sample, rules_root) == 0
    table = write_mod.ensure_table(write_mod.load_rule_for_tests(rules_root, "retail_logistics.orders"))
    snapshots = table.metadata.snapshots
    props = snapshots[-1].summary.additional_properties
    assert "fingerprint" in props
    assert "file_id" in props

    def boom(*_args, **_kwargs):
        raise RuntimeError("files table failed")

    monkeypatch.setattr(write_mod, "record_files_row", boom)
    other = _csv(tmp_path / "second.csv", ["Order ID", "Item code"], [["2", "B"]])
    _upload(other, rules_root)
    capsys.readouterr()
    again = [
        "upload",
        str(other),
        "--dataset",
        "retail_logistics.orders",
        "--file-date",
        "2026-12-01",
        "--rules",
        str(rules_root),
    ]
    code = main(again)
    text = capsys.readouterr().out.lower()
    assert code != 0
    assert "yes" in text or "again" in text

    second_rule = {
        "dataset": "retail_logistics.other",
        "schema": "write",
        "versions": {
            "v1": {
                "sheets": ["Orders"],
                "header_row": 1,
                "columns": [
                    {"name": "order_id", "headers": ["Order ID"], "optional": False},
                    {"name": "item_code", "headers": ["Item code"], "optional": False},
                ],
            }
        },
    }
    path = rules_root / "rules" / "retail_logistics" / "other.yml"
    path.write_text(yaml.safe_dump(second_rule, sort_keys=False), encoding="utf-8")
    assert _upload(sample, rules_root, dataset="retail_logistics.other") == 0


def test_each_version_uses_its_own_sheet_and_header_row(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    rule = yaml.safe_load((rules_root / "rules" / "retail_logistics" / "orders.yml").read_text(encoding="utf-8"))
    rule["versions"]["v2"]["sheets"] = ["Sales"]
    rule["versions"]["v2"]["header_row"] = 2
    (rules_root / "rules" / "retail_logistics" / "orders.yml").write_text(
        yaml.safe_dump(rule, sort_keys=False), encoding="utf-8"
    )
    sample = _xlsx(
        tmp_path / "sales.xlsx",
        {"Sales": [["title"], ["Order ID", "Item code", "UNITS_JAN", "Store"], ["9", "003", "1", "B"]]},
    )
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "retail_logistics.orders",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    text = capsys.readouterr().out
    assert code == 0
    assert "v2" in text
    assert "1 rows" in text or "1 row" in text


def test_bad_headers_stop_with_a_clear_reason(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    identical = _csv(tmp_path / "dup.csv", ["Order ID", "Order ID", "Item code"], [["1", "2", "A"]])
    same_column = _csv(tmp_path / "alias.csv", ["Order ID", "order_id", "Item code"], [["1", "2", "A"]])
    for sample in (identical, same_column):
        code = main(
            [
                "upload",
                str(sample),
                "--dataset",
                "retail_logistics.orders",
                "--rules",
                str(rules_root),
                "--preview",
            ]
        )
        text = capsys.readouterr().out.lower()
        assert code != 0
        assert "header" in text or "column" in text
        assert "unknown headers" not in text
    nameless = _csv(tmp_path / "blank.csv", ["Order ID", "Item code", ""], [["1", "A", "hidden"]])
    preview = main(
        [
            "upload",
            str(nameless),
            "--dataset",
            "retail_logistics.orders",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    text = capsys.readouterr().out.lower()
    assert preview == 0
    assert "notes sit outside the table" in text
    loaded = main(
        [
            "upload",
            str(nameless),
            "--dataset",
            "retail_logistics.orders",
            "--file-date",
            "2026-12-01",
            "--rules",
            str(rules_root),
        ]
    )
    assert loaded != 0


def test_new_rule_column_is_added_to_the_table(
    rules_root: Path, local_settings: Path, tmp_path: Path
):
    first = _csv(tmp_path / "v1.csv", ["Order ID", "Item code"], [["1", "A"]])
    assert _upload(first, rules_root) == 0
    rule_path = rules_root / "rules" / "retail_logistics" / "orders.yml"
    rule = yaml.safe_load(rule_path.read_text(encoding="utf-8"))
    rule["versions"]["v1"]["columns"].append({"name": "note", "headers": ["Note"], "optional": True})
    rule_path.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    second = _csv(tmp_path / "note.csv", ["Order ID", "Item code", "Note"], [["2", "B", "ok"]])
    assert _upload(second, rules_root) == 0
    table = write_mod.ensure_table(write_mod.load_rule_for_tests(rules_root, "retail_logistics.orders"))
    names = [field.name for field in table.schema().fields]
    assert "note" in names
    values = table.scan().to_arrow().column("note").to_pylist()
    assert "ok" in values


def test_s3_layout_includes_the_initiative_folder(
    rules_root: Path, local_settings: Path, tmp_path: Path
):
    sample = _csv(tmp_path / "layout.csv", ["Order ID", "Item code"], [["1", "A"]])
    assert _upload(sample, rules_root) == 0
    originals = list((tmp_path / "originals").rglob("layout.csv"))
    assert originals
    parts = originals[0].parts
    assert "retail" in parts
    assert "retail_logistics" in parts
    assert "orders" in parts
    warehouse_parts = []
    for path in (tmp_path / "warehouse").rglob("metadata"):
        warehouse_parts.extend(path.parts)
    assert "retail" in warehouse_parts
    assert "retail_logistics" in warehouse_parts
    assert "orders" in warehouse_parts


def test_hidden_and_excel_lock_files_are_skipped(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    folder = tmp_path / "mix"
    folder.mkdir()
    _csv(folder / "ok.csv", ["Order ID", "Item code"], [["1", "A"]])
    _csv(folder / ".secret.csv", ["Order ID", "Item code"], [["2", "B"]])
    _csv(folder / "~$lock.csv", ["Order ID", "Item code"], [["3", "C"]])
    code = main(
        [
            "upload",
            str(folder),
            "--dataset",
            "retail_logistics.orders",
            "--file-date",
            "2026-12-01",
            "--rules",
            str(rules_root),
            "--yes",
        ]
    )
    text = capsys.readouterr().out
    assert code == 0
    assert "ok.csv" in text
    assert ".secret.csv" not in text
    assert "~$lock.csv" not in text
    names = {path.name for path in (tmp_path / "originals").rglob("*") if path.is_file()}
    assert names == {"ok.csv"}


def test_file_row_count_uses_a_file_id_filter(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    sample = _csv(tmp_path / "count.csv", ["Order ID", "Item code"], [["1", "A"], ["2", "B"]])
    seen: dict[str, object] = {}
    original = Table.scan

    def wrapped(self, *args, **kwargs):
        seen["row_filter"] = kwargs.get("row_filter")
        if seen["row_filter"] is None and args:
            seen["row_filter"] = args[0]
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Table, "scan", wrapped)
    assert _upload(sample, rules_root) == 0
    assert seen.get("row_filter") is not None
    assert "file_id" in str(seen["row_filter"])


def test_xlsb_date_serial_converts_when_the_rule_marks_a_date(
    rules_root: Path, local_settings: Path, tmp_path: Path
):
    rule_path = rules_root / "rules" / "retail_logistics" / "orders.yml"
    rule = yaml.safe_load(rule_path.read_text(encoding="utf-8"))
    rule["versions"]["v1"]["columns"].append(
        {"name": "sold_on", "headers": ["Sold on"], "optional": False, "date": True}
    )
    rule_path.write_text(yaml.safe_dump(rule, sort_keys=False), encoding="utf-8")
    sample = _write_xlsb(tmp_path / "dates.xlsb", ["Order ID", "Item code", "Sold on"], [["1", "A", 44927]])
    assert _upload(sample, rules_root) == 0
    table = write_mod.ensure_table(write_mod.load_rule_for_tests(rules_root, "retail_logistics.orders"))
    values = table.scan().to_arrow().column("sold_on").to_pylist()
    assert values == ["2023-01-01"]


def test_only_not_found_means_a_missing_table(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(tmp_path / "deny.csv", ["Order ID", "Item code"], [["1", "A"]])

    class FakeCatalog:
        def create_namespace(self, *_args, **_kwargs):
            return None

        def load_table(self, ident):
            if ident.endswith(".files"):
                raise NoSuchTableError(ident)
            raise RuntimeError("AccessDenied: not allowed")

        def create_table(self, *_args, **_kwargs):
            raise AssertionError("must not treat AccessDenied as a missing table")

    monkeypatch.setattr(write_mod, "catalog", lambda: FakeCatalog())
    code = _upload(sample, rules_root)
    text = capsys.readouterr().out
    assert code != 0
    assert "AccessDenied" in text or "not allowed" in text
