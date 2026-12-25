"""Runner tests for scripts/test_changed.py. They do not run the setup suite."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "test_changed.py"
SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", ".pytest_cache", ".terraform", ".cache"}
LEGACY_SETUP_PATHS = [
    "src/catalog/init",
    "src/catalog/check",
    "src/catalog/deploy",
    "src/catalog/aws.py",
    "src/catalog/policies.py",
    "src/catalog/terraform.py",
    "infra/terraform",
    "templates",
    "tests/unit",
    "tests/contract",
    "tests/integration",
    "tests/conftest.py",
    "tests/helpers.py",
]


def _run(hash_path: Path, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["CATALOG_TEST_HASH_PATH"] = str(hash_path)
    env["CATALOG_TEST_CHANGED_DRY"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _hash_paths(base: Path, paths: list[str]) -> str:
    digest = hashlib.sha256()
    for relative in paths:
        path = base / relative
        files = [path] if path.is_file() else sorted(
            item
            for item in path.rglob("*")
            if item.is_file() and not any(part in SKIP_DIR_NAMES for part in item.parts)
        ) if path.exists() else []
        for file_path in files:
            digest.update(str(file_path.relative_to(base)).encode("utf-8"))
            digest.update(b"\0")
            digest.update(file_path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def _fake_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src" / "init").mkdir(parents=True)
    (root / "src" / "check").mkdir(parents=True)
    (root / "tests" / "init").mkdir(parents=True)
    (root / "tests" / "check").mkdir(parents=True)
    (root / "src" / "init" / "run.py").write_text("INIT = 1\n", encoding="utf-8")
    (root / "src" / "check" / "run.py").write_text("CHECK = 1\n", encoding="utf-8")
    (root / "src" / "aws.py").write_text("AWS = 1\n", encoding="utf-8")
    (root / "tests" / "init" / "test_init.py").write_text("def test_init():\n    assert True\n", encoding="utf-8")
    (root / "tests" / "check" / "test_check.py").write_text("def test_check():\n    assert True\n", encoding="utf-8")
    (root / "tests" / "conftest.py").write_text("", encoding="utf-8")
    (root / "tests" / "helpers.py").write_text("", encoding="utf-8")
    groups = {
        "groups": {
            "init": {
                "paths": ["src/init", "src/aws.py", "tests/init/test_init.py", "tests/conftest.py"],
                "tests": ["tests/init/test_init.py"],
            },
            "check": {
                "paths": ["src/check", "src/aws.py", "tests/check/test_check.py", "tests/conftest.py"],
                "tests": ["tests/check/test_check.py"],
            },
            "rules": {
                "paths": ["tests/init/test_init.py"],
                "tests": ["tests/init/test_init.py"],
            },
        }
    }
    (root / "tests" / "groups.yml").write_text(yaml.safe_dump(groups, sort_keys=False), encoding="utf-8")
    return root


def test_skips_unchanged_groups_and_names_them(tmp_path: Path):
    hash_path = tmp_path / "hashes.json"
    first = _run(hash_path)
    assert first.returncode == 0, first.stdout + first.stderr
    second = _run(hash_path)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "skipped init" in second.stdout
    assert "skipped groups:" in second.stdout


def test_failed_group_is_not_saved(tmp_path: Path):
    hash_path = tmp_path / "hashes.json"
    result = _run(hash_path, {"CATALOG_TEST_CHANGED_FAIL": "rules"})
    assert result.returncode != 0
    saved = json.loads(hash_path.read_text(encoding="utf-8")) if hash_path.is_file() else {}
    assert "rules" not in saved


def test_setup_seed_from_main_is_skipped_without_running_setup(tmp_path: Path):
    hash_path = tmp_path / "hashes.json"
    result = _run(hash_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipped init" in result.stdout
    assert "skipped check" in result.stdout
    assert "skipped deploy" in result.stdout
    assert "skipped terraform" in result.stdout
    assert "skipped templates" in result.stdout
    assert "running init" not in result.stdout
    assert "running check" not in result.stdout
    assert "running deploy" not in result.stdout
    assert "running terraform" not in result.stdout
    assert "running templates" not in result.stdout


def test_matching_setup_hash_marks_new_groups_passed(tmp_path: Path):
    fake = _fake_repo(tmp_path)
    seed = tmp_path / "setup-passed.json"
    seed.write_text(json.dumps({"setup": _hash_paths(fake, LEGACY_SETUP_PATHS)}) + "\n", encoding="utf-8")
    hash_path = tmp_path / "hashes.json"
    result = _run(
        hash_path,
        {
            "CATALOG_TEST_ROOT": str(fake),
            "CATALOG_TEST_GROUPS_FILE": str(fake / "tests" / "groups.yml"),
            "CATALOG_TEST_SEED_FILE": str(seed),
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "running init" not in result.stdout
    assert "running check" not in result.stdout
    saved = json.loads(hash_path.read_text(encoding="utf-8"))
    assert "init" in saved
    assert "check" in saved


def test_changed_setup_hash_runs_only_groups_that_differ_from_main(tmp_path: Path):
    fake = _fake_repo(tmp_path)
    seed = tmp_path / "setup-passed.json"
    seed.write_text(json.dumps({"setup": "not-the-current-setup-hash"}) + "\n", encoding="utf-8")
    (fake / "src" / "init" / "run.py").write_text("INIT = 2\n", encoding="utf-8")
    diff = tmp_path / "diff.txt"
    diff.write_text("src/init/run.py\n", encoding="utf-8")
    hash_path = tmp_path / "hashes.json"
    result = _run(
        hash_path,
        {
            "CATALOG_TEST_ROOT": str(fake),
            "CATALOG_TEST_GROUPS_FILE": str(fake / "tests" / "groups.yml"),
            "CATALOG_TEST_SEED_FILE": str(seed),
            "CATALOG_TEST_MAIN_DIFF": str(diff),
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "running init" in result.stdout
    assert "running check" not in result.stdout
    assert "skipped check" in result.stdout
    saved = json.loads(hash_path.read_text(encoding="utf-8"))
    assert "init" in saved
    assert "check" in saved


def test_seed_file_can_hold_one_hash_per_group(tmp_path: Path):
    fake = _fake_repo(tmp_path)
    groups = yaml.safe_load((fake / "tests" / "groups.yml").read_text(encoding="utf-8"))["groups"]
    seed = {
        "init": _hash_paths(fake, groups["init"]["paths"]),
        "check": _hash_paths(fake, groups["check"]["paths"]),
    }
    seed_path = tmp_path / "setup-passed.json"
    seed_path.write_text(json.dumps(seed) + "\n", encoding="utf-8")
    hash_path = tmp_path / "hashes.json"
    result = _run(
        hash_path,
        {
            "CATALOG_TEST_ROOT": str(fake),
            "CATALOG_TEST_GROUPS_FILE": str(fake / "tests" / "groups.yml"),
            "CATALOG_TEST_SEED_FILE": str(seed_path),
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipped init" in result.stdout
    assert "skipped check" in result.stdout
    assert "running init" not in result.stdout
    assert "running check" not in result.stdout
