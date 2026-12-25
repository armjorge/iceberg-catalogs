"""Tag match, filter, rename, and delete."""

from __future__ import annotations

from pathlib import Path

from catalog.docs.store import DocsError, load_tags, save_tags
from catalog.load.rules import list_rule_datasets


def normalize_tag(tag: str) -> str:
    return " ".join(str(tag).strip().split()).casefold()


def display_tags(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    shown: list[str] = []
    for tag in tags:
        key = normalize_tag(tag)
        if not key or key in seen:
            continue
        seen.add(key)
        shown.append(tag.strip())
    return shown


def table_tags(folder: Path, database: str, table: str) -> list[str]:
    stored = load_tags(folder, database)
    combined = list(stored.get("database") or []) + list((stored.get("tables") or {}).get(table) or [])
    return display_tags(combined)


def all_known_tags(folder: Path) -> list[str]:
    found: list[str] = []
    root = folder / "descriptions"
    if not root.is_dir():
        return []
    for path in sorted(root.glob("*/tags.yml")):
        stored = load_tags(folder, path.parent.name)
        found.extend(stored.get("database") or [])
        for values in (stored.get("tables") or {}).values():
            found.extend(values or [])
    return display_tags(found)


def usage_count(folder: Path, tag: str) -> int:
    key = normalize_tag(tag)
    count = 0
    for dataset in _all_tables(folder):
        database, table = dataset.split(".", 1)
        if any(normalize_tag(item) == key for item in table_tags(folder, database, table)):
            count += 1
    return count


def filter_tables(rows: list[dict], selected: list[str], mode: str) -> list[dict]:
    wanted = [normalize_tag(tag) for tag in selected if normalize_tag(tag)]
    if not wanted:
        return rows
    matched = []
    for row in rows:
        have = {normalize_tag(tag) for tag in row.get("tags") or []}
        if mode == "any":
            ok = any(tag in have for tag in wanted)
        else:
            ok = all(tag in have for tag in wanted)
        if ok:
            matched.append(row)
    return matched


def set_database_tags(folder: Path, database: str, tags: list[str]) -> dict:
    stored = load_tags(folder, database)
    stored["database"] = display_tags(tags)
    save_tags(folder, database, stored)
    return stored


def set_table_tags(folder: Path, database: str, table: str, tags: list[str]) -> dict:
    stored = load_tags(folder, database)
    if not stored.get("database"):
        raise DocsError("a database needs at least one tag")
    tables = dict(stored.get("tables") or {})
    tables[table] = display_tags(tags)
    stored["tables"] = tables
    save_tags(folder, database, stored)
    return stored


def rename_tag(folder: Path, old: str, new: str) -> int:
    count = usage_count(folder, old)
    old_key = normalize_tag(old)
    for database in _databases(folder):
        stored = load_tags(folder, database)
        stored["database"] = _replace(stored.get("database") or [], old_key, new)
        tables = {}
        for table, tags in (stored.get("tables") or {}).items():
            tables[table] = _replace(tags or [], old_key, new)
        stored["tables"] = tables
        if stored.get("database") or any(stored["tables"].values()):
            if not stored.get("database"):
                stored["database"] = display_tags([new])
            save_tags(folder, database, stored)
    return count


def delete_tag(folder: Path, tag: str) -> int:
    count = usage_count(folder, tag)
    key = normalize_tag(tag)
    for database in _databases(folder):
        stored = load_tags(folder, database)
        stored["database"] = [item for item in stored.get("database") or [] if normalize_tag(item) != key]
        tables = {}
        for table, tags in (stored.get("tables") or {}).items():
            tables[table] = [item for item in tags or [] if normalize_tag(item) != key]
        stored["tables"] = tables
        if stored.get("database"):
            save_tags(folder, database, stored)
        elif (folder / "descriptions" / database / "tags.yml").is_file():
            raise DocsError("a database needs at least one tag")
    return count


def _replace(tags: list[str], old_key: str, new: str) -> list[str]:
    replaced = [new if normalize_tag(item) == old_key else item for item in tags]
    return display_tags(replaced)


def _databases(folder: Path) -> list[str]:
    root = folder / "descriptions"
    names = set()
    if root.is_dir():
        names.update(path.name for path in root.iterdir() if path.is_dir())
    for dataset in list_rule_datasets(folder):
        names.add(dataset.split(".", 1)[0])
    return sorted(names)


def _all_tables(folder: Path) -> list[str]:
    found = set(list_rule_datasets(folder))
    root = folder / "descriptions"
    if root.is_dir():
        for tags_file in root.glob("*/tags.yml"):
            stored = load_tags(folder, tags_file.parent.name)
            for table in (stored.get("tables") or {}):
                found.add(f"{tags_file.parent.name}.{table}")
    return sorted(found)
