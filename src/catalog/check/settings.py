"""Read private settings for check. Values stay out of the public repo."""

from __future__ import annotations

from pathlib import Path

from catalog.aws import REGION
from catalog.init.names import validate_main_bucket

REQUIRED = (
    "bucket_name",
    "alert_email",
    "monthly_limit_usd",
    "release",
    "architecture",
    "aws_account_id",
    "region",
)


class SettingsError(RuntimeError):
    """A setting is missing or wrong. The message names it and never shows private values."""


def load_private_settings(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise SettingsError(f"the settings file {path} does not exist; pass it with --settings") from exc
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        values[key.strip()] = value.partition(" #")[0].strip().strip("\"'")
    return values


def validate_settings(values: dict[str, str], account_id: str) -> None:
    empty = [key for key in REQUIRED if not values.get(key) or values[key].startswith("REPLACE_")]
    if empty:
        raise SettingsError(f"fill in these settings first: {', '.join(empty)}")
    if values["region"] != REGION:
        raise SettingsError(f"region must be {REGION}")
    if values["aws_account_id"] != account_id:
        raise SettingsError("aws_account_id names another AWS account than the one you are signed in to")
    if values["architecture"] not in {"x86_64", "arm64"}:
        raise SettingsError("architecture must be x86_64 or arm64")
    try:
        limit = float(values["monthly_limit_usd"])
    except ValueError:
        limit = 0
    if not 0 < limit < float("inf"):
        raise SettingsError("monthly_limit_usd must be a number above 0")
    if "@" not in values["alert_email"]:
        raise SettingsError("alert_email must be an email address")
    try:
        validate_main_bucket(values["bucket_name"], account_id)
    except ValueError as exc:
        raise SettingsError(f"bucket_name: {exc}") from exc
