"""Stop unless the commit on main came from a merged pull request."""

from __future__ import annotations

import json
import os
import subprocess


def commit_came_from_merged_pr() -> bool:
    if os.environ.get("CATALOG_TEST") == "1" and os.environ.get("CATALOG_SKIP_GITHUB") == "1":
        return os.environ.get("CATALOG_MERGED_PR", "1") != "0"
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER") or os.environ.get("GITHUB_OWNER")
    repo = os.environ.get("GITHUB_REPOSITORY", "").split("/")[-1] or os.environ.get("GITHUB_REPO")
    sha = os.environ.get("GITHUB_SHA")
    if not (owner and repo and sha):
        return False
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}/commits/{sha}/pulls"],
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return False
    if result.returncode != 0:
        return False
    return merged_into_main(json.loads(result.stdout or "[]"))


def merged_into_main(pulls: list[dict]) -> bool:
    return any(item.get("merged_at") and (item.get("base") or {}).get("ref") == "main" for item in pulls)
