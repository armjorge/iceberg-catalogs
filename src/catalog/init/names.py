"""Bucket-name resolution and unique ending."""

from __future__ import annotations

import hashlib
import re

S3_NAME = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


def unique_ending(account_id: str) -> str:
    return hashlib.sha256(account_id.encode("utf-8")).hexdigest()[:12]


def default_main_bucket(account_id: str) -> str:
    return f"iceberg-catalogs-{unique_ending(account_id)}"


def state_bucket_name(account_id: str) -> str:
    return f"iceberg-catalogs-state-{unique_ending(account_id)}"


def validate_main_bucket(name: str, account_id: str) -> None:
    if account_id and account_id in name:
        raise ValueError("bucket name must not contain the account number")
    if not (3 <= len(name) <= 63) or not S3_NAME.match(name):
        raise ValueError("bucket name does not follow S3 naming rules")


def resolve_bucket_name(
    *,
    flag: str | None,
    local: str | None,
    parameter_store: str | None,
    account_id: str,
) -> tuple[str, str]:
    if flag:
        source, name = "flag", flag
    elif local:
        source, name = "local", local
    elif parameter_store:
        source, name = "parameter_store", parameter_store
    else:
        source, name = "default", default_main_bucket(account_id)
    validate_main_bucket(name, account_id)
    return source, name


def bucket_belongs_to_other_account(s3_client, bucket: str, account_id: str) -> bool:
    try:
        s3_client.head_bucket(Bucket=bucket, ExpectedBucketOwner=account_id)
        return False
    except Exception as exc:
        code = _error_code(exc)
        if code in {"404", "NoSuchBucket", "NotFound"}:
            return False
        if code in {"403", "AccessDenied", "Forbidden"}:
            return True
        status = getattr(exc, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status == 404:
            return False
        if status == 403:
            return True
        raise


def _error_code(exc: Exception) -> str:
    response = getattr(exc, "response", None) or {}
    error = response.get("Error") or {}
    return str(error.get("Code") or "")
