# Feature Specification: Init and Deploy

**Feature Branch**: `001-init-infrastructure`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Build section 4.1 of docs/blueprint.md. Follow the AWS layout in section 3, step 1 objects only. GitHub Actions in the private repo now deploys everything, and catalog init only creates what GitHub needs to sign in."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Create GitHub sign-in from a computer (Priority: P1)

An operator with a current cloud sign-in runs init once. Init lists the
missing sign-in objects and, after a yes, creates only the infrastructure
record store, the GitHub sign-in provider, the deploy role, the check
role, and the permissions boundary. It creates nothing else.

**Why this priority**: GitHub cannot deploy until those sign-in objects
exist.

**Independent Test**: Start from an account with none of those objects,
run init, accept creation, and confirm only that sign-in set appears.

**Acceptance Scenarios**:

1. **Given** a current sign-in and none of the GitHub sign-in objects,
   **When** the operator runs init and accepts creation, **Then** init
   creates only the record store, sign-in provider, deploy role, check
   role, and permissions boundary.
2. **Given** a missing-object list, **When** the operator declines,
   **Then** init creates nothing.
3. **Given** no current sign-in, **When** the operator runs init,
   **Then** init says that sign-in is required and stops without
   changing anything.
4. **Given** a successful init connection, **When** init finishes,
   **Then** the main storage name is saved locally.

---

### User Story 2 - Reconnect without creating more objects (Priority: P1)

Later init runs only connect and compare. A freshly formatted computer
can reconnect with sign-in and init.

**Why this priority**: After the one-time computer step, reconnect must
stay read-only.

**Independent Test**: With the sign-in objects already present, run init
and confirm it connects, compares, and creates nothing.

**Acceptance Scenarios**:

1. **Given** the GitHub sign-in objects already exist and match,
   **When** the operator runs init, **Then** init reports a successful
   connection and changes nothing.
2. **Given** a freshly formatted computer, **When** the operator signs
   in and runs init, **Then** reconnect succeeds with no other local
   recovery steps.

---

### User Story 3 - Check reports connected, missing, or different (Priority: P1)

A person or an agent starts the private project's check from GitHub.
The check compares the live account with the step 1 inventory and
returns a readable summary plus a JSON report. It changes nothing.

**Why this priority**: The pull request and later agents both depend on
a check that can be read without cloud access.

**Independent Test**: Start a check from the private project and read
the summary and JSON report from GitHub with no cloud sign-in.

**Acceptance Scenarios**:

1. **Given** a complete matching step 1 inventory, **When** check runs,
   **Then** the report says connected and no object is changed.
2. **Given** one or more missing step 1 objects, **When** check runs,
   **Then** the report lists every missing object and changes nothing.
3. **Given** an object changed outside the private project, **When**
   check runs, **Then** the report shows the difference and changes
   nothing.
4. **Given** a finished check, **When** an agent reads the result from
   GitHub, **Then** it can start the check and read the JSON report
   with no cloud access.

---

### User Story 4 - Merge deploys only the listed change (Priority: P2)

A pull request shows the full list of changes. Merging to the private
project's main line is the yes. Deploy builds the container image,
creates or updates the listed objects, writes the shared storage name
last, and runs the check again.

**Why this priority**: Deploy is how the rest of the step 1 inventory
appears after init.

**Independent Test**: Open a pull request that adds a missing object,
confirm the list, merge, and confirm deploy creates only that object
and then reports connected.

**Acceptance Scenarios**:

1. **Given** a pull request whose check lists missing objects, **When**
   the pull request is merged, **Then** deploy creates only those
   objects and runs the check again.
2. **Given** a new release or setting that changes an object, **When**
   the pull request is opened, **Then** it shows that change, and
   deploy applies only that change after merge.
3. **Given** a successful deploy of every other step 1 object, **When**
   deploy finishes, **Then** the shared storage name is written last.
4. **Given** a deploy run, **When** the image is built, **Then** the
   build happens in the private project's automation for the processor
   type used by the loaders, and a computer does not need a container
   builder.

---

### User Story 5 - Stop when something differs or a bucket would be lost (Priority: P2)

If someone changed an object outside the private project, check shows
the difference and deploy stops without changing anything. A plan that
would delete or replace a storage bucket always stops.

**Why this priority**: Silent repair or a bucket replacement could
destroy originals.

**Independent Test**: Change one object outside the private project,
run check and deploy, and confirm deploy changes nothing. Separately,
present a plan that would delete or replace a bucket and confirm it
stops.

**Acceptance Scenarios**:

1. **Given** an object changed outside the private project, **When**
   deploy runs, **Then** it stops and changes nothing.
2. **Given** a plan that would delete or replace a storage bucket,
   **When** check or deploy evaluates that plan, **Then** the run
   stops.
3. **Given** a mix of missing objects and differing objects, **When**
   check runs, **Then** it reports the differences and deploy creates
   nothing.

---

### User Story 6 - Report blockers before anything is created (Priority: P2)

Check reports a missing default network or a storage name that belongs
to someone else before any object is created.

**Why this priority**: Those blockers make later create steps unsafe.

**Independent Test**: Run check against an account with no default
network, and against a storage name owned by another account, and
confirm each report names the blocker and creates nothing.

**Acceptance Scenarios**:

1. **Given** an account with no default network, **When** check runs,
   **Then** it reports that blocker and creates nothing.
2. **Given** a storage name owned by another account, **When** check
   runs, **Then** it reports that blocker and creates nothing.

---

### User Story 7 - Keep deploy access private and keyless (Priority: P3)

The public project cannot sign in to the cloud. After init, the private
project's main line can deploy, pull requests and the main line can
run the read-only check, and neither project stores a long-lived cloud
key.

**Why this priority**: This is a required done-when, and it protects
the live account.

**Independent Test**: Inspect both project templates and the created
trust, and confirm public workflows cannot sign in, the private
workflows can, and no saved cloud key exists.

**Acceptance Scenarios**:

1. **Given** the public project, **When** its workflows are inspected,
   **Then** none of them can sign in to the cloud, and they run tests
   only.
2. **Given** a completed init, **When** deploy trust is inspected,
   **Then** only the private project's main line can deploy, using
   short-lived sign-in.
3. **Given** a completed init, **When** check trust is inspected,
   **Then** the check role is read-only and trusts the main line and
   pull requests.
4. **Given** both projects, **When** their stored secrets are
   inspected, **Then** neither holds a saved cloud access key.

---

### Edge Cases

- What happens when sign-in expires during init? Init stops, reports
  that sign-in is required, and does not save a storage name.
- What happens when the operator gives a storage name, and a local
  setting and the shared settings store also have names? Init uses the
  name given by the operator.
- What happens when the operator gives no name, a local setting exists,
  and the shared store also has a name? Init uses the local setting.
- What happens when neither a given name nor a local setting exists,
  and the shared store has a name? Init uses the shared store.
- What happens when none of those names exist? Init uses a default name
  whose unique ending is a short code made from the account number,
  never the number itself.
- What happens when init creation fails halfway? Init reports the
  failure, does not save the storage name, and leaves already created
  matching sign-in objects in place for the next run.
- What happens when the operator runs init from a computer with no
  local setting? Init can still find the name in the shared settings
  store after sign-in, once deploy has written that store.
- What happens when a new release needs different sign-in permissions?
  Deploy stops and asks for init. Init shows each permission added or
  removed and updates it after a yes. Deploy can never change them.
- What happens when a deploy fails halfway? The record keeps what was
  created, and running deploy again continues from there.
- What happens when two pull requests are merged close together? Deploys
  run one at a time.
- What happens when a later-step object is already present? Check and
  deploy ignore it for create and change decisions in this feature, and
  they do not create any later-step object.
- What happens when a newer loader image was deployed from a new
  release? The image version belongs to the private project's deploys.
  Check compares the running image with the release named in settings.
- What happens when the alert email is not confirmed yet? Check says
  that the confirmation is pending. It does not treat it as missing or
  different.
- What happens when the account already has an identity provider for
  the same code host? Init reuses it and does not create a second one.
- What happens when the private project does not exist yet? Init says
  so and stops before creating anything, because sign-in trust needs
  its identity.
- What happens when the account has no default network? Check says so
  and stops before anything is created.
- What happens when the storage name belongs to someone else? Check
  says so and stops before anything is created. Init does not save
  that name.
- What happens when a plan would delete or replace a storage bucket?
  Check and deploy stop.
- What happens when the bucket name, alert email, or spending limit is
  already in the private project's settings file? Deploy and check read
  those values and do not ask anyone to type them again.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Init MUST use the operator's current cloud sign-in. If
  there is none, it MUST say so and stop.
- **FR-002**: Init MUST list what is missing and, after a yes, MUST
  create only the infrastructure record store, the GitHub sign-in
  provider, the deploy role, the check role, and the permissions
  boundary. It MUST create nothing else.
- **FR-003**: Later init runs MUST only connect and compare, unless a
  new release changes the sign-in objects. In that case init MUST show
  each change and update only those objects after a yes.
- **FR-004**: Init MUST resolve the main storage name in this order:
  name given by the operator, local setting, shared settings store,
  then a default with a unique ending. The ending MUST be a short code
  made from the account number, never the number itself.
- **FR-005**: Init MUST save the main storage name locally only after a
  successful connection.
- **FR-006**: The first init MUST run from a computer with operator
  sign-in, because it creates the roles that the private project uses
  afterwards. The private project's automation MUST deploy everything
  else.
- **FR-007**: The check workflow MUST start on each pull request and on
  demand. It MUST compare the live account with the step 1 inventory,
  report what is connected, missing, or different, and MUST change
  nothing.
- **FR-008**: The deploy workflow MUST start when a pull request is
  merged to the private project's main line. The merge MUST be the yes.
  The pull request MUST show the full list of changes first.
- **FR-009**: Deploy MUST build the container image, create or update
  the objects, write the shared storage name last only after everything
  else succeeds, and run the check again.
- **FR-010**: The image MUST be built in the private project's
  automation for the processor type set on the loaders. A computer MUST
  NOT need a container builder.
- **FR-011**: The report MUST be a readable summary plus a JSON file,
  so a person or an agent can start a check and read the result from
  the code host with no cloud access.
- **FR-012**: The expected list MUST be the step 1 objects in the
  section 3 table. Comparison and creation by the infrastructure tool
  is proposed. The infrastructure record MUST stay in shared storage,
  never only on the computer.
- **FR-013**: The bucket name, alert email, and spending limit MUST
  live in the private project's settings file.
- **FR-014**: The public project MUST include a template for the
  private project: settings file, rules folder, descriptions folder,
  and both workflows. This template is proposed. Public workflows MUST
  run tests only.
- **FR-015**: No workflow in the public project MUST be able to sign in
  to the cloud. Neither project MUST store a cloud access key.
- **FR-016**: The check role MUST be read-only. It MUST be able to read
  settings and the infrastructure record, and MUST NOT open the files or
  tables. It may see file names.
- **FR-017**: The deploy role MUST manage only this app's objects. It
  MUST NOT change its own permissions, the check role, or the
  permissions boundary. Every role it creates MUST carry the boundary.
- **FR-018**: The loader role MUST read the inbox, rules, originals, and
  warehouse areas, write the originals and warehouse areas, and delete only from the
  inbox. It MUST never delete from originals.
- **FR-019**: When every expected step 1 object exists and matches,
  check MUST say connected and MUST change nothing.
- **FR-020**: When one or more step 1 objects are missing and none
  differ, the pull request MUST list them, and deploy MUST create only
  that set after merge.
- **FR-021**: When any step 1 object was changed outside the private
  project, check MUST show the difference and deploy MUST stop without
  changing anything. Check MUST report such a change separately from a
  change requested by a release or a setting.
- **FR-022**: When a new release or setting changes an object, the pull
  request MUST show it, and deploy MUST apply only that change.
- **FR-023**: A plan that would delete or replace a storage bucket MUST
  always stop.
- **FR-024**: When the account has no default network, or the storage
  name belongs to someone else, check MUST say so before anything is
  created.
- **FR-025**: On a freshly formatted computer, sign-in plus init MUST
  be enough to reconnect.
- **FR-026**: An agent MUST be able to start a check and read its
  report using only the code host.
- **FR-027**: Step 1 storage MUST include a private, versioned main
  store for uploads, originals, rules, and tables, and a separate store
  that holds only the infrastructure record.
- **FR-028**: The main store MUST provide these areas: inbox,
  originals, rules, and warehouse. The optional Fivetran area is out of
  scope for this feature.
- **FR-029**: Step 1 MUST make the catalog available so later features
  can create databases and tables. Dataset databases and tables
  themselves are out of scope for this feature.
- **FR-030**: Step 1 loading objects MUST include a work queue, a
  failed-message queue, a normal-file loader, a large-file runner that
  starts only while loading, a network rule that allows no incoming
  connections on the account default network with no address-translation
  gateway, and an image store for the loader.
- **FR-031**: Step 1 MUST include a saved main-storage name, an alert
  topic, loader logs, an alarm for a failed load, and a monthly
  spending alert.
- **FR-032**: Step 1 access MUST include a loader role, a deploy role,
  a read-only check role, a GitHub sign-in provider, and a permissions
  boundary.
- **FR-033**: Each created part MUST receive only the permissions it
  needs.
- **FR-034**: Cost settings, proposed: encryption with the store's own
  keys; logs kept 30 days; the 10 latest container images kept;
  replaced or deleted files in inbox and warehouse removed for good
  after 30 days; originals never removed by that cleanup.
- **FR-035**: Init, check, and deploy MUST use the proposed Region
  `us-east-1` until that choice is confirmed or replaced.

Step 1 inventory used by FR-007 and FR-012:

| Group | Object | Role in this feature |
| --- | --- | --- |
| Storage | Main store | Uploads, originals, rules, and tables |
| Storage | Record store | Infrastructure record only |
| Catalog | Catalog service | Ready for later databases and tables |
| Loading | Work queue and failed-message queue | Hold each new file until it loads |
| Loading | Normal-file loader | Present for later loads; starts the large-file runner |
| Loading | Large-file cluster and task | Present for later large loads; runs only while loading |
| Loading | Network rule | No incoming connections; default network; no address-translation gateway |
| Loading | Loader image store | Holds the loader image |
| Settings | Saved storage name | Shared copy of the main storage name |
| Alerts | Alert topic | Sends alert emails |
| Alerts | Logs and alarm | Loader logs, and an alarm when a load fails |
| Alerts | Spending alert | Email when the month goes over the limit |
| Access | Loader role | Reads all four areas; writes originals and tables; deletes only from inbox |
| Access | Deploy role, check role, and identity provider | Lets the private project deploy from main and check from main and pull requests, without saved keys |
| Access | Permissions boundary | The most that any role created by the deploy role can do |

Init creates only the record store, identity provider, deploy role,
check role, and permissions boundary. Deploy creates or updates the
rest of this inventory.

Out of scope for this feature: cleanup schedule, per-dataset upload
permission, warehouse read roles, Fivetran role, web page objects,
dataset rules, file upload and load behavior, descriptions, tags, and
warehouse connections.

### Key Entities

- **Operator sign-in**: The current local cloud session used by init.
- **Main storage name**: The chosen name of the main store, resolved by
  the order in FR-004.
- **Unique ending**: A short code made from the account number, never
  the number itself.
- **Step 1 inventory**: The expected objects listed above.
- **Infrastructure record**: The shared record of what deploy manages.
- **Local setting**: The computer's copy of the main storage name,
  saved only after a successful init connection.
- **Shared settings entry**: The account copy of the main storage name,
  written by deploy last.
- **Private project settings**: Bucket name, alert email, spending
  limit, and release name.
- **Private project template**: Settings file, rules folder,
  descriptions folder, and both workflows supplied by the public
  project.
- **Deploy trust**: The rule that lets only the private project's main
  line deploy.
- **Check trust**: The rule that lets the private project's main line
  and pull requests run the read-only check.
- **Permissions boundary**: The most that any role created by deploy
  can do.
- **Check report**: The readable summary and JSON file produced by
  check.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: When the GitHub sign-in objects are missing, an operator
  can run init, accept the list, and see only the record store,
  sign-in provider, deploy role, check role, and permissions boundary
  created.
- **SC-002**: When those sign-in objects already match, a later init
  run connects and changes zero objects.
- **SC-003**: When the step 1 inventory is complete and matching, check
  reports connected and changes zero objects.
- **SC-004**: When one or more step 1 objects are missing and none
  differ, the pull request lists 100% of the missing objects and, after
  merge, deploy creates only those objects.
- **SC-005**: When any step 1 object was changed outside the private
  project, check shows the
  difference and deploy changes zero objects.
- **SC-006**: When a plan would delete or replace a storage bucket,
  check and deploy stop in 100% of those runs.
- **SC-007**: When the account has no default network, or the storage
  name belongs to someone else, check reports the blocker and creates
  zero objects.
- **SC-008**: After a successful init connection, a freshly formatted
  computer can reconnect with only sign-in and init.
- **SC-009**: After init, public project workflows have zero paths to
  cloud sign-in, the private project's main line has one deploy path,
  pull requests have one read-only check path, and both projects store
  zero long-lived cloud keys.
- **SC-010**: An agent can start a check and read the JSON report using
  only the code host, with zero cloud sign-in steps.
- **SC-011**: After a first successful deploy, the live account
  contains every step 1 object in the inventory and zero later-step
  objects created by this feature.
- **SC-012**: Deploy writes the shared storage name only after every
  other step 1 object has succeeded, in 100% of successful deploys.

## Assumptions

- The operator already has a cloud account and can complete local
  sign-in.
- The private project exists before the first init.
- The unique ending is stable for the same account, so reconnect can
  rebuild the default name without putting the account number in the
  name.
- The account number, bucket name, alert email, and spending limit are
  stored in the private project's settings file and never written to the public
  project.
- The Region `us-east-1` remains the proposed working default from the
  constitution.
- The catalog service in the chosen Region is available to the account;
  this feature prepares it for later databases and tables and does not
  create example dataset tables.
- Loader, queue, and large-file objects created by deploy are the
  runtime pieces for later load behavior. File matching, upload, and
  load behavior belong to later features.
- The public project template for the private project is proposed.
- Comparison and creation by the infrastructure tool, with the record
  kept in shared storage, is proposed.
- Cost settings in FR-034 are proposed.
- Later-step objects named in the blueprint layout table stay out of
  this feature even if they appear on the full architecture diagram.
- If the architecture diagram differs from the section 3 object table,
  the table wins.
