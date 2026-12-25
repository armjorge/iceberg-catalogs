"""Shared AWS client helpers."""

from __future__ import annotations

import os
from typing import Any

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-1"


def endpoint_url() -> str | None:
    return os.environ.get("AWS_ENDPOINT_URL") or os.environ.get("CATALOG_AWS_ENDPOINT")


def session(profile: str | None = None) -> boto3.Session:
    name = profile or os.environ.get("AWS_PROFILE") or None
    if name:
        return boto3.Session(profile_name=name, region_name=REGION)
    return boto3.Session(region_name=REGION)


def client(service: str, *, profile: str | None = None) -> Any:
    kwargs: dict[str, Any] = {"region_name": REGION}
    endpoint = endpoint_url()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return session(profile).client(service, **kwargs)


def resource(service: str, *, profile: str | None = None) -> Any:
    kwargs: dict[str, Any] = {"region_name": REGION}
    endpoint = endpoint_url()
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return session(profile).resource(service, **kwargs)


NOT_FOUND_CODES = {
    "404",
    "NoSuchBucket",
    "NoSuchEntity",
    "NoSuchKey",
    "NoSuchPublicAccessBlockConfiguration",
    "NotFound",
    "ParameterNotFound",
}


def is_not_found(exc: ClientError) -> bool:
    """Only a real "not found" means missing. A denied or failed read must stop init."""
    return str(exc.response.get("Error", {}).get("Code", "")) in NOT_FOUND_CODES
