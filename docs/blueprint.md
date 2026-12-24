# Warehouse-agnostic ingestion: blueprint

Draft 11, December 24, 2026. Nothing is deployed yet. Items marked **(proposed)** are not confirmed yet.

This file is safe to publish: every initiative and dataset in it is an example. Real ones live in the private repo.

## 1. Purpose

A company uses different data warehouses for different initiatives, so the same data has to be set up again in each one. Its files arrive as Excel in many layouts, spread across folders and drives. They are hard to version, hard to describe and slow to load into each warehouse. This app keeps them in one raw Iceberg catalog on AWS that Snowflake, BigQuery, Redshift and MotherDuck can read, with every row traceable to its file.

**In scope:** storing originals, loading raw tables, versioned layouts, descriptions, tags, read access for warehouses, and tables that Fivetran writes into the same catalog.

**Out of scope:** curated tables, dbt models, dashboards. Those are built by whoever connects to the catalog.

## 2. Rules that apply to everything

1. AWS Glue is the catalog and S3 is the storage. Region `us-east-1` (proposed).
2. Data is exposed raw. Business columns are text (proposed).
3. Every row loaded from a file carries `file_name`, `file_date`, `loaded_at` and `file_id`. Fivetran tables have no file, so they carry `_fivetran_synced` instead.
4. Originals are never modified or deleted by the app.
5. Nothing lives only on a computer. Rules and descriptions are in the private GitHub repo; files and tables are in S3.
6. The public repo holds no credentials, account numbers, client names or real data, and has no access to AWS. Local use relies on `aws login`; AWS services use their own roles.
7. A file that matches no rule stops and sends an alert. It is never loaded partially.
8. Each part gets only the permissions it needs. Warehouses are read-only.

## 3. How it fits together

```mermaid
flowchart LR
  U[User: terminal or web page] --> I[(S3 inbox)]
  B[Script: batches of files] --> I
  I --> Q[Queue]
  Q --> L[Loader:<br/>Lambda, or Fargate<br/>for big files]
  G[Private repo: rules<br/>and descriptions] --> L
  L --> O[(S3 originals)]
  L --> T[(Raw Iceberg tables)]
  L -->|No match or error| A[Email alert]
  T -.-> C[Glue Data Catalog]
  F[Fivetran, optional] --> X[(Fivetran Iceberg tables)]
  X -.-> C
  C --> W[Snowflake, BigQuery,<br/>Redshift, MotherDuck]
```

**Hierarchy:** Glue catalog > database > table, for example `retail_logistics.orders`.

**Initiatives:** the app groups databases by initiative. This blueprint uses `retail`, `health` and `finance` as examples. Glue has no level for this, so the initiative is the start of the database name, such as `retail_` (proposed). Each initiative has its own folder inside each S3 area, and warehouse access is granted per initiative (proposed).

**Tags:** every database has one or more tags, and a table can have its own as well. A database has one name, but its tags can group it in several ways, such as by company, source or topic. See 4.4.

**Stack (proposed):** Python, PyIceberg, Terraform, one container image for Lambda and Fargate, GitHub Actions with short-lived AWS access. Terminal command: `catalog`.

### Two repos (proposed)

| Repo | Visibility | What it holds | Access to AWS |
|---|---|---|---|
| `iceberg-catalogs` | Public | App code, Terraform, tests, example datasets with public or synthetic data, this blueprint | None |
| `iceberg-catalogs-live` | Private | Real initiatives, dataset rules, descriptions, deployment settings, the deploy workflow | Its own role, with no saved AWS keys |

- The code is written once, in the public repo. The private repo doesn't copy it: a settings file names the release to use, such as `v0.1.0`.
- Changing that release number on the private repo's `main` branch builds the container image and deploys. The private repo takes the code from the public one, so the public repo never needs a credential for the private one.
- Merging a rule or description on the private `main` branch copies it to S3. No new release is needed.
- The private repo uses two AWS roles through GitHub's short-lived sign-in (OIDC). The deploy role trusts only its `main` branch. The check role is read-only and trusts `main` and pull requests. GitHub repos created after July 15, 2026 include numeric owner and repo IDs in that identity, so the trust rule must use that format.
- The first `catalog init` runs once from a computer with `aws login`, because it creates the roles that GitHub uses afterwards. GitHub Actions deploys everything else.

### AWS layout (proposed)

**Main bucket**, private and versioned:

```text
iceberg-catalogs-<unique ending>/
├── inbox/                        files just uploaded, waiting to load
│   └── retail/retail_logistics/orders/
├── originals/                    untouched files, kept forever
│   ├── retail/
│   │   └── retail_logistics/
│   │       └── orders/<file_id>/orders 2026-12-01.xlsx
│   ├── health/
│   │   └── health_demand/
│   │       └── sheet_rows/<file_id>/...
│   └── finance/
├── fivetran/                     Iceberg tables written only by Fivetran (optional)
├── rules/                        copy of the private repo's rules, read by the loader
│   └── retail/retail_logistics/orders.yml
└── warehouse/                    Iceberg tables, written only by the loader
    ├── retail/
    │   └── retail_logistics/
    │       ├── orders/
    │       │   ├── data/         Parquet files with the rows
    │       │   └── metadata/     Iceberg versions and columns
    │       ├── files/
    │       └── catalog_docs/
    ├── health/
    │   └── health_demand/
    │       ├── sheet_rows/
    │       ├── sheet_info/
    │       ├── files/
    │       └── catalog_docs/
    ├── finance/
    └── control/
        └── catalog_control/load_log/
```

- A file moves from `inbox/` to `originals/` once it loads. If it fails, it stays in `inbox/`.
- `file_date` is not part of the path, so correcting it never moves a file.
- A second small bucket, `iceberg-catalogs-state-<unique ending>`, holds only the Terraform state.

**Glue catalog:**

```text
Glue Data Catalog
├── retail_logistics           schema on write
│   ├── orders, contracts, inventory, ...
│   ├── files                  one row per file: name, date, source URL, notes, fingerprint
│   └── catalog_docs           descriptions and data dictionary
├── health_demand              schema on read
│   ├── sheet_rows             one row per Excel row
│   ├── sheet_info             header rows, merged cells, column ranges
│   ├── files
│   └── catalog_docs
├── finance_...                created with its first dataset
├── retail_shop                created by Fivetran (optional)
└── catalog_control
    └── load_log               every load: result, row counts, errors. Private to the app
```

`files` and `catalog_docs` exist in each database that the app creates, so a warehouse with access to one initiative cannot see another's file names or descriptions.

**All objects:**

| Group | AWS object | What it does | Built in step |
|---|---|---|---|
| Storage | S3 main bucket | Uploads, originals, rules and tables | 1 |
| Storage | S3 state bucket | Terraform state | 1 |
| Catalog | Glue databases and tables | Names, columns, and where each table's current version is | 1 to 4 |
| Loading | SQS queue, plus one for failed messages | Holds each new file until it loads | 1 |
| Loading | Lambda function | Loads normal files; starts Fargate for big ones | 1, 3 |
| Loading | ECS cluster and Fargate task | Loads big files, and runs only while loading | 1, 3 |
| Loading | Security group | Fargate's network rules: no incoming connections. Uses the account's default network, with no NAT gateway | 1 |
| Loading | ECR repository | Holds the loader's container image | 1 |
| Loading | EventBridge schedule | Starts the cleanup of old table versions | 3 |
| Settings | Parameter Store entry | Saved bucket name | 1 |
| Alerts | SNS topic | Sends the alert emails | 1 |
| Alerts | CloudWatch logs and alarm | Loader logs, and an alarm when a load fails | 1 |
| Alerts | AWS Budgets alert | Email when the month goes over the limit | 1 |
| Access | IAM role for the loader | Reads uploads, rules and tables, writes originals and tables | 1 |
| Access | IAM roles and identity provider for GitHub | A deploy role for the private repo's `main` branch and a read-only check role, without saved keys | 1 |
| Access | IAM permissions boundary | The most that any role created by the deploy role can do | 1 |
| Access | IAM upload-only permission per dataset, for scripts | Lets a script add files to one dataset's address and nothing else | 3 |
| Access | IAM role for Fivetran (optional) | Writes to `fivetran/` and to its own Glue databases | 7 |
| Access | IAM read-only role per warehouse and initiative | Lets each warehouse read only its databases | 6 |
| Web page | Cognito user pool | Private sign-in | 5 |
| Web page | CloudFront and a small S3 bucket | Serves the page | 5 |
| Web page | API Gateway and a Lambda function | Handles the page's actions | 5 |
| Web page | Secrets Manager entry | Key of the GitHub App that saves rule changes (proposed) | 5 |

Nothing here is a server running all day.

### Storage size

Both the original and its table are kept. In a test with five real Excel files, 581 MB of Excel became 75 MB of tables. Rows are stored as rows, never as one row per cell.

Iceberg keeps old table versions after a reload or correction. A scheduled cleanup removes versions older than 30 days (proposed). Originals are not touched by it.

## 4. Features, in build order

### 4.1 `init` and deploy: connect or create the infrastructure
GitHub Actions in the private repo deploys everything. A computer is needed once, to create what GitHub needs to sign in to AWS.

**Once, from a computer: `catalog init`**
- Uses the current `aws login` session. If there is none, it says so and stops.
- Lists what is missing and, after a yes, creates only the Terraform state bucket, the GitHub sign-in provider (reused if the account has one), the deploy role, the check role and the permissions boundary.
- Creates nothing else. Later runs only connect and compare. If a new release needs different sign-in permissions, `init` shows the change and applies it after a yes.
- Looks for the bucket name in this order: name given by the user, local setting, AWS Parameter Store, then a default with a unique ending. The ending is a short code made from the account number, never the number itself.
- Saves the bucket name locally only after a successful connection.

**Everything else: two workflows in the private repo**

| Workflow | Starts | What it does | AWS role |
|---|---|---|---|
| Check | On each pull request, and on demand | Compares AWS with the expected list and reports what is connected, missing or different. Changes nothing | Check role, read-only |
| Deploy | When a pull request is merged to `main` | Builds the container image, creates or updates the objects, then runs the check again | Deploy role |

- The merge is the yes. The pull request shows the full list of changes first.
- The report is a readable summary plus a JSON file, so a person or an agent can start a check and read the result from GitHub, with no AWS access.
- The expected list is the step 1 objects in the table of section 3. Terraform does the comparison and creation (proposed). Its state is kept in S3, never only on the computer.
- The bucket name, alert email and spending limit are in the private repo's settings file. No one has to type them again.
- Deploy writes the bucket name to Parameter Store last, only after everything else succeeds.
- The image is built in GitHub Actions for the processor type set in Lambda and Fargate, so a computer doesn't need Docker.
- The public repo includes a template for the private one: settings file, `rules/`, `descriptions/` and both workflows (proposed). Its own workflows run tests only.

**Permissions**
- The check role can read settings and the Terraform state. It can see file names, but it can't open the files or tables.
- The deploy role manages only this app's objects. It can't change its own permissions, the check role or the boundary, and every role it creates must carry the boundary.
- The loader reads all four areas, because adding rows to a table starts by reading it. It writes `originals/` and `warehouse/`, and deletes only from `inbox/`. It can never delete from `originals/`.

**Cost settings (proposed)**
- Encryption with S3's own keys, which has no monthly key charge.
- Logs are kept 30 days, and the 10 latest container images are kept.
- Replaced or deleted files in `inbox/` and `warehouse/` are removed for good after 30 days. This never applies to `originals/`.

**Done when**
- Everything exists: the check says connected and changes nothing.
- Something is missing: the pull request lists it, and deploy creates only that.
- Someone changed an object outside GitHub: check shows the difference, and deploy stops without changing anything.
- A new release or setting changes an object: the pull request shows it, separately from changes made outside GitHub, and deploy applies only that change.
- A plan that would delete or replace a bucket always stops.
- The account has no default network, or the bucket name belongs to someone else: check says so before anything is created.
- On a freshly formatted computer, `aws login` and `catalog init` are enough to reconnect.
- No workflow in the public repo can sign in to AWS, and no AWS key is saved in either repo.
- An agent can start a check and read its report using only GitHub.

### 4.2 Dataset rules
One YAML file per table. Each dataset is set as schema on write or schema on read in the Schema page.

**Schema on write** (columns are defined before loading; for layouts that are constant or change little)
- Versions v1, v2 and so on, recognized by their headers.
- Add a column, remove a column, and save several header names for the same column.
- **Ignore case and trim spaces:** one checkbox per dataset, checked by default.
  - Header names and condition values match regardless of upper or lower case, or spaces at the start or end.
  - Text values are stored without spaces at the start or end. Their upper and lower case is kept (proposed).
  - If two headers in one file become the same name, the file stops with a clear reason.
  - The original file is not changed.
- Conditions based on another column, for a whole file or per row. The original column stays beside the result (proposed).
- Removing a column affects new files only (proposed).

**Schema on read** (columns are interpreted when querying; for irregular layouts)
- Sheets are stored as they come, so the ignore case and trim checkbox doesn't apply. There is one row per Excel row, never one per cell. Rows go to `sheet_rows`: `sheet`, `row_number`, `cells` (JSON keyed by Excel column letter).
- `sheet_info` keeps header rows and merged cells.
- `catalog profile <file>` reads a file and drafts its rule. For schema-on-read datasets, it also suggests where each table sits in its sheet: first and last column, header rows and data rows. The user confirms or corrects it, and it is saved with the description (see 4.4) (proposed).

A dataset can move from one setting to the other by replaying its originals into a new table, comparing row counts, and then switching.

**Done when**
- With the checkbox on, ` Item code ` and `ITEM CODE` land in the same column without saving another header name. With it off, they don't.
- With both saved as header names for one column, `UNITS JAN` and `UNITS_JAN` land in it, and missing months are empty.
- A file matching no version, or more than one, stops with a clear reason.
- A value with no condition raises an alert.

### 4.3 Upload and load
- Reads xlsx, xlsb and csv.
- `catalog upload <files> --dataset retail_logistics.orders --file-date now|<date>` for one or several files. The app suggests the date found in the file name, and the user confirms it.
- **Upload address:** each dataset has its own S3 address, shown on its Schema page with a Copy button, for example `s3://iceberg-catalogs-<unique ending>/inbox/retail/retail_logistics/orders/`. The address already says which dataset the files belong to.
- **Batch uploads from a script:** `catalog upload <folder> --dataset retail_logistics.orders` sends every file in a folder. Any other tool that can write to S3, such as `aws s3 cp`, can send files to the address directly.
- Files from a script go through the same checks as files from the page: known version, fingerprint, conditions and alerts.
- When a file arrives without a confirmed date, `file_date` comes from the `file-date` value sent with it, then from the date in its name, then from the upload time. The load log records which one was used (proposed).
- Each script gets an upload-only permission for one dataset. It can't read, delete or reach another dataset (proposed).
- Optional source URL and notes per file.
- The same file uploaded twice is recognized by its fingerprint and not loaded again without a yes.
- `file_date` can be corrected later without uploading again.
- Files over a size limit run on Fargate, because Lambda stops at 15 minutes.

**Done when**
- Row counts in the table match the rows in each file.
- Two files uploaded together don't lose or duplicate rows.
- A failure leaves no partial rows and sends an email.
- After a dataset is reloaded, the cleanup removes the old table version once it passes the limit in section 3, and row counts stay the same.
- A 300 MB Excel file loads completely, with its time recorded.
- A schema-on-read example keeps the value of every cell.
- A script sends a folder with one invalid file: the valid ones load, and the invalid one stops with an alert.
- A script with access to one dataset is refused when it writes to another.

### 4.4 Descriptions and tags
- One Markdown page per database and per table, with support for simple tables, and a data dictionary per dataset.
- A short plain-text version goes to the Glue descriptions and column comments. The full text goes to the `catalog_docs` table of each database, which any warehouse with access to that database can query.
- For schema-on-read datasets, the description also records where each table sits in its sheet, so whoever flattens it later knows which cells to take. For each file and sheet, and for each table when a sheet has more than one:
  - sheet and table name;
  - first and last column, as Excel letters (for example `A:AD`);
  - header rows, and first and last data row;
  - rows or columns to skip, such as titles, logos, totals rows or trailing marks;
  - what each block of columns means.
- These ranges are also kept as rows in `sheet_info`, next to its header rows and merged cells, and `catalog_docs` shows them with the description. Both can be queried from any warehouse (proposed).

Example, measured from a public health demand file:

| File | Sheet | Table | Columns | Header rows | Data rows | Skip | Column blocks |
|---|---|---|---|---|---|---|---|
| Demand 2025-2026 | `MED_MAT` | Demand by item | `A:T` | 2-4 | 5-3904 | Last row 3905 holds only `.` | `A:E` item; `F:H` offered presentation (empty); `I:L` quantity requested 2025 and 2026, MIN and MAX; `M:P` unit, registry, maker, price (empty); `Q:T` total amount 2025 and 2026 (empty) |

**Done when**
- Someone new can tell what a database contains, what one row means in each table, and what to watch out for, without opening a file.
- For a schema-on-read dataset, someone can flatten a sheet into columns using only the description: which columns, which header rows, which data rows, and which rows to skip.

**Tags**
- Every database needs at least one. A table uses its database's tags plus its own.
- The user can add a tag, remove it, or create a new one. Existing tags are suggested first, and case and outer spaces are ignored, so `Logistics` and `logistics` are the same tag.
- Filtering by several tags shows the tables that have all of them, or any of them, across initiatives.
- Tags are saved in the private repo with the rules, and copied to `catalog_docs` so warehouses can query them. Database tags are also saved as [AWS tags in Glue](https://docs.aws.amazon.com/glue/latest/dg/monitor-tags.html), which allows them on databases but not on tables, up to 50 each (proposed).
- Tags are for finding tables. They don't give or remove access.

**Done when, for tags**
- Saving a database without a tag is refused.
- Filtering by two tags returns the tables that have both, even in different databases.
- Renaming or deleting a tag updates every table that uses it, after showing how many there are.

### 4.5 Web page
- Private sign-in.
- **Catalog:** choose or add an initiative, then see its databases and tables. Filter by one or more tags, inside one initiative or across all. Upload always shows which initiative the files go to.
- **Upload:** one or several files, with **Now** or **Another date** for all of them, and a change for any single one.
- **Schema:** choose schema on write or schema on read for each dataset. Each has its own view, with its tags and upload address at the top:
  - On write: headers found, the ignore case and trim checkbox, versions, columns, other header names, conditions, and a preview before saving.
  - On read: where each table sits in its sheet, what each block of columns means, and a preview of the stored rows.
- **Connect Fivetran** (optional): the guided steps of 4.7. It is built in step 7.
- **Descriptions:** read and edit the Markdown pages with tables formatted, including the column ranges of schema-on-read sheets.
- Rule and description changes are saved to the private repo with their history. This uses a GitHub App that can only write to that repo (proposed).
- Big files go from the browser straight to S3 in parts.

**Done when**
- A file uploaded to one initiative never appears in another.
- Everything in 4.2 to 4.4 can be done from a browser on a computer with nothing installed.

### 4.6 Connect warehouses
- Snowflake first, then MotherDuck, BigQuery and Redshift.
- Each has its own read-only access, limited to chosen databases or tables.
- One address for all of them: Glue's Iceberg REST endpoint, `https://glue.us-east-1.amazonaws.com/iceberg`. Each warehouse is set up once:

| Warehouse | How it connects |
|---|---|
| [Snowflake](https://docs.snowflake.com/en/user-guide/tables-iceberg-catalog-linked-database) | Catalog integration for Glue, then a catalog-linked database |
| [MotherDuck](https://motherduck.com/docs/integrations/file-formats/apache-iceberg/) | Glue attached as a database. Its guide uses an AWS access key |
| [BigQuery](https://docs.cloud.google.com/lakehouse/docs/about-cross-cloud-data-access) | Federated catalog that syncs from Glue on a schedule |
| [Redshift](https://docs.aws.amazon.com/redshift/latest/dg/referencing-iceberg-tables.html) | Uses Glue directly, without the address |

**Done when**
- The same count query on one table returns the same number in each warehouse.
- A warehouse cannot write, and cannot read a table it wasn't given.

### 4.7 Fivetran tables (optional)
Fivetran copies data from databases and apps. Its [Managed Data Lake Service](https://fivetran.com/docs/destinations/managed-data-lake-service) writes Iceberg tables to our own S3 bucket and can [list them in Glue](https://fivetran.com/docs/destinations/managed-data-lake-service/metadata-catalogs). They then appear in the same catalog, and warehouses read them from the same address.

| | Files | Fivetran |
|---|---|---|
| Path | Inbox, queue, loader | Straight to `fivetran/` in S3, then Glue |
| Who writes the table | Our loader | Fivetran only. Nothing else may change it |
| Columns | Our rules: schema on write or on read | Taken from the source |
| Row traceability | `file_name`, `file_date` | `_fivetran_synced` |
| Cleanup of old versions | Our schedule | Fivetran's own |
| Tags and descriptions | Yes | Yes, saved on our side |

- **Connect Fivetran** in the web page, or `catalog connect fivetran` in the terminal (proposed):
  1. The user pastes the External ID that Fivetran shows when adding an S3 Data Lake destination.
  2. The app creates an IAM role that only Fivetran can use, limited to the `fivetran/` prefix and its own databases, and shows the values to paste in Fivetran: bucket, prefix and role.
  3. The user chooses the initiative, schema name and tags.
  4. After the first sync, the app checks that the tables are in Glue.
- Glue must be turned on in Fivetran before the first sync, because [catalog settings can't be edited after it](https://fivetran.com/docs/managed-data-lake-service/setup-guide). The bucket name can't be changed after saving either.
- Each new Fivetran schema is added to the role's list of databases.
- Later, a Fivetran API key could let the app create the destination and show sync status. It would be kept in Secrets Manager (proposed).
- Our loader has no write access to `fivetran/`.
- Database names start with the initiative, such as `retail_shop`, because names can't repeat inside one Glue catalog and Region.
- The Catalog page marks these tables as **Fivetran** and has no Upload button for them.
- If a source already goes through Fivetran to a warehouse, it needs this second destination. Tables already in that warehouse don't appear here on their own.
- Cost: Fivetran has a [free plan](https://www.fivetran.com/pricing/free-plan) up to 500,000 monthly active rows, with no card. It can be chosen only when the usage estimate is ready, [after about seven days of continuous activity](https://www.fivetran.com/docs/getting-started/free-trials/account-trial). The 14-day trial starts with the first finished sync, so the bucket should be ready first. Its pages don't list this destination by plan, so confirm it before the trial ends.

**Done when**
- One small source appears in Glue and gives the same count in Fivetran's source and in one warehouse.
- With the bucket ready, someone can connect Fivetran using only the page and the Fivetran dashboard.
- It can be found by its tags, next to tables loaded from files.
- The Fivetran role is refused when it writes outside its prefix.

## 5. Example datasets for the public repo

| Database | Table | Schema | Data |
|---|---|---|---|
| `retail_logistics` | `orders` | Schema on write | Synthetic, with three layouts to test versions |
| `health_demand` | `sheet_rows` | Schema on read | One public demand file, or a synthetic copy of its layout |

## 6. Building it with Spec Kit

This file goes in the public repo as `docs/blueprint.md`. Prompts go in the Cursor chat, one at a time, reviewing each result before the next.

| Step | Prompt |
|---|---|
| Principles, once | `/speckit-constitution` with sections 1 and 2 |
| 1. Infrastructure and deploy | `/speckit-specify Build section 4.1 of docs/blueprint.md` |
| 2. Dataset rules | `/speckit-specify Build section 4.2 of docs/blueprint.md` |
| 3. Upload and load | `/speckit-specify Build section 4.3 of docs/blueprint.md` |
| 4. Descriptions and tags | `/speckit-specify Build section 4.4 of docs/blueprint.md` |
| 5. Web page | `/speckit-specify Build section 4.5 of docs/blueprint.md` |
| 6. Warehouses | `/speckit-specify Build section 4.6 of docs/blueprint.md` |
| 7. Fivetran, if needed | `/speckit-specify Build section 4.7 of docs/blueprint.md` |

After each step: `/speckit-plan`, `/speckit-tasks`, `/speckit-implement` and `/speckit-converge`. Repeat implement and converge until it reports `Converged`.
