---

description: "Task list for Init and Deploy"
---

# Tasks: Init and Deploy

**Input**: Design documents from `/specs/001-init-infrastructure/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. The spec names independent tests, plan.md and quickstart.md require an automated suite that never calls the operator AWS account, and `contracts/iam-roles.md` lists required permission tests. User request: catalog init works and is tested first, then the check workflow, then the deploy workflow.

**Organization**: Tasks are grouped by user story. Live AWS work is isolated in the last phase and must not run without operator yes.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1–US7)
- Include exact file paths in descriptions

## Path Conventions

Single public-repo project from `plan.md`:

- `src/catalog/`
- `infra/terraform/init/` and `infra/terraform/deploy/`
- `images/loader/`
- `templates/live-repo/`
- `tests/`

Placeholders in IAM JSON (`<account-id>`, `<bucket>`, `<ending>`, `<region>`, `<owner>`, `<repo>`, `<owner-id>`, `<repo-id>`) are substituted only at apply time. They are never committed with real values.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure. No AWS account access.

- [X] T001 Create the repository directories in `src/catalog/`, `src/catalog/init/`, `infra/terraform/init/policies/`, `infra/terraform/init/tests/`, `infra/terraform/deploy/policies/`, `infra/terraform/deploy/tests/`, `images/loader/`, `templates/live-repo/rules/`, `templates/live-repo/descriptions/`, `templates/live-repo/.github/workflows/`, `tests/unit/`, `tests/contract/`, and `tests/integration/`
- [X] T002 Create `pyproject.toml` with package `catalog`, Python 3.12, CLI entry `catalog`, `boto3[crt]>=1.41.0`, and a `[dev]` extra with pytest and `moto[server]`
- [X] T003 [P] Add `src/catalog/__init__.py` and `src/catalog/cli.py` with a `catalog init` stub that exits without calling AWS
- [X] T004 [P] Pin Terraform `>=1.15.0` and AWS provider `>=6.23.0` in `infra/terraform/init/versions.tf` and `infra/terraform/deploy/versions.tf`
- [X] T005 [P] Add public CI that runs tests only in `.github/workflows/test.yml`, with no `id-token: write` and no AWS role
- [X] T006 [P] Add `.gitignore` entries for `.venv/`, Terraform local state, and local setting files so they never enter the public repo

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared sign-in, naming, region, and test harness. Must finish before any user story. No live AWS.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T007 Implement `src/catalog/aws.py` so Boto3 uses the selected profile and dummy credentials and a local endpoint in tests, honoring `data-model.md` `OperatorSignIn.profile` and `OperatorSignIn.region`
- [X] T008 Implement session detection in `src/catalog/init/session.py` for `data-model.md` `OperatorSignIn.login_session` and `OperatorSignIn.account_id`, treating a missing or expired session as unusable
- [X] T009 Implement unique-ending and bucket-name derivation in `src/catalog/init/names.py` from `data-model.md` `UniqueEnding.value`, `UniqueEnding.account_id`, `BucketNameChoice.source`, `BucketNameChoice.main_bucket`, `BucketNameChoice.unique_ending`, and `BucketNameChoice.state_bucket`
- [X] T010 Implement local bucket-name storage in `src/catalog/init/settings.py` for `data-model.md` `LocalSetting.bucket_name` and `LocalSetting.path`, writing only after a successful connection
- [X] T011 Add shared pytest fixtures in `tests/conftest.py` that inject Moto and dummy keys such as `AWS_ACCESS_KEY_ID=testing`, start Moto's local server, point both Boto3 and Terraform to it, never read `~/.aws`, and fail any test that tries to reach a real `amazonaws.com` address. The only exception is the public service reference named in `specs/001-init-infrastructure/contracts/iam-roles.md`
- [X] T012 Add unit tests in `tests/unit/test_names.py` that resolve `data-model.md` `BucketNameChoice.source` in flag, local, Parameter Store, then default order, and that the default matches `iceberg-catalogs-<12 hex chars>` without the account number
- [X] T013 Add partial S3 backends in `infra/terraform/init/backend.tf` and `infra/terraform/deploy/backend.tf` using `data-model.md` `InfrastructureRecord.bucket`, `InfrastructureRecord.key`, `InfrastructureRecord.lockfile`, and `InfrastructureRecord.region`
- [X] T014 Add Terraform variables in `infra/terraform/init/variables.tf` and `infra/terraform/deploy/variables.tf` for the inputs listed in `specs/001-init-infrastructure/contracts/terraform-step1.md`
- [X] T015 Implement one Terraform runner in `src/catalog/terraform.py` for init, import, plan, and apply. It passes the backend values and variables from `specs/001-init-infrastructure/contracts/terraform-step1.md`, uses the signed-in profile for init, and accepts a test endpoint. No other module starts Terraform
- [X] T016 Add tests in `tests/unit/test_terraform_runner.py` that a test run gives Terraform only dummy keys and the local endpoint, even when the computer has a current `aws login` session. If the S3 state does not work with Moto, use local state in tests only

**Checkpoint**: Foundation ready — catalog init implementation can start

---

## Phase 3: User Story 1 - Create GitHub sign-in from a computer (Priority: P1) 🎯 MVP

**Goal**: Operator with a current `aws login` session runs `catalog init` once. After a yes, init creates only the state bucket, GitHub OIDC provider, deploy role, check role, and permissions boundary.

**Independent Test**: From a mocked account with none of those objects, run init, accept creation, and confirm only that sign-in set appears. Automated tests must not call the operator AWS account.

### Tests for User Story 1

> Write these tests first and confirm they fail before implementation. Tests use Moto and dummy credentials only.

- [X] T017 [P] [US1] Contract test for CLI flags, results, exit codes, and JSON shape in `tests/contract/test_cli_init.py` against `specs/001-init-infrastructure/contracts/cli-init.md`
- [X] T018 [P] [US1] Contract test that init-scope objects match `specs/001-init-infrastructure/contracts/inventory-step1.md` Init rows in `tests/contract/test_init_inventory.py`
- [X] T019 [P] [US1] Contract test that rendered init policies equal `specs/001-init-infrastructure/contracts/iam-roles.md` exactly in `tests/contract/test_iam_init_policies.py`
- [X] T020 [P] [US1] Unit test in `tests/unit/test_init_session.py` that missing sign-in yields `needs-login`, exit code 2, and no write of `data-model.md` `LocalSetting.bucket_name`
- [X] T021 [P] [US1] Integration test in `tests/integration/test_init_create.py` that an empty mocked account plus yes creates only `data-model.md` `InitInventory.s3_state`, `InitInventory.iam_github_oidc`, `InitInventory.iam_github_deploy`, `InitInventory.iam_github_check`, and `InitInventory.iam_boundary`
- [X] T022 [P] [US1] Integration test in `tests/integration/test_init_decline.py` that declining creation creates nothing and does not save `data-model.md` `LocalSetting.bucket_name`
- [X] T023 [P] [US1] Unit test in `tests/unit/test_iam_reference.py` for the init-role checks listed at the end of `specs/001-init-infrastructure/contracts/iam-roles.md`
- [X] T024 [P] [US1] Integration test in `tests/integration/test_init_oidc_reuse.py` that an account that already has the GitHub sign-in provider keeps it, and that a second and a third init plan show no change and never remove it
- [X] T025 [P] [US1] Integration test in `tests/integration/test_init_resume.py` that an init that failed after creating the state bucket continues on the next run and creates only what is still missing
- [X] T026 [P] [US1] Unit test in `tests/unit/test_custom_bucket_name.py` that a name given with `--bucket-name` appears in the rendered check, deploy, loader, and boundary policies, and that the state bucket keeps its derived name

### Implementation for User Story 1

- [X] T027 [P] [US1] Copy the deploy role trust policy from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/init/policies/deploy-trust.json`
- [X] T028 [P] [US1] Copy the check role trust policy from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/init/policies/check-trust.json`
- [X] T029 [P] [US1] Copy the check role permissions from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/init/policies/check-permissions.json`
- [X] T030 [P] [US1] Copy the deploy role permissions from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/init/policies/deploy-permissions.json`
- [X] T031 [P] [US1] Copy the permissions boundary from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/init/policies/boundary.json`, honoring `data-model.md` `PermissionsBoundary.name`
- [X] T032 [US1] Implement GitHub OIDC provider and deploy/check trust in `infra/terraform/init/main.tf` from `data-model.md` `DeployTrust.provider_url`, `DeployTrust.audience`, `DeployTrust.subject`, `DeployTrust.reused_provider`, `CheckTrust.subjects`, and `CheckTrust.read_only`. If the provider already exists, import it as `specs/001-init-infrastructure/contracts/terraform-step1.md` says; do not switch between a resource and a lookup
- [X] T033 [US1] Attach the copied inline policies and boundary managed policy in `infra/terraform/init/main.tf` so init creates only `data-model.md` `InitInventory` objects
- [X] T034 [US1] Add mocked Terraform tests in `infra/terraform/init/tests/init.tftest.hcl` that apply those exact policies without calling AWS
- [X] T035 [US1] Implement Boto3 state-bucket bootstrap in `src/catalog/init/bootstrap.py` so the private versioned bucket exists before Terraform uses it, then import it into the init state. A bucket left by a failed run is reused. Covers `data-model.md` `InfrastructureRecord.bucket`
- [X] T036 [US1] Implement missing private-repo detection and first-run GitHub id lookup in `src/catalog/init/session.py`, stopping before any create when the private project does not exist
- [X] T037 [US1] Implement init inventory compare in `src/catalog/init/inventory.py` for `data-model.md` `InitInventory` match, missing, and outside-change states
- [X] T038 [US1] Implement `catalog init` create flow in `src/catalog/cli.py` and `src/catalog/init/` so it lists missing sign-in objects, waits for yes, creates only those objects, and never creates the main bucket, queues, loader, image, alerts, or Parameter Store
- [X] T039 [US1] Save `data-model.md` `LocalSetting.bucket_name` only after `data-model.md` `InitRun.result` is `connected`, `created`, or `updated`, using `InitRun.sign_in`, `InitRun.name_choice`, and `InitRun.inventory`, and never write `data-model.md` `SharedSettingsEntry.name` from init
- [X] T040 [US1] Print private `settings.yml` values only on the computer after `created` or `updated`, using `data-model.md` `PrivateSettings.aws_account_id`, `PrivateSettings.region`, and `PrivateSettings.bucket_name`
- [X] T041 [US1] Run the User Story 1 automated tests from `specs/001-init-infrastructure/quickstart.md` with Moto only and confirm init creates only the sign-in set

**Checkpoint**: `catalog init` create path works and is tested without a live AWS account

---

## Phase 4: User Story 2 - Reconnect without creating more objects (Priority: P1)

**Goal**: Later `catalog init` runs only connect and compare. A freshly formatted computer can reconnect with sign-in and init.

**Independent Test**: With matching sign-in objects in the mocked account, run init and confirm it connects, compares, and creates nothing. A later mocked run with no local setting still reconnects.

### Tests for User Story 2

- [X] T042 [P] [US2] Integration test in `tests/integration/test_init_connected.py` that matching sign-in objects yield `connected` and zero changes
- [X] T043 [P] [US2] Integration test in `tests/integration/test_init_reconnect.py` that a run with no `data-model.md` `LocalSetting.bucket_name` still resolves the name from Parameter Store or the hashed default
- [X] T044 [P] [US2] Integration test in `tests/integration/test_init_differs.py` that an init object changed outside init reports `differs` and changes nothing
- [X] T045 [P] [US2] Integration test in `tests/integration/test_init_release_change.py` that a new release permission change shows each added or removed permission and applies it only after yes, never from `--yes` alone

### Implementation for User Story 2

- [X] T046 [US2] Read owner, repo, and ids from the existing deploy-role trust on later runs in `src/catalog/init/session.py` so a formatted computer needs no extra typed ids
- [X] T047 [US2] Implement later-run connect-and-compare in `src/catalog/cli.py` so init creates nothing when `data-model.md` `InitInventory` already matches
- [X] T048 [US2] Implement release-driven sign-in updates in `src/catalog/init/inventory.py` that show the change and apply only after a yes, covering `data-model.md` `InitRun.result` values `changes` and `updated`
- [X] T049 [US2] Keep init from saving a colliding bucket name when `HeadBucket` with expected owner returns 403, using `data-model.md` `BucketNameChoice.main_bucket` rules
- [X] T050 [US2] Run the User Story 2 automated tests from `specs/001-init-infrastructure/quickstart.md` and confirm later init only connects

**Checkpoint**: Catalog init create and reconnect both work in the automated suite

---

## Phase 5: User Story 3 - Check reports connected, missing, or different (Priority: P1)

**Goal**: A person or an agent starts the private check workflow. Check compares the live account with the step 1 inventory and returns a readable summary plus `check-report.json`. It changes nothing.

**Independent Test**: Feed fixture inventories into the check reporter and confirm `check-report.json` matches `specs/001-init-infrastructure/contracts/workflows.md`. A connected report changes nothing.

### Tests for User Story 3

- [ ] T051 [P] [US3] Contract test for `check-report.json` fields and priority in `tests/contract/test_check_report.py` against `specs/001-init-infrastructure/contracts/workflows.md` and `data-model.md` `CheckReport.result`, `CheckReport.connected`, `CheckReport.missing`, `CheckReport.changes`, `CheckReport.differs`, `CheckReport.blockers`, and `CheckReport.changed`
- [ ] T052 [P] [US3] Contract test that check classifies every `data-model.md` `Step1Object.id` from `specs/001-init-infrastructure/contracts/inventory-step1.md` in `tests/contract/test_inventory_check.py`
- [ ] T053 [P] [US3] Unit test in `tests/unit/test_check_classify.py` that fixture plans produce `connected`, `missing`, `changes`, or `differs` using `data-model.md` `Step1Object.status` and `Step1Object.detail`
- [ ] T054 [P] [US3] Unit test in `tests/unit/test_check_readonly.py` that a check run never writes AWS and sets `data-model.md` `CheckReport.changed` to false
- [ ] T055 [P] [US3] Contract test in `tests/contract/test_check_workflow.py` that `templates/live-repo/.github/workflows/check.yml` matches the check workflow table in `specs/001-init-infrastructure/contracts/workflows.md`

### Implementation for User Story 3

- [ ] T056 [US3] Implement check classification in `src/catalog/check/classify.py` from `terraform plan -lock=false` JSON, including `data-model.md` `Step1Inventory.objects`, `Step1Inventory.missing`, `Step1Inventory.changes`, `Step1Inventory.differs`, and `Step1Inventory.later_step_ignored`
- [ ] T057 [US3] Implement the readable summary and `check-report.json` writer in `src/catalog/check/report.py` using every `data-model.md` `CheckReport` field and the full JSON schema in `specs/001-init-infrastructure/contracts/workflows.md`
- [ ] T058 [US3] Add `catalog check` in `src/catalog/cli.py` and `src/catalog/check/` so it can run both Terraform states with the check role and never applies
- [ ] T059 [US3] Add the private repo owner, name, and ids from the GitHub run context as Terraform variables, the public-release checkout, OIDC assume of `iceberg-catalogs-check`, plan, summary, pull-request comment, and artifact upload in `templates/live-repo/.github/workflows/check.yml`
- [ ] T060 [US3] Add placeholder-only private settings in `templates/live-repo/settings.yml` for `data-model.md` `PrivateSettings.bucket_name`, `PrivateSettings.alert_email`, `PrivateSettings.monthly_limit_usd`, `PrivateSettings.release`, `PrivateSettings.architecture`, `PrivateSettings.aws_account_id`, and `PrivateSettings.region`
- [ ] T061 [US3] Add empty `templates/live-repo/rules/` and `templates/live-repo/descriptions/` so `data-model.md` `PrivateRepoTemplate.settings`, `PrivateRepoTemplate.rules/`, `PrivateRepoTemplate.descriptions/`, and `PrivateRepoTemplate.check_workflow` exist
- [ ] T062 [US3] Run the User Story 3 automated tests from `specs/001-init-infrastructure/quickstart.md` with fixture inventories only

**Checkpoint**: Check reporting works in tests. Live GitHub/AWS check waits for the last phase and operator yes

---

## Phase 6: User Story 5 - Stop when something differs or a bucket would be lost (Priority: P2)

**Goal**: Check shows outside changes. A plan that would delete or replace a storage bucket always stops. Deploy stop on those reports is completed with User Story 4.

**Independent Test**: Change one object in a fixture inventory and confirm the report shows `differs`. Feed a plan that would delete or replace a bucket and confirm the report lists `bucket_would_be_deleted`.

### Tests for User Story 5

- [ ] T063 [P] [US5] Unit test in `tests/unit/test_check_differs.py` that outside changes populate `data-model.md` `CheckReport.differs` with `data-model.md` `Step1Object.detail` and leave `data-model.md` `CheckReport.changed` false
- [ ] T064 [P] [US5] Unit test in `tests/unit/test_bucket_stop.py` that a delete or replace of `s3_main` or `s3_state` adds `data-model.md` `Step1Inventory.blockers` and `CheckReport.blockers`
- [ ] T065 [P] [US5] Unit test in `tests/unit/test_mixed_inventory.py` that a mix of missing and differing objects reports differences and does not treat the run as create-ready

### Implementation for User Story 5

- [ ] T066 [US5] Record outside changes from `resource_drift` in `src/catalog/check/classify.py` as `data-model.md` `Step1Inventory.differs`, separate from release or setting `Step1Inventory.changes`
- [ ] T067 [US5] Detect bucket delete or replace in `src/catalog/check/classify.py` and set `data-model.md` `CheckReport.result` to `blocked` with reason `bucket_would_be_deleted`
- [ ] T068 [US5] Keep Terraform `prevent_destroy` on the state bucket in `infra/terraform/init/main.tf`. The main bucket gets it in User Story 4
- [ ] T069 [US5] Run the User Story 5 check-side tests from `specs/001-init-infrastructure/quickstart.md`. Deploy stop on these reports is verified in User Story 4

**Checkpoint**: Check reports outside changes and bucket-loss plans. Deploy stop is finished with the deploy workflow

---

## Phase 7: User Story 6 - Report blockers before anything is created (Priority: P2)

**Goal**: Check reports a missing default network or a storage name that belongs to someone else before any object is created.

**Independent Test**: Stub a missing default VPC, then a foreign bucket name, and confirm each report is `blocked` with the matching reason and that nothing is created.

### Tests for User Story 6

- [ ] T070 [P] [US6] Unit test in `tests/unit/test_blockers.py` that no default network yields `data-model.md` `CheckReport.blockers` reason `no_default_network`
- [ ] T071 [P] [US6] Unit test in `tests/unit/test_foreign_bucket.py` that `HeadBucket` 403 yields reason `bucket_owned_by_other_account` for `data-model.md` `BucketNameChoice.main_bucket`

### Implementation for User Story 6

- [ ] T072 [US6] Implement default-network and foreign-bucket probes in `src/catalog/check/blockers.py` and include them in the check report before any create decision
- [ ] T073 [US6] Make init refuse to save a colliding name in `src/catalog/init/names.py` when check would report `bucket_owned_by_other_account`
- [ ] T074 [US6] Run the User Story 6 automated tests from `specs/001-init-infrastructure/quickstart.md`

**Checkpoint**: Check reports both create-time blockers without touching a live account

---

## Phase 8: User Story 7 - Keep deploy access private and keyless (Priority: P3)

**Goal**: Public workflows cannot sign in to AWS. After init, private `main` can deploy, pull requests and `main` can run the read-only check, and neither repo stores a long-lived AWS key.

**Independent Test**: Inspect public workflows, the private template, and the copied trust policies. Confirm public workflows have no AWS sign-in, private workflows use OIDC, and no saved AWS key exists.

### Tests for User Story 7

- [ ] T075 [P] [US7] Contract test in `tests/contract/test_public_isolation.py` that `.github/workflows/test.yml` has no `id-token: write` and no AWS role
- [ ] T076 [P] [US7] Contract test in `tests/contract/test_private_trust.py` that `infra/terraform/init/policies/deploy-trust.json` and `infra/terraform/init/policies/check-trust.json` still equal `specs/001-init-infrastructure/contracts/iam-roles.md` and use `data-model.md` `DeployTrust.subject` and `CheckTrust.subjects`
- [ ] T077 [P] [US7] Contract test in `tests/contract/test_no_aws_keys.py` that no workflow template and no public file contains access keys. It scans every file in `templates/live-repo/`, so it also covers the deploy workflow later

### Implementation for User Story 7

- [ ] T078 [US7] Keep public CI tests-only in `.github/workflows/test.yml` and confirm it cannot assume any AWS role
- [ ] T079 [US7] Give the private check template only short-lived OIDC in `templates/live-repo/.github/workflows/check.yml`. The deploy template gets the same rule in User Story 4
- [ ] T080 [US7] Run the User Story 7 automated inspection tests

**Checkpoint**: Isolation and trust are verified from files and policies. Live trust inspection waits for the last phase and operator yes

---

## Phase 9: User Story 4 - Merge deploys only the listed change (Priority: P2)

**Goal**: After merge to private `main`, deploy builds the container image in GitHub Actions, creates or updates only the listed objects, writes Parameter Store last, and runs check again. A computer does not build the image.

**Independent Test**: In the automated suite, a mocked missing object is applied only after a non-`differs` check, Parameter Store stays absent if an earlier object fails, and the deploy workflow template builds the image. Live merge waits for the last phase and operator yes.

### Tests for User Story 4

- [ ] T081 [P] [US4] Contract test that rendered deploy policies equal `specs/001-init-infrastructure/contracts/iam-roles.md` exactly in `tests/contract/test_iam_deploy_policies.py`
- [ ] T082 [P] [US4] Contract test in `tests/contract/test_deploy_workflow.py` that `templates/live-repo/.github/workflows/deploy.yml` matches the deploy workflow, image build, and Parameter Store last rules in `specs/001-init-infrastructure/contracts/workflows.md`
- [ ] T083 [P] [US4] Unit test in `tests/unit/test_deploy_gate.py` that deploy does not apply when the check result is `differs` or `blocked`
- [ ] T084 [P] [US4] Unit test in `tests/unit/test_merge_gate.py` that deploy stops before it signs in to AWS when the commit on `main` did not come from a merged pull request
- [ ] T085 [P] [US4] Integration test in `tests/integration/test_ssm_last.py` that a failed deploy leaves `data-model.md` `SharedSettingsEntry.value` absent
- [ ] T086 [P] [US4] Unit test in `tests/unit/test_loader_image.py` for `data-model.md` `LoaderImage.repository`, `LoaderImage.architecture`, `LoaderImage.tag`, and `LoaderImage.uri`
- [ ] T087 [P] [US4] Unit test in `tests/unit/test_iam_reference.py` that the boundary allows every loader and task-execution permission and that policy size limits in `specs/001-init-infrastructure/contracts/iam-roles.md` hold
- [ ] T088 [P] [US4] Terraform tests in `infra/terraform/deploy/tests/settings.tftest.hcl` for every deploy row of `specs/001-init-infrastructure/contracts/inventory-step1.md`: both access blocks and versioning on the main bucket, cleanup on `inbox/` and `warehouse/` only and never on `originals/`, no inbound rules, 30-day logs, 10 images kept, and one processor type for Lambda and Fargate
- [ ] T089 [P] [US4] Contract test in `tests/contract/test_inventory_addresses.py` that every id in `specs/001-init-infrastructure/contracts/inventory-step1.md` maps to an object that exists in `infra/terraform/init/` or `infra/terraform/deploy/`, except `glue_catalog`, so check can never skip one silently
- [ ] T090 [P] [US4] Unit test in `tests/unit/test_loader_handler.py` that the first loader fails on every message and never reports success

### Implementation for User Story 4

- [ ] T091 [P] [US4] Copy the loader role trust policy from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/deploy/policies/loader-trust.json`
- [ ] T092 [P] [US4] Copy the task execution role trust policy from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/deploy/policies/task-exec-trust.json`
- [ ] T093 [P] [US4] Copy the loader role permissions from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/deploy/policies/loader-permissions.json`
- [ ] T094 [P] [US4] Copy the task execution role permissions from `specs/001-init-infrastructure/contracts/iam-roles.md` exactly into `infra/terraform/deploy/policies/task-exec-permissions.json`
- [ ] T095 [US4] Implement the main bucket in `infra/terraform/deploy/storage.tf`: private, versioned, SSE-S3, `prevent_destroy`, and cleanup rules on `inbox/` and `warehouse/` only
- [ ] T096 [US4] Implement the loader and task execution roles in `infra/terraform/deploy/access.tf` with the copied policies and `data-model.md` `PermissionsBoundary.attached_to`
- [ ] T097 [US4] Implement the two queues, ECR repository, security group, ECS cluster, Fargate task definition, and Lambda function in `infra/terraform/deploy/loading.tf`. Do not connect the inbox to the queue or the queue to the loader; that belongs to the upload feature
- [ ] T098 [US4] Implement the log groups, alarm, SNS topic, and budget in `infra/terraform/deploy/alerts.tf`
- [ ] T099 [US4] Implement the Parameter Store entry in `infra/terraform/deploy/settings.tf` for `data-model.md` `SharedSettingsEntry.name`, `SharedSettingsEntry.value`, and `SharedSettingsEntry.type`, depending on every other deploy object so it is written last
- [ ] T100 [US4] Keep Glue dataset databases and tables out of `infra/terraform/deploy/` and confirm only that Glue is reachable
- [ ] T101 [US4] Add mocked Terraform tests in `infra/terraform/deploy/tests/deploy.tftest.hcl` that the copied loader and task-execution policies are attached with the boundary
- [ ] T102 [US4] Add the loader image files in `images/loader/Dockerfile` and `images/loader/handler.py` as the GitHub Actions build input. The handler has no load logic yet, so it must fail on every message, never report success; do not build or push from a computer
- [ ] T103 [US4] Implement the merged-pull-request check, deploy gating, exact-plan apply, Parameter Store last, and a follow-up check in `src/catalog/deploy/`
- [ ] T104 [US4] Add `templates/live-repo/.github/workflows/deploy.yml` so it confirms the commit came from a merged pull request, checks first, assumes `iceberg-catalogs-deploy`, creates ECR if missing, builds `linux/amd64` or `linux/arm64` from `data-model.md` `PrivateSettings.architecture`, pushes, plans, applies, writes Parameter Store last, and checks again, with one concurrent run
- [ ] T105 [US4] Complete `data-model.md` `PrivateRepoTemplate.deploy_workflow` in `templates/live-repo/`
- [ ] T106 [US4] Wire User Story 5 deploy stop in `src/catalog/deploy/` so a `differs` or `blocked` check, or a bucket delete/replace plan, applies nothing
- [ ] T107 [US4] Run the User Story 4 automated tests and the quickstart deploy-gate and Parameter Store-last scenarios with Moto and fixtures only

**Checkpoint**: Deploy workflow code and tests exist. No live merge or AWS deploy has run

---

## Phase 10: Polish & Cross-Cutting Concerns

**Purpose**: Finish the automated suite and template review. Still no live AWS.

- [ ] T108 Run the full automated quickstart suite in `specs/001-init-infrastructure/quickstart.md`: `pytest`, `terraform fmt -check -recursive infra/terraform`, and `terraform validate` / `terraform test` for init and deploy, with no AWS login
- [ ] T109 [P] Confirm `specs/001-init-infrastructure/contracts/iam-roles.md` policies in `infra/terraform/init/policies/` and `infra/terraform/deploy/policies/` still match the contract byte-for-byte aside from run-time placeholders
- [ ] T110 [P] Confirm later-step objects listed in `specs/001-init-infrastructure/contracts/inventory-step1.md` are ignored by check and not created by deploy
- [ ] T111 [P] Confirm a pending alert email is reported in `data-model.md` `CheckReport` pending notes and is not treated as missing or different
- [ ] T112 Confirm `templates/live-repo/settings.yml`, `infra/terraform/`, `src/catalog/`, and `.github/workflows/test.yml` contain no account numbers, emails, or private repo ids

**Checkpoint**: Automated work is complete. The next phase touches the real AWS account and must not start without operator yes

---

## Phase 11: Live AWS account (needs operator yes)

**Purpose**: Every step that signs in to AWS, creates or changes objects in the operator account, starts a private workflow that assumes an AWS role, or inspects live trust. **Do not run any task in this phase until the operator explicitly says yes.**

**⚠️ NEEDS YOUR YES**: These tasks touch the real AWS account. Skip the whole phase unless the operator approves.

- [ ] T113 Needs operator yes. Merge the reviewed code to public `main` and create the release tag `v0.1.0`. Init and both private workflows must use that same release
- [ ] T114 Needs operator yes. Run `aws login` as described in `specs/001-init-infrastructure/quickstart.md` so `src/catalog/init/session.py` can use a real session
- [ ] T115 Needs operator yes. From the `v0.1.0` files, run `catalog init` from `src/catalog/cli.py` against the real account and confirm only the sign-in objects are created after a yes
- [ ] T116 Needs operator yes. Run `catalog init` again from `src/catalog/cli.py` and confirm `connected` with no changes
- [ ] T117 Needs operator yes. Create `main` in the private repo with only a `README.md`. Never push `templates/live-repo/` straight to `main`, because a push to `main` starts deploy
- [ ] T118 Needs operator yes. Copy `templates/live-repo/` to a new branch in the private repo, fill `settings.yml` with the values init printed, the alert email, the monthly limit, and release `v0.1.0`, and open a pull request
- [ ] T119 Needs operator yes. Read `check-report.json` from the check that the pull request started, with no local AWS access. Confirm the sign-in objects are `connected`, every deploy object is `missing`, and there are no blockers. Then stop and show the report to the operator
- [ ] T120 Needs a second operator yes, given after the report. Merge that pull request so `.github/workflows/deploy.yml` deploys, writes Parameter Store last, and checks again
- [ ] T121 Needs operator yes. Start `.github/workflows/check.yml` on demand from `main`, which is possible only after the merge, and confirm `connected`
- [ ] T122 Needs operator yes. On a clean local config directory, run `aws login` and `catalog init` from `src/catalog/cli.py` and confirm reconnect
- [ ] T123 Needs operator yes. Inspect live deploy and check trust in the operator account and confirm the public repo still has no AWS sign-in path

**Checkpoint**: Live account work happens only after explicit operator yes

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies
- **Foundational (Phase 2)**: Depends on Setup; blocks all user stories
- **User Story 1 (Phase 3)**: Catalog init create; depends on Foundational
- **User Story 2 (Phase 4)**: Catalog init reconnect; depends on User Story 1
- **User Story 3 (Phase 5)**: Check workflow; depends on User Story 1 and 2 so the check role and state exist in code
- **User Story 5 (Phase 6)**: Check reports differs and bucket loss; depends on User Story 3
- **User Story 6 (Phase 7)**: Check blockers; depends on User Story 3
- **User Story 7 (Phase 8)**: Isolation and trust inspection of files; depends on User Stories 1–3
- **User Story 4 (Phase 9)**: Deploy workflow; depends on User Stories 3, 5, 6, and 7
- **Polish (Phase 10)**: Depends on User Stories 1–7 automated work
- **Live AWS (Phase 11)**: Depends on Polish; **must not run without operator yes**

### User Story Dependencies

- **US1**: After Foundational. No dependency on other stories
- **US2**: After US1. Reconnect uses the objects US1 creates
- **US3**: After US1 and US2. Check assumes the role US1 creates
- **US5**: After US3 for check reporting. Deploy stop is completed in US4
- **US6**: After US3
- **US7**: After US1–US3 templates and trust files exist
- **US4**: After check, blockers, differs, and isolation. Merge is the yes

### Within Each User Story

- Tests are written and fail before implementation
- Policy JSON is copied exactly from `specs/001-init-infrastructure/contracts/iam-roles.md` before Terraform attaches it
- Catalog init is complete and tested before check work starts
- Check work is complete before deploy work starts
- Live AWS tasks stay in Phase 11

### Parallel Opportunities

- T003–T006 in Setup
- T027–T031 init policy copies
- T017–T026 US1 tests
- T042–T045 US2 tests
- T051–T055 US3 tests
- T063–T065 US5 tests
- T070–T071 US6 tests
- T075–T077 US7 tests
- T081–T090 US4 tests
- T091–T094 deploy policy copies
- T109–T111 polish inspections

User stories after Foundational are ordered, not parallel: init, then check, then deploy.

---

## Parallel Example: User Story 1

```bash
# Copy init IAM policies from the contract, one file each:
Task: "Copy the deploy role trust policy from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/init/policies/deploy-trust.json"
Task: "Copy the check role trust policy from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/init/policies/check-trust.json"
Task: "Copy the check role permissions from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/init/policies/check-permissions.json"
Task: "Copy the deploy role permissions from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/init/policies/deploy-permissions.json"
Task: "Copy the permissions boundary from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/init/policies/boundary.json"

# Launch User Story 1 tests together:
Task: "Contract test for CLI flags, results, exit codes, and JSON shape in tests/contract/test_cli_init.py"
Task: "Integration test in tests/integration/test_init_create.py that an empty mocked account plus yes creates only the sign-in set"
```

## Parallel Example: User Story 3

```bash
Task: "Contract test for check-report.json fields and priority in tests/contract/test_check_report.py"
Task: "Contract test that check classifies every step 1 id in tests/contract/test_inventory_check.py"
Task: "Unit test in tests/unit/test_check_classify.py"
Task: "Contract test in tests/contract/test_check_workflow.py"
```

## Parallel Example: User Story 4

```bash
Task: "Copy the loader role permissions from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/deploy/policies/loader-permissions.json"
Task: "Copy the task execution role permissions from specs/001-init-infrastructure/contracts/iam-roles.md exactly into infra/terraform/deploy/policies/task-exec-permissions.json"
Task: "Contract test in tests/contract/test_deploy_workflow.py"
Task: "Integration test in tests/integration/test_ssm_last.py"
```

---

## Implementation Strategy

### MVP First (User Story 1, then User Story 2)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational
3. Complete Phase 3: User Story 1 and confirm catalog init create works in tests
4. Complete Phase 4: User Story 2 and confirm later init only connects
5. **STOP and VALIDATE**: Catalog init works and is tested without a live AWS account
6. Do not run Phase 11 unless the operator says yes

### Incremental Delivery

1. Setup + Foundational
2. US1 + US2 → catalog init tested
3. US3 + US5 + US6 + US7 → check workflow and isolation tested
4. US4 → deploy workflow tested, including deploy stop
5. Polish the automated suite
6. Phase 11 live AWS only after operator yes

### Parallel Team Strategy

Keep one implementer on catalog init until US1 and US2 pass. Check work starts after that. Deploy work starts after check. No one runs Phase 11 without operator yes.

---

## Notes

- [P] tasks use different files and have no incomplete dependencies
- [Story] labels map to spec.md user stories
- Copy IAM JSON exactly; do not rewrite actions, resources, or conditions
- Automated tests never call the operator AWS account
- Phase 11 is the only phase that may touch the real AWS account, and only after operator yes
- Verify tests fail before implementing
- Do not commit unless asked
