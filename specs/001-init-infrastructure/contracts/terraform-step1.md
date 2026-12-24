# Terraform Contract: Step 1 Inventory

## Scope

Terraform has two separate folders, each with its own state file. The
deploy role can write only the deploy state, so it can't change the
record of its own permissions.

Init scope, `infra/terraform/init/`, applied only by `catalog init`:

- State bucket, imported after Boto3 creates it
- GitHub OIDC provider. If the account already has one, it is imported,
  never looked up as data, so later plans don't try to remove it. It has
  `prevent_destroy` and `ignore_changes = all`, because other apps may
  use it
- Deploy role
- Check role
- Permissions boundary

Deploy scope, `infra/terraform/deploy/`, applied only by the private
deploy workflow:

- Main bucket and cost settings
- SQS queues
- ECR repository
- Loader role and ECS task execution role, both with the boundary
- Security group, ECS cluster, Fargate task definition
- CloudWatch logs and alarm
- SNS topic
- Budgets alert
- Lambda function, after the image URI exists
- Parameter Store bucket name, last

Check runs `terraform plan -lock=false` for both and never applies.

Object names are fixed in [iam-roles.md](./iam-roles.md).

## Backend

Partial backend, filled at run time:

| Setting | Value |
| --- | --- |
| `bucket` | State bucket name |
| `key` | `iceberg-catalogs/init.tfstate` or `iceberg-catalogs/deploy.tfstate` |
| `region` | `us-east-1` (proposed) |
| `use_lockfile` | `true` |
| init credentials | current `aws login` profile |
| check and deploy credentials | GitHub OIDC role |

The backend bucket must already exist. Bucket names use the unique
ending, never the account number.

## Required inputs

| Variable | Meaning |
| --- | --- |
| `main_bucket_name` | Name from private settings or init resolution |
| `state_bucket_name` | Derived state bucket |
| `alert_email` | From private settings |
| `monthly_limit_usd` | From private settings |
| `github_owner` | Private repo owner |
| `github_repo` | Private repo name |
| `github_owner_id` | Numeric owner id |
| `github_repo_id` | Numeric repo id |
| `loader_image_uri` | ECR image URI built by the deploy workflow |
| `architecture` | Processor type for Lambda and Fargate |

No real account numbers, emails, or private repo ids are committed to
the public repo.

## Plan rules

| Condition | Check and deploy behavior |
| --- | --- |
| Plan exit 0 | Connected |
| Named object absent | Missing |
| Object changed in AWS since the last apply (`resource_drift`) | Differs |
| Release or setting changes an object (`resource_changes`, no drift) | Changes |
| Plan would delete or replace `s3_main` or `s3_state` | Stop |
| No default VPC | Blocked |
| Bucket name owned by another account | Blocked |

## Apply rules

- Init apply creates or updates only init-scope objects, after a yes.
- Deploy apply runs only after merge, and only when check reported
  missing objects or requested changes.
- Deploy never applies when check reported `differs` or `blocked`.
- The Parameter Store resource depends on every other deploy-scope
  resource, so Terraform writes it last.
- Both buckets use `prevent_destroy`.
- Glue dataset databases and tables are not resources in this feature.
