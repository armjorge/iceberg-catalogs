---

description: "Task list for Dataset Rules, Uploads, Docs, Page, and Query"
---

# Tasks: Dataset Rules, Uploads, Docs, Page, and Query

**Input**: Design documents from `/specs/002-dataset-rules-upload/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. The spec names independent tests and FR-040 to FR-047. Build `scripts/test_changed.py` first. Leave existing setup tests in `tests/unit`, `tests/contract`, and `tests/integration` as they are.

**Organization**: Tasks are grouped by user story P1, P2, and P3. MotherDuck is in scope. Inbox load, Fargate, upload addresses, cleanup, the online page, and Fivetran stay later.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1–US4)
- Include exact file paths in descriptions

## Path Conventions

- `src/catalog/load/`
- `scripts/test_changed.py`
- `tests/groups.yml`
- Existing setup tests stay in `tests/unit/`, `tests/contract/`, `tests/integration/`
- New tests go in `tests/rules/`, `tests/load/`, `tests/docs/`, `tests/web/`, `tests/fivetran/`

While implementing, run only the current task’s tests, then `scripts/test_changed.py` once at the end of each part. Never run the full suite.

## Phase 1: Setup

**Purpose**: Add dependencies and the empty group folders. No AWS account access.

- [X] T001 Add PyIceberg, PyArrow, openpyxl, pyxlsb, and pytest-xdist to `pyproject.toml`
- [X] T002 [P] Create `src/catalog/load/`, `tests/rules/`, `tests/load/`, `tests/docs/`, `tests/web/`, and `tests/fivetran/` without moving existing setup tests

---

## Phase 2: Foundational

**Purpose**: Test groups and `scripts/test_changed.py` before any load code.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T003 Write `tests/groups.yml` for `setup`, `rules`, `load`, `docs and tags`, `web`, and `fivetran`, including shared code so a rules change also runs load tests. Point `setup` at the existing tests in `tests/unit`, `tests/contract`, and `tests/integration`
- [X] T004 Add runner tests in `tests/load/test_changed.py` that hash groups, skip unchanged groups, never save a failed group as passed, and seed the `data-model.md` `TestGroupHash` setup hash from `main` without running setup
- [X] T005 Implement `scripts/test_changed.py` for `data-model.md` `TestGroupHash`: run only changed groups, print skipped groups, and use pytest-xdist with a separate fake AWS and temporary folder per worker only when setup must run
- [X] T006 Save the current setup hash from `main` as passed in the local hash file used by `scripts/test_changed.py`, without running setup
- [X] T007 Point `.github/workflows/test.yml` at `scripts/test_changed.py` on pull requests and on demand only, and keep passed hashes in the Actions cache

**Checkpoint**: `python scripts/test_changed.py` can skip unchanged groups

---

## Phase 3: User Story 1 - First batches from a computer (Priority: P1) 🎯 MVP

**Goal**: One fixed-column rule per table, preview, and one folder upload from the computer.

**Independent Test**: Preview and upload a synthetic `retail_logistics.orders` folder, including one invalid file, and confirm counts, trace columns, unchanged originals, and stop reasons.

### Tests for User Story 1

> Write these tests first and confirm they fail before implementation.

- [X] T008 [P] [US1] Rule tests in `tests/rules/test_rules.py` against `specs/002-dataset-rules-upload/contracts/rules.md`
- [X] T009 [P] [US1] Upload, preview, and load tests in `tests/load/test_upload.py` against `specs/002-dataset-rules-upload/contracts/cli-upload.md` and `specs/002-dataset-rules-upload/contracts/load.md`

### Implementation for User Story 1

- [X] T010 [US1] Implement rule loading in `src/catalog/load/rules.py` for `data-model.md` `DatasetRule.dataset`, `DatasetRule.schema`, `DatasetRule.ignore_case_and_trim`, `DatasetRule.versions`, `DatasetRule.columns`, `LayoutVersion.id`, `LayoutVersion.sheets`, `LayoutVersion.header_row`, and `LayoutVersion.columns`
- [X] T011 [US1] Implement chunked xlsx, xlsb, and csv readers, matching, text conversion, and one Iceberg commit per file in `src/catalog/load/` for `data-model.md` `SourceFile.file_name`, `SourceFile.file_id`, `SourceFile.fingerprint`, `SourceFile.file_date`, `LoadedRow.file_name`, `LoadedRow.file_date`, `LoadedRow.loaded_at`, `LoadedRow.file_id`, and `LoadResult` matched version, stop reason, file row count, and table row count
- [X] T012 [US1] Add `catalog upload` in `src/catalog/cli.py` so it calls `src/catalog/load/` and requires a current `aws login` session
- [X] T013 [US1] Add the synthetic public example `retail_logistics.orders` with more than one layout under `examples/retail_logistics/`

**Checkpoint**: P1 folder upload works from the computer

### P1 load fixes

- [X] T030 [US1] Pass refreshed boto3 credentials and region to PyIceberg for Glue and S3 in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T031 [US1] Write each chunk to Parquet and commit once with `add_files` in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T032 [US1] Save the original before rows in `src/catalog/load/upload.py`, and load nothing if the original cannot be saved, with a test in `tests/load/test_p1_fixes.py`
- [X] T033 [US1] Store fingerprint and `file_id` as snapshot properties of the row commit, checked per table, in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T034 [US1] Use each version's own sheets and `header_row` in `src/catalog/load/read.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T035 [US1] Stop a file when headers are identical, map to the same column, or a nameless column has data, in `src/catalog/load/match.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T036 [US1] Add a new rule column to an existing table in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T037 [US1] Write originals and tables under the section 3 initiative layout in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T038 [US1] Skip hidden files and Excel lock files that start with `~$` in `src/catalog/load/upload.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T039 [US1] Count a file's rows with a `file_id` filter in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T040 [US1] Convert xlsb date numbers when a rule marks a column as a date in `src/catalog/load/text.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T041 [US1] Treat only not-found as a missing table and show every other AWS error in `src/catalog/load/write.py`, with a test in `tests/load/test_p1_fixes.py`
- [X] T044 [US1] Write Parquet through the table file system and pass `s3://` paths to `add_files` in `src/catalog/load/write.py`. Test schema-on-write and schema-on-read uploads against moto S3 and Glue in `tests/load/test_load_followups.py`, without `CATALOG_TEST` and without real AWS
- [X] T045 [US1] Write 100,000 rows per table file in `src/catalog/load/write.py`, with a test in `tests/load/test_load_followups.py`
- [X] T046 [US1] Build the column list and date columns once per file, and check headers and empty columns in one sheet read, in `src/catalog/load/`. Test in `tests/load/test_load_followups.py`
- [X] T047 [US1] Skip blank schema-on-write rows in both preview and load in `src/catalog/load/read.py`, with a test in `tests/load/test_load_followups.py`
- [X] T048 [US1] Add `catalog profile --schema write|read` in `src/catalog/cli.py`. For write, name columns in lowercase with underscores and no accents, keep the original header text, list only the first sheet, and stop when two headers give the same name. Test in `tests/load/test_load_followups.py`

---

## Phase 4: User Story 2 - The rest of loading (Priority: P2)

**Goal**: Inbox load, large files, schema on read, conditions, docs, tags, and 30-day cleanup.

**Independent Test**: Load a synthetic inbox file, a schema-on-read example, a conditioned file, and save a description and tags. Confirm counts, cell values, alerts, and that a one-dataset upload permission cannot write to another dataset.

### Tests for User Story 2

- [ ] T014 [P] [US2] Inbox, large-file, schema-on-read, condition, and cleanup tests in `tests/load/test_inbox.py` and `tests/load/test_read.py`
- [X] T015 [P] [US2] Description and tag tests in `tests/docs/test_docs.py` and `tests/docs/test_tags.py`

### Implementation for User Story 2

- [ ] T016 [US2] Wire the inbox loader in `images/loader/handler.py` to `src/catalog/load/` and record `data-model.md` `LoadLog` result, row counts, errors, and `file_date` source
- [ ] T017 [US2] Start Fargate from Lambda for files over the size limit in `infra/terraform/deploy/loading.tf`, and record load time
- [X] T018 [US2] Store schema-on-read rows in `sheet_rows` and header rows and merged cells in `sheet_info` in `src/catalog/load/`, with a test in `tests/load/test_schema_read.py`
- [X] T042 [US2] Add `catalog profile <file> --dataset <database.table> --rules <folder>` in `src/catalog/cli.py` so the draft is saved only after a yes, with a test in `tests/load/test_schema_read.py`
- [X] T043 [US2] Make `--preview` for schema on read show each sheet and its row count without AWS, with a test in `tests/load/test_schema_read.py`
- [ ] T019 [US2] Add per-dataset upload addresses and upload-only permissions in `infra/terraform/deploy/`
- [X] T020 [US2] Implement descriptions and tags in `src/catalog/docs/` for `data-model.md` `DescriptionAndTags` description, data dictionary, and tags. Save them in `descriptions/<database>/` of the private rules folder
- [ ] T021 [US2] Remove old table versions after 30 days in `src/catalog/load/cleanup.py` for `data-model.md` `TableVersion` current snapshot and older snapshots, keeping row counts the same and never removing originals

**Checkpoint**: P2 inbox, docs, and tags work without the page

---

## Phase 5: User Story 3 - Private web page (Priority: P3)

**Goal**: A local page first, for catalog, upload, schema, descriptions, and tags. The online page comes later.

**Independent Test**: Start `catalog-app`, upload a synthetic file to one initiative, and confirm it never appears in another. Confirm schema, descriptions, and tags can be edited from the page.

### Tests for User Story 3

- [X] T022 [P] [US3] Page tests in `tests/web/test_web.py` against `specs/002-dataset-rules-upload/contracts/web.md`

### Implementation for User Story 3

- [X] T049 [US3] Add the `catalog-app` command in `pyproject.toml`, with code in `src/catalog/app/`. Start on `127.0.0.1` only, open the browser, and use the current `aws login` session and the saved rules folder. Check the Host header and a random token for each run
- [X] T024 [US3] Implement the static page in `web/` and the local page API in `src/catalog/app/` so upload calls `src/catalog/load/`. Keep API functions separate from the server
- [ ] T023 [US3] Later: add the cheapest serverless page in `infra/terraform/deploy/web.tf`: private S3 + CloudFront, HTTP API, Lambda, Cognito, and one Secrets Manager secret for the GitHub App writer. Large online uploads go to S3 in parts

**Checkpoint**: The local page reuses P1 and P2 load logic. The online page is later

---

## Phase 6: User Story 4 - Connect Fivetran, optional (Priority: P4)

**Goal**: Optional Fivetran tables in the same catalog.

**Independent Test**: Connect a synthetic or small Fivetran source and confirm the tables appear in the catalog, can be found by tags, and that the Fivetran role cannot write outside its prefix.

### Tests for User Story 4

- [ ] T025 [P] [US4] Fivetran tests in `tests/fivetran/test_fivetran.py`

### Implementation for User Story 4

- [ ] T026 [US4] Implement `catalog connect fivetran` and the Fivetran role in `src/catalog/fivetran.py` and `infra/terraform/deploy/fivetran.tf` for `data-model.md` `FivetranConnection` prefix `fivetran/` and `_fivetran_synced`
- [ ] T027 [US4] Mark Fivetran tables on the page in `web/` and keep the file loader from writing `fivetran/`

**Checkpoint**: P4 Fivetran is optional and isolated

---

## Phase 7: Polish

**Purpose**: End-of-part checks. Do not implement warehouse connections.

- [X] T028 Run `python scripts/test_changed.py` once after each completed part using `tests/groups.yml`
- [X] T029 Scan `examples/`, `docs/`, and `templates/` so public files stay synthetic

---

## Phase 8: Local catalog finish

**Purpose**: Finish the local page so a person can create a dataset, upload files, and query them from MotherDuck.

- [X] T050 [US3] Save initiatives in `rules/initiatives.yml` and use that list for loading, originals, catalog, and every screen. Refuse to move a database that already has tables
- [X] T051 [US3] Rebuild New dataset: empty start, initiative and database lists, name checks, optional sample files, one version per layout, and ask before replacing a rule
- [X] T052 [US1] Draft schema-on-write columns without stopping on `%` or duplicate names. Offer unknown-header choices, a new sheet version, and ignore empty nameless columns
- [X] T053 [US2] Apply FR-031 conditions, list unmatched values, and record left-out cells after the person asks
- [X] T054 [US2] Store new schema-on-read datasets in `<table>` and `<table>_sheet_info`, keep legacy `sheet_rows` and `sheet_info`, and add optional table positions plus a sample grid
- [X] T055 [US2] Move a dataset between read and write by reloading originals into a new table, comparing counts, and switching only after confirm. Never drop the old table
- [X] T056 [US3] Rebuild Upload: dataset list, automatic check, date picker, suggested Spanish dates, sequential load, Load N files, and Open table
- [X] T057 [US2] Correct a loaded file date without uploading again
- [X] T058 [US3] Add Connect a warehouse for MotherDuck: share databases, create one read-only AWS user, Copy setup, and Copy query. Never show, log, or save the key
- [X] T059 [US3] Button feedback, Save labels, highlighted choices, readable summaries, no sideways scroll, and Save to GitHub includes initiatives
- [X] T060 [US3] Tests in `tests/load/`, `tests/web/`, and `tests/rules/` for the synthetic `retail_logistics` cases, plus the MotherDuck user deny checks
- [X] T061 Run `python scripts/test_changed.py` once for the changed groups, then rerun only failures. Skip init, check, deploy, and terraform

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies
- **Foundational (Phase 2)**: Depends on Setup. Blocks all user stories. `scripts/test_changed.py` comes first
- **P1 (Phase 3)**: Depends on Foundational. MVP
- **P2 (Phase 4)**: Depends on P1 shared load
- **P3 (Phase 5)**: Depends on P1 and P2 load and rule logic
- **P4 (Phase 6)**: Optional. Depends on the catalog from P2. The page marks Fivetran tables after P3
- **Polish (Phase 7)**: After each completed part

### User Story Dependencies

- **US1 (P1)**: After Foundational. No dependency on later stories
- **US2 (P2)**: After US1 load module
- **US3 (P3)**: After US1 and US2. Must call `src/catalog/load/`
- **US4 (P4)**: Optional. After US2. Does not need the page to connect

### Within Each User Story

- Tests first, then implementation
- Shared `src/catalog/load/` before CLI, inbox, or page callers

### Parallel Opportunities

- T001 and T002
- T008 and T009
- T014 and T015
- T022 and later page Terraform can start after P2
- P4 tests can be written while P3 is in progress after P2

---

## Parallel Example: User Story 1

```bash
Task: "Rule tests in tests/rules/test_rules.py"
Task: "Upload, preview, and load tests in tests/load/test_upload.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 and Phase 2, starting with `scripts/test_changed.py`
2. Complete Phase 3: User Story 1
3. Stop and validate P1 independently
4. Run `scripts/test_changed.py` once

### Incremental Delivery

1. Test runner ready
2. P1 folder upload from the computer
3. P2 inbox, docs, tags, and cleanup
4. P3 web page
5. P4 optional Fivetran

### Parallel Team Strategy

After Phase 2, one person can implement P1. P3 and P4 wait for the shared load module.

---

## Notes

- Leave existing setup tests as they are
- Run setup with pytest-xdist only when that group must run
- `[P]` tasks use different files and have no unfinished dependency
- Commit after each task only when asked
