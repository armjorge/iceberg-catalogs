"""Read and write description files in the private rules folder."""

from __future__ import annotations

from pathlib import Path

import yaml

from catalog.docs.markdown import render_markdown
from catalog.load.rules import RuleError, split_dataset


class DocsError(RuntimeError):
    """A description or tag save was refused."""


def descriptions_dir(folder: Path, database: str) -> Path:
    return folder / "descriptions" / database


def database_doc_path(folder: Path, database: str) -> Path:
    return descriptions_dir(folder, database) / "_database.md"


def table_doc_path(folder: Path, database: str, table: str) -> Path:
    return descriptions_dir(folder, database) / f"{table}.md"


def tags_path(folder: Path, database: str) -> Path:
    return descriptions_dir(folder, database) / "tags.yml"


def dictionary_path(folder: Path, database: str, table: str) -> Path:
    return descriptions_dir(folder, database) / f"{table}.dictionary.yml"


def read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def load_tags(folder: Path, database: str) -> dict:
    path = tags_path(folder, database)
    if not path.is_file():
        return {"database": [], "tables": {}}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        "database": list(raw.get("database") or []),
        "tables": dict(raw.get("tables") or {}),
    }


def save_tags(folder: Path, database: str, tags: dict) -> Path:
    database_tags = [str(item) for item in tags.get("database") or []]
    if not database_tags:
        raise DocsError("a database needs at least one tag")
    path = tags_path(folder, database)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(
            {"database": database_tags, "tables": tags.get("tables") or {}},
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return path


def load_dictionary(folder: Path, database: str, table: str) -> list[dict]:
    path = dictionary_path(folder, database, table)
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if isinstance(raw, dict):
        return list(raw.get("columns") or [])
    return list(raw)


def save_dictionary(folder: Path, database: str, table: str, columns: list[dict]) -> Path:
    path = dictionary_path(folder, database, table)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(columns, sort_keys=False), encoding="utf-8")
    return path


def load_description(folder: Path, target: str) -> dict:
    if "." in target:
        database, table = split_dataset(target)
        body = read_text(table_doc_path(folder, database, table))
        dictionary = load_dictionary(folder, database, table)
        tags = load_tags(folder, database)
        table_tags = list((tags.get("tables") or {}).get(table) or [])
        return {
            "target": target,
            "database": database,
            "table": table,
            "markdown": body,
            "html": render_markdown(body),
            "dictionary": dictionary,
            "database_tags": tags.get("database") or [],
            "table_tags": table_tags,
            "source_url": _field_from_markdown(body, "Source URL"),
            "notes": _field_from_markdown(body, "Notes"),
        }
    database = target
    body = read_text(database_doc_path(folder, database))
    tags = load_tags(folder, database)
    return {
        "target": database,
        "database": database,
        "table": None,
        "markdown": body,
        "html": render_markdown(body),
        "dictionary": [],
        "database_tags": tags.get("database") or [],
        "table_tags": [],
        "source_url": _field_from_markdown(body, "Source URL"),
        "notes": _field_from_markdown(body, "Notes"),
    }


def save_description(
    folder: Path,
    target: str,
    markdown_text: str,
    dictionary: list[dict] | None = None,
    source_url: str = "",
    notes: str = "",
) -> dict:
    if not folder.is_dir():
        raise RuleError(f"the rules folder was not found; expected {folder}")
    body = markdown_text or ""
    if source_url and "Source URL:" not in body:
        body = f"Source URL: {source_url}\n\n{body}"
    if notes and "Notes:" not in body:
        body = f"{body.rstrip()}\n\nNotes: {notes}\n"
    if "." in target:
        database, table = split_dataset(target)
        write_text(table_doc_path(folder, database, table), body)
        if dictionary is not None:
            save_dictionary(folder, database, table, dictionary)
    else:
        write_text(database_doc_path(folder, target), body)
    return load_description(folder, target)


def _field_from_markdown(text: str, label: str) -> str:
    prefix = f"{label}:"
    for line in text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return ""
