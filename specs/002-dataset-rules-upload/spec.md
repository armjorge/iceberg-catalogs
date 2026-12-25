# Feature Specification: Dataset Rules, Uploads, Docs, Page, and Query

**Feature Branch**: `002-dataset-rules-upload`

**Created**: 2026-12-24

**Status**: Draft

**Input**: Finish the local catalog app so a person can create a dataset, upload real files, and query them from MotherDuck without scripts or manual fixes. Update this spec to match that prompt. Replace FR-020: MotherDuck is now in scope, other warehouses come later. Leave out inbox load, Fargate, per-dataset upload addresses, 30-day cleanup, the online page, and Fivetran.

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

### User Story 2 - The rest of loading that the page needs (Priority: P2)

A dataset can use schema on read, conditions, a later file-date
correction, source URL and notes, and a choice to leave notes outside
the table. Descriptions, a data dictionary, and tags explain and find
tables. A dataset can move between schema on write and schema on read
after a reload and a row-count compare. Inbox load, large-file Fargate,
upload-only addresses, and 30-day cleanup stay later.

**Why this priority**: P1 already loads fixed-column files. This part
adds the remaining load, docs, and tag work the page needs.

**Independent Test**: Load a schema-on-read synthetic example, a
conditioned file, a file with notes outside the table, and save a
description and tags. Confirm counts, cell values, and that a later
file-date correction does not upload the file again.

**Acceptance Scenarios**:

1. **Given** a schema-on-read synthetic file, **When** it loads,
   **Then** every cell value is kept, with one row per sheet row, in
   that dataset's own tables.
2. **Given** a condition value with no matching condition, **When** the
   file is previewed or loaded, **Then** the unmatched values are listed.
3. **Given** a loaded file, **When** the person corrects `file_date`,
   **Then** the date changes and the file is not uploaded again.
4. **Given** descriptions and tags, **When** a person filters by two
   tags, **Then** the result lists tables that have both tags, even in
   different databases.
5. **Given** notes or a leftover column outside the table, **When** the
   person chooses to leave those cells out, **Then** the original stays
   complete and the omitted cells are recorded.

---

### User Story 3 - Local catalog page (Priority: P3)

A person uses the catalog, upload, new dataset, schema, descriptions,
tags, and MotherDuck query from a browser. The page runs locally on the
operator computer, with the current `aws login` session and the saved
rules folder. The page uses the P1 and P2 load and rule logic. It does
not keep a second copy of that logic. The online page, Fivetran, inbox
load, and script upload addresses are not shown.

**Why this priority**: Computer loads work first. The page is the way
to create datasets, upload many files, and query them.

**Independent Test**: Start the local page, create an initiative and
dataset, upload synthetic files to one initiative, and confirm they
never appear in another. Confirm schema, descriptions, tags, date
correction, and MotherDuck setup can be done from the page.

**Acceptance Scenarios**:

1. **Given** the local page and a current `aws login`, **When** the
   person uploads a file to one initiative, **Then** that file never
   appears in another initiative.
2. **Given** the Schema, Descriptions, and Catalog screens, **When** the
   person edits a rule, a description, or tags, **Then** the change is
   saved in the private rules folder, and Save to GitHub includes
   initiatives, rules, descriptions, and tags.
3. **Given** a dataset, **When** the person opens Upload, **Then** the
   page always shows the initiative, database, and final table that
   receive the files.
4. **Given** shared databases, **When** the person connects MotherDuck,
   **Then** one AWS user can read only those databases, and Copy setup
   puts the SQL on the clipboard without showing or saving the key.

---

### Edge Cases

- What happens when the dataset has no rule? Upload stops and writes
  nothing for that dataset.
- What happens when schema on write has no columns? The catalog shows
  "Needs columns" and upload is refused.
- What happens when a file type is not xlsx, xlsb, or csv? That file
  stops with a clear reason. Other supported files still load.
- What happens when ignore case and trim is off? ` Item code ` and
  `ITEM CODE` do not land in the same column unless both names are
  saved on the rule.
- What happens when ignore case and trim is on? Those two headers land
  in the same column without saving another header name. Stored text
  loses spaces at the start or end, and keeps its upper and lower case.
- What happens when a version is missing a month or other optional
  header that the rule still knows? The column is empty for that file.
- What happens when two files are uploaded together? Neither file loses
  or duplicates the other's rows. The page sends files one at a time.
- What happens when the person declines a second load of the same file?
  The table stays as it was.
- What happens when a file date is missing or not `YYYY-MM-DD HH:MM:SS`?
  The page, the API, and the load path reject it.
- What happens when an Excel file has several sheets? Only the sheet
  named in the rule is read. If the columns match but the sheet name is
  different, the page offers to add a version for that sheet. Other
  sheets are shown as "not loaded".
- What happens when a file has a header that the rule doesn't know? The
  page offers to add it as a new optional column, use it as another
  name for an existing column, or leave it out.
- What happens when a draft header is `%` or two headers give the same
  name? The draft keeps going and marks the column "Needs a name".
- What happens when a column has no header and no data? It is ignored.
- What happens when notes sit outside the table? The page shows the
  exact cells and values and asks before leaving them out.
- What happens when a database already has tables? It cannot move to
  another initiative, and the page explains why.
- What happens when a database is saved with no tag? The save is
  refused.
- What happens when a tag is renamed or deleted? Every table that uses
  it is updated, after the count of those tables is shown.
- What happens when MotherDuck is given a database that was not shared?
  Reading and writing that database are both denied.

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
  apply the same load rules as computer upload. Inbox wiring stays
  later and is not shown on the page.
- **FR-019**: Public examples MUST use only synthetic data. The public
  example dataset is `retail_logistics.orders`, with more than one
  layout so versions can be tested.
- **FR-020**: MotherDuck MUST be in scope. Other warehouses come later.
  After a confirm, the app MUST create one AWS user that can only read
  the chosen databases in Glue and their files under `warehouse/`. That
  user MUST NOT write, and MUST NOT read `originals/`, other databases'
  files, or other databases' tables. Copy setup MUST put the MotherDuck
  SQL on the clipboard and MUST never show, log, or save the key. The
  key MAY be replaced. The page MUST say that MotherDuck needs DuckDB
  1.5.2 or later, and that the cell with the key must be deleted after
  running it. Every table page MUST offer Copy query with the full
  table name, real columns, a count per file and `file_date`, and the
  DETACH and ATTACH lines needed to see new tables.
- **FR-021**: A failed load MUST leave no partial rows from that file.
- **FR-022**: Two files loaded together MUST NOT lose or duplicate
  rows.
- **FR-023**: For Excel files, a rule version MUST say which sheet to
  read, with one or more accepted sheet names, and which row holds the
  headers.
- **FR-024**: A version MUST mark which columns are optional. A missing
  optional column MUST be empty. A missing required column or an unknown
  header MUST mean that the file does not match that version, unless
  the rule already leaves that header out.
- **FR-025**: `file_date` MUST hold a date and a time. The page MUST
  use a date and time picker, never free text. The stored value MUST
  be `YYYY-MM-DD HH:MM:SS`. The page, the API, and the load path MUST
  reject any other value. The page MUST suggest the date in the file
  name, including Spanish months. Otherwise it MUST use today and the
  current time. CLI `now` still means the current date and time, and a
  CLI date without a time still uses 00:00:00.
- **FR-026**: For an inbox file, `file_date` MUST come from the
  `file-date` value sent with the file, then the date in its name, then
  the upload time. The load log MUST record which one was used. Inbox
  wiring stays later.
- **FR-027**: Values MUST become text in one fixed way: dates as
  `YYYY-MM-DD`, with the time only when the cell has one, whole numbers
  without `.0`, and codes stored as text with their leading zeros.
- **FR-028**: A file over the short loader time limit MUST still load
  completely, and the load time MUST be recorded. Fargate wiring stays
  later.
- **FR-029**: A schema-on-read dataset MUST store one row per sheet
  row, with `sheet`, `row_number`, and `cells` keyed by column letter,
  and MUST keep header rows and merged cells in a sheet-info table.
  New datasets MUST create `<table>` and `<table>_sheet_info`. The
  first tables, named `sheet_rows` and `sheet_info`, MUST keep
  working with no migration. Ignore case and trim MUST NOT apply to
  schema on read.
- **FR-030**: The page MUST draft a rule from optional sample files.
  Several sample files MUST be compared and MUST draft one version per
  layout. For schema on write, a header that does not make a name, or
  two headers that give the same name, MUST mark the column
  "Needs a name" and MUST NOT stop the draft. Schema on read MUST show
  sample rows as a grid with column letters and row numbers. Table
  positions are optional notes and MUST NOT change what gets loaded.
  An empty last row means "to the end of the sheet" and is the default.
  CLI profile stays as it is.
- **FR-031**: A rule MAY define conditions from another column, for a
  whole file or per row, with simple "when column X is A, write B"
  rows. The original column MUST stay beside the result. A value with
  no condition MUST be listed in the preview and the result.
- **FR-032**: A dataset MUST be able to move between schema on write
  and schema on read by replaying originals into a new table, comparing
  row counts per file, and switching only after a confirm. The old
  table MUST never be dropped.
- **FR-033**: `file_date` MUST be correctable later without uploading
  the file again.
- **FR-034**: A file MAY carry an optional source URL and notes.
- **FR-035**: Each dataset MAY have its own upload address later. That
  address and script access are not shown until they are built.
- **FR-036**: Each database and table MUST have a description page and
  a data dictionary. A short plain-text form MUST appear on the catalog
  descriptions. The full text MUST be queryable from `catalog_docs` of
  that database. A schema-on-read description MUST record optional
  table positions.
- **FR-037**: Every database MUST have at least one tag. A table MUST
  use its database tags plus its own. Tag match MUST ignore case and
  outer spaces. Filtering by several tags MUST support all or any,
  across initiatives. Tags MUST NOT grant or remove access. Renaming or
  deleting a tag MUST update every table that uses it after showing how
  many there are.
- **FR-038**: The web page MUST run locally, started by `catalog-app`
  on `127.0.0.1`, using the current `aws login` session and the saved
  rules folder. If the login has expired or the rules folder is
  missing, the page MUST say so and show the exact fix. The page MUST
  accept requests only from its own origin, checking the Host header
  and a random token for each run. It MUST cover catalog, upload,
  new dataset, schema, descriptions, tags, and MotherDuck. Upload MUST
  show which initiative, database, and table receive the files. A file
  uploaded to one initiative MUST never appear in another. The page
  MUST reuse the P1 and P2 load and rule logic, with no second copy of
  that logic. Rule, initiative, and description changes MUST stay in
  the private rules folder. Save to GitHub MUST show the changes, then
  open a pull request from a new branch based on `origin/main`,
  without touching the current branch and without pushing to `main` or
  merging. Publish descriptions MUST be a separate confirmed action.
  The online page comes later. The page MUST NOT show a button for a
  part that is not built.
- **FR-039**: Fivetran connect stays out of this run and MUST NOT
  appear on the page.
- **FR-040**: Tests MUST be split into groups `init`, `check`,
  `deploy`, `terraform`, `templates`, `rules`, `load`, `docs and tags`,
  `web`, and `fivetran`. One file MUST list which paths belong to each
  group. A test MUST NOT rerun if the code it covers did not change.
- **FR-041**: `scripts/test_changed.py` MUST hash each group's code and
  tests, run only the groups whose hash changed since their last pass,
  and say which groups it skipped. A failed group MUST never count as
  passed.
- **FR-042**: The setup groups MUST run only if their own code or
  tests change. Changing `cli.py` MUST run only the fast command tests.
- **FR-043**: GitHub MUST run `scripts/test_changed.py` on pull
  requests and on demand, and MUST NOT run it again on push or after
  the merge. Passed hashes MUST be kept in the Actions cache.
- **FR-044**: When a setup group runs, it MUST run in parallel, with a
  separate fake AWS and temporary folder per worker. New tests MUST
  use small synthetic files and a fake AWS in memory. They MUST never
  run a real infrastructure apply.
- **FR-045**: Any change outside the setup groups MUST finish testing
  in under 2 minutes. While implementing, only the current task's tests
  MUST run, then `scripts/test_changed.py` once at the end. The full
  suite MUST never run.
- **FR-046**: Old table versions MAY be removed after 30 days later.
  This run MUST NOT add that cleanup.
- **FR-047**: A group's paths MUST include the shared code it uses, so a
  change in rules also runs the load tests. The setup code on `main`
  already passed, so its current hash MUST be saved as passed without
  running it.
- **FR-048**: Initiatives MUST be saved in `rules/initiatives.yml` in
  the private rules folder, with a name and databases. A database
  belongs to one initiative. An unlisted database keeps the earlier
  name-prefix behavior. Loading, original file paths, the Catalog, and
  every screen MUST use this one source. Existing tables and originals
  stay where they are. A database with tables MUST NOT move to another
  initiative, and the page MUST explain why.
- **FR-049**: New dataset MUST start empty. Initiative is a list with
  "Create new initiative". Database is a list for that initiative with
  "Create new database". Table is a text field. Names MUST use
  lowercase letters, numbers, and underscores, with problems next to
  the field. Sample files are optional. Without a sample, the dataset
  can be saved and columns added by hand or from a sample later. If
  the dataset exists, the page MUST ask before replacing its rule.
- **FR-050**: Notes or calculations outside the table MUST show the
  exact cells and values. The page MUST offer "Leave these cells out"
  for that file and MUST never leave anything out without asking. Rows
  where every column of the rule is empty are not data rows. The
  original stays complete, and what was left out is recorded in the
  files table.
- **FR-051**: Upload MUST check files automatically after they are
  added, show "Checking files...", and offer "Check again". The load
  button MUST say "Load N files". While it is off, it MUST look off
  and say why. Files MUST be sent one at a time, with the file number,
  name, current step, time elapsed, and each result. Double clicks
  MUST be prevented. Finish with "Open table".
- **FR-052**: Every button MUST give a visible response next to the
  button. Old messages MUST clear when the person changes screens or
  starts something new. Save buttons MUST say "Save". Selected options
  MUST be the highlighted ones. Summaries MUST be readable, not JSON.
  The page MUST never scroll sideways.

### Key Entities

- **Initiative list**: Names and databases saved in
  `rules/initiatives.yml`.
- **Dataset rule**: The private-project rule for one table, including
  schema mode, versions or table positions, header names, ignored
  headers, conditions, and ignore case and trim.
- **Layout version**: One recognized header set, such as v1 or v2.
- **Upload request**: The files, the dataset name, the file date, and
  whether leftover cells may be left out.
- **Source file**: One xlsx, xlsb, or csv file, with a fingerprint,
  optional source URL and notes, and an unchanged original.
- **Loaded row**: One table row from a file, with business columns as
  text and the four trace values. A schema-on-read row keeps sheet,
  row number, and cells.
- **Load result**: For each file, the matched version or stop reason,
  the file row count, the rows loaded, and the rows in the table.
- **Description and tags**: The page, data dictionary, and tags used to
  explain and find a database or table.
- **Warehouse connection**: MotherDuck read access for chosen
  databases, through one AWS user.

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
- **SC-008**: A schema-on-read synthetic example keeps 100% of cell
  values.
- **SC-009**: A person new to a dataset can tell what one row means and
  what to watch out for from the description alone, without opening a
  file.
- **SC-010**: A file uploaded on the local page to one initiative
  appears in 0 other initiatives.
- **SC-011**: A person can create a dataset, upload files, correct a
  date, and copy a MotherDuck query without scripts or manual fixes.
- **SC-012**: A MotherDuck user for one shared database is denied when
  it reads or writes a database that was not shared.
- **SC-013**: A change outside the setup groups finishes
  `scripts/test_changed.py` in under 2 minutes.

## Assumptions

- Step 1 infrastructure is already in place: storage, catalog, inbox,
  loader, and alerts.
- Rules, initiatives, descriptions, and tags stay in the private
  project. Public docs and tests use only synthetic examples.
- `--file-date` is required for a computer upload. `now` means the date
  and time of the upload. A calendar date is stored at 00:00:00 unless
  a time is given. The page always stores `YYYY-MM-DD HH:MM:SS`.
- Computer upload can ask for a yes before loading the same file again.
- Removing a column in a later version affects new files only.
- Business columns stored as text, and region `us-east-1`, remain
  proposed defaults from the constitution.
- Inbox load, Fargate, per-dataset upload addresses, 30-day cleanup,
  the online page, and Fivetran stay later and are not shown.
- Other warehouse connections come after MotherDuck.
