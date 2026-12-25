"""Local copy of the main bucket name."""

from __future__ import annotations

import json
import os
from pathlib import Path


def settings_path() -> Path:
    override = os.environ.get("CATALOG_SETTINGS_PATH")
    if override:
        return Path(override)
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home) if config_home else Path.home() / ".config"
    return base / "iceberg-catalogs" / "settings.json"


def read_local_bucket() -> str | None:
    path = settings_path()
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    value = data.get("bucket_name")
    return str(value) if value else None


def write_local_bucket(bucket_name: str) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"bucket_name": bucket_name}, indent=2) + "\n", encoding="utf-8")
