"""Decide whether deploy may apply."""

from __future__ import annotations

from catalog.check.classify import BUCKET_ADDRESSES, classify_plans


def may_apply(report: dict) -> bool:
    return report.get("result") not in {"differs", "blocked", "failed", "needs-login"}


def plan_is_safe(plan: dict) -> bool:
    classified = classify_plans([plan])
    if any(item.get("reason") == "bucket_would_be_deleted" for item in classified["blockers"]):
        return False
    for item in plan.get("resource_changes") or []:
        address = (item.get("address") or "").split("[")[0]
        actions = (item.get("change") or {}).get("actions") or []
        if address in BUCKET_ADDRESSES and "delete" in actions:
            return False
    return True


def unexpected_changes(first: dict, plan: dict) -> list[str]:
    """Changes the first check did not list. Deploy stops rather than apply a surprise."""
    planned = classify_plans([plan])
    listed = {item["id"] for item in first.get("changes") or []}
    listed |= set(first.get("missing") or [])
    extra = []
    for item in planned["changes"]:
        if item["id"] not in listed:
            extra.append(item["id"])
    for object_id in planned["missing"]:
        if object_id not in listed and object_id not in (first.get("connected") or []):
            extra.append(object_id)
    return extra
