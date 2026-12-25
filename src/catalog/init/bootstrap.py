"""Create or reuse the Terraform state bucket before Terraform uses it."""

from __future__ import annotations

from botocore.exceptions import ClientError


def ensure_state_bucket(s3_client, bucket: str) -> None:
    if _bucket_exists(s3_client, bucket):
        _harden_bucket(s3_client, bucket)
        return
    s3_client.create_bucket(Bucket=bucket)
    _harden_bucket(s3_client, bucket)


def _bucket_exists(s3_client, bucket: str) -> bool:
    try:
        s3_client.head_bucket(Bucket=bucket)
        return True
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchBucket", "NotFound"}:
            return False
        raise


def _harden_bucket(s3_client, bucket: str) -> None:
    s3_client.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3_client.put_bucket_versioning(
        Bucket=bucket,
        VersioningConfiguration={"Status": "Enabled"},
    )
    s3_client.put_bucket_encryption(
        Bucket=bucket,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )
