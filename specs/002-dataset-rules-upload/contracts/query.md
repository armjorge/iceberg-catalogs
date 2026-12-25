# Query Contract

MotherDuck is the first warehouse. Other warehouses come later.

## Connect

- The person chooses which databases to share
- After a confirm, the app creates one AWS user
- That user can only read those databases in Glue and their files
  under `warehouse/`
- Glue permission includes the catalog
  (`arn:aws:glue:<region>:<account>:catalog`) and `glue:GetCatalog`,
  as well as the shared database and its tables
- S3 stays limited to the shared databases
- That user cannot write, and cannot read `originals/`, other
  databases' files, or other databases' tables
- When the shared databases change, the user policy is updated even
  if the existing key is kept
- The secret key can be replaced

## Copy setup

Copy setup puts this SQL on the clipboard:

```sql
CREATE SECRET iceberg_s3 IN MOTHERDUCK (
  TYPE S3,
  KEY_ID ...,
  SECRET ...,
  REGION ...
);

CREATE DATABASE iceberg_catalogs (
  TYPE ICEBERG,
  endpoint_type 'glue',
  warehouse '<AWS account ID>',
  "secret" iceberg_s3,
  default_schema '<a shared database>'
);
```

The `"secret"` value is the secret name, without single quotes.
The page never shows, logs, or saves the key. MotherDuck needs DuckDB
1.5.2 or later. The cell with the key must be deleted after running
it.

## Copy query

Every table page has Copy query with:

- the full table name and real columns
- `LIMIT 100` on the first `SELECT`
- a count per file and `file_date`
- a separate block labeled `Only if a new table does not appear`
  with `DETACH iceberg_catalogs;` and `ATTACH 'md:iceberg_catalogs';`
