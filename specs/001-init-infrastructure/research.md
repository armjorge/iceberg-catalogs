# Research: Init and Deploy

## Stack and region

**Decision**: Python 3.12, `boto3[crt]>=1.41.0`, Terraform `>=1.15.0`, AWS
provider `>=6.23.0`, one container image for Lambda and Fargate, CLI command
`catalog`. Region `us-east-1` (proposed). GitHub Actions in the private repo
builds the image and deploys.

**Rationale**: Blueprint section 3 proposes this stack. Python 3.12 matches
the current AWS Lambda Python base image. Region stays the constitution
working default until confirmed.

**Alternatives considered**:
- Older Terraform or AWS provider versions: rejected because `aws login`
  support for the S3 backend starts at Terraform 1.15.0, and provider
  support starts at 6.23.0.
- Zip Lambda packages: rejected because the stack requires one container
  image for Lambda and Fargate.

## Split of init, check, and deploy

**Decision**: `catalog init` creates only the Terraform state bucket, the
GitHub OIDC provider, the deploy role, the check role, and the permissions
boundary. Later init runs only connect and compare. The private repo check
workflow compares the step 1 inventory. The private repo deploy workflow
builds the image and creates or updates everything else.

**Rationale**: Blueprint section 4.1 now says GitHub Actions deploys
everything, and a computer is needed once to create what GitHub needs to
sign in.

**Alternatives considered**:
- Let init create the full step 1 inventory: rejected because it
  contradicts the new section 4.1.
- Let init write Parameter Store: rejected because deploy writes that
  entry last.

## Step 1 inventory and the diagram

**Decision**: The expected list is the section 3 table rows marked `1`,
`1, 3`, or `1 to 4`, plus the new step 1 rows for the check role and the
permissions boundary. If `docs/diagrams/aws-objects.png` differs from that
table, the table wins.

| Table object | Who creates it |
| --- | --- |
| S3 state bucket | Init |
| GitHub OIDC provider | Init, reused if the account already has one |
| Deploy role | Init |
| Check role | Init |
| Permissions boundary | Init |
| S3 main bucket | Deploy |
| Glue databases and tables | Later features. Deploy only confirms Glue is reachable in step 1 |
| SQS queues | Deploy |
| Lambda, ECS, Fargate task, security group, ECR | Deploy |
| Parameter Store | Deploy, last |
| SNS, CloudWatch, Budgets | Deploy |
| Loader role | Deploy, with the permissions boundary |

Out of this feature, even when the diagram shows them: EventBridge
(step 3), upload-only dataset permission (step 3), warehouse read roles
(step 6), Fivetran and `fivetran/` (step 7), Cognito, CloudFront, API
Gateway, and the web-page Lambda (step 5). The diagram also omits the
security group, the ECS cluster, the check role, and the permissions
boundary as labeled objects. Those stay in scope because the table lists
them.

**Alternatives considered**:
- Follow the diagram over the table: rejected by the earlier planning
  instruction, which still applies.
- Create Glue example databases in step 1: rejected. Dataset databases
  and tables remain later-step work.

## Unique bucket ending

**Decision**: The default unique ending is the first 12 lowercase hex
characters of SHA-256 over the account ID. Bucket names are
`iceberg-catalogs-<ending>` and `iceberg-catalogs-state-<ending>`. The
account number itself never appears in a bucket name, in the public
repo, or in committed examples.

**Rationale**: Section 4.1 requires a short code made from the account
number, never the number itself. The public repo must hold no account
numbers.

**Alternatives considered**:
- Use the 12-digit account ID as the ending: rejected by the new
  section 4.1 and by constitution principle VI.
- Random ending stored only locally: rejected because reconnect would
  need local recovery.

## AWS login for Terraform and Python

**Decision**: `catalog init` uses the current `aws login` session.
Terraform and Python consume that session through the shared AWS config
profile. GitHub workflows use OIDC and never `aws login`.

Official behavior, checked 2026-12-24:

1. AWS CLI 2.32.0+ `aws login` writes `login_session` into the chosen
   profile and caches short-term credentials in `~/.aws/login/cache`.
   Source: [Login for AWS local development using console credentials](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html).
2. Python Boto3 support requires CRT. Source: [Login credentials provider](https://docs.aws.amazon.com/sdkref/latest/guide/feature-login-credentials.html).
3. Boto3 1.41.0+ uses the login session when the profile is selected.
   Install with `pip install boto3[crt]`. Source: [Boto3 credentials](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html).
4. Terraform AWS Provider 6.23.0+ and Terraform 1.15.0+ S3 backend
   accept `aws login` credentials. Source: [Terraform AWS provider security best practices](https://docs.aws.amazon.com/prescriptive-guidance/latest/terraform-aws-provider-best-practices/security.html)
   and [Terraform 1.15 release notes](https://www.hashicorp.com/en/blog/new-in-terraform-115-dynamic-sources-variable-deprecation-and-more).

**Rationale**: Constitution principle VI requires local use to rely on
`aws login`. Official docs confirm both Terraform and Python can use that
session.

**Alternatives considered**:
- Long-lived access keys: rejected by the constitution and blueprint.
- IAM Identity Center as the init login: rejected because the blueprint
  names `aws login`.

## Terraform state bucket bootstrap

**Decision**: Init creates the state bucket with Boto3 before any
S3-backend `terraform init`. After the backend is active, init uses
Terraform for the OIDC provider, deploy role, check role, and
permissions boundary, and imports the state bucket into that state.

Official constraint: HashiCorp S3 backend docs say the example "assumes
we have a bucket created". Source: [Backend Type: s3](https://developer.hashicorp.com/terraform/language/backend/s3).

**Rationale**: Terraform cannot store state in a bucket that does not
exist yet. Init is the one computer step that can create that bucket.

**Alternatives considered**:
- Local Terraform state: rejected because a crash could leave the only
  record on the computer.
- Ask the operator to create the bucket by hand: rejected because init
  creates missing sign-in objects after a yes.

## Image built in GitHub Actions

**Decision**: The deploy workflow builds the container image on GitHub
Actions for the architecture set on Lambda and Fargate, then pushes it
to ECR. A computer does not build or push the image. The first deploy
creates ECR, pushes the image, then creates Lambda and the Fargate task
definition.

Official constraint: Lambda requires the image in ECR before the
function is created. Source: [Create a Lambda function using a container image](https://docs.aws.amazon.com/lambda/latest/dg/images-create.html).

**Rationale**: Section 4.1 says the image is built in GitHub Actions so
a computer does not need Docker.

**Alternatives considered**:
- Keep the build records that Docker adds by default: rejected because
  Lambda needs a single-platform image.
- Build a placeholder image on the operator computer: rejected by the
  new section 4.1.
- Create Lambda with a zip package first: rejected because package type
  cannot change later.

## Parameter Store written last by deploy

**Decision**: Deploy writes `/iceberg-catalogs/bucket-name` only after
every other step 1 object succeeds. Init saves the bucket name locally
only after a successful init connection. Init does not write Parameter
Store.

**Rationale**: Section 4.1 now says init saves the bucket name locally
only after a successful connection, and deploy writes Parameter Store
last.

**Alternatives considered**:
- Init writes Parameter Store: rejected by the new section 4.1.
- Terraform writes Parameter Store with the rest of the stack: rejected
  because a later failure could leave the name saved.

## Tests without the operator AWS account

**Decision**: Automated tests never call the operator account. Python
tests use pytest, Moto, and fake credentials. Terraform tests use
mocked providers. Public CI runs tests only and has no AWS sign-in.

Source: [Getting Started with Moto](https://docs.getmoto.org/en/latest/docs/getting_started.html).

**Rationale**: The public repo has no AWS access. Tests must not touch
the operator account.

**Alternatives considered**:
- Recorded live AWS tests: rejected because they would use the
  operator account.

## Bucket name collision and default network

**Decision**: Check reports a foreign bucket name or a missing default
network before deploy creates anything. `HeadBucket` with
`ExpectedBucketOwner` is the collision test: 404 means free, 403 means
unusable.

Source: [HeadBucket](https://docs.aws.amazon.com/AmazonS3/latest/API/API_HeadBucket.html).

**Rationale**: Section 4.1 done-when says check reports those blockers
before anything is created.

**Alternatives considered**:
- Have init ask for another name as the only collision path: the new
  done-when assigns that report to check. Init still refuses to save a
  colliding name.

## GitHub trust for deploy and check

**Decision**: Create or reuse IAM OIDC provider
`https://token.actions.githubusercontent.com`. Deploy trusts only
`repo:OWNER@OWNER-ID/REPO@REPO-ID:ref:refs/heads/main`. Check trusts
that main subject and
`repo:OWNER@OWNER-ID/REPO@REPO-ID:pull_request`. On-demand check uses
`workflow_dispatch` on `main`.

Sources: [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
and [OIDC reference](https://docs.github.com/en/actions/reference/security/oidc).
IAM requires the GitHub trust policy to evaluate `sub` or
`job_workflow_ref`. Source: [Identity-provider controls for shared OIDC providers](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_oidc_secure-by-default.html).

**Rationale**: Section 3 requires two roles, the immutable subject
format, and no saved AWS keys.

**Alternatives considered**:
- One role for check and deploy: rejected because check must stay
  read-only.
- Name-only `sub` without numeric IDs: rejected for new private repos.

## IAM permissions

**Decision**: Exact actions, resources, and conditions are listed in
[iam-roles.md](./contracts/iam-roles.md). The check role can read
settings and Terraform state and cannot read files or tables. The
deploy role manages this app's objects, cannot change its own
permissions, the check role, or the boundary, and must attach the
boundary to every role it creates. The loader reads all four areas,
writes `originals/` and `warehouse/`, and deletes only from
`inbox/`.

**Rationale**: Section 4.1 now states those permission rules. The
contract records the exact IAM form.

**Alternatives considered**:
- Broad administrator policies: rejected by constitution principle VIII.
- `Resource: "*"` on actions that AWS can limit by name: rejected
  because deploy and loader could then change another app's objects.
- One state file for init and deploy: rejected because deploy could then
  write the record of its own permissions.

## Check and deploy workflows

**Decision**: Workflow triggers, OIDC use, Terraform plan rules, JSON
report fields, and artifact names are listed in
[workflows.md](./contracts/workflows.md). A plan that would delete or
replace a bucket always stops. Deploy stops when check reports a
difference.

**Rationale**: Section 4.1 requires a readable summary plus JSON so a
person or an agent can start a check and read the result from GitHub.

**Alternatives considered**:
- Human-only console output: rejected because an agent must read the
  report from GitHub.

## Compare, create, and differ

**Decision**: Check reads `terraform plan -lock=false` as JSON.
`resource_drift` lists changes made outside GitHub. `resource_changes`
lists what the release or settings ask for. Missing objects are listed on the pull request. Merge
is the yes. Any change made outside GitHub makes deploy stop, even when other
objects are missing. A requested change is applied after merge.
Source: [Terraform JSON output](https://developer.hashicorp.com/terraform/internals/json-format).

**Rationale**: This matches the new done-when rules.

**Alternatives considered**:
- One `differs` result for both kinds of change: rejected because every
  new release would stop deploy.
- Auto-apply on drift: rejected because an outside change must stop
  deploy.

## Local setting and reconnect

**Decision**: Name resolution order is operator flag, local setting,
Parameter Store, then default with the hashed ending. Init writes the
local setting after a successful connection. After the first successful
deploy, a formatted computer can recover the name from Parameter Store.

**Rationale**: Section 4.1 requires `aws login` and `catalog init` to
be enough to reconnect.

**Alternatives considered**:
- Save the local setting before init succeeds: rejected because a
  failed run must not leave a saved name.

## Cost settings

**Decision**: Proposed cost settings from section 4.1: SSE-S3, 30-day
log retention, keep the 10 latest images, expire replaced or deleted
`inbox/` and `warehouse/` objects after 30 days, never expire
`originals/`.

**Rationale**: Those settings are in section 4.1 and marked proposed.

**Alternatives considered**:
- Customer-managed KMS keys: rejected for step 1 because the blueprint
  chooses S3 keys to avoid a monthly key charge.

## Supporting AWS objects required by the table

**Decision**:
- Fargate uses the default VPC, public IP assignment, and no NAT
  gateway.
- Deploy creates an ECS task execution role with the permissions
  boundary because Fargate must pull the image.
- SQS event wiring and Fargate `RunTask` stay in step 3.
- SNS email confirmation pending is reported and is not treated as
  missing or different.
- Bucket name, alert email, and spending limit come from the private
  settings file.

**Rationale**: These details make the table objects creatable without
pulling later-step behavior into this feature.

**Alternatives considered**:
- Always-on Fargate service: rejected because nothing in the layout is
  a server running all day.
- NAT gateway: rejected by the table.
