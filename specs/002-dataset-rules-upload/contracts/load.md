# Load Contract

Callers: computer upload, AWS inbox loader, web page. All three call
`src/catalog/load/`.

## Input

- File bytes, file name, dataset, file date, optional source URL and notes
- The dataset rule
- Preview or load
- Optional leave-out of leftover cells, only after the person asks

## Match

- Schema on write: headers choose at most one version
- Ignore case and trim defaults to on
- Headers saved as left out do not stop the match
- Schema on read: store sheet rows as they come
- No match or more than one match: stop, alert, write no rows
- Rows where every rule column is empty are not data rows

## Write

- Save the original unchanged before any rows. If the original cannot
  be saved, load nothing
- Read big Excel files in chunks and write 100,000 rows per Parquet
  file through the table file system
- Skip blank schema-on-write rows in both preview and load
- One Iceberg commit per file, with the fingerprint and `file_id` as
  snapshot properties of that commit
- Check a fingerprint on that table, not on the whole database
- Write originals and tables under the initiative from
  `rules/initiatives.yml`, or the earlier name-prefix path when the
  database is unlisted
- Business columns as text, plus the four trace columns
- Conditions fill a result column and keep the original column
- `file_date` on the page and API must be `YYYY-MM-DD HH:MM:SS`
- Failed commit leaves no partial rows from that file
- Schema on read writes `<table>` and `<table>_sheet_info`, unless the
  database already has the earlier `sheet_rows` and `sheet_info`
  tables and the dataset table is not there yet

## Inbox

- Same checks as computer upload
- `file_date` comes from the sent value, then the name, then upload time
- Large files still load completely. Files over the size limit run on
  Fargate. Load time is recorded. Inbox wiring stays later.

## Cleanup

Old table versions may be removed after 30 days later. This run does
not add that cleanup. Originals are never removed.
