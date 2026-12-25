"""Schema-on-read upload, profile, and preview."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from openpyxl import Workbook

from catalog.cli import main
from catalog.load import write as write_mod


def _demand(path: Path) -> Path:
    book = Workbook()
    ws = book.active
    ws.title = "Demand"
    ws.merge_cells("A1:B1")
    ws["A1"] = "Weekly demand"
    ws["A2"] = "Code"
    ws["B2"] = "Qty"
    ws["A3"] = "001"
    ws["B3"] = 4
    book.save(path)
    return path


def _write_rule(root: Path) -> None:
    path = root / "rules" / "health_demand" / "demand.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump({"dataset": "health_demand.demand", "schema": "read"}, sort_keys=False),
        encoding="utf-8",
    )


def test_schema_on_read_stores_one_row_per_sheet_row(
    rules_root: Path, local_settings: Path, tmp_path: Path
):
    _write_rule(rules_root)
    sample = _demand(tmp_path / "demand.xlsx")
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "health_demand.demand",
            "--file-date",
            "2026-12-01",
            "--rules",
            str(rules_root),
            "--yes",
        ]
    )
    assert code == 0
    table = write_mod.load_named_table("health_demand", "demand")
    rows = table.scan().to_arrow().to_pylist()
    assert len(rows) == 3
    third = next(row for row in rows if str(row["row_number"]) == "3")
    cells = json.loads(third["cells"])
    assert cells["A"] == "001"
    assert str(cells["B"]) in {"4", "4.0"}
    assert third["sheet"] == "Demand"
    assert third["file_name"] == "demand.xlsx"
    assert third["file_date"]
    assert third["loaded_at"]
    assert third["file_id"]
    info = write_mod.load_named_table("health_demand", "demand_sheet_info").scan().to_arrow().to_pylist()
    kinds = {row["kind"] for row in info}
    assert "header" in kinds
    assert "merged" in kinds


def test_profile_saves_the_draft_only_after_yes(
    rules_root: Path, local_settings: Path, tmp_path: Path, monkeypatch
):
    sample = _demand(tmp_path / "demand.xlsx")
    rule_path = rules_root / "rules" / "health_demand" / "profiled.yml"
    monkeypatch.setattr("builtins.input", lambda *_args, **_kwargs: "no")
    code = main(
        [
            "profile",
            str(sample),
            "--dataset",
            "health_demand.profiled",
            "--rules",
            str(rules_root),
        ]
    )
    assert code != 0
    assert not rule_path.is_file()
    code = main(
        [
            "profile",
            str(sample),
            "--dataset",
            "health_demand.profiled",
            "--rules",
            str(rules_root),
            "--yes",
        ]
    )
    assert code == 0
    saved = yaml.safe_load(rule_path.read_text(encoding="utf-8"))
    assert saved["dataset"] == "health_demand.profiled"
    assert saved["schema"] == "read"
    assert saved.get("header_rows") or saved.get("sheets")


def test_schema_on_read_preview_lists_sheets_without_aws(
    rules_root: Path,
    local_settings: Path,
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    _write_rule(rules_root)
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    sample = _demand(tmp_path / "demand.xlsx")
    code = main(
        [
            "upload",
            str(sample),
            "--dataset",
            "health_demand.demand",
            "--rules",
            str(rules_root),
            "--preview",
        ]
    )
    text = capsys.readouterr().out
    assert code == 0
    assert "Demand" in text
    assert "3" in text
    originals = tmp_path / "originals"
    assert not originals.exists() or list(originals.rglob("*")) == []
