from catalog.check.blockers import find_blockers
from catalog.check.report import build_report


class _EmptyVpcs:
    def describe_vpcs(self):
        return {"Vpcs": [{"VpcId": "vpc-1", "IsDefault": False}]}


class _OkS3:
    def head_bucket(self, **_kwargs):
        return {}


def test_no_default_network_is_blocked():
    blockers = find_blockers(
        ec2=_EmptyVpcs(),
        s3=_OkS3(),
        account_id="123456789012",
        main_bucket="iceberg-catalogs-aaaaaaaaaaaa",
        state_bucket="iceberg-catalogs-state-aaaaaaaaaaaa",
    )
    assert blockers[0]["reason"] == "no_default_network"
    report = build_report({"connected": [], "missing": [], "changes": [], "differs": [], "blockers": blockers})
    assert report["result"] == "blocked"
    assert report["changed"] is False
