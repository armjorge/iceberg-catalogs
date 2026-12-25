"""Decide whether deploy may apply."""

from __future__ import annotations

from catalog.check.classify import classify_plans
from catalog.init.inventory import INIT_IDS

ALLOWED_RESULTS = {"connected", "missing", "changes"}


def reason_to_stop(report: dict, *, release: str, bucket_name: str) -> str | None:
    """Why the first check does not allow a deploy. None means deploy may plan."""
    if report.get("workflow") != "check":
        return "the report is not from a check that ran just before this deploy"
    if report.get("release") != release or report.get("bucket_name") != bucket_name:
        return "the check report is for other settings"
    if report.get("result") not in ALLOWED_RESULTS or report.get("differs") or report.get("blockers"):
        return f"check found a problem: {report.get('result')}"
    waiting = [item["id"] for item in report.get("changes") or [] if item["id"] in INIT_IDS]
    waiting += [object_id for object_id in report.get("missing") or [] if object_id in INIT_IDS]
    if waiting:
        return f"run `catalog init` first, these objects need it: {', '.join(sorted(waiting))}"
    return None


def plan_problems(first: dict, plan: dict) -> tuple[list[dict], list[str]]:
    """Blockers, and changes the first check did not list. Deploy never applies a surprise."""
    planned = classify_plans([plan])
    listed = {item["id"] for item in first.get("changes") or []} | set(first.get("missing") or [])
    found = {item["id"] for item in [*planned["changes"], *planned["differs"]]} | set(planned["missing"])
    changed_since = {item["id"] for item in planned["differs"]}
    return planned["blockers"], sorted((found - listed) | changed_since)


def plan_has_work(plan: dict) -> bool:
    actions = [item["change"]["actions"] for item in plan.get("resource_changes") or []]
    return any(action not in (["no-op"], ["read"]) for action in actions)
