"""Rule loading against the P1 rule contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from catalog.load.rules import RuleError, load_rule, rule_path


def test_rule_path_uses_database_and_table(rules_root: Path):
    path = rule_path(rules_root, "retail_logistics.orders")
    assert path == rules_root / "rules" / "retail_logistics" / "orders.yml"
    assert path.is_file()


def test_missing_folder_names_the_expected_path(tmp_path: Path):
    missing = tmp_path / "no-such-live"
    with pytest.raises(RuleError, match=str(missing)):
        load_rule(missing, "retail_logistics.orders")


def test_missing_rule_names_the_expected_path(rules_root: Path):
    expected = rules_root / "rules" / "retail_logistics" / "missing.yml"
    with pytest.raises(RuleError, match=str(expected)):
        load_rule(rules_root, "retail_logistics.missing")


def test_ignore_case_and_trim_defaults_to_true(rules_root: Path):
    rule = load_rule(rules_root, "retail_logistics.orders")
    assert rule.dataset == "retail_logistics.orders"
    assert rule.schema == "write"
    assert rule.ignore_case_and_trim is True
    assert rule.versions[0].id == "v1"
    assert "ID" in rule.versions[0].columns[0].headers
