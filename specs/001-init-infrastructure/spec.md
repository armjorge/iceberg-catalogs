# Feature Specification: Init Infrastructure

**Feature Branch**: `001-init-infrastructure`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Build section 4.1 of docs/blueprint.md. Follow the AWS layout in section 3, step 1 objects only"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Connect when everything already exists (Priority: P1)

An operator with a current cloud sign-in runs init. The catalog infrastructure
already matches the expected step 1 inventory. Init reports that it connected
and leaves every object unchanged.

**Why this priority**: Reconnect is the everyday path after the first setup,
including on a freshly formatted computer.

**Independent Test**: With a complete matching inventory, run init and confirm
the report says connected and that no object was created, replaced, or deleted.

**Acceptance Scenarios**:

1. **Given** a current sign-in and a complete matching step 1 inventory,
   **When** the operator runs init, **Then** init reports a successful
   connection and changes nothing.
2. **Given** a successful connection, **When** init finishes, **Then** the
   main storage name is saved locally and in the shared settings store.
3. **Given** no current sign-in, **When** the operator runs init, **Then**
   init says that sign-in is required and stops without changing anything.

---

### User Story 2 - Create only what is missing (Priority: P1)

On a first run, or after a partial setup, init compares the live account with
the step 1 inventory. It lists every missing object and creates only those
objects after the operator says yes.

**Why this priority**: First-time setup and repair both depend on creating
only the missing pieces.

**Independent Test**: Start from an account that lacks one or more step 1
objects, run init, confirm the missing list, accept creation, and confirm
only the listed objects appear.

**Acceptance Scenarios**:

1. **Given** a signed-in account with no catalog infrastructure, **When** the
   operator runs init and accepts creation, **Then** every step 1 object
   exists and later-step objects do not.
2. **Given** a partial inventory, **When** init finds missing objects,
   **Then** it lists those objects and creates only that set after a yes.
3. **Given** a missing-object list, **When** the operator declines, **Then**
   init creates nothing.

---

### User Story 3 - Stop when something differs (Priority: P2)

Init finds an object that exists but does not match the expected shape, name,
or access rule. It shows the difference and changes nothing.

**Why this priority**: Silent repair could destroy data or widen access.

**Independent Test**: Introduce one mismatched step 1 object, run init, and
confirm the difference is shown and the account is unchanged.

**Acceptance Scenarios**:

1. **Given** a step 1 object that differs from the expected inventory,
   **When** the operator runs init, **Then** init shows the difference and
   changes nothing.
2. **Given** a mix of missing objects and differing objects, **When** the
   operator runs init, **Then** init shows the differences and creates
   nothing.

---

### User Story 4 - Recover from a taken storage name (Priority: P2)

The chosen main storage name belongs to another account. Init asks for
another name and does not save the unusable name.

**Why this priority**: Storage names are global, so a collision is a normal
first-run case.

**Independent Test**: Point init at a name owned by another account and
confirm it asks for a replacement and saves nothing until a usable name
connects.

**Acceptance Scenarios**:

1. **Given** a main storage name owned by another account, **When** the
   operator runs init, **Then** init asks for another name.
2. **Given** that collision, **When** the operator has not yet supplied a
   usable name, **Then** init does not save the colliding name locally or
   in the shared settings store.

---

### User Story 5 - Keep deploy access private and keyless (Priority: P3)

The public project cannot sign in to the cloud. After init, only the private
project's main line can deploy, and neither project stores a long-lived cloud
key.

**Why this priority**: This is a required done-when for init, and it protects
the live account.

**Independent Test**: Inspect both project templates and the created deploy
trust, and confirm public workflows cannot sign in, the private main line
can, and no saved cloud key exists.

**Acceptance Scenarios**:

1. **Given** the public project, **When** its workflows are inspected,
   **Then** none of them can sign in to the cloud.
2. **Given** a completed init, **When** deploy trust is inspected, **Then**
   only the private project's main line can deploy, using short-lived
   sign-in.
3. **Given** both projects, **When** their stored secrets are inspected,
   **Then** neither holds a saved cloud access key.

---

### Edge Cases

- What happens when sign-in expires during init? Init stops, reports that
  sign-in is required, and does not save a storage name.
- What happens when the operator gives a storage name, and a local setting
  and the shared settings store also have names? Init uses the name given
  by the operator.
- What happens when the operator gives no name, a local setting exists, and
  the shared store also has a name? Init uses the local setting.
- What happens when neither a given name nor a local setting exists, and the
  shared store has a name? Init uses the shared store.
- What happens when none of those names exist? Init uses a default name with
  a unique ending.
- What happens when creation fails halfway? Init reports the failure, does
  not save the storage name, and leaves already created matching objects in
  place for the next run.
- What happens when the operator runs init from a computer with no local
  setting? Init can still find the name in the shared settings store after
  sign-in.
- What happens when a later-step object is already present? Init ignores it
  for create and change decisions in this feature, and does not create any
  later-step object.
- What happens when a newer loader image was deployed after init? The image
  version belongs to the private project's deploys, so init does not report
  it as a difference.
- What happens when the alert email is not confirmed yet? Init says that the
  confirmation is pending. It does not treat it as missing or different.
- What happens when the account already has an identity provider for the same
  code host? Init reuses it and does not create a second one.
- What happens when the private project does not exist yet? Init says so and
  stops before creating anything, because deploy trust needs its identity.
- What happens when the account has no default network? Init says so and
  stops before creating anything.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Init MUST use the operator's current cloud sign-in. If there is
  none, it MUST say so and stop.
- **FR-002**: Init MUST resolve the main storage name in this order: name
  given by the operator, local setting, shared settings store, then a
  default with a unique ending.
- **FR-003**: Init MUST compare the live account with the step 1 inventory
  below and with no later-step objects.
- **FR-004**: When every expected step 1 object exists and matches, init
  MUST connect and MUST change nothing.
- **FR-005**: When one or more step 1 objects are missing and none differ,
  init MUST list the missing objects and MUST create only those objects
  after the operator says yes.
- **FR-006**: When any step 1 object differs from the expected inventory,
  init MUST show the difference and MUST change nothing.
- **FR-007**: When the main storage name belongs to another account, init
  MUST ask for another name.
- **FR-008**: Init MUST save the main storage name locally and in the shared
  settings store only after a successful connection.
- **FR-009**: Init MUST keep the infrastructure record in shared storage,
  never only on the computer.
- **FR-010**: On a freshly formatted computer, sign-in plus init MUST be
  enough to reconnect.
- **FR-011**: The public project MUST include a template for the private
  project: settings file, rules folder, descriptions folder, and deploy
  workflow. This template is proposed.
- **FR-012**: No workflow in the public project MUST be able to sign in to
  the cloud. The private project's main line MUST be able to deploy after
  init. Neither project MUST store a cloud access key.
- **FR-013**: The first init MUST run from a computer with operator sign-in,
  because it creates the deploy trust that later private-project deploys
  use.
- **FR-014**: Step 1 storage MUST include a private, versioned main store
  for uploads, originals, rules, and tables, and a separate store that holds
  only the infrastructure record.
- **FR-015**: The main store MUST provide these areas: inbox, originals,
  rules, and warehouse. The optional Fivetran area is out of scope for this
  feature.
- **FR-016**: Step 1 MUST make the catalog available so later features can
  create databases and tables. Dataset databases and tables themselves are
  out of scope for this feature.
- **FR-017**: Step 1 loading objects MUST include a work queue, a failed-
  message queue, a normal-file loader, a large-file runner that starts only
  while loading, a network rule that allows no incoming connections on the
  account default network with no address-translation gateway, and an image
  store for the loader.
- **FR-018**: Step 1 MUST include a saved main-storage name, an alert topic,
  loader logs, an alarm for a failed load, and a monthly spending alert.
- **FR-019**: Step 1 access MUST include a loader role that can read the
  inbox and rules and write originals and tables, plus a deploy role and
  identity provider that trust only the private project's main line.
- **FR-020**: Each created part MUST receive only the permissions it needs.
- **FR-021**: Init MUST use the proposed Region `us-east-1` until that
  choice is confirmed or replaced.
- **FR-022**: Comparison and creation by the infrastructure tool is
  proposed. The required operator outcomes in FR-004 through FR-008 MUST
  hold regardless of that tool choice.

Step 1 inventory used by FR-003:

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
| Access | Loader role | Reads inbox and rules; writes originals and tables |
| Access | Deploy role and identity provider | Lets only the private project deploy, without saved keys |

Out of scope for this feature: cleanup schedule, per-dataset upload
permission, warehouse read roles, Fivetran role, web page objects, dataset
rules, file upload and load behavior, descriptions, tags, and warehouse
connections.

### Key Entities

- **Operator sign-in**: The current local cloud session used by init.
- **Main storage name**: The chosen name of the main store, resolved by the
  order in FR-002.
- **Step 1 inventory**: The expected objects listed above.
- **Infrastructure record**: The shared record of what init manages.
- **Local setting**: The computer's copy of the main storage name, saved
  only after a successful connection.
- **Shared settings entry**: The account copy of the main storage name.
- **Private project template**: Settings file, rules folder, descriptions
  folder, and deploy workflow supplied by the public project.
- **Deploy trust**: The rule that lets only the private project's main line
  deploy.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: When the step 1 inventory is complete and matching, an
  operator can run init and receive a connected result with zero created,
  replaced, or deleted objects.
- **SC-002**: When one or more step 1 objects are missing and none differ,
  init lists 100% of the missing objects and, after a yes, creates only
  those objects.
- **SC-003**: When any step 1 object differs, init shows the difference and
  changes zero objects.
- **SC-004**: When the main storage name belongs to another account, init
  asks for another name in the same run and saves zero names until a
  connection succeeds.
- **SC-005**: After a successful connection, a freshly formatted computer
  can reconnect with only sign-in and init, with no other local recovery
  steps.
- **SC-006**: After init, public project workflows have zero paths to cloud
  sign-in, the private project's main line has one deploy path, and both
  projects store zero long-lived cloud keys.
- **SC-007**: After a first successful init, the live account contains every
  step 1 object in the inventory and zero later-step objects created by
  this feature.
- **SC-008**: An operator can finish a first-time init, including reviewing
  the missing list and answering yes, in one sitting without editing cloud
  objects by hand.

## Assumptions

- The operator already has a cloud account and can complete local sign-in.
- The private project exists before the first init.
- The alert email and spending limit are never written to the public project.
- The Region `us-east-1` remains the proposed working default from the
  constitution.
- The unique ending on the default storage name is stable for the same
  account, so reconnect can rebuild the default name.
- Init asks for an alert email address and a monthly spending limit on first
  run if those values are not already stored, then reuses the stored values.
- The catalog service in the chosen Region is available to the account;
  this feature prepares it for later databases and tables and does not
  create example dataset tables.
- Loader, queue, and large-file objects created in this feature are the
  empty or placeholder runtime pieces. File matching, upload, and load
  behavior belong to later features.
- The public project template for the private project is proposed and is
  included as part of this feature's done-when for keyless deploy.
- Comparison and creation by the infrastructure tool, with the record kept
  in shared storage, is proposed.
- Later-step objects named in the blueprint layout table stay out of this
  feature even if they appear on the full architecture diagram.
