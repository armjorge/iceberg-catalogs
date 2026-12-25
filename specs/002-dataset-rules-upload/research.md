# Research: Dataset Rules, Uploads, Docs, Page, and Fivetran

## Shared load module

**Decision**: One module, `src/catalog/load/`, reads, matches, and
writes. Computer upload, the AWS loader, and the web page all call it.

**Rationale**: The spec requires one copy of the load logic.

**Alternatives considered**:
- Separate loaders per caller: rejected because they would drift.

## Python and Iceberg

**Decision**: Python 3.12 and PyIceberg with Glue. Tables stay on
Iceberg format v2. Chunks are written as Parquet, then one commit per
file with `add_files`. A small file may use one `append`. Either way,
one file is one commit.

**Rationale**: The user required PyIceberg and one commit per file.
Writing chunks first keeps memory low. One commit keeps a failed load
from leaving partial rows.

**Alternatives considered**:
- One commit per chunk: rejected because a failure could leave a
  partial file in the table.

## Big Excel files

**Decision**: Stream xlsx with openpyxl read-only, xlsb with pyxlsb,
and csv with the standard library. Yield rows in chunks.

**Rationale**: The user required chunked reads. A 300 MB Excel file
must load completely. Lambda starts Fargate when the file is over the
size limit.

**Alternatives considered**:
- pandas full-file load: rejected because a 300 MB file would not fit
  a small loader.

## Web page

**Decision**: Cheapest serverless page: private S3 + CloudFront,
API Gateway HTTP API, Lambda, Cognito, and one Secrets Manager secret
for the GitHub App writer. No always-on server and no NAT gateway.
Large uploads go straight to S3 in parts. The API calls
`src/catalog/load/`.

**Rationale**: The user asked for the cheapest serverless option.
This stack has no idle compute cost.

**Alternatives considered**:
- REST API and an always-on container: rejected as more expensive for
  a mostly idle private page.

## Tests first

**Decision**: Build `tests/groups.yml` and `scripts/test_changed.py`
before load code. Leave the existing setup tests where they are:
`tests/unit`, `tests/contract`, and `tests/integration`. New tests go
under the later groups. Run setup with pytest-xdist only when that
group’s hash changed. Each worker gets its own fake AWS and temporary
folder. Save the current setup hash from `main` as passed without
running it. A group’s paths include the shared code it uses.

**Rationale**: The user asked to keep existing setup tests and to run
them in parallel only when needed. FR-047 requires the seeded setup
hash and shared-code paths.

**Alternatives considered**:
- Move setup tests into a new folder: rejected by the user.
- Always run the full suite: rejected by FR-045.
