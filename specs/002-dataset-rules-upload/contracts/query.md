# Query Contract

MotherDuck is the first warehouse. Other warehouses come later.

## Connect

- The person chooses which databases to share
- After a confirm, the app creates one AWS user
- That user can only read those databases in Glue and their files
  under `warehouse/`
- That user cannot write, and cannot read `originals/`, other
  databases' files, or other databases' tables
- The secret key can be replaced

## Copy setup

Copy setup puts this SQL on the clipboard:

```sql
CREATE SECRET ... IN MOTHERDUCK (
  TYPE S3,
  KEY_ID ...,
  SECRET ...,
  REGION ...
);

CREATE DATABASE iceberg_catalogs (
  TYPE ICEBERG,
  endpoint_type 'glue',
  warehouse '<AWS account ID>',
  "secret" ...,
  default_schema '<a shared database>'
);
```

The page never shows, logs, or saves the key. MotherDuck needs DuckDB
1.5.2 or later. The cell with the key must be deleted after running
it.

## Copy query

Every table page has Copy query with:

- the full table name and real columns
- a count per file and `file_date`
- the DETACH and ATTACH lines needed to see new tables
