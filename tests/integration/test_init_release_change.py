import json
import shutil

import catalog.init.run
import catalog.policies
from catalog.terraform import INIT_DIR
from tests.helpers import run_init


def _new_release(tmp_path, monkeypatch) -> None:
    """A release whose check role gains one permission and loses its last statement."""
    module = tmp_path / "release" / "init"
    shutil.copytree(INIT_DIR, module, ignore=shutil.ignore_patterns(".terraform"))
    path = module / "policies" / "check-permissions.json"
    policy = json.loads(path.read_text())
    policy["Statement"].pop()
    policy["Statement"].append({"Effect": "Allow", "Action": "glue:GetTags", "Resource": "*"})
    path.write_text(json.dumps(policy))
    monkeypatch.setattr(catalog.init.run, "INIT_DIR", module)
    monkeypatch.setattr(catalog.policies, "INIT_POLICIES", module / "policies")


def _live_check_policy(boto_clients) -> str:
    document = boto_clients["iam"].get_role_policy(RoleName="iceberg-catalogs-check", PolicyName="check")["PolicyDocument"]
    return json.dumps(document, sort_keys=True)


def test_release_permission_change_needs_explicit_yes(aws, boto_clients, monkeypatch, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    before = _live_check_policy(boto_clients)
    _new_release(aws["tmp"], monkeypatch)
    capsys.readouterr()

    code, payload = run_init(aws, yes=True)
    assert (code, payload["result"]) == (1, "changes")
    shown = capsys.readouterr().err
    assert "added allow glue:GetTags on *" in shown
    assert "removed deny s3:GetObject" in shown

    monkeypatch.setattr("builtins.input", lambda *_: "n")
    code, payload = run_init(aws)
    assert (code, payload["result"]) == (0, "declined")
    assert _live_check_policy(boto_clients) == before

    monkeypatch.setattr("builtins.input", lambda *_: "y")
    code, payload = run_init(aws)
    assert (code, payload["result"]) == (0, "updated")
    assert "glue:GetTags" in _live_check_policy(boto_clients)
    assert run_init(aws, yes=True)[1]["result"] == "connected"


def test_new_bucket_name_shows_each_resource(aws, boto_clients, monkeypatch, capsys):
    assert run_init(aws, yes=True)[1]["result"] == "created"
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda *_: "y")
    code, payload = run_init(aws, extra=["--bucket-name", "my-own-bucket"])
    assert (code, payload["result"]) == (0, "updated")
    assert "arn:aws:s3:::my-own-bucket" in capsys.readouterr().err
