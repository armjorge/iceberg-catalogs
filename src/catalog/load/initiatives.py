"""Initiative list saved in rules/initiatives.yml."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from catalog.load.rules import RuleError

NAME = re.compile(r"^[a-z0-9_]+$")


def initiatives_path(folder: Path) -> Path:
    return folder / "rules" / "initiatives.yml"


def valid_name(value: str) -> bool:
    return bool(value) and bool(NAME.fullmatch(value))


def load_initiatives(folder: Path) -> list[dict]:
    path = initiatives_path(folder)
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = raw.get("initiatives") if isinstance(raw, dict) else raw
    found = []
    for item in items or []:
        name = str(item.get("name") or "").strip()
        databases = [str(db).strip() for db in (item.get("databases") or []) if str(db).strip()]
        if name:
            found.append({"name": name, "databases": databases})
    return found


def save_initiatives(folder: Path, items: list[dict]) -> Path:
    path = initiatives_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = []
    seen: dict[str, str] = {}
    for item in items:
        name = str(item.get("name") or "").strip()
        if not valid_name(name):
            raise RuleError("initiative names use lowercase letters, numbers and underscores")
        databases = []
        for database in item.get("databases") or []:
            database = str(database).strip()
            if not valid_name(database):
                raise RuleError("database names use lowercase letters, numbers and underscores")
            owner = seen.get(database)
            if owner and owner != name:
                raise RuleError(f"{database} already belongs to {owner}")
            seen[database] = name
            if database not in databases:
                databases.append(database)
        cleaned.append({"name": name, "databases": databases})
    path.write_text(yaml.safe_dump({"initiatives": cleaned}, sort_keys=False), encoding="utf-8")
    return path


def initiative_for_database(folder: Path | None, database: str) -> str | None:
    if folder is None or not folder.is_dir():
        return None
    for item in load_initiatives(folder):
        if database in item["databases"]:
            return item["name"]
    return None


def add_database(folder: Path, initiative: str, database: str) -> list[dict]:
    items = load_initiatives(folder)
    found = False
    for item in items:
        if database in item["databases"] and item["name"] != initiative:
            raise RuleError(f"{database} already belongs to {item['name']}")
        if item["name"] == initiative:
            found = True
            if database not in item["databases"]:
                item["databases"].append(database)
    if not found:
        items.append({"name": initiative, "databases": [database]})
    save_initiatives(folder, items)
    return items


def move_database(folder: Path, database: str, initiative: str, *, has_tables: bool) -> list[dict]:
    if has_tables:
        raise RuleError(
            f"{database} already has tables, so it cannot move to another initiative. "
            "Existing tables and originals stay where they are."
        )
    items = load_initiatives(folder)
    for item in items:
        item["databases"] = [name for name in item["databases"] if name != database]
    return add_database(folder, initiative, database)
