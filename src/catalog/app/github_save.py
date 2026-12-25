"""Save chosen files to a GitHub pull request from a temporary worktree."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path


class GitHubSaveError(RuntimeError):
    """The private repo save could not be prepared."""


def changed_files(folder: Path) -> list[str]:
    repo = _repo_root(folder)
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise GitHubSaveError("the rules folder is not a GitHub repo; expected a private clone")
    files = []
    for line in result.stdout.splitlines():
        path = line[3:].strip()
        if path.startswith("rules/") or path.startswith("descriptions/"):
            files.append(path)
    return files


def preview_save(folder: Path) -> dict:
    files = changed_files(folder)
    diffs = []
    repo = _repo_root(folder)
    for path in files:
        diff = subprocess.run(
            ["git", "diff", "--", path],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard", "--", path],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        text = diff.stdout
        if untracked.stdout.strip() and (repo / path).is_file():
            text = (repo / path).read_text(encoding="utf-8")
        diffs.append({"path": path, "diff": text})
    return {"files": files, "diffs": diffs}


def save_to_github(folder: Path, files: list[str] | None = None) -> dict:
    preview = preview_save(folder)
    chosen = files or preview["files"]
    if not chosen:
        raise GitHubSaveError("there are no rule or description changes to save")
    if os.environ.get("CATALOG_TEST") == "1" or os.environ.get("CATALOG_SKIP_GITHUB") == "1":
        return {
            "ok": True,
            "dry_run": True,
            "files": chosen,
            "branch": "catalog-app-test",
            "url": None,
        }
    repo = _repo_root(folder)
    _run(["git", "fetch", "origin"], repo)
    branch = f"catalog-app-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    work = Path(tempfile.mkdtemp(prefix="catalog-app-"))
    try:
        _run(["git", "worktree", "add", "-b", branch, str(work), "origin/main"], repo)
        for relative in chosen:
            source = repo / relative
            target = work / relative
            if not source.is_file():
                raise GitHubSaveError(f"the file was not found; expected {source}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        _run(["git", "add", "--", *chosen], work)
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=work,
            check=False,
            capture_output=True,
            text=True,
        )
        if not status.stdout.strip():
            raise GitHubSaveError("those files match origin/main; nothing to save")
        _run(["git", "commit", "-m", "Update catalog rules and descriptions"], work)
        _run(["git", "push", "-u", "origin", branch], work)
        created = subprocess.run(
            ["gh", "pr", "create", "--base", "main", "--head", branch, "--title", "Update catalog rules and descriptions", "--body", "Saved from the local catalog page."],
            cwd=work,
            check=False,
            capture_output=True,
            text=True,
        )
        if created.returncode != 0:
            raise GitHubSaveError(created.stderr.strip() or "could not open the pull request")
        return {"ok": True, "dry_run": False, "files": chosen, "branch": branch, "url": created.stdout.strip()}
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(work)], cwd=repo, check=False)
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)


def _repo_root(folder: Path) -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise GitHubSaveError("the rules folder is not a GitHub repo; expected a private clone")
    return Path(result.stdout.strip())


def _run(command: list[str], cwd: Path) -> None:
    result = subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise GitHubSaveError(result.stderr.strip() or f"{command[0]} failed")
