# Iceberg Catalogs Constitution

## Core Principles

### I. Glue Catalog and S3 Storage
AWS Glue MUST be the catalog and Amazon S3 MUST be the storage for this system.
The Region MUST be `us-east-1` unless this constitution is amended after that
proposed choice is confirmed or replaced. Every warehouse that reads the catalog
MUST resolve tables through Glue. Rationale: one catalog and one storage layer
let Snowflake, BigQuery, Redshift, and MotherDuck read the same raw tables.

### II. Raw Data and Text Business Columns
The catalog MUST expose data raw. Business columns MUST be stored as text, as
proposed in the blueprint, unless this constitution is amended. Curated tables,
dbt models, and dashboards MUST stay outside this app. Rationale: each warehouse
and each initiative can apply its own later modeling without a second copy of
the source files.

### III. Row Traceability
Every row loaded from a file MUST carry `file_name`, `file_date`, `loaded_at`,
and `file_id`. Fivetran tables have no source file, so each of those rows MUST
carry `_fivetran_synced`. Rationale: every stored
row MUST remain traceable to the file or Fivetran sync that produced it.

### IV. Immutable Originals
The app MUST keep original files. It MUST NOT modify or delete those originals.
A successful load MAY move a file from the inbox to the originals area; the
bytes of the original MUST stay unchanged. Rationale: reloads, audits, and
layout corrections MUST be able to start from the same source file.

### V. Durable Source of Truth
Nothing required to run or rebuild the catalog MUST live only on a computer.
Rules and descriptions MUST live in the private GitHub repo. Files and tables
MUST live in S3. Local copies MAY exist for convenience and MUST be
reconstructable from those stores. Rationale: a freshly formatted computer
MUST be able to reconnect without recovering unique local state.

### VI. Public Repo Isolation
The public repo MUST hold no credentials, account numbers, client names, or
real data, and MUST have no access to AWS. Local operator use MUST rely on
`aws login`. AWS services MUST use their own roles. Rationale: the public
codebase can be published and reviewed without exposing the live account or
customer data.

### VII. Fail Closed on Unmatched Files
A file that matches no rule MUST stop and MUST send an alert. The loader MUST
NOT load that file partially. Rationale: silent or partial loads would break
row counts and traceability.

### VIII. Least Privilege and Read-Only Warehouses
Each part of the system MUST receive only the permissions it needs. Warehouse
access MUST be read-only. A warehouse MUST NOT write tables, and MUST NOT
read a database or table it was not granted. Rationale: loaders, deploy
roles, upload scripts, and warehouses have different jobs and MUST stay
separated.

## Purpose and Scope

This app MUST keep Excel and similar source files in one raw Iceberg catalog
on AWS so several warehouses can read the same tables without setting the
data up again in each warehouse. Every loaded row MUST remain traceable to
its file.

In scope: storing originals, loading raw tables, versioned layouts,
descriptions, tags, read access for warehouses, and tables that Fivetran
writes into the same catalog.

Out of scope: curated tables, dbt models, and dashboards. Those MUST be
built by whoever connects to the catalog.

Example initiatives and datasets in public docs MUST stay examples. Real
initiatives, rules, and data MUST stay in the private repo.

## Proposed Items

Items marked proposed in `docs/blueprint.md` sections 1 and 2 MUST be
treated as the working default until confirmed:

- Region `us-east-1`
- Business columns stored as text

A confirmation or change to either item MUST be recorded as a constitution
amendment. Specs and plans MUST cite these items as proposed until that
amendment lands.

## Governance

This constitution supersedes other project practices. Specs, plans, tasks,
and reviews MUST check compliance with these principles before work proceeds.
Complexity that conflicts with a principle MUST be justified in the plan's
Complexity Tracking table or rejected.

Amendments MUST update `.specify/memory/constitution.md`, bump the version,
and set **Last Amended** to the amendment date. Versioning follows semantic
versioning: MAJOR for incompatible principle removals or redefinitions,
MINOR for a new principle or materially expanded guidance, PATCH for
clarifications and wording. Ratification date stays the original adoption
date.

`docs/blueprint.md` sections 1 and 2 are the source for purpose, scope, and
the eight rules. If those sections change, this constitution MUST be amended
to match before later Spec Kit steps rely on the new text.

**Version**: 1.0.0 | **Ratified**: 2026-12-24 | **Last Amended**: 2026-12-24
