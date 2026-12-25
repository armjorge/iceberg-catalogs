"""GitHub save lists every file in a new folder and shows new file contents."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def test_github_save_new_database_folder_with_local_remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo = tmp_path / "private"
    remote = tmp_path / "remote.git"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.test")
    _git(repo, "config", "user.name", "Catalog Test")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("catalog\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True, text=True)
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-u", "origin", "main")

    rule_dir = repo / "rules" / "nueva_base"
    rule_dir.mkdir(parents=True)
    rule = rule_dir / "pedidos.yml"
    rule.write_text("dataset: nueva_base.pedidos\nschema: write\n", encoding="utf-8")
    (repo / "rules" / "initiatives.yml").write_text("initiatives:\n- name: retail\n  databases:\n  - retail_logistics\n", encoding="utf-8")
    (repo / "rules" / ".warehouse.json").write_text('{"databases":["retail_logistics"],"key_id":"TESTKEYID"}\n', encoding="utf-8")
    desc_dir = repo / "descriptions" / "nueva_base"
    desc_dir.mkdir(parents=True)
    accented = desc_dir / "descripción del día.md"
    accented.write_text("hola desde el archivo nuevo\n", encoding="utf-8")

    from catalog.app.github_save import preview_save, save_to_github

    preview = preview_save(repo)
    assert "rules/nueva_base/pedidos.yml" in preview["files"]
    assert "rules/initiatives.yml" in preview["files"]
    assert "rules/.warehouse.json" not in preview["files"]
    assert "descriptions/nueva_base/descripción del día.md" in preview["files"]
    diffs = {item["path"]: item["diff"] for item in preview["diffs"]}
    assert "dataset: nueva_base.pedidos" in diffs["rules/nueva_base/pedidos.yml"]
    assert "hola desde el archivo nuevo" in diffs["descriptions/nueva_base/descripción del día.md"]

    monkeypatch.delenv("CATALOG_SKIP_GITHUB", raising=False)

    def fake_pr(cwd: Path, branch: str):
        class Result:
            returncode = 0
            stdout = "http://example.test/pr/1\n"
            stderr = ""

        assert cwd.exists()
        assert branch.startswith("catalog-app-")
        return Result()

    monkeypatch.setattr("catalog.app.github_save.create_pull_request", fake_pr)
    saved = save_to_github(repo)
    assert saved["ok"] is True
    assert saved["dry_run"] is False
    assert saved["url"].strip() == "http://example.test/pr/1"
    branches = subprocess.run(
        ["git", "branch", "--list", saved["branch"]],
        cwd=remote,
        check=True,
        capture_output=True,
        text=True,
    )
    assert saved["branch"] in branches.stdout
