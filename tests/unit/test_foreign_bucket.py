from botocore.exceptions import ClientError

from catalog.check.blockers import find_blockers
from catalog.check.report import build_report
from catalog.init.names import bucket_belongs_to_other_account


class _DefaultVpc:
    def describe_vpcs(self):
        return {"Vpcs": [{"VpcId": "vpc-default", "IsDefault": True}]}


class _ForeignS3:
    def head_bucket(self, **_kwargs):
        raise ClientError(
            {"Error": {"Code": "403", "Message": "Forbidden"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
            "HeadBucket",
        )


def test_head_bucket_403_is_foreign_name():
    assert bucket_belongs_to_other_account(_ForeignS3(), "iceberg-catalogs-aaaaaaaaaaaa", "123456789012") is True
    blockers = find_blockers(
        ec2=_DefaultVpc(),
        s3=_ForeignS3(),
        account_id="123456789012",
        main_bucket="iceberg-catalogs-aaaaaaaaaaaa",
        state_bucket="iceberg-catalogs-state-aaaaaaaaaaaa",
    )
    assert any(item["reason"] == "bucket_owned_by_other_account" for item in blockers)
    report = build_report({"connected": [], "missing": [], "changes": [], "differs": [], "blockers": blockers})
    assert report["result"] == "blocked"
