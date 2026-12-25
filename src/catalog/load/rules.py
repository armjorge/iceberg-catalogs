"""Read one dataset rule from a local folder."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class RuleError(RuntimeError):
    """The rules folder or rule file is missing, or the rule is invalid."""


@dataclass
class RuleColumn:
    name: str
    headers: list[str]
    optional: bool = False
    date: bool = False


@dataclass
class LayoutVersion:
    id: str
    sheets: list[str]
    header_row: int
    columns: list[RuleColumn]


@dataclass
class DatasetRule:
    dataset: str
    schema: str
    ignore_case_and_trim: bool = True
    versions: list[LayoutVersion] = field(default_factory=list)
    ignored_headers: list[str] = field(default_factory=list)
    conditions: list[dict] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    stored_table: str | None = None
    stored_info: str | None = None


def split_dataset(dataset: str) -> tuple[str, str]:
    if "." not in dataset:
        raise RuleError(f"dataset must be database.table, got {dataset}")
    database, table = dataset.split(".", 1)
    return database, table


def initiative_of(database: str) -> str:
    from catalog.load.initiatives import initiative_for_database
    from catalog.load.settings import read_rules_folder

    mapped = initiative_for_database(read_rules_folder(), database)
    if mapped:
        return mapped
    return database.split("_", 1)[0]


def initiative_folder_of(database: str) -> str:
    from catalog.load.initiatives import folder_for_database
    from catalog.load.settings import read_rules_folder

    mapped = folder_for_database(read_rules_folder(), database)
    if mapped:
        return mapped
    return database.split("_", 1)[0]


def rule_path(folder: Path, dataset: str) -> Path:
    database, table = split_dataset(dataset)
    return folder / "rules" / database / f"{table}.yml"


def load_rule(folder: Path, dataset: str) -> DatasetRule:
    if not folder.is_dir():
        raise RuleError(f"the rules folder was not found; expected {folder}")
    path = rule_path(folder, dataset)
    if not path.is_file():
        raise RuleError(f"the rule was not found; expected {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not raw.get("dataset") or not raw.get("schema"):
        raise RuleError(f"the rule is missing dataset or schema; expected {path}")
    versions: list[LayoutVersion] = []
    for version_id, body in (raw.get("versions") or {}).items():
        columns = [
            RuleColumn(
                name=item["name"],
                headers=list(item.get("headers") or [item["name"]]),
                optional=bool(item.get("optional", False)),
                date=bool(item.get("date", False)),
            )
            for item in body.get("columns") or []
        ]
        versions.append(
            LayoutVersion(
                id=str(version_id),
                sheets=list(body.get("sheets") or []),
                header_row=int(body.get("header_row") or 1),
                columns=columns,
            )
        )
    trim = raw.get("ignore_case_and_trim")
    return DatasetRule(
        dataset=str(raw["dataset"]),
        schema=str(raw["schema"]),
        ignore_case_and_trim=True if trim is None else bool(trim),
        versions=versions,
        ignored_headers=[str(item) for item in (raw.get("ignored_headers") or [])],
        conditions=list(raw.get("conditions") or []),
        tables=list(raw.get("tables") or []),
        stored_table=raw.get("stored_table"),
        stored_info=raw.get("stored_info"),
    )


def save_rule(folder: Path, dataset: str, raw: dict) -> Path:
    path = rule_path(folder, dataset)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def load_rule_document(folder: Path, dataset: str) -> dict:
    if not folder.is_dir():
        raise RuleError(f"the rules folder was not found; expected {folder}")
    path = rule_path(folder, dataset)
    if not path.is_file():
        raise RuleError(f"the rule was not found; expected {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def list_rule_datasets(folder: Path) -> list[str]:
    rules = folder / "rules"
    if not rules.is_dir():
        return []
    found: list[str] = []
    for path in sorted(rules.glob("*/*.yml")):
        if path.name == "initiatives.yml":
            continue
        found.append(f"{path.parent.name}.{path.stem}")
    return found
