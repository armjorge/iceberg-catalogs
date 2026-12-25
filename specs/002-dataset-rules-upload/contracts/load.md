# Load Contract

Callers: computer upload, AWS inbox loader, web page. All three call
`src/catalog/load/`.

## Input

- File bytes, file name, dataset, file date, optional source URL and notes
- The dataset rule
- Preview or load

## Match

- Schema on write: headers choose at most one version
- Ignore case and trim defaults to on
- Schema on read: store sheet rows as they come
- No match or more than one match: stop, alert, write no rows

## Write

- Save the original unchanged before any rows. If the original cannot
  be saved, load nothing
- Read big Excel files in chunks and write 100,000 rows per Parquet
  file through the table file system
- Skip blank schema-on-write rows in both preview and load
- One Iceberg commit per file, with the fingerprint and `file_id` as
  snapshot properties of that commit
- Check a fingerprint on that table, not on the whole database
- Write originals and tables under `originals/<initiative>/...` and
  `warehouse/<initiative>/...`
- Business columns as text, plus the four trace columns
- Failed commit leaves no partial rows from that file

## Inbox

- Same checks as computer upload
- `file_date` comes from the sent value, then the name, then upload time
- Large files still load completely. Files over the size limit run on
  Fargate. Load time is recorded.

## Cleanup

Old table versions are removed after 30 days. Row counts stay the
same. Originals are never removed.
