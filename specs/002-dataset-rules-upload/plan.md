# Implementation Plan: Dataset Rules, Uploads, Docs, Page, and Fivetran

**Branch**: `002-dataset-rules-upload` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

One shared Python module reads, matches, and loads files. The computer
command, the AWS loader, and the web page all call that module. P1
loads fixed-column folders from a computer. P2 adds the inbox loader,
large files, schema on read, conditions, docs, tags, and 30-day
cleanup. P3 adds the cheapest serverless page. P4 optionally connects
Fivetran. Warehouse connections stay out. Test groups and
`scripts/test_changed.py` are built first. Existing setup tests stay
where they are and run with pytest-xdist only when needed.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: PyIceberg, PyArrow, openpyxl, pyxlsb,
PyYAML, boto3. Existing Terraform and pytest stay. Add pytest-xdist
for setup only.

**Storage**: S3 main bucket (`inbox/`, `originals/`, `rules/`,
`warehouse/`) and Glue Iceberg tables. Rules, descriptions, and tags
live in the private repo.

**Testing**: `scripts/test_changed.py` and the six groups in
`tests/groups.yml`. Existing setup tests stay in `tests/unit`,
`tests/contract`, and `tests/integration`. New tests use small
synthetic files and in-memory fake AWS. They never run
`terraform apply`.

**Target Platform**: Operator computer for P1; Lambda and Fargate for
P2; CloudFront, S3, HTTP API, Lambda, and Cognito for P3; AWS
`us-east-1` (proposed).

**Project Type**: CLI, shared load library, AWS loader, and a later
private web page.

**Performance Goals**: A 300 MB Excel file loads completely. Any
change outside the setup group finishes `scripts/test_changed.py` in
under 2 minutes.

**Constraints**:
- One shared load module; no second copy of the logic
- Read big Excel files in chunks
- One Iceberg commit per file
- Current `aws login` for computer upload
- Business columns as text (proposed)
- Region `us-east-1` (proposed)
- Public examples use synthetic data only
- Tests never call the operator AWS account
- Leave existing setup tests in place
- Run setup with pytest-xdist only when that group must run

**Scale/Scope**: One account, schema-on-write and schema-on-read
datasets, docs and tags, one private page, optional Fivetran.
Warehouse connections are out of scope.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-research gate | Notes |
| --- | --- | --- |
| I. Glue catalog and S3 storage | Pass | Loads write Glue Iceberg tables in S3, `us-east-1` proposed |
| II. Raw data and text business columns | Pass | Business columns stored as text |
| III. Row traceability | Pass | File rows carry the four trace columns; Fivetran rows carry `_fivetran_synced` |
| IV. Immutable originals | Pass | Originals are saved unchanged and never removed by cleanup |
| V. Durable source of truth | Pass | Rules and descriptions stay in the private repo |
| VI. Public repo isolation | Pass | Public examples are synthetic; computer use relies on `aws login` |
| VII. Fail closed on unmatched files | Pass | Unmatched files stop, alert, and load nothing |
| VIII. Least privilege and read-only warehouses | Pass | Upload-only roles are per dataset; warehouse connections stay out |

## Project Structure

### Documentation (this feature)

```text
specs/002-dataset-rules-upload/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
└── tasks.md
```

### Source Code (repository root)

```text
src/catalog/
├── load/                 shared read, match, and write
├── cli.py
└── ...                   existing init, check, deploy

images/loader/            AWS loader calls catalog.load
web/                      static page, added in P3

scripts/test_changed.py
tests/
├── groups.yml
├── unit/                 existing setup tests, left as they are
├── contract/             existing setup tests, left as they are
├── integration/          existing setup tests, left as they are
├── rules/
├── load/
├── docs/
├── web/
└── fivetran/

infra/terraform/deploy/   inbox wiring added in P2; page and
                          upload roles added in later parts
```

**Structure Decision**: Keep the existing `src/catalog` package and
the existing setup tests. Add `src/catalog/load/` as the only load
path. New tests live under the later groups. The page is static files
plus a thin API that imports `catalog.load`.

## Build order

1. Test groups and `scripts/test_changed.py`. Save the current setup
   hash as passed without running it.
2. P1 shared load, rules, preview, computer upload
3. P2 inbox loader, Fargate, schema on read, conditions, docs, tags,
   30-day cleanup
4. P3 serverless page
5. P4 optional Fivetran

While implementing, run only the current task’s tests, then
`scripts/test_changed.py` once at the end of each part.

## Complexity Tracking

None. The constitution gates pass.

## Post-design Constitution Check

| Principle | Post-design gate | Notes |
| --- | --- | --- |
| I | Pass | Contracts write Glue tables through PyIceberg |
| II | Pass | Data model stores business columns as text |
| III | Pass | Trace columns are required on every loaded row |
| IV | Pass | Originals are never rewritten or removed |
| V | Pass | Rules and docs stay in the private repo |
| VI | Pass | Public fixtures are synthetic |
| VII | Pass | Contracts stop unmatched files with no partial commit |
| VIII | Pass | Dataset upload permission cannot reach another dataset |
