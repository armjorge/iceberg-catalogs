# Workflow Contract: Check and Deploy

Both workflows live in the private repo template. Public repo workflows
run tests only and never request an AWS token.

Both workflows check out the public repo at the release named in
settings. That release holds the Terraform files, the check command, and
the Dockerfile. The private repo holds only settings, rules, and
descriptions.

The private repo owner, name, and ids that Terraform needs come from the
GitHub run context, not from settings.

## Check workflow

| Field | Value |
| --- | --- |
| File | `.github/workflows/check.yml` |
| Starts | `pull_request`, and `workflow_dispatch` on `main` |
| AWS role | `iceberg-catalogs-check` |
| Permissions | `id-token: write`, `contents: read`, `pull-requests: write` |
| Changes AWS | Never |

Steps:

1. Read private settings.
2. Assume the check role through GitHub OIDC. The role address is built
   from `aws_account_id` in settings.
3. Look for blockers: no default network, or a bucket name that belongs
   to someone else.
4. Run `terraform plan -lock=false` for the init state and the deploy
   state. The check role can't write, so it can't take a lock.
5. Read both plans as JSON and sort every object with the rules below.
6. Write the readable summary to the job summary and, on a pull request,
   to one comment that is updated on each run.
7. Upload `check-report.json` as a GitHub Actions artifact.

On `differs` or `blocked` the job is red. Steps 6 and 7 still run,
because that is when people need the report.

An agent starts check with the GitHub API `workflow_dispatch` endpoint
and reads the artifact. No AWS access is required.

## Telling an outside change from a requested change

| What the plan shows | Meaning | Report field | Deploy |
| --- | --- | --- | --- |
| In `resource_drift`, and the plan would change the same setting back | Someone changed it outside GitHub | `differs` | Stops |
| A setting of an object was deleted, and the object still exists | Someone changed it outside GitHub | `differs` | Stops |
| Would be created, but it already exists in AWS | Deploy did not create it | `differs` | Stops |
| The ECR repository exists, but the state has no record of it | An earlier deploy stopped after creating it for the image | `changes` | Adds it to the state |
| Not in AWS | It was never created, or was deleted outside GitHub | `missing` | Creates it |
| In `resource_changes`, not in `resource_drift` | The release or a setting in this pull request changes it | `changes` | Applies it |
| Deletes or replaces a bucket | Files could be lost | `blockers` | Stops |

Values that AWS fills in by itself, and a pending alert email, are not
differences. A deleted object is only `missing`, not `differs`.

For sign-in objects, check uses the same rules as `catalog init`, so the
two always agree. Before init, there is no record to plan with, and every
object that is not in AWS is `missing`.

If the state bucket name belongs to someone else, check stops there with
`blocked` and empty lists. If the main bucket name does, the lists hold
only what live reads show.

Changes to init objects are listed with the note "run `catalog init`".
Deploy can't apply them, so it stops until init has.

## Deploy workflow

| Field | Value |
| --- | --- |
| File | `.github/workflows/deploy.yml` |
| Starts | Push to `main`. It stops at once if the commit did not come from a merged pull request |
| AWS roles | `iceberg-catalogs-check` for the check jobs, `iceberg-catalogs-deploy` for the others |
| Permissions | `id-token: write`, `contents: read`, `pull-requests: read` |
| At the same time | One run only. A later run waits, and a running deploy is never canceled |

Steps:

0. Ask GitHub whether the commit came from a pull request merged into
   `main`. If not, stop before signing in to AWS.
1. Run the check with the check role. If the result is `differs` or
   `blocked`, or sign-in objects wait for `catalog init`, stop and change
   nothing. Deploy uses this report. It never runs the check itself,
   because the deploy role can't read the sign-in objects.
2. Assume the deploy role through GitHub OIDC.
3. Create the ECR repository if it is missing. The image needs it.
4. Build the image and push it.
5. Plan again with the real image. If the plan has a blocker, or a
   change that the check in step 1 didn't list, stop.
6. Apply that exact plan. Parameter Store depends on every other object,
   so it is written last.
7. Run `catalog check --after-deploy` with the check role. The job is
   green only if every object is `connected`.
8. Upload `check-report.json`, also when a step failed.

The merge is the yes. The pull request shows the full change list first,
from the check report.

If a deploy fails halfway, the state keeps what was created. Running it
again continues from there. The report then says `"changed": true`.

## Image build

| Setting | Value |
| --- | --- |
| Platform | `linux/amd64` for `x86_64`, `linux/arm64` for `arm64`, from settings |
| Extra build records | Off, with `--provenance=false`. Lambda needs a single-platform image |
| Tag | The release name |

An existing tag is reused, not built again.

## JSON report

File name: `check-report.json`

```json
{
  "schema_version": 1,
  "workflow": "check",
  "result": "changes",
  "release": "v0.2.0",
  "bucket_name": "iceberg-catalogs-a1b2c3d4e5f6",
  "connected": ["s3_state", "iam_github_oidc", "s3_main"],
  "missing": [],
  "changes": [
    {
      "id": "lambda_loader",
      "action": "update",
      "detail": "Image v0.1.0 to v0.2.0"
    }
  ],
  "differs": [],
  "blockers": [],
  "pending": ["Alert email not confirmed yet"],
  "changed": false,
  "summary": "Merge will change 1 object.\n\n- Change: `lambda_loader`, Image v0.1.0 to v0.2.0\n- Note: Alert email not confirmed yet"
}
```

| Field | Rule |
| --- | --- |
| `schema_version` | Integer, currently `1` |
| `workflow` | `check` or `deploy` |
| `result` | The first that applies: `blocked`, `differs`, `changes`, `missing`, `connected` |
| `release` | Public release named in settings |
| `bucket_name` | Main bucket name |
| `connected` | Object ids that match |
| `missing` | Object ids that are absent |
| `changes` | `{ "id", "action", "detail" }` with `action` `update`, `replace`, or `delete` |
| `differs` | `{ "id", "detail" }`, changed outside GitHub |
| `blockers` | `{ "reason", "detail" }` with `reason` `no_default_network`, `bucket_owned_by_other_account`, or `bucket_would_be_deleted` |
| `pending` | Notes that stop nothing |
| `changed` | `false` for check. For deploy, `true` only if something was applied |
| `summary` | Same text as the readable summary: a first line, then one line per object |

All lists are always complete. For example, a `changes` result also
lists missing objects.

The report never includes the AWS account number or the alert email. They
are replaced with `<account>` and `<alert email>`, also inside AWS
addresses and error messages.

## Public workflows

Public workflows install dependencies and run tests. They have no
`id-token: write` permission and no AWS role.
