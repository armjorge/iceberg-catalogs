from catalog.cli import build_parser, main


def test_cli_flags_exist():
    parser = build_parser()
    args = parser.parse_args(
        [
            "init",
            "--bucket-name",
            "custom-bucket",
            "--private-owner",
            "example",
            "--private-repo",
            "live",
            "--private-owner-id",
            "11",
            "--private-repo-id",
            "22",
            "--yes",
            "--json",
        ]
    )
    assert args.bucket_name == "custom-bucket"
    assert args.private_owner == "example"
    assert args.yes is True
    assert args.json is True


def test_needs_login_exit_code(monkeypatch):
    def boom(*_a, **_k):
        raise Exception("no creds")

    monkeypatch.setattr("catalog.init.run.require_session", lambda: (_ for _ in ()).throw(__import__("catalog.init.session", fromlist=["NeedsLogin"]).NeedsLogin("sign-in is required")))
    import io, contextlib, json

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(["init", "--json"])
    assert code == 2
    payload = json.loads(buf.getvalue())
    assert payload["result"] == "needs-login"
    assert payload["saved_local_setting"] is False
    assert set(payload) >= {"result", "bucket_name", "missing", "differs", "saved_local_setting"}
