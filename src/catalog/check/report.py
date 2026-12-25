"""Build the readable summary and check-report.json."""

from __future__ import annotations

import json
from pathlib import Path

from catalog.init.inventory import INIT_IDS

VERBS = {"update": "Change", "replace": "Replace", "delete": "Delete"}


def choose_result(inventory: dict) -> str:
    if inventory.get("blockers"):
        return "blocked"
    if inventory.get("differs"):
        return "differs"
    if inventory.get("changes"):
        return "changes"
    if inventory.get("missing"):
        return "missing"
    return "connected"


def _count(number: int) -> str:
    return f"{number} object" if number == 1 else f"{number} objects"


def _first_line(result: str, inventory: dict) -> str:
    if result == "blocked":
        return "Blocked. Nothing will be applied until this is fixed."
    if result == "differs":
        number = len(inventory["differs"])
        verb = "was" if number == 1 else "were"
        return f"{_count(number)} {verb} changed outside GitHub. Nothing will be applied."
    if result == "connected":
        return "Every step 1 object is connected."
    missing = inventory.get("missing") or []
    changes = inventory.get("changes") or []
    by_init = [item for item in [*missing, *(change["id"] for change in changes)] if item in INIT_IDS]
    if by_init:
        first = f"Run `catalog init` first, for {_count(len(by_init))}. "
    else:
        first = ""
    parts = []
    created = sum(1 for item in missing if item not in INIT_IDS)
    if created:
        parts.append(f"create {_count(created)}")
    for action, verb in VERBS.items():
        number = sum(1 for item in changes if item["action"] == action and item["id"] not in INIT_IDS)
        if number:
            parts.append(f"{verb.lower()} {_count(number)}")
    if not parts:
        return first.strip()
    if by_init:
        return f"{first}Then deploy will {', '.join(parts)}."
    return f"Merge will {', '.join(parts)}."


def summarize(result: str, inventory: dict, pending: list[str] | None = None) -> str:
    """A first line, then one line per object, so a pull request shows the full list."""
    lines = [f"- Blocked: {item['detail']}" for item in inventory.get("blockers") or []]
    lines += [f"- Changed outside: `{item['id']}`, {item['detail']}" for item in inventory.get("differs") or []]
    lines += [
        f"- {VERBS.get(item['action'], 'Change')}: `{item['id']}`, {item['detail']}"
        for item in inventory.get("changes") or []
    ]
    lines += [f"- Missing: `{object_id}`" for object_id in inventory.get("missing") or []]
    lines += [f"- Note: {note}" for note in pending or []]
    first = _first_line(result, inventory)
    return "\n".join([first, "", *lines]) if lines else first


def build_report(
    inventory: dict,
    *,
    workflow: str = "check",
    release: str = "",
    bucket_name: str = "",
    pending: list[str] | None = None,
    changed: bool = False,
) -> dict:
    result = choose_result(inventory)
    return {
        "schema_version": 1,
        "workflow": workflow,
        "result": result,
        "release": release,
        "bucket_name": bucket_name,
        "connected": list(inventory.get("connected") or []),
        "missing": list(inventory.get("missing") or []),
        "changes": list(inventory.get("changes") or []),
        "differs": list(inventory.get("differs") or []),
        "blockers": list(inventory.get("blockers") or []),
        "pending": list(pending or []),
        "changed": False if workflow == "check" else changed,
        "summary": summarize(result, inventory, pending),
    }


def redact(value, private: dict[str, str]):
    """Replace the account number and the alert email wherever they appear, also inside AWS addresses."""
    if isinstance(value, str):
        for secret, shown in private.items():
            if secret:
                value = value.replace(secret, shown)
        return value
    if isinstance(value, list):
        return [redact(item, private) for item in value]
    if isinstance(value, dict):
        return {key: redact(item, private) for key, item in value.items()}
    return value


def write_report(report: dict, path: Path) -> None:
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
