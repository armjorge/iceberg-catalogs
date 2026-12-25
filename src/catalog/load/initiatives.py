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


def item_folder(item: dict) -> str:
    name = str(item.get("name") or "").strip()
    folder = str(item.get("folder") or "").strip()
    return folder or name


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
        saved_folder = str(item.get("folder") or "").strip()
        if name:
            entry = {"name": name, "databases": databases}
            if saved_folder:
                entry["folder"] = saved_folder
            found.append(entry)
    return found


def save_initiatives(folder: Path, items: list[dict]) -> Path:
    path = initiatives_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = []
    seen: dict[str, str] = {}
    names: set[str] = set()
    for item in items:
        name = str(item.get("name") or "").strip()
        if not valid_name(name):
            raise RuleError("initiative names use lowercase letters, numbers and underscores")
        if name in names:
            raise RuleError("that initiative name is already in use")
        names.add(name)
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
        entry = {"name": name}
        saved_folder = str(item.get("folder") or "").strip()
        if saved_folder:
            if not valid_name(saved_folder):
                raise RuleError("initiative folders use lowercase letters, numbers and underscores")
            if saved_folder != name:
                entry["folder"] = saved_folder
        entry["databases"] = databases
        cleaned.append(entry)
    path.write_text(yaml.safe_dump({"initiatives": cleaned}, sort_keys=False), encoding="utf-8")
    return path


def initiative_for_database(folder: Path | None, database: str) -> str | None:
    if folder is None or not folder.is_dir():
        return None
    for item in load_initiatives(folder):
        if database in item["databases"]:
            return item["name"]
    return None


def folder_for_database(folder: Path | None, database: str) -> str | None:
    if folder is None or not folder.is_dir():
        return None
    for item in load_initiatives(folder):
        if database in item["databases"]:
            return item_folder(item)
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


def keep_saved_folders(incoming: list[dict], current: list[dict]) -> list[dict]:
    by_name = {item["name"]: item for item in current}
    merged = []
    for item in incoming:
        entry = dict(item)
        if not str(entry.get("folder") or "").strip():
            old = by_name.get(str(entry.get("name") or "").strip())
            if old:
                entry["folder"] = item_folder(old)
        merged.append(entry)
    return merged


def rename_initiative(folder: Path, old: str, new: str, databases: list[str] | None = None) -> list[dict]:
    old = str(old or "").strip()
    new = str(new or "").strip()
    if not new:
        raise RuleError("Initiative is required")
    if not valid_name(new):
        raise RuleError("Initiative uses lowercase letters, numbers and underscores")
    items = load_initiatives(folder)
    if new != old and any(item["name"] == new for item in items):
        raise RuleError("that initiative name is already in use")
    found = next((item for item in items if item["name"] == old), None)
    if found:
        if not str(found.get("folder") or "").strip():
            found["folder"] = old
        found["name"] = new
    else:
        items.append({"name": new, "folder": old, "databases": list(databases or [])})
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
