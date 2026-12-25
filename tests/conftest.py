"""Shared fixtures. Tests never read ~/.aws or call real AWS."""

from __future__ import annotations

import json
import os
import socket
from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest
from moto.budgets.responses import BudgetsResponse
from moto.server import ThreadedMotoServer

ALLOWED_PUBLIC_HOSTS = {"servicereference.us-east-1.amazonaws.com"}
_orig_getaddrinfo = socket.getaddrinfo


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host and isinstance(host, str):
        lowered = host.lower()
        if lowered.endswith("amazonaws.com") and lowered not in ALLOWED_PUBLIC_HOSTS:
            raise AssertionError(f"test tried to reach real AWS host {host}")
    return _orig_getaddrinfo(host, *args, **kwargs)


@pytest.fixture(scope="session", autouse=True)
def _block_real_aws() -> Iterator[None]:
    socket.getaddrinfo = _guarded_getaddrinfo  # type: ignore[assignment]
    os.environ["CATALOG_TEST"] = "1"
    os.environ["CATALOG_SKIP_GITHUB"] = "1"
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    cache = Path(__file__).resolve().parents[1] / ".terraform-plugin-cache"
    cache.mkdir(exist_ok=True)
    os.environ["TF_PLUGIN_CACHE_DIR"] = str(cache)
    os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
    os.environ["AWS_REGION"] = "us-east-1"
    os.environ.pop("AWS_PROFILE", None)
    home_aws = Path.home() / ".aws"
    # Tests must not depend on a real login cache. We do not read it.
    assert "login/cache" not in os.environ.get("AWS_SHARED_CREDENTIALS_FILE", "")
    yield
    socket.getaddrinfo = _orig_getaddrinfo  # type: ignore[assignment]
    _ = home_aws


def _subscribers(self) -> str:
    budget = self.backend.budgets[self._get_param("AccountId")][self._get_param("BudgetName")]
    wanted = self._get_param("Notification")
    keys = ("NotificationType", "ComparisonOperator", "Threshold")
    for item in budget.notifications:
        if all(item.details[key] == wanted[key] for key in keys):
            return json.dumps({"Subscribers": item.subscribers})
    return json.dumps({"Subscribers": []})


# Moto does not answer these two budget requests, and Terraform needs them to read a budget back.
BudgetsResponse.describe_subscribers_for_notification = _subscribers
BudgetsResponse.list_tags_for_resource = lambda self: json.dumps({"ResourceTags": []})


@pytest.fixture(scope="session")
def moto_server() -> Iterator[str]:
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0)
    server.start()
    host, port = server.get_host_and_port()
    url = f"http://{host}:{port}"
    os.environ["AWS_ENDPOINT_URL"] = url
    os.environ["CATALOG_AWS_ENDPOINT"] = url
    yield url
    server.stop()


@pytest.fixture
def aws(moto_server: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict]:
    monkeypatch.setenv("AWS_ENDPOINT_URL", moto_server)
    monkeypatch.setenv("CATALOG_AWS_ENDPOINT", moto_server)
    monkeypatch.setenv("CATALOG_TEST", "1")
    monkeypatch.setenv("CATALOG_SKIP_GITHUB", "1")
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(tmp_path / "settings.json"))
    monkeypatch.setenv("CATALOG_FAKE_OWNER_ID", "11")
    monkeypatch.setenv("CATALOG_FAKE_REPO_ID", "22")
    monkeypatch.delenv("CATALOG_MISSING_PRIVATE_REPO", raising=False)
    import requests

    requests.post(f"{moto_server}/moto-api/reset", timeout=10)
    yield {
        "endpoint": moto_server,
        "settings": tmp_path / "settings.json",
        "tmp": tmp_path,
    }


@pytest.fixture
def boto_clients(aws: dict) -> dict:
    kwargs = {
        "region_name": "us-east-1",
        "endpoint_url": aws["endpoint"],
        "aws_access_key_id": "testing",
        "aws_secret_access_key": "testing",
        "aws_session_token": "testing",
    }
    return {
        "sts": boto3.client("sts", **kwargs),
        "s3": boto3.client("s3", **kwargs),
        "iam": boto3.client("iam", **kwargs),
        "ssm": boto3.client("ssm", **kwargs),
    }
