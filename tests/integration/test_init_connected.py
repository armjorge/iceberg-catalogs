from tests.helpers import run_init


def test_later_init_only_connects(aws, boto_clients):
    code, payload = run_init(aws, yes=True)
    assert payload["result"] == "created"
    roles_before = boto_clients["iam"].list_roles()["Roles"]
    code2, payload2 = run_init(aws, yes=True)
    assert code2 == 0
    assert payload2["result"] == "connected"
    assert payload2["saved_local_setting"] is True
    roles_after = boto_clients["iam"].list_roles()["Roles"]
    assert len(roles_after) == len(roles_before)
