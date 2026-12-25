"""MotherDuck read access. The secret key is never saved."""

from __future__ import annotations

import json
import os
from pathlib import Path

from catalog.aws import REGION, client
from catalog.init.session import require_session
from catalog.init.settings import read_local_bucket
from catalog.load.rules import RuleError, initiative_folder_of
from catalog.load.settings import read_rules_folder

USER_NAME = "iceberg-catalogs-motherduck"
SECRET_NAME = "iceberg_s3"
_MEMORY: dict[str, str] = {}


def warehouse_state_path() -> Path:
    folder = read_rules_folder()
    if folder is None:
        raise RuleError("the rules folder was not found")
    return folder / "rules" / ".warehouse.json"


def load_state() -> dict:
    path = warehouse_state_path()
    if not path.is_file():
        return {"databases": [], "key_id": ""}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {"databases": list(raw.get("databases") or []), "key_id": raw.get("key_id") or ""}


def save_state(databases: list[str], key_id: str) -> None:
    path = warehouse_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"databases": databases, "key_id": key_id}, indent=2) + "\n", encoding="utf-8")


def policy_for(databases: list[str], bucket: str, account: str) -> dict:
    warehouse_arns = []
    glue_tables = []
    glue_dbs = []
    for database in databases:
        initiative = initiative_folder_of(database)
        warehouse_arns.append(f"arn:aws:s3:::{bucket}/warehouse/{initiative}/{database}")
        warehouse_arns.append(f"arn:aws:s3:::{bucket}/warehouse/{initiative}/{database}/*")
        glue_dbs.append(f"arn:aws:glue:{REGION}:{account}:database/{database}")
        glue_tables.append(f"arn:aws:glue:{REGION}:{account}:table/{database}/*")
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "ListSharedWarehouse",
                "Effect": "Allow",
                "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
                "Resource": [f"arn:aws:s3:::{bucket}"],
                "Condition": {
                    "StringLike": {
                        "s3:prefix": [f"warehouse/{initiative_folder_of(database)}/{database}/*" for database in databases]
                    }
                },
            },
            {
                "Sid": "ReadSharedWarehouse",
                "Effect": "Allow",
                "Action": ["s3:GetObject"],
                "Resource": warehouse_arns or ["arn:aws:s3:::none"],
            },
            {
                "Sid": "ReadSharedGlue",
                "Effect": "Allow",
                "Action": [
                    "glue:GetCatalog",
                    "glue:GetDatabase",
                    "glue:GetDatabases",
                    "glue:GetTable",
                    "glue:GetTables",
                    "glue:GetPartition",
                    "glue:GetPartitions",
                ],
                "Resource": [
                    f"arn:aws:glue:{REGION}:{account}:catalog",
                    *glue_dbs,
                    *glue_tables,
                ],
            },
        ],
    }


def connect_motherduck(databases: list[str], *, confirm: bool, replace_key: bool = False) -> dict:
    if not confirm:
        raise RuleError("share databases only after confirm")
    if not databases:
        raise RuleError("choose at least one database")
    if os.environ.get("CATALOG_TEST") == "1" and not os.environ.get("AWS_ENDPOINT_URL"):
        key_id = "TESTKEYID"
        _MEMORY["secret"] = "TESTSECRET"
        save_state(databases, key_id)
        return {
            "ok": True,
            "databases": databases,
            "key_id": key_id,
            "account": "000000000000",
            "region": REGION,
            "duckdb": "MotherDuck needs DuckDB 1.5.2 or later. Delete the cell with the key after running it.",
        }
    require_session()
    bucket = read_local_bucket()
    if not bucket:
        raise RuleError("the main bucket name is missing from local settings")
    sts = client("sts")
    account = sts.get_caller_identity()["Account"]
    iam = client("iam")
    try:
        iam.get_user(UserName=USER_NAME)
    except Exception:
        iam.create_user(UserName=USER_NAME)
    # Always refresh the read policy when the shared databases change,
    # even if the existing access key is kept.
    iam.put_user_policy(
        UserName=USER_NAME,
        PolicyName="motherduck-read",
        PolicyDocument=json.dumps(policy_for(databases, bucket, account)),
    )
    state = load_state()
    if replace_key or not state.get("key_id"):
        if state.get("key_id"):
            try:
                iam.delete_access_key(UserName=USER_NAME, AccessKeyId=state["key_id"])
            except Exception:
                pass
        created = iam.create_access_key(UserName=USER_NAME)["AccessKey"]
        _MEMORY["secret"] = created["SecretAccessKey"]
        key_id = created["AccessKeyId"]
    else:
        key_id = state["key_id"]
        if "secret" not in _MEMORY:
            raise RuleError("the key is not in this run; replace the key to copy setup again")
    save_state(databases, key_id)
    return {
        "ok": True,
        "databases": databases,
        "key_id": key_id,
        "account": account,
        "region": REGION,
        "duckdb": "MotherDuck needs DuckDB 1.5.2 or later. Delete the cell with the key after running it.",
    }


def setup_sql() -> dict:
    state = load_state()
    secret = _MEMORY.get("secret")
    if not secret or not state.get("key_id"):
        raise RuleError("connect MotherDuck first, or replace the key")
    database = (state.get("databases") or ["retail_logistics"])[0]
    account = "000000000000"
    if os.environ.get("CATALOG_TEST") != "1" or os.environ.get("AWS_ENDPOINT_URL"):
        account = client("sts").get_caller_identity()["Account"]
    sql = (
        f"CREATE SECRET {SECRET_NAME} IN MOTHERDUCK (\n"
        f"  TYPE S3,\n"
        f"  KEY_ID '{state['key_id']}',\n"
        f"  SECRET '{secret}',\n"
        f"  REGION '{REGION}'\n"
        f");\n\n"
        f"CREATE DATABASE iceberg_catalogs (\n"
        f"  TYPE ICEBERG,\n"
        f"  endpoint_type 'glue',\n"
        f"  warehouse '{account}',\n"
        f'  "secret" {SECRET_NAME},\n'
        f"  default_schema '{database}'\n"
        f");"
    )
    return {
        "sql": sql,
        "duckdb": "MotherDuck needs DuckDB 1.5.2 or later. Delete the cell with the key after running it.",
    }


def table_query(dataset: str, columns: list[str]) -> str:
    database, table = dataset.split(".", 1)
    cols = ", ".join(columns) if columns else "*"
    return (
        f"SELECT {cols}\n"
        f"FROM iceberg_catalogs.{database}.{table}\n"
        f"LIMIT 100;\n\n"
        f"SELECT file_name, file_date, COUNT(*) AS rows\n"
        f"FROM iceberg_catalogs.{database}.{table}\n"
        f"GROUP BY file_name, file_date\n"
        f"ORDER BY file_date, file_name;\n\n"
        f"-- Only if a new table does not appear\n"
        f"DETACH iceberg_catalogs;\n"
        f"ATTACH 'md:iceberg_catalogs';"
    )
