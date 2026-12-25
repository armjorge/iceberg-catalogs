# Feature Specification: Dataset Rules, Uploads, Docs, Page, and Fivetran

**Feature Branch**: `002-dataset-rules-upload`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Expand specs/002-dataset-rules-upload/spec.md to cover everything left in sections 4.2, 4.3, 4.4, 4.5 and 4.7 of docs/blueprint.md. Stay on the current branch, don't create a new feature, and keep FR-001 to FR-019 and FR-021 to FR-027. Replace FR-020 and every line that puts these parts out of scope. Only warehouse connections (4.6) stay out."

## User Scenarios & Testing *(mandatory)*

Each part is usable without the next.

### User Story 1 - First batches from a computer (Priority: P1)

A person keeps one fixed-column rule per table, previews files, and runs
one upload command on a folder. Each valid xlsx, xlsb, or csv file
becomes rows in the table. A bad file stops with a clear reason. Other
valid files in the folder still load.

**Why this priority**: The first usable result is a folder load from the
computer.

**Independent Test**: Preview and upload a synthetic
`retail_logistics.orders` folder, including one invalid file, and confirm
counts, trace columns, unchanged originals, and stop reasons.

**Acceptance Scenarios**:

1. **Given** a saved fixed-column rule and a folder of valid synthetic
   files, **When** the person runs
   `catalog upload <folder> --dataset retail_logistics.orders --file-date now`,
   **Then** each valid file's rows are in the table and the command
   shows each file's row count next to the rows in the table.
2. **Given** the preview option, **When** the person previews the same
   folder, **Then** the matched version and row count are shown and
   nothing is written.
3. **Given** a folder with valid files and one file that matches no
   version or more than one, **When** upload runs, **Then** the valid
   files load and the invalid file stops with a clear reason and no
   partial rows.

---

### User Story 2 - The rest of loading (Priority: P2)

The same load runs when a file reaches the inbox. Large files still
load completely. A dataset can use schema on read, conditions, a later
file-date correction, source URL and notes, and an upload-only
permission for one dataset. Descriptions, a data dictionary, and tags
explain and find tables. A dataset can move between schema on write and
schema on read after a reload and a row-count compare.

**Why this priority**: P1 already loads fixed-column files. This part
adds the remaining load, docs, and tag work without the web page.

**Independent Test**: Load a synthetic inbox file, a schema-on-read
example, a conditioned file, and save a description and tags. Confirm
counts, cell values, alerts, and that a one-dataset upload permission
cannot write to another dataset.

**Acceptance Scenarios**:

1. **Given** a valid file in the dataset inbox, **When** the loader
   runs, **Then** it applies the same load rules as computer upload.
2. **Given** a schema-on-read synthetic file, **When** it loads,
   **Then** every cell value is kept, with one row per sheet row.
3. **Given** a condition value with no matching condition, **When** the
   file loads, **Then** an alert is sent.
4. **Given** a loaded file, **When** the person corrects `file_date`,
   **Then** the date changes and the file is not uploaded again.
5. **Given** descriptions and tags, **When** a person filters by two
   tags, **Then** the result lists tables that have both tags, even in
   different databases.

---

### User Story 3 - Private web page (Priority: P3)

A person uses the catalog, upload, schema, descriptions, and tags from
a browser. The page runs locally first, on the operator computer, with
the current `aws login` session and the saved rules folder. The online
version comes later. The page uses the P1 and P2 load and rule logic.
It does not keep a second copy of that logic.

**Why this priority**: Computer and inbox loads work first. The page
is another way to do the same work. The local page comes before the
online page.

**Independent Test**: Start the local page, upload a synthetic file to
one initiative, and confirm it never appears in another. Confirm schema,
descriptions, and tags can be edited from the page.

**Acceptance Scenarios**:

1. **Given** the local page and a current `aws login`, **When** the
   person uploads a file to one initiative, **Then** that file never
   appears in another initiative.
2. **Given** the Schema, Descriptions, and Catalog screens, **When** the
   person edits a rule, a description, or tags, **Then** the change is
   saved in the private rules folder, and Save to GitHub opens a pull
   request with history.
3. **Given** a dataset, **When** the person opens Upload, **Then** the
   page always shows the initiative and dataset that receive the files.

---

### User Story 4 - Connect Fivetran, optional (Priority: P4)

A person connects Fivetran so its tables land in the same catalog.
Those tables keep Fivetran trace values, can have tags and
descriptions, and cannot be written by the file loader.

**Why this priority**: File loading, docs, and the page work without
Fivetran. This part is optional.

**Independent Test**: Connect a synthetic or small Fivetran source and
confirm the tables appear in the catalog, can be found by tags, and
that the Fivetran role cannot write outside its prefix.

**Acceptance Scenarios**:

1. **Given** a ready bucket, **When** the person connects Fivetran and
   the first sync finishes, **Then** the tables are in the catalog and
   a count matches the source.
2. **Given** those tables, **When** the person filters by tags,
   **Then** the Fivetran tables appear next to tables loaded from
   files.
3. **Given** the Fivetran role, **When** it writes outside its prefix,
   **Then** the write is refused.

---

### Edge Cases

- What happens when the dataset has no rule? Upload stops and writes
  nothing for that dataset.
- What happens when a file type is not xlsx, xlsb, or csv? That file
  stops with a clear reason. Other supported files in the folder still
  load.
- What happens when ignore case and trim is off? ` Item code ` and
  `ITEM CODE` do not land in the same column unless both names are
  saved on the rule.
- What happens when ignore case and trim is on? Those two headers land
  in the same column without saving another header name. Stored text
  loses spaces at the start or end, and keeps its upper and lower case.
- What happens when a version is missing a month or other optional
  header that the rule still knows? The column is empty for that file.
- What happens when two files are uploaded together? Neither file loses
  or duplicates the other's rows.
- What happens when the person declines a second load of the same file?
  The table stays as it was.
- What happens when `--file-date` is missing? Upload stops and writes
  nothing.
- What happens when an Excel file has several sheets? Only the sheet
  named in the rule is read. If that sheet is missing, the file stops
  with a clear reason.
- What happens when a file has a header that the rule doesn't know? The
  file matches no version and stops, and the reason names the header.
- What happens when an inbox file arrives without a file date? The date
  in its name is used, then the upload time.
- What happens when a folder is empty? Upload reports that there is
  nothing to load and writes nothing.
- What happens when a database is saved with no tag? The save is
  refused.
- What happens when a tag is renamed or deleted? Every table that uses
  it is updated, after the count of those tables is shown.
- What happens when a large file would exceed the short loader time
  limit? It still loads completely, and the load time is recorded.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each table MUST have one rule, kept in the private
  project.
- **FR-002**: A rule MUST define schema-on-write versions, such as v1
  and v2, recognized by their headers.
- **FR-003**: A rule MUST allow several header names for the same
  column.
- **FR-004**: Ignore case and trim MUST be on by default for a dataset.
  When it is on, header matching MUST ignore upper or lower case and
  spaces at the start or end.
- **FR-005**: When ignore case and trim is on, stored text MUST drop
  spaces at the start or end and MUST keep upper and lower case.
- **FR-006**: If two headers in one file become the same name, that
  file MUST stop with a clear reason and MUST NOT load.
- **FR-007**: Users MUST be able to run
  `catalog upload <files or folder> --dataset <database.table> --file-date now|<date>`.
- **FR-008**: Upload MUST accept xlsx, xlsb, and csv files.
- **FR-009**: A preview option MUST show the matched version and the
  row count, and MUST write nothing.
- **FR-010**: Business columns MUST be stored as text.
- **FR-011**: Every loaded row MUST carry `file_name`, `file_date`,
  `loaded_at`, and `file_id`.
- **FR-012**: The original file MUST be saved unchanged.
- **FR-013**: The same file MUST NOT load twice unless the person says
  yes. Recognition MUST use the file's fingerprint.
- **FR-014**: A file that matches no version, or more than one version,
  MUST stop with a clear reason, MUST send an alert, and MUST NOT load
  in part.
- **FR-015**: Valid files in the same folder MUST still load when
  another file in that folder stops.
- **FR-016**: At the end of a load, the command MUST show each file's
  row count next to the rows in the table.
- **FR-017**: Computer upload MUST use the current `aws login` session.
  If there is none, it MUST say so and stop.
- **FR-018**: When a file reaches the dataset inbox, the loader MUST
  apply the same load rules as computer upload.
- **FR-019**: Public examples MUST use only synthetic data. The public
  example dataset is `retail_logistics.orders`, with more than one
  layout so versions can be tested.
- **FR-020**: This feature MUST NOT implement warehouse connections.
- **FR-021**: A failed load MUST leave no partial rows from that file.
- **FR-022**: Two files loaded together MUST NOT lose or duplicate
  rows.
- **FR-023**: For Excel files, a rule version MUST say which sheet to
  read, with one or more accepted sheet names, and which row holds the
  headers.
- **FR-024**: A version MUST mark which columns are optional. A missing
  optional column MUST be empty. A missing required column or an unknown
  header MUST mean that the file does not match that version.
- **FR-025**: `file_date` MUST hold a date and a time. `now` MUST use the
  current date and time. A date given without a time MUST use 00:00.
- **FR-026**: For an inbox file, `file_date` MUST come from the
  `file-date` value sent with the file, then the date in its name, then
  the upload time. The load log MUST record which one was used.
- **FR-027**: Values MUST become text in one fixed way: dates as
  `YYYY-MM-DD`, with the time only when the cell has one, whole numbers
  without `.0`, and codes stored as text with their leading zeros.
- **FR-028**: A file over the short loader time limit MUST still load
  completely, and the load time MUST be recorded.
- **FR-029**: A schema-on-read dataset MUST store one row per sheet
  row in `sheet_rows`, with `sheet`, `row_number`, and `cells` keyed by
  column letter, and MUST keep header rows and merged cells in
  `sheet_info`. Ignore case and trim MUST NOT apply to schema on read.
- **FR-030**: `catalog profile <file>` MUST draft a rule. For schema on
  read it MUST also suggest table ranges, header rows, and data rows.
  The person MUST confirm or correct that draft before it is saved.
- **FR-031**: A rule MAY define conditions from another column, for a
  whole file or per row. The original column MUST stay beside the
  result. A value with no condition MUST raise an alert.
- **FR-032**: A dataset MUST be able to move between schema on write
  and schema on read by replaying originals into a new table, comparing
  row counts, and then switching.
- **FR-033**: `file_date` MUST be correctable later without uploading
  the file again.
- **FR-034**: A file MAY carry an optional source URL and notes.
- **FR-035**: Each dataset MUST have its own upload address. A script
  with upload-only permission for one dataset MUST be refused when it
  writes to another, and MUST NOT read or delete.
- **FR-036**: Each database and table MUST have a description page and
  a data dictionary. A short plain-text form MUST appear on the catalog
  descriptions. The full text MUST be queryable from `catalog_docs` of
  that database. A schema-on-read description MUST record table ranges,
  header rows, data rows, skipped rows or columns, and column blocks.
- **FR-037**: Every database MUST have at least one tag. A table MUST
  use its database tags plus its own. Tag match MUST ignore case and
  outer spaces. Filtering by several tags MUST support all or any,
  across initiatives. Tags MUST NOT grant or remove access. Renaming or
  deleting a tag MUST update every table that uses it after showing how
  many there are.
- **FR-038**: The web page MUST run locally first, started by
  `catalog-app` on `127.0.0.1`, using the current `aws login` session
  and the saved rules folder. If the login has expired or the rules
  folder is missing, the page MUST say so and show the exact fix. The
  page MUST accept requests only from its own origin, checking the Host
  header and a random token for each run. It MUST cover catalog,
  upload, schema, descriptions, and tags. Upload MUST show which
  initiative and dataset receive the files. A file uploaded to one
  initiative MUST never appear in another. The page MUST reuse the P1
  and P2 load and rule logic, with no second copy of that logic. Rule
  and description changes MUST stay in the private rules folder. Save
  to GitHub MUST show the changes, then open a pull request from a new
  branch based on `origin/main`, without touching the current branch
  and without pushing to `main` or merging. Publish descriptions MUST
  be a separate confirmed action. The online page, with private
  sign-in, comes later. Large online uploads MUST go to storage in
  parts.
- **FR-039**: Fivetran connect MUST be optional. The person MUST paste
  the External ID, receive the values to paste in Fivetran, choose
  initiative, schema name, and tags, and after the first sync the app
  MUST check that the tables are in the catalog. The Fivetran role MUST
  write only its prefix and its own databases. File loading MUST NOT
  write that prefix. Fivetran rows MUST carry `_fivetran_synced`.
  Catalog MUST mark those tables as Fivetran and MUST NOT offer upload
  for them.
- **FR-040**: Tests MUST be split into groups `setup`, `rules`, `load`,
  `docs and tags`, `web`, and `fivetran`. One file MUST list which
  paths belong to each group. A test MUST NOT rerun if the code it
  covers did not change.
- **FR-041**: `scripts/test_changed.py` MUST hash each group's code and
  tests, run only the groups whose hash changed since their last pass,
  and say which groups it skipped. A failed group MUST never count as
  passed.
- **FR-042**: The `setup` group MUST run only if `src/catalog/init`,
  `check`, `deploy`, `aws.py`, `policies.py`, `terraform.py`,
  `infra/terraform`, `templates`, or its own tests change. Changing
  `cli.py` MUST run only the fast command tests.
- **FR-043**: GitHub MUST run `scripts/test_changed.py` on pull
  requests and on demand, and MUST NOT run it again on push or after
  the merge. Passed hashes MUST be kept in the Actions cache.
- **FR-044**: When the `setup` group runs, it MUST run in parallel,
  with a separate fake AWS and temporary folder per worker. New tests
  MUST use small synthetic files and a fake AWS in memory. They MUST
  never run a real infrastructure apply. New infrastructure MUST be
  checked with validate and mocked tests.
- **FR-045**: Any change outside the `setup` group MUST finish testing
  in under 2 minutes. While implementing, only the current task's tests
  MUST run, then `scripts/test_changed.py` once at the end of each
  part. The full suite MUST never run.
- **FR-046**: Old table versions MUST be removed after 30 days, with the
  same row counts before and after. Originals MUST never be removed. This
  belongs to P2.
- **FR-047**: A group's paths MUST include the shared code it uses, so a
  change in rules also runs the load tests. The `setup` code on `main`
  already passed, so its current hash MUST be saved as passed without
  running it.

### Key Entities

- **Dataset rule**: The private-project rule for one table, including
  schema mode, versions or sheet ranges, header names, conditions, and
  ignore case and trim.
- **Layout version**: One recognized header set, such as v1 or v2.
- **Upload request**: The files or folder, the dataset name, the file
  date, and whether the run is a preview.
- **Source file**: One xlsx, xlsb, or csv file, with a fingerprint,
  optional source URL and notes, and an unchanged original.
- **Loaded row**: One table row from a file, with business columns as
  text and the four trace values. A schema-on-read row keeps sheet,
  row number, and cells.
- **Load result**: For each file, the matched version or stop reason,
  the file row count, and the rows in the table.
- **Description and tags**: The page, data dictionary, and tags used to
  explain and find a database or table.
- **Fivetran connection**: Optional tables written by Fivetran into the
  same catalog, marked as Fivetran.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A person can load a folder of valid synthetic files with
  one command, and 100% of those files appear as table rows.
- **SC-002**: For every loaded file, the row count shown for the file
  equals the rows that file added to the table.
- **SC-003**: 100% of loaded file rows carry `file_name`, `file_date`,
  `loaded_at`, and `file_id`, and every business value is text.
- **SC-004**: A preview reports the matched version and row count and
  writes 0 originals and 0 table rows.
- **SC-005**: A file that matches no version, or more than one, adds 0
  rows and shows a clear reason. Valid files in the same folder still
  load.
- **SC-006**: Uploading the same file a second time adds 0 rows unless
  the person says yes.
- **SC-007**: With ignore case and trim on, ` Item code ` and
  `ITEM CODE` land in the same column without an extra saved header
  name. With it off, they do not.
- **SC-008**: An inbox file that uses the same rule loads with the same
  row-count and stop results as a computer upload of that file.
- **SC-009**: A schema-on-read synthetic example keeps 100% of cell
  values.
- **SC-010**: A person new to a dataset can tell what one row means and
  what to watch out for from the description alone, without opening a
  file.
- **SC-011**: A file uploaded on the local page to one initiative
  appears in 0 other initiatives. The online page is a later step.
- **SC-012**: After Fivetran connect, one small source appears in the
  catalog and its row count matches the source.
- **SC-013**: A change outside the setup group finishes
  `scripts/test_changed.py` in under 2 minutes.

## Assumptions

- Step 1 infrastructure is already in place: storage, catalog, inbox,
  loader, and alerts.
- Rules, descriptions, and tags stay in the private project. Public
  docs and tests use only synthetic examples.
- `--file-date` is required for a computer upload. `now` means the date
  and time of the upload. A calendar date is stored at 00:00 unless a
  time is given.
- Computer upload can ask for a yes before loading the same file again.
  An inbox load does not reload a duplicate unless a yes was already
  given for that file.
- Removing a column in a later version affects new files only.
- Business columns stored as text, and region `us-east-1`, remain
  proposed defaults from the constitution.
- Items marked proposed in blueprint sections 4.2, 4.3, 4.4, 4.5, and
  4.7 are the defaults: trimmed text keeps case; the original column
  stays beside a condition result; profile suggestions are saved with
  the description after confirmation; schema-on-read ranges live with
  the description and in `sheet_info`; database tags are also saved on
  the catalog database, up to 50; page saves use a private-project
  writer that can change only that project; Fivetran connect can start
  from the page or from `catalog connect fivetran`.
- Warehouse connections stay out of this feature.
- A later Fivetran API key for destination status stays out until that
  later step is chosen.
