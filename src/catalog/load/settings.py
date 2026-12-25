"""Local rules folder. Saved after the first --rules use."""

from __future__ import annotations

import json
from pathlib import Path

from catalog.init.settings import settings_path


def read_settings() -> dict:
    path = settings_path()
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_settings(values: dict) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")


def read_rules_folder() -> Path | None:
    value = read_settings().get("rules_folder")
    return Path(value) if value else None


def save_rules_folder(folder: Path) -> None:
    values = read_settings()
    values["rules_folder"] = str(folder.resolve())
    write_settings(values)
