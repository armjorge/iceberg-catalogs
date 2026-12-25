import io
import contextlib
import json

from catalog.cli import main
from catalog.deploy.merge import merged_into_main


def test_unmerged_commit_stops_before_signing_in(monkeypatch, capsys):
    signed_in = []

    def require_session():
        signed_in.append(True)
        raise AssertionError("deploy signed in to AWS before the merge check")

    monkeypatch.delenv("CATALOG_SKIP_GITHUB", raising=False)
    monkeypatch.setenv("CATALOG_TEST", "1")
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    monkeypatch.setattr("catalog.deploy.run.commit_came_from_merged_pr", lambda: False)
    monkeypatch.setattr("catalog.deploy.run.require_session", require_session)
    monkeypatch.setattr("catalog.init.session.require_session", require_session)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["deploy", "--json"])
    payload = json.loads(buf.getvalue())
    assert signed_in == []
    assert code != 0
    assert payload["changed"] is False
    assert payload["result"] in {"failed", "blocked"}
    assert "merged" in (payload.get("summary") or capsys.readouterr().err).lower() or payload["result"] == "failed"


def test_only_a_pull_request_merged_into_main_counts():
    merged = {"merged_at": "2026-12-24T00:00:00Z", "base": {"ref": "main"}}
    assert merged_into_main([merged])
    assert not merged_into_main([])
    assert not merged_into_main([{**merged, "merged_at": None}])
    assert not merged_into_main([{**merged, "base": {"ref": "other"}}])
