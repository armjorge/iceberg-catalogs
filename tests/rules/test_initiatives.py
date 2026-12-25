"""Initiative list rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from catalog.load.initiatives import add_database, load_initiatives, move_database, save_initiatives
from catalog.load.rules import RuleError, initiative_of
from catalog.load.settings import save_rules_folder


def test_unlisted_database_keeps_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    folder = tmp_path / "private"
    folder.mkdir()
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(tmp_path / "settings.json"))
    save_rules_folder(folder)
    assert initiative_of("retail_logistics") == "retail"


def test_listed_database_uses_saved_initiative(tmp_path: Path):
    folder = tmp_path / "private"
    save_initiatives(folder, [{"name": "shops", "databases": ["retail_logistics"]}])
    assert load_initiatives(folder)[0]["name"] == "shops"
    from catalog.load.initiatives import initiative_for_database

    assert initiative_for_database(folder, "retail_logistics") == "shops"


def test_database_belongs_to_one_initiative(tmp_path: Path):
    folder = tmp_path / "private"
    add_database(folder, "retail", "retail_logistics")
    with pytest.raises(RuleError):
        add_database(folder, "other", "retail_logistics")


def test_move_refuses_when_tables_exist(tmp_path: Path):
    folder = tmp_path / "private"
    add_database(folder, "retail", "retail_logistics")
    with pytest.raises(RuleError, match="already has tables"):
        move_database(folder, "retail_logistics", "other", has_tables=True)


def test_save_keeps_folder_after_rename(tmp_path: Path):
    folder = tmp_path / "private"
    save_initiatives(folder, [{"name": "retail", "databases": ["retail_logistics"]}])
    from catalog.load.initiatives import rename_initiative

    rename_initiative(folder, "retail", "shops")
    loaded = load_initiatives(folder)[0]
    assert loaded["name"] == "shops"
    assert loaded["folder"] == "retail"
    save_initiatives(folder, [loaded, {"name": "other", "databases": []}])
    kept = load_initiatives(folder)[0]
    assert kept["folder"] == "retail"
    from catalog.load.initiatives import folder_for_database

    assert folder_for_database(folder, "retail_logistics") == "retail"
