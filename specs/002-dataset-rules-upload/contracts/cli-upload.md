# CLI Contract: Upload, Preview, Profile, and Fivetran

## `catalog upload`

```text
catalog upload <files or folder> --dataset <database.table> --file-date now|<date>
               [--rules <folder>] [--preview] [--yes]
```

- Reads rules from a local folder. `--rules <folder>` names that folder.
  After the first use, the folder is saved in the local settings.
- Each rule is at `rules/<database>/<table>.yml` under that folder.
- If the folder or the rule is missing, the command says which path was
  expected and writes nothing.
- `--preview` works without `aws login` and without any AWS resource.
  It only needs the file and its rule. It shows the matched version and
  row count and writes nothing.
- A real load requires a current `aws login` session. Missing sign-in
  writes nothing.
- Reads xlsx, xlsb, and csv.
- A file that matches no version stops with a clear reason that lists
  the unknown headers and the missing required ones, sends an alert,
  and loads no rows from that file.
- A file that matches more than one version stops with a clear reason,
  sends an alert, and loads no rows from that file.
- Other valid files in the same folder still load.
- The same fingerprint is not loaded again without `--yes`.
- At the end, each file shows its row count next to the rows in the table.

## `catalog profile`

```text
catalog profile <file> --dataset <database.table> --rules <folder>
               [--schema write|read] [--yes]
```

Drafts a rule. `--schema write|read` chooses the draft. For schema on
write, column names are lowercase with underscores and no accents, the
original header text is kept, and only the first sheet is listed. If
two headers give the same name, profile stops and names those headers.
For schema on read it also suggests table ranges, header rows, and
data rows. Nothing is saved until the person confirms.

For a schema-on-read dataset, `catalog upload --preview` shows each
sheet and its row count and needs no AWS login.

## `catalog connect fivetran`

Optional. Accepts the External ID, prints the values to paste in
Fivetran, and after the first sync checks that the tables are in Glue.
