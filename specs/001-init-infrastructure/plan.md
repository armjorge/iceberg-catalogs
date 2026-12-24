# Implementation Plan: Init and Deploy

**Branch**: `001-init-infrastructure` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

## Summary

`catalog init` runs once from a computer with `aws login` and creates
only what GitHub needs to sign in: the Terraform state bucket, the
GitHub OIDC provider, the deploy role, the check role, and the
permissions boundary. Later init runs only connect and compare.

GitHub Actions in the private repo deploys everything else. The check
workflow compares AWS with the step 1 inventory and writes a readable
summary plus `check-report.json`. The deploy workflow builds the
container image, creates or updates objects after merge, writes
Parameter Store last, and runs the check again.

The stack is the proposed section 3 stack. The section 3 object table
wins over `docs/diagrams/aws-objects.png` wherever they differ. Bucket
names use a short hashed ending, never the account number. Automated
tests never call the operator AWS account.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: `boto3[crt]>=1.41.0`, Terraform `>=1.15.0`,
Terraform AWS provider `>=6.23.0`, AWS CLI `>=2.32.0` for live
`aws login` runs. PyIceberg belongs to later loader work.

**Storage**: S3 main bucket, S3 Terraform state bucket, Parameter Store
for the saved bucket name. Glue remains the catalog; this feature does
not create dataset databases or tables.

**Testing**: pytest with Moto and dummy credentials; `terraform validate`
and `terraform test` with mocked providers. Automated tests do not
touch the operator AWS account.

**Target Platform**: Operator workstation for one-time `catalog init`;
GitHub Actions in the private repo for check and deploy; AWS
`us-east-1` (proposed) for the step 1 objects.

**Project Type**: CLI plus infrastructure-as-code in a public repo,
with a proposed private-repo template that holds both workflows.

**Performance Goals**: First init finishes in one sitting. A check
report can be started and read from GitHub with no AWS access.

**Constraints**:
- Current `aws login` session only for init; no saved AWS keys
- Init creates only the sign-in objects
- GitHub Actions deploys everything else
- Image built in GitHub Actions; a computer does not need Docker
- State bucket exists before Terraform uses it
- Parameter Store written last by deploy
- Unique bucket ending is a short code from the account number, never
  the number itself
- Tests run without the operator AWS account
- Public repo workflows cannot sign in to AWS
- Region `us-east-1` remains proposed

**Scale/Scope**: One AWS account, one catalog, one `catalog init`
command, two private workflows, the step 1 inventory in the section 3
table.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-research gate | Notes |
| --- | --- | --- |
| I. Glue catalog and S3 storage | Pass | S3 and Glue stay in proposed `us-east-1` |
| II. Raw data and text business columns | Pass | This feature creates no dataset tables |
| III. Row traceability | Pass | No rows are loaded here |
| IV. Immutable originals | Pass | Loader may not delete `originals/`; cost cleanup never applies there |
| V. Durable source of truth | Pass | State lives in S3; deploy writes Parameter Store last |
| VI. Public repo isolation | Pass | Init uses `aws login`; public workflows have no AWS access; bucket names omit the account number |
| VII. Fail closed on unmatched files | Pass | File matching is out of scope |
| VIII. Least privilege and read-only warehouses | Pass | Check is read-only; deploy, loader, and boundary are scoped; warehouse roles are later-step |

No gate failed. Complexity Tracking records the bootstrap exceptions
required by Terraform and GitHub sign-in.

## Project Structure

### Documentation (this feature)

```text
specs/001-init-infrastructure/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cli-init.md
│   ├── terraform-step1.md
│   ├── inventory-step1.md
│   ├── iam-roles.md
│   └── workflows.md
└── tasks.md
```

### Source Code (repository root)

```text
src/catalog/
├── __init__.py
├── cli.py
├── init/
│   ├── session.py
│   ├── names.py
│   ├── bootstrap.py
│   └── settings.py
└── aws.py

infra/terraform/
├── init/                 state bucket, sign-in provider, two roles, boundary
│   ├── main.tf
│   ├── policies/         one file per policy in contracts/iam-roles.md
│   └── tests/
└── deploy/               everything else
    ├── storage.tf
    ├── access.tf
    ├── loading.tf
    ├── alerts.tf
    ├── settings.tf
    ├── policies/
    └── tests/

images/loader/
├── Dockerfile
└── handler.py

templates/live-repo/
├── settings.yml
├── rules/
├── descriptions/
└── .github/workflows/
    ├── check.yml
    └── deploy.yml

tests/
├── unit/
├── contract/
└── integration/
```

**Structure Decision**: Single public-repo project. The `catalog` CLI
lives in `src/catalog/`. Terraform lives in `infra/terraform/`. The
loader image lives in `images/loader/` and is built by the private
deploy workflow. The proposed private-repo template lives in
`templates/live-repo/` and includes both workflows. Tests stay under
`tests/` and in each Terraform folder.

## Init sequence

1. Require a current `aws login` session. If none, stop.
2. Resolve the main bucket name: flag, local setting, Parameter Store,
   default with hashed unique ending.
3. List missing sign-in objects: state bucket, OIDC provider, deploy
   role, check role, permissions boundary.
4. If anything was changed outside init, show it and change nothing.
5. If objects are missing, list them and wait for yes.
6. If the state bucket is missing, create it with Boto3, then
   `terraform init` and import the bucket.
7. Terraform-apply only the remaining missing sign-in objects.
8. Save the bucket name locally after a successful connection.
9. Print the values that the private repo's `settings.yml` needs.
10. Later runs only connect and compare. If a new release changes the
    sign-in objects, init shows the change and applies it after a yes.

Init does not create the main bucket, build an image, or write
Parameter Store.

## Check and deploy sequence

1. Check starts on each pull request and on demand.
2. Check assumes the read-only check role, compares the step 1
   inventory, and uploads `check-report.json`.
3. If the account has no default network, or a bucket name belongs to
   someone else, check reports `blocked` before anything is created.
4. The pull request shows the full change list. Merge is the yes.
5. Deploy assumes the deploy role. If check reported `differs` or
   `blocked`, deploy stops.
6. If a plan would delete or replace a bucket, deploy stops. A change
   that comes from the release or a setting is listed as `changes` and is
   applied after merge.
7. Deploy builds the image for the architecture in settings, creates or
   updates objects, writes Parameter Store last, and runs check again.

## AWS login: official docs check

Live init uses `aws login`. Official docs confirm the session can be
used as follows.

**AWS CLI.** Version 2.32.0+ `aws login` writes `login_session` to the
profile and caches credentials in `~/.aws/login/cache`.
[CLI login guide](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html)

**Python.** Boto3 1.41.0+ with CRT reads that login session from the
selected profile. Install with `pip install boto3[crt]`.
[Boto3 credentials](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)
[SDK login provider](https://docs.aws.amazon.com/sdkref/latest/guide/feature-login-credentials.html)

**Terraform.** AWS Provider 6.23.0+ accepts `aws login` credentials.
Terraform 1.15.0+ S3 backend also accepts them. Use the default profile
or `AWS_PROFILE`.
[AWS provider security best practices](https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html)
[Terraform 1.15 notes](https://www.hashicorp.com/en/blog/new-in-terraform-115-dynamic-sources-variable-deprecation-and-more)

GitHub check and deploy use OIDC, not `aws login`.

## Required solutions

### State bucket before Terraform

HashiCorp S3 backend docs assume the bucket already exists.
[S3 backend](https://developer.hashicorp.com/terraform/language/backend/s3)

Init creates `iceberg-catalogs-state-<ending>` with Boto3, then
Terraform initializes against it and imports the bucket.

### Image before Lambda, built in GitHub Actions

Lambda container docs require the image in ECR before the function is
created.
[Lambda container images](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html)

The deploy workflow builds the image for the architecture set on Lambda
and Fargate, pushes it to ECR, then creates or updates those objects. A
computer does not build the image.

### Terraform and Python `aws login` support

Confirmed in official docs and applied to init as described above.

### Parameter Store last

Deploy writes `/iceberg-catalogs/bucket-name` only after every other
step 1 object succeeds. Init saves the local setting after a successful
init connection and does not write Parameter Store.

### Tests without the operator AWS account

pytest + Moto + dummy credentials. Terraform mocked tests. Public CI
has no AWS sign-in. Live account checks stay optional and outside the
default suite.

### Bucket names without the account number

The unique ending is the first 12 lowercase hex characters of SHA-256
over the account ID. Example shape: `iceberg-catalogs-a1b2c3d4e5f6`.

## Diagram versus table

The plan follows the section 3 table. Differences resolved in favor of
the table:

- Step 1 includes the security group, ECS cluster, GitHub identity
  provider, check role, and permissions boundary even though the
  diagram does not label them as separate objects.
- EventBridge, warehouse access, Fivetran, and the web page appear on
  the diagram and stay out of this feature.
- Glue dataset databases and tables are later-step work. This feature
  only confirms Glue is reachable.

## Constitution Check (post-design)

| Principle | Post-design gate | Notes |
| --- | --- | --- |
| I | Pass | Buckets and Glue checks stay in proposed `us-east-1` |
| II | Pass | No curated modeling and no dataset tables |
| III | Pass | No load path in this feature |
| IV | Pass | Loader deny on `originals/` delete; lifecycle never expires originals |
| V | Pass | State bucket bootstrap plus deploy's last Parameter Store write keep reconnect off local-only state |
| VI | Pass | `aws login` for init; OIDC for GitHub; tests use fake credentials; public CI has no AWS; names omit the account number |
| VII | Pass | Image build does not load files |
| VIII | Pass | Deploy, loader, and boundary are limited to this app's object names; init and deploy have separate state files |

Post-design gates pass. Proposed items still cited as proposed:
Region `us-east-1`, Terraform comparison and creation, private-repo
template, cost settings.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
| --- | --- | --- |
| Boto3 creates the state bucket before Terraform | S3 backend requires an existing bucket | Terraform cannot initialize against a bucket it has not created yet |
| Init creates only sign-in objects; GitHub deploys the rest | Section 4.1 now splits those jobs | Letting init create the full inventory contradicts the new blueprint |
| Image build in GitHub Actions before Lambda create | Lambda needs an ECR image, and a computer must not need Docker | A computer-built placeholder contradicts the new section 4.1 |
| ECS task execution role beside the loader role | Fargate must pull the ECR image | The table names one loader role; the execution role is required for that Fargate object to start |
