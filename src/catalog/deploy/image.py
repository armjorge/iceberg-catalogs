"""Loader image address shared by check and deploy."""

from __future__ import annotations

REPOSITORY = "iceberg-catalogs-loader"


def platform_for(architecture: str) -> str:
    return "linux/arm64" if architecture == "arm64" else "linux/amd64"


def loader_image_uri(account_id: str, region: str, release: str) -> str:
    return f"{account_id}.dkr.ecr.{region}.amazonaws.com/{REPOSITORY}:{release}"
