# Inventory Contract: Step 1 Objects

Check compares the live account with this list. Later-step objects are
ignored. Init compares only the sign-in objects marked Init.

| Id | Expected object | Created by | Match rule |
| --- | --- | --- | --- |
| `s3_state` | State bucket | Init | Exists in this account, private, versioned, holds only Terraform state |
| `iam_github_oidc` | GitHub OIDC provider | Init | Exists for `token.actions.githubusercontent.com` |
| `iam_github_deploy` | Deploy role | Init | Trusts only the private repo `main` subject |
| `iam_github_check` | Check role | Init | Read-only; trusts `main` and pull requests |
| `iam_boundary` | Permissions boundary | Init | Exists, matches the IAM contract, and is required on roles deploy creates |
| `s3_main` | Main bucket | Deploy | Exists in this account, private, versioned, SSE-S3, cleanup rules on `inbox/` and `warehouse/` only, for files already replaced or deleted. Current files never expire. S3 has no folders to check: the areas appear with the first file |
| `glue_catalog` | Glue in `us-east-1` | Account catalog | Check identity can call Glue. Dataset databases are not required |
| `sqs_load` | Load queue | Deploy | Exists |
| `sqs_failed` | Failed-message queue | Deploy | Exists |
| `lambda_loader` | Loader Lambda | Deploy | Exists, package type Image, uses the loader role |
| `ecs_cluster` | ECS cluster | Deploy | Exists |
| `ecs_task` | Fargate task definition | Deploy | Exists, same image architecture as Lambda, no always-on service |
| `security_group` | Fargate security group | Deploy | Exists, no inbound rules, default VPC |
| `ecr_loader` | ECR repository | Deploy | Exists, keeps the 10 latest images |
| `ssm_bucket_name` | Parameter Store entry | Deploy, last | Value equals the settings bucket name |
| `sns_alerts` | SNS topic | Deploy | Exists. Pending email confirmation is not a difference |
| `cloudwatch_logs` | Loader log groups | Deploy | Lambda and Fargate groups exist, 30-day retention |
| `cloudwatch_alarm` | Load-failure alarm | Deploy | Exists and targets the SNS topic |
| `budgets_alert` | Monthly budget | Deploy | Exists with email notification |
| `iam_loader` | Loader role | Deploy | Exists, carries the boundary, matches the loader contract |
| `iam_task_exec` | ECS task execution role | Deploy | Exists, carries the boundary, matches the IAM contract |

Bucket names use the unique ending. They do not contain the account
number.

## Differ examples

All of these were changed outside GitHub. A change that comes from a
release or a setting is listed under `changes` instead. See
[workflows.md](./workflows.md).

- Main bucket exists but versioning is off
- Security group allows inbound traffic
- Deploy role trust includes a branch other than private `main`
- Check role can open files in the main bucket
- Loader role can delete from `originals/`
- Parameter Store value names a different bucket
- A role created by deploy is missing the permissions boundary
- A role has a policy that this tool never adds

## Missing examples

- First deploy, main bucket absent
- State bucket absent before init
- ECR repository present and empty before the first image push

## Blocker examples

- Account has no default network
- Main bucket name or state bucket name belongs to another account

## Stop examples

- A plan would delete or replace the main bucket or the state bucket

## Ignored later-step examples

EventBridge cleanup schedule, per-dataset upload permission, warehouse
read roles, Fivetran role, `fivetran/` prefix, Cognito, CloudFront, API
Gateway, web-page Lambda, Secrets Manager GitHub App key.
