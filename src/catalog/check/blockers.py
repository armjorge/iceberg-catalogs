"""Create-time blockers. Check reports them and creates nothing."""

from __future__ import annotations

from botocore.exceptions import ClientError

from catalog.aws import is_not_found
from catalog.init.names import bucket_belongs_to_other_account


def find_blockers(*, ec2, s3, account_id: str, main_bucket: str, state_bucket: str) -> list[dict]:
    blockers: list[dict] = []
    if not _has_default_network(ec2):
        blockers.append({"reason": "no_default_network", "detail": "the account has no default network"})
    for bucket in (main_bucket, state_bucket):
        if bucket_belongs_to_other_account(s3, bucket, account_id):
            blockers.append(
                {
                    "reason": "bucket_owned_by_other_account",
                    "detail": f"{bucket} belongs to another account",
                    "bucket": bucket,
                }
            )
    return blockers


def _has_default_network(ec2) -> bool:
    try:
        vpcs = ec2.describe_vpcs().get("Vpcs") or []
    except ClientError as exc:
        if is_not_found(exc):
            return False
        raise
    return any(vpc.get("IsDefault") for vpc in vpcs)
