# Data Model: Init and Deploy

This feature stores names, session state, inventory results, and check
reports. It does not store catalog rows or dataset rules.

## OperatorSignIn

Current local AWS session used by init.

| Field | Meaning | Validation |
| --- | --- | --- |
| `profile` | AWS config profile in use | Defaults to the current CLI profile |
| `login_session` | Identity written by `aws login` | Must be present for a usable session |
| `account_id` | Account from `sts.get_caller_identity()` | Used only to derive the unique ending and to call AWS. Never written into a bucket name |
| `region` | Working region | `us-east-1` (proposed) |

Relationships: one sign-in authorizes one init run.

State transitions:
- missing → init stops
- present → name resolution starts
- expired during the run → init stops and saves no bucket name

## UniqueEnding

Short code made from the account number.

| Field | Meaning | Validation |
| --- | --- | --- |
| `value` | Bucket-name suffix | First 12 lowercase hex characters of SHA-256 over the account ID |
| `account_id` | Source value | Never copied into the ending or the bucket name |

## BucketNameChoice

Resolved main-bucket name and its unique ending.

| Field | Meaning | Validation |
| --- | --- | --- |
| `source` | `flag`, `local`, `parameter_store`, or `default` | First match in that order |
| `main_bucket` | Main bucket name | 3 to 63 chars, S3 naming rules, no account number |
| `unique_ending` | Stable suffix | `UniqueEnding.value` |
| `state_bucket` | `iceberg-catalogs-state-<unique ending>` | Derived, never taken from the operator flag |

Relationships: one choice names the main bucket, the state bucket, and
later Parameter Store and local setting values.

Validation:
- If `HeadBucket` with expected owner returns 403, the name belongs to
  another account or is otherwise unusable.
- Check reports that blocker before deploy creates anything.
- Init never saves a colliding name.

## LocalSetting

Computer copy of the main bucket name.

| Field | Meaning | Validation |
| --- | --- | --- |
| `bucket_name` | Saved main bucket | Written only after a successful init connection |
| `path` | User config file | Outside the public repo |

Relationships: optional cache. After the first successful deploy, the
name is also reconstructable from Parameter Store.

## SharedSettingsEntry

Parameter Store copy of the main bucket name.

| Field | Meaning | Validation |
| --- | --- | --- |
| `name` | `/iceberg-catalogs/bucket-name` | Fixed |
| `value` | Main bucket name | Written by deploy last, after every other step 1 object succeeds |
| `type` | `String` | Not a secret |

State transitions:
- absent during a failed deploy → stays absent
- absent after every other object succeeds → written by deploy
- present and equal → left unchanged
- present and different from settings → differs, deploy stops

## PrivateSettings

Values kept in the private repo settings file.

| Field | Meaning | Validation |
| --- | --- | --- |
| `bucket_name` | Main bucket name | Required for check and deploy |
| `alert_email` | SNS and Budgets email | Required for deploy |
| `monthly_limit_usd` | Budget amount | Required for deploy |
| `release` | Public release to deploy, such as `v0.1.0` | Required for deploy |
| `architecture` | `x86_64` or `arm64`, for Lambda and Fargate | Required for the image build. Default `x86_64` |
| `aws_account_id` | AWS account number, used to build the role addresses | Required. Private repo only |
| `region` | `us-east-1` (proposed) | Required |

These values stay out of the public repo.

## InfrastructureRecord

Terraform state in the state bucket.

| Field | Meaning | Validation |
| --- | --- | --- |
| `bucket` | State bucket | Must exist before Terraform uses it |
| `key` | `iceberg-catalogs/init.tfstate` and `iceberg-catalogs/deploy.tfstate` | Fixed. Init writes the first, deploy writes the second |
| `lockfile` | S3 lock object | Enabled |
| `region` | `us-east-1` (proposed) | Must match the provider region |

Relationships: records init-created sign-in objects and deploy-managed
step 1 objects.

## InitInventory

Objects init may create.

| Field | Meaning | Validation |
| --- | --- | --- |
| `s3_state` | State bucket | Private, versioned |
| `iam_github_oidc` | GitHub sign-in provider | Reused if present |
| `iam_github_deploy` | Deploy role | Trusts only private `main` |
| `iam_github_check` | Check role | Read-only; trusts `main` and pull requests |
| `iam_boundary` | Permissions boundary | Attached to every role deploy creates |

State transitions:
- missing and operator says yes → init creates only the missing items
- all match → later init connects and creates nothing
- any changed outside init → init reports the difference and changes
  nothing
- a new release changes them → init shows the change and applies it after
  a yes

## Step1Object

One expected inventory item used by check and deploy.

| Field | Meaning | Validation |
| --- | --- | --- |
| `id` | Stable object id | From the step 1 list below |
| `status` | `connected`, `missing`, `changes`, or `differs` | Exactly one |
| `detail` | Human-readable difference or change | Required when `changes` or `differs` |

Step 1 ids:

- `s3_main`
- `s3_state`
- `glue_catalog`
- `sqs_load`
- `sqs_failed`
- `lambda_loader`
- `ecs_cluster`
- `ecs_task`
- `security_group`
- `ecr_loader`
- `ssm_bucket_name`
- `sns_alerts`
- `cloudwatch_logs`
- `cloudwatch_alarm`
- `budgets_alert`
- `iam_loader`
- `iam_task_exec`
- `iam_github_oidc`
- `iam_github_deploy`
- `iam_github_check`
- `iam_boundary`

`ssm_bucket_name` is evaluated last and is excluded from the
"everything else succeeded" check that gates its write.

## Step1Inventory

Full comparison result for one check.

| Field | Meaning | Validation |
| --- | --- | --- |
| `objects` | All `Step1Object` rows | Complete step 1 list |
| `missing` | Objects with `missing` | Listed on the pull request |
| `changes` | Objects changed by the release or a setting | Listed on the pull request, applied after merge |
| `differs` | Objects changed outside GitHub | If any exist, deploy changes nothing |
| `blockers` | No default network, foreign bucket name, or a bucket that would be deleted | Reported before anything is created |
| `later_step_ignored` | Seen objects from steps 3, 5, 6, 7 | Ignored |

State transitions:
- all connected → report connected, change nothing
- any differs → show differences, deploy stops
- missing or changes, and no differs → pull request lists them; merge is
  the yes
- blockers present → report blockers, create nothing

## LoaderImage

Image built by the deploy workflow.

| Field | Meaning | Validation |
| --- | --- | --- |
| `repository` | ECR repository name | Created by deploy before the push |
| `architecture` | Processor type | Same value on Lambda and Fargate |
| `tag` | Release or commit tag | Built in GitHub Actions |
| `uri` | Image URI given to Lambda and the task definition | Same Region as Lambda |

State transitions:
- deploy starts → build image for the configured architecture
- ECR exists → push image
- Lambda and Fargate task → created or updated against that URI

## DeployTrust

GitHub OIDC trust for deploy.

| Field | Meaning | Validation |
| --- | --- | --- |
| `provider_url` | `https://token.actions.githubusercontent.com` | Fixed |
| `audience` | `sts.amazonaws.com` | Fixed |
| `subject` | `repo:OWNER@OWNER-ID/REPO@REPO-ID:ref:refs/heads/main` | Exact match |
| `reused_provider` | Whether the account already had the provider | Reuse, do not create a second one |

## CheckTrust

GitHub OIDC trust for check.

| Field | Meaning | Validation |
| --- | --- | --- |
| `subjects` | Main subject and `repo:OWNER@OWNER-ID/REPO@REPO-ID:pull_request` | Both required |
| `read_only` | Role permissions | No writes except none |

## PermissionsBoundary

Maximum permissions for roles created by deploy.

| Field | Meaning | Validation |
| --- | --- | --- |
| `name` | Boundary policy name | Fixed in the IAM contract |
| `attached_to` | Every role deploy creates | Required on create and update |

## CheckReport

Readable summary plus JSON file.

| Field | Meaning | Validation |
| --- | --- | --- |
| `result` | `connected`, `missing`, `changes`, `differs`, or `blocked` | Exactly one |
| `connected` | Matching object ids | List |
| `missing` | Missing object ids | List |
| `changes` | Requested changes and details | List |
| `differs` | Objects changed outside GitHub, and details | List |
| `blockers` | Network, bucket-name, or bucket-deletion blockers | List |
| `changed` | Whether the run changed AWS | Always false for check |

Relationships: one check run produces one summary and one JSON file
stored as a GitHub Actions artifact.

## PrivateRepoTemplate

Public-repo files copied later into the private repo.

| Field | Meaning |
| --- | --- |
| `settings` | AWS account number, Region, bucket name, alert email, spending limit, release, architecture |
| `rules/` | Empty rules folder |
| `descriptions/` | Empty descriptions folder |
| `check_workflow` | Pull request and on-demand check |
| `deploy_workflow` | Main-branch deploy |

This template is proposed.

## InitRun

One `catalog init` execution.

| Field | Meaning |
| --- | --- |
| `sign_in` | `OperatorSignIn` |
| `name_choice` | `BucketNameChoice` |
| `inventory` | `InitInventory` |
| `result` | `connected`, `created`, `updated`, `declined`, `differs`, `needs_login`, or `failed` |

A successful `connected`, `created`, or `updated` result is the only path that
writes the local setting. Init never writes Parameter Store.
