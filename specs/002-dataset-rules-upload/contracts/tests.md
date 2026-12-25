# Test Contract

## Groups

`tests/groups.yml` lists the paths for:

- `init`
- `check`
- `deploy`
- `terraform`
- `templates`
- `rules`
- `load`
- `docs and tags`
- `web`
- `fivetran`

The `web` group includes `src/catalog/app/`.

A group’s paths include the shared code it uses, so a rules change
also runs the load tests.

## Existing setup tests

Leave `tests/unit`, `tests/contract`, `tests/integration`,
`tests/helpers.py`, and `tests/conftest.py` where they are. Do not
move or rewrite those tests as part of grouping.

The setup code on `main` already passed. If that combined setup hash
still matches, `init`, `check`, `deploy`, `terraform`, and `templates`
are saved as passed without running them. `tests/setup-passed.json`
can hold one hash per group.

## `scripts/test_changed.py`

- Hashes each group’s code and tests
- Runs only the groups whose hash changed since their last pass
- Prints skipped groups
- A failed group is never saved as passed

## Setup groups

`init`, `check`, `deploy`, `terraform`, and `templates` each list only
the code their tests use, including shared files such as `aws.py`, and
only their own test files. If the combined setup hash no longer
matches, only the groups whose files differ from `main` run. A
`cli.py` change still runs the fast command tests when `init` is
otherwise skipped.

When one of these groups runs, use pytest-xdist. Each worker uses a
separate fake AWS and temporary folder. Do not run them in parallel
when the hash did not change.

GitHub runs Terraform fmt, validate, and test only when
`infra/terraform` changed.

## GitHub

Runs `scripts/test_changed.py` on pull requests and on demand. Does
not run it again on push or after the merge. Keeps passed hashes in
the Actions cache.

## Limits

New tests use small synthetic files and in-memory fake AWS. They never
run `terraform apply`. New Terraform uses validate and mocked tests.
A change outside setup finishes in under 2 minutes.
