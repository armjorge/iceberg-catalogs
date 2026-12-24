import io
import json
import contextlib

import pytest

import catalog.init.session as session
from catalog.cli import main
from catalog.init.session import MissingPrivateRepo, NeedsLogin


def test_missing_sign_in(monkeypatch, tmp_path):
    monkeypatch.setenv("CATALOG_SETTINGS_PATH", str(tmp_path / "settings.json"))

    def _needs():
        raise NeedsLogin("sign-in is required")

    monkeypatch.setattr("catalog.init.run.require_session", _needs)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["init", "--json"])
    payload = json.loads(buf.getvalue())
    assert payload["result"] == "needs-login"
    assert code == 2
    assert not (tmp_path / "settings.json").exists()


def _github_says(monkeypatch, **changes):
    answer = {"name": "Live", "private": True, "id": 22, "owner": {"login": "Example", "id": 11}, **changes}
    monkeypatch.setattr(session, "_gh_repo", lambda *_: answer)


def test_uses_the_spelling_github_uses(monkeypatch):
    _github_says(monkeypatch)
    assert session.lookup_private_repo("example", "live", None, None) == session.PrivateRepo("Example", "Live", "11", "22")


def test_public_project_and_wrong_ids_are_refused(monkeypatch):
    _github_says(monkeypatch)
    with pytest.raises(MissingPrivateRepo):
        session.lookup_private_repo("example", "live", "11", "99")
    _github_says(monkeypatch, private=False)
    with pytest.raises(MissingPrivateRepo):
        session.lookup_private_repo("example", "live", None, None)
