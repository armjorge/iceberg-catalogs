"""P1 upload, preview, and load tests."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from catalog.cli import main


def _csv(path: Path, headers: list[str], rows: list[list[str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def _xlsx(path: Path, headers: list[str], rows: list[list[object]], sheet: str = "Orders") -> Path:
    book = Workbook()
    ws = book.active
    ws.title = sheet
    ws.append(headers)
    for row in rows:
        ws.append(row)
    book.save(path)
    return path


def test_preview_needs_no_aws(
    rules_root: Path,
    local_settings: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    folder = tmp_path / "in"
    folder.mkdir()
    _csv(folder / "ok.csv", ["Order ID", "Item code", "UNITS JAN"], [["1", "001", "2"]])
    code = main(
        [
            "upload",
            str(folder),
            "--dataset",
            "retail_logistics.orders",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "v1" in out
    originals = tmp_path / "originals"
    assert not originals.exists() or list(originals.rglob("*")) == []


def test_missing_rules_folder_names_path(
    local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    missing = tmp_path / "absent-rules"
    sample = _csv(tmp_path / "a.csv", ["Order ID", "Item code"], [["1", "A"]])
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "retail_logistics.orders",
            "--rules",
            str(missing),
            "--preview",
        ]
    )
    text = capsys.readouterr().out
    assert code != 0
    assert str(missing) in text


def test_missing_rule_names_expected_file(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(tmp_path / "a.csv", ["Order ID", "Item code"], [["1", "A"]])
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "retail_logistics.other",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    text = capsys.readouterr().out
    expected = str(rules_root / "rules" / "retail_logistics" / "other.yml")
    assert code != 0
    assert expected in text


def test_unmatched_file_lists_unknown_and_missing(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(tmp_path / "bad.csv", ["Order ID", "Mystery"], [["1", "x"]])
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
    assert code != 0
    assert "Mystery" in text
    assert "Item code" in text or "item_code" in text


def test_upload_loads_valid_files_and_stops_invalid(
    rules_root: Path,
    local_settings: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    folder = tmp_path / "batch"
    folder.mkdir()
    _csv(folder / "v1.csv", ["Order ID", "Item code", "UNITS JAN"], [["10", "001", "3"]])
    _xlsx(folder / "v2.xlsx", ["Order ID", "Item code", "UNITS_JAN", "Store"], [["11", "002", 4, "A"]])
    _csv(folder / "bad.csv", ["Order ID", "Nope"], [["12", "z"]])
    code = main(
        [
            "upload",
            str(folder),
            "--dataset",
            "retail_logistics.orders",
            "--file-date",
            "now",
            "--rules",
            str(rules_root),
            "--yes",
        ]
    )
    text = capsys.readouterr().out
    assert "v1.csv" in text
    assert "v2.xlsx" in text
    assert "bad.csv" in text
    assert "Nope" in text
    originals = tmp_path / "originals"
    names = {path.name for path in originals.rglob("*") if path.is_file()}
    assert "v1.csv" in names
    assert "v2.xlsx" in names
    assert "bad.csv" not in names
    assert code != 0


def test_second_load_needs_yes(
    rules_root: Path, local_settings: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    sample = _csv(tmp_path / "once.csv", ["Order ID", "Item code"], [["1", "001"]])
    args = [
        "upload",
        str(sample),
        "--dataset",
        "retail_logistics.orders",
        "--file-date",
        "2026-12-01",
        "--rules",
        str(rules_root),
        "--yes",
    ]
    assert main(args) == 0
    capsys.readouterr()
    args_no_yes = [item for item in args if item != "--yes"]
    code = main(args_no_yes)
    text = capsys.readouterr().out
    assert code != 0
    assert "yes" in text.lower() or "again" in text.lower()


def test_ignore_case_and_trim_on_by_default(rules_root: Path, local_settings: Path, tmp_path: Path):
    sample = _csv(tmp_path / "trim.csv", [" Item code ", "ORDER ID"], [[" 001 ", "9"]])
    from catalog.load.match import match_file
    from catalog.load.read import read_headers_and_count
    from catalog.load.rules import load_rule

    rule = load_rule(rules_root, "retail_logistics.orders")
    headers, count = read_headers_and_count(sample, rule)
    result = match_file(rule, headers)
    assert result.version == "v1"
    assert count == 1


def test_rules_folder_saved_after_first_use(
    rules_root: Path, local_settings: Path, tmp_path: Path
):
    sample = _csv(tmp_path / "ok.csv", ["Order ID", "Item code"], [["1", "A1"]])
    assert (
        main(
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
        == 0
    )
    saved = json.loads(local_settings.read_text(encoding="utf-8"))
    assert saved["rules_folder"] == str(rules_root.resolve())
    assert main(["upload", str(sample), "--dataset", "retail_logistics.orders", "--preview"]) == 0


def test_upload_without_login_stops(
    rules_root: Path,
    local_settings: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    monkeypatch.delenv("CATALOG_TEST", raising=False)
    monkeypatch.setenv("CATALOG_FORCE_LOGIN_CHECK", "1")
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("CATALOG_AWS_ENDPOINT", raising=False)

    def no_login(*_args, **_kwargs):
        from catalog.init.session import NeedsLogin

        raise NeedsLogin("sign-in is required")

    monkeypatch.setattr("catalog.load.upload.require_session", no_login)
    sample = _csv(tmp_path / "ok.csv", ["Order ID", "Item code"], [["1", "A1"]])
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "retail_logistics.orders",
            "--file-date",
            "now",
            "--rules",
            str(rules_root),
        ]
    )
    text = capsys.readouterr().out.lower()
    assert code != 0
    assert "login" in text or "sign-in" in text or "aws" in text
