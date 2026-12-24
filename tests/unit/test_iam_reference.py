import json
from pathlib import Path

import pytest
import requests

from catalog.policies import compact, extract_contract_policies, render_policy

SERVICE_REF = "https://servicereference.us-east-1.amazonaws.com/"
VALUES = {
    "account-id": "123456789012",
    "bucket": "iceberg-catalogs-aaaaaaaaaaaa",
    "ending": "aaaaaaaaaaaa",
    "region": "us-east-1",
    "owner": "example",
    "repo": "live",
    "owner-id": "11",
    "repo-id": "22",
}


@pytest.fixture(scope="module")
def service_index():
    listing = requests.get(SERVICE_REF, timeout=30)
    listing.raise_for_status()
    return listing.json()


def _actions_for(service_index, prefix: str) -> set[str]:
    # listing is a list of services with a url
    actions: set[str] = set()
    for item in service_index:
        name = (item.get("service") or item.get("name") or "").lower()
        url = item.get("url") or item.get("href")
        if prefix.lower() != name:
            continue
        if not url:
            continue
        detail = requests.get(url, timeout=30)
        if detail.status_code != 200:
            continue
        body = detail.json()
        for action in body.get("Actions") or body.get("actions") or []:
            action_name = action.get("Name") or action.get("name")
            if action_name:
                actions.add(f"{prefix}:{action_name}" if ":" not in action_name else action_name)
                actions.add(action_name)
    return actions


def test_init_policy_actions_exist_in_service_reference(service_index):
    policies = extract_contract_policies()
    rendered = [
        render_policy(policies["check-permissions"], VALUES),
        render_policy(policies["deploy-permissions"], VALUES),
        render_policy(policies["boundary"], VALUES),
    ]
    # Collect service prefixes used
    used = []
    for doc in rendered:
        for statement in doc["Statement"]:
            value = statement["Action"]
            used.extend([value] if isinstance(value, str) else value)
    missing = []
    cache: dict[str, set[str]] = {}
    for action in used:
        if action.endswith("*"):
            continue
        prefix, _, name = action.partition(":")
        if prefix not in cache:
            cache[prefix] = _actions_for(service_index, prefix)
        known = cache[prefix]
        assert known, f"service {prefix} was not found in the public reference"
        if name not in known and action not in known:
            missing.append(action)
    assert missing == []


def test_init_policy_sizes():
    policies = extract_contract_policies()
    boundary = compact(render_policy(policies["boundary"], VALUES))
    assert len(boundary) <= 6144
    for key in ("check-permissions", "deploy-permissions"):
        assert len(compact(render_policy(policies[key], VALUES))) <= 10240


KNOWN_CONDITION_KEYS = {
    "token.actions.githubusercontent.com:aud",
    "token.actions.githubusercontent.com:sub",
    "aws:RequestTag/app",
    "aws:ResourceTag/app",
    "ec2:CreateAction",
    "iam:PermissionsBoundary",
    "iam:PassedToService",
    "iam:AWSServiceName",
    "ecs:cluster",
}


def test_condition_keys_are_known():
    policies = extract_contract_policies()
    for key in ("deploy-trust", "check-trust", "check-permissions", "deploy-permissions", "boundary"):
        doc = render_policy(policies[key], VALUES)
        for statement in doc["Statement"]:
            condition = statement.get("Condition") or {}
            for operator_values in condition.values():
                for condition_key in operator_values:
                    assert condition_key in KNOWN_CONDITION_KEYS


def test_resource_limits_present():
    policies = extract_contract_policies()
    for key in ("check-permissions", "deploy-permissions", "boundary"):
        doc = render_policy(policies[key], VALUES)
        for statement in doc["Statement"]:
            assert "Resource" in statement
            assert statement["Resource"]


def _grants(document: dict) -> set[tuple[str, str, str, str]]:
    import json

    def as_list(value):
        return value if isinstance(value, list) else [value]

    def canonical(value):
        if isinstance(value, dict):
            return {key: canonical(item) for key, item in value.items()}
        if isinstance(value, list):
            items = sorted((canonical(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
            return items[0] if len(items) == 1 else items
        return value

    grants = set()
    for statement in document.get("Statement", []):
        condition = json.dumps(canonical(statement.get("Condition") or {}), sort_keys=True)
        for action in as_list(statement.get("Action", [])):
            for resource in as_list(statement.get("Resource", [])):
                grants.add((statement.get("Effect", ""), action, resource, condition))
    return grants


def test_loader_and_task_exec_policy_sizes_and_actions(service_index):
    policies = extract_contract_policies()
    rendered = [
        render_policy(policies["loader-permissions"], VALUES),
        render_policy(policies["task-exec-permissions"], VALUES),
        render_policy(policies["boundary"], VALUES),
    ]
    assert len(compact(rendered[2])) <= 6144
    for doc in rendered[:2]:
        assert len(compact(doc)) <= 10240
    used = []
    for doc in rendered:
        for statement in doc["Statement"]:
            value = statement["Action"]
            used.extend([value] if isinstance(value, str) else value)
    missing = []
    cache: dict[str, set[str]] = {}
    for action in used:
        if action.endswith("*"):
            continue
        prefix, _, name = action.partition(":")
        if prefix not in cache:
            cache[prefix] = _actions_for(service_index, prefix)
        known = cache[prefix]
        assert known, f"service {prefix} was not found in the public reference"
        if name not in known and action not in known:
            missing.append(action)
    assert missing == []
    for statement in rendered[0]["Statement"] + rendered[1]["Statement"]:
        assert "Resource" in statement
        condition = statement.get("Condition") or {}
        for operator_values in condition.values():
            for condition_key in operator_values:
                assert condition_key in KNOWN_CONDITION_KEYS


def test_boundary_allows_every_loader_and_task_execution_permission():
    policies = extract_contract_policies()
    boundary = _grants(render_policy(policies["boundary"], VALUES))
    loader = _grants(render_policy(policies["loader-permissions"], VALUES))
    task_exec = _grants(render_policy(policies["task-exec-permissions"], VALUES))
    missing = [grant for grant in loader | task_exec if grant[0] == "Allow" and grant not in boundary]
    assert missing == []
    denies = [grant for grant in loader if grant[0] == "Deny"]
    for grant in denies:
        assert grant in boundary

