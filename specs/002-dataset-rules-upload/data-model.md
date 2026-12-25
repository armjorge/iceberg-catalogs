# Data Model: Dataset Rules, Uploads, Docs, Page, and Fivetran

## DatasetRule

One private-repo YAML rule per table.

| Field | Meaning | Validation |
| --- | --- | --- |
| `dataset` | `database.table` | Required |
| `schema` | `write` or `read` | Required |
| `ignore_case_and_trim` | Header and text matching | Default true. Unused for schema on read |
| `versions` | v1, v2, ... for schema on write | Each version has sheet names, header row, columns |
| `columns` | Name, header names, optional flag | Several header names allowed |
| `conditions` | File or row rules from another column | Optional. Original column stays beside the result |

## LayoutVersion

| Field | Meaning | Validation |
| --- | --- | --- |
| `id` | `v1`, `v2`, ... | Unique in the rule |
| `sheets` | Accepted sheet names | Required for Excel |
| `header_row` | Row that holds headers | Required |
| `columns` | Required and optional columns | Missing optional is empty. Unknown header means no match |

## SourceFile

| Field | Meaning | Validation |
| --- | --- | --- |
| `file_name` | Original name | Required |
| `file_id` | Id of the stored original | Required after a successful load |
| `fingerprint` | Same-file check | Required |
| `file_date` | Date and time | `now` is upload time. Date without time is 00:00 |
| `source_url` | Optional source | Optional |
| `notes` | Optional notes | Optional |

State: received → previewed or loaded → original stored unchanged.
A second load of the same fingerprint needs a yes. Cleanup never
removes originals.

## LoadedRow

Schema on write: business columns as text, plus `file_name`,
`file_date`, `loaded_at`, `file_id`.

Schema on read: `sheet`, `row_number`, `cells` keyed by column letter.

Text conversion: dates `YYYY-MM-DD`, time only when the cell has one,
whole numbers without `.0`, codes keep leading zeros. When trim is on,
outer spaces are dropped and case is kept.

## SheetInfo

Header rows, merged cells, and confirmed table ranges for schema on
read.

## FilesRecord

One row per loaded file in the database `files` table: name, date,
source URL, notes, fingerprint.

## LoadLog

One row per load: result, row counts, errors, and which `file_date`
source was used. Private to the app.

## DescriptionAndTags

One description per database and table, a data dictionary, and tags.
A database needs at least one tag. Tag match ignores case and outer
spaces. Tags do not grant access. Full text is queryable from
`catalog_docs`.

## TableVersion

Current table snapshot plus older snapshots. After 30 days, old
versions are removed. Row counts stay the same. Originals stay.

## FivetranConnection

Optional. Tables live under `fivetran/`. Rows carry
`_fivetran_synced`. The file loader never writes that prefix.

## LoadResult

Per file: matched version or stop reason, file row count, table row
count. A failed file adds no rows.

## TestGroupHash

One hash per test group. Setup’s current hash from `main` is saved as
passed without running. A failed group is never saved as passed.

## Relationships

A dataset has one rule. A file matches at most one version. A loaded
file has one original and many rows. Descriptions and tags belong to
a database or table. Each test group has one saved hash.
