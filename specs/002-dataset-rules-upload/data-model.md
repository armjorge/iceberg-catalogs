# Data Model: Dataset Rules, Uploads, Docs, Page, and Query

## InitiativeList

Saved at `rules/initiatives.yml` in the private rules folder.

| Field | Meaning | Validation |
| --- | --- | --- |
| `name` | Name people see and filter by | Required. Lowercase letters, numbers, underscores |
| `folder` | Folder used in S3 paths | Optional. If missing, it equals the name |
| `databases` | Databases in that initiative | A database belongs to one initiative |

An unlisted database keeps the earlier name-prefix behavior. The
prefix is then both the name and the folder. Rename changes only the
name. If folder is missing, the old name is saved as folder first.
Rename does not move, copy, or delete anything in S3 or Glue, and it
is allowed when the databases already have tables. A database with
tables cannot move to another initiative. Existing tables and
originals stay where they are. Every save of the initiative list
keeps the folder.

## DatasetRule

One private-repo YAML rule per table.

| Field | Meaning | Validation |
| --- | --- | --- |
| `dataset` | `database.table` | Required |
| `schema` | `write` or `read` | Required |
| `ignore_case_and_trim` | Header and text matching | Default true. Unused for schema on read |
| `versions` | v1, v2, ... for schema on write | Each version has sheet names, header row, columns |
| `columns` | Name, header names, optional flag | Several header names allowed. A draft may mark "Needs a name" |
| `ignored_headers` | Headers left out of every load | Optional. Listed in every preview |
| `conditions` | File or row rules from another column | Optional. Original column stays beside the result |
| `tables` | Optional table positions for schema on read | Notes only. Empty last row means to the end of the sheet |

## LayoutVersion

| Field | Meaning | Validation |
| --- | --- | --- |
| `id` | `v1`, `v2`, ... | Unique in the rule |
| `sheets` | Accepted sheet names | Required for Excel |
| `header_row` | Row that holds headers | Required |
| `columns` | Required and optional columns | Missing optional is empty. Unknown header means no match unless left out |

## SourceFile

| Field | Meaning | Validation |
| --- | --- | --- |
| `file_name` | Original name | Required |
| `file_id` | Id of the stored original | Required after a successful load |
| `fingerprint` | Same-file check | Required |
| `file_date` | Date and time | Stored as `YYYY-MM-DD HH:MM:SS`. Page rejects any other value |
| `source_url` | Optional source | Optional |
| `notes` | Optional notes | Optional |
| `left_out` | Cells or headers left out | Recorded only after the person asks |

State: received → checked or previewed → loaded → original stored
unchanged. A second load of the same fingerprint needs a yes.

## LoadedRow

Schema on write: business columns as text, plus `file_name`,
`file_date`, `loaded_at`, `file_id`.

Schema on read: `sheet`, `row_number`, `cells` keyed by column letter.
New datasets use `<table>` and `<table>_sheet_info`. Existing
`sheet_rows` and `sheet_info` keep working.

Text conversion: dates `YYYY-MM-DD`, time only when the cell has one,
whole numbers without `.0`, codes keep leading zeros. When trim is on,
outer spaces are dropped and case is kept.

A row where every rule column is empty is not a data row.

## SheetInfo

Header rows, merged cells, and optional table positions for schema on
read. Positions do not change what gets loaded.

## FilesRecord

One row per loaded file in the database `files` table: name, date,
source URL, notes, fingerprint, `file_id`, and what was left out.

## LoadLog

One row per load: result, row counts, errors, and which `file_date`
source was used. Private to the app.

## DescriptionAndTags

One description per database and table, a data dictionary, and tags.
A database needs at least one tag. Tag match ignores case and outer
spaces. Tags do not grant access. Full text is queryable from
`catalog_docs`.

## TableVersion

Current table snapshot plus older snapshots. Moving a dataset between
schema on write and schema on read writes a new table and never drops
the old one.

## WarehouseConnection

MotherDuck only. One AWS user reads the chosen databases and their
`warehouse/` files. The secret key is copied once and is never shown,
logged, or saved.

## LoadResult

Per file: matched version or stop reason, file row count, rows loaded,
table row count, already loaded, or rejected with the reason and how
to fix it. A failed file adds no rows.

## TestGroupHash

One hash per test group. Setup’s current hash from `main` is saved as
passed without running. A failed group is never saved as passed.

## Relationships

An initiative has many databases. A database belongs to one
initiative. A dataset has one rule. A file matches at most one
version. A loaded file has one original and many rows. Descriptions
and tags belong to a database or table. A warehouse connection reads
chosen databases. Each test group has one saved hash.
