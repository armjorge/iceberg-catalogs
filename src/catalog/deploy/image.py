"""Loader image address and repository, shared by check and deploy."""

from __future__ import annotations

from botocore.exceptions import ClientError

REPOSITORY = "iceberg-catalogs-loader"


def platform_for(architecture: str) -> str:
    return "linux/arm64" if architecture == "arm64" else "linux/amd64"


def loader_image_uri(account_id: str, region: str, release: str) -> str:
    return f"{account_id}.dkr.ecr.{region}.amazonaws.com/{REPOSITORY}:{release}"


def existing_repository(ecr) -> dict[str, str]:
    """The workflow creates the repository before Terraform runs, because the image needs it.

    Terraform must adopt it. Otherwise it would try to create it again.
    """
    try:
        ecr.describe_repositories(repositoryNames=[REPOSITORY])
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "RepositoryNotFoundException":
            return {}
        raise
    return {"aws_ecr_repository.loader": REPOSITORY}


def image_exists(ecr, release: str) -> bool:
    try:
        ecr.describe_images(repositoryName=REPOSITORY, imageIds=[{"imageTag": release}])
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in {"ImageNotFoundException", "RepositoryNotFoundException"}:
            return False
        raise
    return True
