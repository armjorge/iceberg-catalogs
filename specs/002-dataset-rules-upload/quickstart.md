# Quickstart: Dataset Rules and Uploads

Validate with synthetic files only. No live AWS for automated tests.

## Prerequisites

- Python 3.12
- `scripts/test_changed.py` and `tests/groups.yml`
- Existing setup tests still in `tests/unit`, `tests/contract`, and
  `tests/integration`

## Automated validation

```bash
python scripts/test_changed.py
```

Expected: only changed groups run. Skipped groups are named. Setup
runs with pytest-xdist only when its hash changed. A change outside
setup finishes in under 2 minutes. The current setup hash from `main`
is already saved as passed.

## P1: first batches

1. Save a synthetic `retail_logistics.orders` rule with two versions.
2. Preview a small synthetic folder. Expect matched versions and row
   counts, and no writes.
3. Upload the folder with `--file-date now`. Expect table rows, the
   four trace columns, unchanged originals, and matching counts.
4. Add one unmatched file. Expect that file to stop and the valid
   files to load.

See [cli-upload.md](./contracts/cli-upload.md) and
[load.md](./contracts/load.md).

## P2: rest of loading

Load a synthetic inbox file, a schema-on-read example, and a file with
a missing condition. Save a description and two tags. After a reload,
remove table versions older than 30 days and confirm the same row
counts and unchanged originals.

## P3: web page

Sign in, upload a synthetic file to one initiative, and confirm it is
absent from another. Edit schema, a description, and tags from the
page.

## P4: Fivetran, optional

Connect a small source. Expect catalog tables, tag search, and a
refused write outside the Fivetran prefix.

Warehouse connections are not part of this quickstart.
