# Quickstart: Init and Deploy

Validate init, check, and deploy without using a live AWS account for
automated tests. Optional operator checks against a real account are
listed last and are not part of the default suite.

See [cli-init.md](./contracts/cli-init.md),
[workflows.md](./contracts/workflows.md),
[iam-roles.md](./contracts/iam-roles.md),
[inventory-step1.md](./contracts/inventory-step1.md), and
[data-model.md](./data-model.md).

## Prerequisites

- Python 3.12
- Terraform 1.15.0 or later. Use 1.17.3, the version in every workflow,
  for the commands below: `terraform validate` fails in 1.15.0 because the
  state bucket name is only given at run time
- No AWS login required for the automated suite
- No Docker required on the computer for these tests
- Only for the optional live check: AWS CLI 2.32.0 or later, and the
  GitHub CLI signed in

## Install for local development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

The package depends on `boto3[crt]>=1.41.0` so a later live init can
use an `aws login` session. Automated tests still inject fake
credentials.

## Automated validation, no AWS account

From the repo root:

```bash
pytest
terraform fmt -check -recursive infra/terraform
for part in init deploy; do
  terraform -chdir=infra/terraform/$part init -backend=false
  terraform -chdir=infra/terraform/$part validate
  terraform -chdir=infra/terraform/$part test
done
```

Expected:

- pytest uses Moto's local server and dummy keys such as
  `AWS_ACCESS_KEY_ID=testing`, for Boto3 and for Terraform
- no test reads `~/.aws/login/cache` or a real profile
- Terraform tests mock the AWS provider and do not call AWS
- public CI can run the same commands with no AWS role
- no test builds or pushes an image to a real ECR repository

### Scenario: missing sign-in

Run the unit test that stubs `sts.get_caller_identity` as missing
credentials.

Expected: result `needs-login`, exit code 2, no local setting write.

### Scenario: init creates only sign-in objects

Start with an empty mocked account. Accept creation.

Expected: only the state bucket, OIDC provider, deploy role, check
role, and permissions boundary are created. The main bucket, queues,
Lambda, and Parameter Store stay absent.

### Scenario: later init only connects

Seed the mocked account with matching sign-in objects.

Expected: result `connected`, nothing created.

### Scenario: decline creation

Same missing sign-in objects, answer no.

Expected: result `declined`, no objects created, no local name saved.

### Scenario: unique ending is not the account number

Resolve the default bucket name from a stubbed account id.

Expected: the name matches `iceberg-catalogs-<12 hex chars>` and does
not contain the account number.

### Scenario: check reports connected, missing, or differs

Feed fixture inventories into the check reporter.

Expected: `check-report.json` matches [workflows.md](./contracts/workflows.md).
A connected report changes nothing. A missing report lists every
missing id. A differs report includes detail and sets `changed` to
false. A new release name in settings gives `changes`, not `differs`.

### Scenario: check reports blockers

Stub a missing default VPC, then a foreign bucket name.

Expected: result `blocked`, reason `no_default_network` or
`bucket_owned_by_other_account`, no creates.

### Scenario: deploy stops on drift or bucket replacement

Feed a differs report, then a plan that would delete a bucket.

Expected: deploy apply does not run.

### Scenario: Parameter Store last

Force a deploy failure after some objects exist.

Expected: Parameter Store remains absent.

### Scenario: image build stays in the workflow contract

Inspect the private deploy workflow template.

Expected: the workflow builds the image. Init and local quickstart
commands do not build or push an image.

### Scenario: IAM contracts

Compare rendered policy fixtures with [iam-roles.md](./contracts/iam-roles.md).

Run the tests listed at the end of that contract.

Expected: check cannot open main-bucket files; deploy cannot change
its own role, the check role, or the boundary; loader cannot delete
`originals/`; created roles require the boundary.

### Scenario: public repo isolation

Inspect public workflows and the private-repo template.

Expected: public workflows have no AWS sign-in and run tests only. The
private template includes check and deploy workflows, OIDC, and the
immutable subject format. Neither repo stores an AWS access key.

### Scenario: name resolution order

Cover flag over local, local over Parameter Store, Parameter Store over
default, and default with the hashed ending.

## Optional operator check, live account

These steps use the operator account and are outside automated tests.

1. `aws login`
2. `catalog init`
3. Confirm init creates only the sign-in objects after a yes
4. Run `catalog init` again and confirm `connected` with no changes
5. Give the private repo a `main` with only a README. Copy
   `templates/live-repo/` to a new branch, fill in `settings.yml`, and
   open a pull request. Never push the template straight to `main`
6. Read `check-report.json` from the check that the pull request
   started, with no AWS access
7. Merge the pull request and confirm deploy writes Parameter Store last
8. On a clean config directory, run `aws login` and `catalog init` and
   confirm reconnect

Do not run this optional check from CI.
