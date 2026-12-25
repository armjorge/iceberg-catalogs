#!/usr/bin/env python3
"""Run only the test groups whose hashed paths changed since their last pass."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", ".pytest_cache", ".terraform", ".cache"}
SETUP_GROUPS = ("init", "check", "deploy", "terraform", "templates")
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


def root() -> Path:
    override = os.environ.get("CATALOG_TEST_ROOT")
    return Path(override) if override else REPO_ROOT


def groups_file() -> Path:
    override = os.environ.get("CATALOG_TEST_GROUPS_FILE")
    return Path(override) if override else root() / "tests" / "groups.yml"


def seed_file() -> Path:
    override = os.environ.get("CATALOG_TEST_SEED_FILE")
    return Path(override) if override else root() / "tests" / "setup-passed.json"


def hash_file_path() -> Path:
    override = os.environ.get("CATALOG_TEST_HASH_PATH")
    if override:
        return Path(override)
    return root() / ".cache" / "test-group-hashes.json"


def load_groups() -> dict:
    data = yaml.safe_load(groups_file().read_text(encoding="utf-8"))
    return data["groups"]


def iter_files(path: Path) -> list[Path]:
    if not path.exists():
        return []
    if path.is_file():
        return [path]
    files: list[Path] = []
    for item in sorted(path.rglob("*")):
        if not item.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in item.parts):
            continue
        files.append(item)
    return files


def group_hash(paths: list[str]) -> str:
    digest = hashlib.sha256()
    base = root()
    for relative in paths:
        for file_path in iter_files(base / relative):
            digest.update(str(file_path.relative_to(base)).encode("utf-8"))
            digest.update(b"\0")
            digest.update(file_path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def load_seed() -> dict[str, str]:
    path = seed_file()
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {str(key): str(value) for key, value in raw.items() if value}


def load_hashes() -> dict[str, str]:
    saved = load_seed()
    path = hash_file_path()
    if path.is_file():
        saved.update(json.loads(path.read_text(encoding="utf-8")))
    return saved


def save_hashes(saved: dict[str, str]) -> None:
    path = hash_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def existing_tests(paths: list[str]) -> list[str]:
    found: list[str] = []
    base = root()
    for relative in paths:
        path = base / relative
        if path.exists():
            found.append(relative)
    return found


def run_pytest(test_paths: list[str], *, parallel: bool) -> int:
    if os.environ.get("CATALOG_TEST_CHANGED_DRY") == "1":
        return 0
    if not test_paths:
        return 0
    command = [sys.executable, "-m", "pytest", *test_paths]
    if parallel:
        command.extend(["-n", "auto"])
    env = os.environ.copy()
    env.setdefault("CATALOG_TEST", "1")
    result = subprocess.run(command, cwd=root(), env=env)
    if result.returncode == 5:
        return 0
    return result.returncode


def cli_hash() -> str:
    return group_hash(["src/catalog/cli.py"])


def files_differing_from_main() -> set[str]:
    override = os.environ.get("CATALOG_TEST_MAIN_DIFF")
    if override is not None:
        path = Path(override)
        if path.is_file():
            return {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
        return {item.strip() for item in override.split(",") if item.strip()}
    result = subprocess.run(
        ["git", "diff", "--name-only", "main"],
        cwd=root(),
        capture_output=True,
        text=True,
        check=False,
    )
    changed = {line.strip() for line in result.stdout.splitlines() if line.strip()}
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard"],
        cwd=root(),
        capture_output=True,
        text=True,
        check=False,
    )
    changed.update(line.strip() for line in untracked.stdout.splitlines() if line.strip())
    return changed


def group_differs_from_main(paths: list[str], changed: set[str]) -> bool:
    base = root()
    hashed = set()
    for relative in paths:
        for file_path in iter_files(base / relative):
            hashed.add(str(file_path.relative_to(base)))
        prefix = relative.rstrip("/") + "/"
        if relative in changed or any(item == relative or item.startswith(prefix) for item in changed):
            return True
    return bool(hashed & changed)


def mark_setup_groups_passed(groups: dict, saved: dict[str, str]) -> None:
    for name in SETUP_GROUPS:
        spec = groups.get(name)
        if not spec:
            continue
        saved[name] = group_hash(list(spec.get("paths") or []))
    save_hashes(saved)


def prepare_setup_groups(groups: dict, saved: dict[str, str]) -> str | None:
    seed = load_seed()
    if all(saved.get(name) for name in SETUP_GROUPS if name in groups):
        return None
    legacy = seed.get("setup")
    if not legacy:
        return None
    current_legacy = group_hash(LEGACY_SETUP_PATHS)
    if current_legacy == legacy:
        mark_setup_groups_passed(groups, saved)
        return "matched"
    return "diverged"


def main() -> int:
    groups = load_groups()
    saved = load_hashes()
    skipped: list[str] = []
    failed = False
    current_cli = cli_hash()
    forced_fail = os.environ.get("CATALOG_TEST_CHANGED_FAIL")
    setup_state = prepare_setup_groups(groups, saved)
    changed_from_main = files_differing_from_main() if setup_state == "diverged" else set()

    for name, spec in groups.items():
        current = group_hash(list(spec.get("paths") or []))
        if saved.get(name) == current:
            skipped.append(name)
            print(f"skipped {name}")
            if name == "init" and saved.get("cli.py") != current_cli:
                tests = existing_tests(list(spec.get("fast_command_tests") or []))
                print("running fast command tests")
                code = run_pytest(tests, parallel=False)
                if code != 0:
                    failed = True
                else:
                    saved["cli.py"] = current_cli
                    save_hashes(saved)
            continue
        if setup_state == "diverged" and name in SETUP_GROUPS:
            if not group_differs_from_main(list(spec.get("paths") or []), changed_from_main):
                saved[name] = current
                save_hashes(saved)
                skipped.append(name)
                print(f"skipped {name}")
                continue
        tests = existing_tests(list(spec.get("tests") or []))
        print(f"running {name}")
        parallel = bool(spec.get("parallel")) and name in SETUP_GROUPS
        code = 1 if forced_fail == name else run_pytest(tests, parallel=parallel)
        if code != 0:
            failed = True
            print(f"failed {name}")
            continue
        saved[name] = current
        if name == "init":
            saved["cli.py"] = current_cli
        save_hashes(saved)

    if skipped:
        print("skipped groups: " + ", ".join(skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
