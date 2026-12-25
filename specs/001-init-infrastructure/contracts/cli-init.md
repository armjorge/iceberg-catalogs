# CLI Contract: `catalog init`

## Command

```text
catalog init [--bucket-name NAME] [--private-owner OWNER] [--private-repo REPO]
             [--private-owner-id ID] [--private-repo-id ID] [--yes] [--json]
```

## Purpose

Create what GitHub needs to sign in to AWS, or reconnect on a later run.
Init creates nothing else. When a new release needs different sign-in
permissions, init shows the change and updates them after a yes.

## Inputs

| Input | Required | Meaning |
| --- | --- | --- |
| Current `aws login` session | Yes | Init stops if it is missing |
| `--bucket-name` | No | Highest-priority main bucket name |
| `--private-owner` | First run | Private GitHub owner |
| `--private-repo` | First run | Private GitHub repo |
| `--private-owner-id` | No | Numeric owner id. Looked up with the GitHub CLI if not given |
| `--private-repo-id` | No | Numeric repo id. Looked up with the GitHub CLI if not given |
| `--yes` | No | Accept creation of the listed missing sign-in objects. Never accepts a permission change |
| `--json` | No | Machine-readable result on stdout |

On later runs, including a freshly formatted computer, init reads the
owner, repo, and ids from the trust of the existing deploy role. Nobody
types them again.

Name resolution order: `--bucket-name`, local setting, Parameter Store,
default `iceberg-catalogs-<unique-ending>`. The unique ending is a short
code made from the account number, never the number itself.

## Objects init may create

- Terraform state bucket
- GitHub OIDC provider, reused if the account already has one
- Deploy role
- Check role
- Permissions boundary

Init creates no other step 1 object.

## Outputs

Human mode prints one result:

- `connected`: sign-in objects matched; nothing changed
- `missing`: lists sign-in objects, asks for yes unless `--yes`
- `created`: missing sign-in objects were created after yes
- `changes`: a new release changes the sign-in objects; shows each
  permission added or removed and asks for yes
- `updated`: those changes were applied after yes
- `differs`: prints each difference; nothing changed
- `needs-login`: no current sign-in
- `failed`: creation or check failed; local setting was not written

JSON mode writes one object:

```json
{
  "result": "connected",
  "bucket_name": "iceberg-catalogs-a1b2c3d4e5f6",
  "missing": [],
  "differs": [],
  "saved_local_setting": true
}
```

`saved_local_setting` is true only after a successful connection or
creation. Init never writes Parameter Store.

After `created` or `updated`, init prints the values that the private
repo's `settings.yml` needs: AWS account number, Region, and bucket name.
It prints them only on the computer.

## How init tells the results apart

Init compares three things: what AWS has now, what init last applied (its
Terraform state), and what this release wants.

| AWS now | Result |
| --- | --- |
| Same as this release | `connected` |
| Same as init last applied, but not as this release | `changes` |
| Anything else | `differs` |
| Not there, or left unfinished by an init that stopped | `missing` |

The order of a list inside a policy never counts as a difference. A read
that AWS denies is `failed`, never `missing`. An existing GitHub sign-in
provider without the audience `sts.amazonaws.com` is `differs`, because
other apps may use it. With `--json`, stdout has only the JSON result;
lists and questions go to stderr.

## Exit codes

| Code | Result |
| --- | --- |
| 0 | `connected`, `created`, `updated`, or `declined` |
| 2 | `needs-login` |
| 3 | `differs` |
| 1 | `failed` or invalid usage |

## Side effects

Allowed:
- Create missing sign-in objects after yes
- Update sign-in objects after yes, only for a change that comes from the
  release
- Bootstrap the state bucket before Terraform uses it
- Save the bucket name locally after a successful connection

Forbidden:
- Create the main bucket, queues, loader, image store, alerts, or
  loader role
- Build or push a container image
- Write Parameter Store
- Change any object when someone changed one outside init
- Store AWS access keys
- Put the account number in a bucket name
