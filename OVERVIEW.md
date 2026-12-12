# MediTrack — Project Overview

MediTrack is a hybrid-database demonstration for a fictional clinic in Alexandria, built as the DS 411 final project. It splits one clinic system across two stores: **SQLite** owns clinic operations (patients, scheduling, prescriptions, billing), **MongoDB** owns clinical visit records, and **Python** joins the two for a doctor-facing “morning list.” A separate **PostgreSQL 17** database is used only to exercise real role grants and scoped functions that SQLite cannot demonstrate.

This is a deeper companion to `README.md`: it explains what each part is for, how a request moves through the system, and where to start reading or changing the code.

## At a glance

| Question | Short answer |
| --- | --- |
| What is it? | A runnable course project showing relational design, document design, cross-store integration, transactions, concurrency, and access control. |
| Who is it for? | The DS 411 submission and anyone learning how SQL and document databases can cooperate. It is not a production clinic system. |
| Main entry point | `scripts/demo.py`, normally run through Docker Compose. |
| Operational store | SQLite 3.37+ database created from `02_sql/schema.sql`, `data.sql`, and `security.sql`. |
| Clinical store | MongoDB 8 collection `meditrack.medical_records`, one document per completed visit. |
| Role demo | PostgreSQL 17 scratch database populated by `02_sql/grants.sql`. |
| Runtime | Python 3.12 with `pymongo` and `psycopg`; `mongosh` for the MongoDB scripts; Docker for the full demo. |
| Seed scale | 4 departments, 8 doctors, 52 patients, 150 appointments, 15 medications, and 105 completed visits. |
| Verification | The demo asserts query results, invariants, cross-store links, role denials, and concurrency behavior, then writes an evidence JSON file. |

## Architecture

```text
                         Docker Compose network
  ┌─────────────┐   ┌────────────────────────────────┐   ┌─────────────────┐
  │  MongoDB 8  │◀──│  app (python:3.12-slim)         │──▶│  PostgreSQL 17  │
  │  meditrack  │   │  scripts/demo.py                │   │  meditrack_     │
  └─────────────┘   │   ├─ scripts/sqlite_demo.py     │   │  grants         │
                    │   ├─ 04_hybrid/integration.py   │   └─────────────────┘
                    │   ├─ 05_bonus/concurrency.py    │
                    │   └─ scripts/verify_roles.py    │
                    └───────────────┬─────────────────┘
                                    │
                                    ▼
                           temporary SQLite file
                           (clinic.db during the run)
```

`compose.yaml` starts three services. MongoDB and PostgreSQL use `tmpfs` data directories, so the demo is isolated and disposable. The `app` service waits for both health checks, then runs `scripts/demo.py`. The Dockerfile builds the app on `python:3.12-slim`, copies the `mongosh` binary from the official MongoDB image, installs the pinned Python requirements, and runs as a non-root user.

The important detail is that the app is the orchestrator, not a web server. It creates a temporary SQLite database, runs the SQL and MongoDB exercise scripts, checks their results, and exits with a status code that Compose uses as the demo result.

## What owns what

| Store | Data it owns | Why |
| --- | --- | --- |
| SQLite | Departments, doctors, patients, appointments, medications, prescriptions, bills, payments, research IDs, audit log | These are structured operational facts with clear relationships and money or scheduling rules. |
| MongoDB | `medical_records` documents for completed visits | A visit is usually read and amended as a unit. Embedding vitals, diagnoses, and labs avoids joins and lets one visit update atomically. |
| PostgreSQL | Isolated `clinic` and `staff` fixtures plus roles, views, and functions | SQLite has no per-user `GRANT` system. PostgreSQL makes the equivalent role design executable and testable on a role-capable engine. |

### The cross-store link

`appointment_id` is the logical foreign key between SQLite and MongoDB. It is not enforced by either database.

- `scripts/sqlite_demo.py::export_visits` queries SQLite for completed appointments and writes a manifest containing `appointment_id`, `patient_id`, `doctor_id`, `visit_date`, and `specialty`.
- `03_mongodb/insert_data.js` reads that manifest from `MEDITRACK_VISITS` and creates one clinical document per visit.
- `scripts/demo.py::reconcile` reads the MongoDB documents back and compares the same tuple set against SQLite. Any missing, extra, or mismatched visit fails the demo.

MongoDB also carries the numeric `patient_id` and `doctor_id` so the two stores can be joined, but it does not receive names, phone numbers, national IDs, or other direct identifiers from SQLite.

## Relational design

The core schema is eight `STRICT` tables in `02_sql/schema.sql`:

- `departments` → `doctors` → `appointments`
- `patients` → `appointments`
- `appointments` → `prescriptions` → `medications`
- `appointments` → `bills` → `payments`

`02_sql/security.sql` adds `patient_research_ids` and `audit_log`. The model is normalized so department fees and doctor details are not repeated on every appointment. A bill stores the amount quoted at booking, which is a transaction-time fact: a later department fee change does not rewrite an issued quote.

Conventions worth knowing:

- Money is stored as integer hundredths of EGP (`*_cents`), never floating point.
- Appointment timestamps are UTC text in `YYYY-MM-DD HH:MM:SS` form.
- Foreign keys are declared, but SQLite requires `PRAGMA foreign_keys = ON` on every connection.
- `STRICT` tables and `CHECK` constraints reject malformed national IDs, dates, statuses, blood types, and non-positive money values.
- Indexes cover the common access paths: appointments by patient, appointments by status and time, prescriptions by appointment, and payments by bill.

### Business rules enforced by triggers

The schema does more than store rows; it encodes the visit and billing lifecycle:

| Event | Effect |
| --- | --- |
| Booking (`T1`) | Insert a `Scheduled` appointment and an `Unpaid` bill quote for the doctor’s current department fee. |
| Completion | Create a bill if the visit was inserted directly as `Completed`; otherwise preserve the quote already created at booking. |
| Cancellation or no-show | Delete the unpaid quote attached to the appointment. |
| Prescription | Only allowed when the appointment is `Completed`. |
| Payment | Allowed only for a completed visit, cannot exceed the outstanding balance, and updates the bill status in the same transaction. |
| Payment ledger | Entries are immutable: updates and deletes are rejected. |
| Patient update/delete | `audit_log` records old and new JSON values. |
| New patient | A stable 32-character research ID is assigned automatically. |

A few guards are intentionally defensive. For example, triggers also reject duplicate patient or appointment IDs on `INSERT OR REPLACE`, because SQLite’s delete hooks depend on connection settings that are easy to overlook.

## Document design

`01_design/mongo_schema.md` and `03_mongodb/insert_data.js` define `meditrack.medical_records`:

- One document per completed SQLite appointment, with a unique `appointment_id` index.
- Embedded `vitals`, `diagnoses`, `lab_results`, and `notes`.
- Specialty-specific embedded sections: `ecg` for Cardiology, `growth` for Pediatrics, and `skin_exam` for Dermatology.
- An optional `follow_up_date`, used by the M6 update exercise.

The collection has a `$jsonSchema` validator that requires the core fields, constrains BSON types, checks ICD-10-style diagnosis codes, requires ECG data for Cardiology visits, and requires growth data for Pediatrics visits. The design keeps a visit atomic while avoiding an ever-growing single document per patient. `M8` adds a `{ patient_id: 1, visit_date: -1 }` index and compares the query plan before and after it.

The MongoDB seed is idempotent: `insert_data.js` skips `appointment_id` values that already exist, so rerunning the demo against a warm MongoDB does not duplicate visits.

## Key flows

### 1. The full verification run

`scripts/demo.py::capture_evidence` is the main path. In order, it:

1. Creates a temporary SQLite database and applies `schema.sql`, `data.sql`, and `security.sql`.
2. Runs `fixture_counts` to check seed minima, foreign-key integrity, completed-visit/bill agreement, status coverage, and research-view age bands.
3. Runs `run_queries`, which parses the `-- Qn` markers in `02_sql/queries.sql` and executes Q1–Q15.
4. Exports completed visits to a JSON manifest.
5. Copies the untouched seed database to a separate file for transaction and audit demonstrations, so H1 still sees the original data.
6. Runs `insert_data.js`, `queries.js`, `aggregations.js`, and `security.js` through `mongosh`, collecting the `EVIDENCE` lines they print.
7. Reconciles SQLite completed visits against MongoDB documents.
8. Runs H1 directly and through the `04_hybrid/integration.py` CLI, requiring both results to match.
9. Runs the transaction and audit demonstrations on the copied SQLite database.
10. Runs the B4 concurrency race on the same copy.
11. Checks MongoDB and PostgreSQL role permissions with `scripts/verify_roles.py`.
12. Writes everything to `meditrack-evidence.json`, which `scripts/build_report.py` can turn into the report.

The script is both a demo and an integration test. It uses assertions rather than a separate unit-test suite; a failing assertion stops the container with a non-zero exit code.

### 2. H1: the doctor’s morning list

`04_hybrid/integration.py` implements the hybrid query.

1. SQLite runs `UPCOMING_APPOINTMENTS` for `Scheduled` appointments in the half-open window from `as_of` to `as_of + 7 days`, ordered by time.
2. Python collects the distinct `patient_id` values from those bookings.
3. MongoDB aggregates only those patients: match visits at or before `as_of`, unwind `lab_results`, keep `HbA1c` entries, sort by patient and newest visit, take the first result per patient, then keep values `>= 6.5`.
4. Python joins the qualifying patients back to the appointment rows and prints the list, or emits JSON with `--json`.

The “latest” detail matters: a patient with an older high HbA1c but a newer normal result is excluded. The demo asserts exactly that with patient 2, while patient 1 remains in the result with 7.4%.

The SQLite connection is opened read-only with `mode=ro`. MongoDB is read through the authorized clinical-reader URI. The query is cross-store and intentionally has no distributed transaction; it is a read-time join over two independently consistent stores.

### 3. Booking, completion, and payment

`02_sql/transactions.sql` contains two transaction templates, and `scripts/sqlite_demo.py` binds their parameters:

- **T1 — booking:** `BEGIN IMMEDIATE`, insert the appointment, insert the bill quote, then commit. A duplicate doctor/time pair raises `IntegrityError` and rolls the whole transaction back.
- **T2 — payment:** insert a payment row inside `BEGIN IMMEDIATE`; the `payments_update_bill` trigger flips the bill from `Unpaid` to `Paid` only when collected payments equal the bill amount.

`demonstrate_transactions` exercises the full lifecycle: book, reject a double booking, reject payment before completion, complete the visit, accept a partial payment, reject an overpayment, accept the final payment, then verify that the bill cannot be deleted or replaced and that cancellation releases a quote.

### 4. B4: concurrent booking

`05_bonus/concurrency.py` races two independent connections for the same doctor and time slot:

- The first session starts an immediate write transaction and holds it.
- The second session reads committed state (still zero bookings), then attempts `BEGIN IMMEDIATE` and receives `SQLITE_BUSY`.
- The first session then commits, and the second session’s retry hits the duplicate-slot trigger and the unique `(doctor_id, starts_at)` constraint.

The demo asserts that exactly one appointment and one bill remain. This shows both application-level serialization and a database-level uniqueness backstop.

## Access control

The project demonstrates three different security models.

**SQLite** uses views for reporting projections: `v_reception`, `v_doctor_patients`, `v_accounting`, and `v_research_patients`. `patient_research_ids` replaces direct identifiers with a random research key, and `audit_log` captures patient updates and deletes. SQLite views are not a substitute for file permissions; `02_sql/security.sql` explicitly notes that the base database file and backups must remain administrator-only.

**MongoDB** uses collection-level read-only roles and views:

- `clinical_readonly` can `find` the base `medical_records` collection.
- `research_readonly` can read only the `research_visits` view, which exposes specialty, visit month, diagnosis codes, and lab flags.
- Each doctor gets a per-doctor view and read-only role; `demo_doctor_1` can see only doctor 1’s visits and cannot read the base collection or another doctor’s view.

**PostgreSQL** is the real role/`GRANT` demonstration. `02_sql/grants.sql` creates `clinic` and `staff` schemas, four application roles, security-barrier views, and `SECURITY DEFINER` functions:

- Reception can book and cancel appointments through functions, but cannot read accounting or raw payments.
- A doctor can see their own patients and write a prescription only for their own completed visit.
- Accounting can read the billing view and record a payment atomically, but cannot read raw patients or the audit log.
- Research can read five approved columns and is denied identity mapping, audit data, and all writes.

`scripts/verify_roles.py` checks both allowed and denied operations. Denials are asserted, not just logged. The script applies the PostgreSQL grant script inside an outer rollback so repeated verification does not leave roles behind.

## Repository map

| Path | What to read it for |
| --- | --- |
| `01_design/ERD.png` | Crow’s Foot ERD for the relational model. |
| `01_design/mongo_schema.md` | Document shape, embedding rationale, indexes, and privacy notes. |
| `02_sql/schema.sql` | Tables, constraints, indexes, and the billing/visit triggers. |
| `02_sql/data.sql` | Synthetic seed data and the relative-date appointment schedule. |
| `02_sql/queries.sql` | Q1–Q15, from basic filters to CTEs and a window function. |
| `02_sql/transactions.sql` | T1 booking and T2 payment templates. |
| `02_sql/security.sql` | SQLite views, research IDs, and audit triggers. |
| `02_sql/grants.sql` | PostgreSQL roles, security-barrier views, and scoped functions. |
| `03_mongodb/insert_data.js` | M1 seed, validator, unique index, and synthetic clinical details. |
| `03_mongodb/queries.js` | M2–M8 queries, update, and index-plan comparison. |
| `03_mongodb/aggregations.js` | A1–A3 aggregation pipelines. |
| `03_mongodb/security.js` | MongoDB views, roles, and demo users. |
| `04_hybrid/integration.py` | H1 morning-list query and CLI. |
| `05_bonus/concurrency.py` | B4 two-session booking race. |
| `scripts/demo.py` | End-to-end orchestration and assertions. |
| `scripts/sqlite_demo.py` | SQLite initialization, query runner, transaction/audit demos, manifest export. |
| `scripts/verify_roles.py` | Positive and negative MongoDB/PostgreSQL permission checks. |
| `scripts/build_erd.py`, `scripts/build_report.py` | Regenerate the design image and PDF report from source/evidence. |
| `compose.yaml`, `Dockerfile` | Service topology and the runnable app image. |
| `.github/workflows/publish-image.yml` | Manual release workflow: verify the image, push it to GHCR, compare digests. |
| `contribution.md` | Team ownership and peer-review assignments. |

### Exercise codes

| Code | Meaning |
| --- | --- |
| Q1–Q15 | SQLite query exercises. |
| T1–T2 | SQLite transactions: booking and payment. |
| M1–M8 | MongoDB seed, queries, update, and index exercise. |
| A1–A3 | MongoDB aggregation pipelines. |
| H1 | Hybrid Python query. |
| B4 | Bonus concurrency demonstration. |

## Getting started

### Full demo with Docker

From the project root:

```sh
docker compose up --build --abort-on-container-exit --exit-code-from app
docker compose cp app:/tmp/meditrack-evidence.json ./meditrack-evidence.json
docker compose down
```

The app seeds both databases, runs the exercises, verifies the results, prints the morning list, and writes the evidence file. Compose databases use temporary storage, so `down` discards their data intentionally.

To use the published image instead of building locally:

```sh
docker pull ghcr.io/mohamed2ze/meditrack:latest
MEDITRACK_IMAGE=ghcr.io/mohamed2ze/meditrack:latest \
  docker compose up --no-build --abort-on-container-exit --exit-code-from app
```

Default Compose credentials are for the synthetic demo and can be overridden with the environment variables listed in `compose.yaml`.

### Run H1 directly

Install the pinned Python requirements, initialize SQLite, seed MongoDB with the same completed visits, and set the clinical-reader URI:

```sh
python3 -m pip install -r requirements.txt
export MEDITRACK_MONGO_URI='mongodb://demo_clinical:PASSWORD@MONGODB_HOST:27017/meditrack'
python3 04_hybrid/integration.py --sqlite clinic.db --as-of 2026-12-12T09:00:00+00:00
```

Use `--json` for machine-readable output. `--as-of` must include a time zone; it controls both the seven-day window and the “no future visits” cutoff. Compose does not publish MongoDB’s port to the host, so use a MongoDB instance you have exposed or started separately, or run H1 inside the Compose network.

### Initialize SQLite locally

```sh
sqlite3 clinic.db < 02_sql/schema.sql
sqlite3 clinic.db < 02_sql/data.sql
sqlite3 clinic.db < 02_sql/security.sql
```

Keep `PRAGMA foreign_keys = ON` for every subsequent connection. The seed dates are relative to the day you run it, so results and the H1 window depend on the run date.

### Run the bonus and package the submission

```sh
python3 05_bonus/concurrency.py          # self-contained; seeds its own temporary SQLite DB
python3 scripts/package_submission.py    # writes MediTrack.zip; requires report.pdf to exist
```

### Regenerate the report

```sh
python3 scripts/demo.py --evidence /tmp/meditrack-evidence.json
python3 scripts/build_report.py /tmp/meditrack-evidence.json
```

`report.pdf` is a generated build artifact and is gitignored. Regenerating it needs the full verification pipeline plus `reportlab`; `scripts/build_erd.py` needs Pillow. The `package_submission.py` script expects `report.pdf` to be present.

## Gotchas and limitations

- **Ephemeral services.** MongoDB and PostgreSQL use `tmpfs`. Restarting or removing the containers loses their data; that is deliberate for a repeatable demo.
- **Date-sensitive seed.** Appointment dates are generated relative to `datetime('now')`, and H1 uses the current UTC time unless `--as-of` is supplied. A stale database can produce a different morning list.
- **Cross-store consistency is application-level.** There is no two-phase commit. The export manifest, `reconcile`, and the unique `appointment_id` index are the consistency mechanism.
- **SQLite security is not per-user.** The views are reporting projections; anyone with the database file can read it. The report and `security.sql` call this out.
- **M6 writes to MongoDB.** The query/aggregation exercise is mostly read-only, but M6 pushes a lab result and sets `follow_up_date`. The seed is written to tolerate reruns, and M8’s index creation is idempotent.
- **`scripts/demo.py` is not standalone.** Outside Compose it needs MongoDB, PostgreSQL, `mongosh`, and the environment variables that point at them. `04_hybrid/integration.py` needs an initialized SQLite file and `MEDITRACK_MONGO_URI`.
- **No unit-test suite.** Verification is the integration demo plus the manual release workflow. The workflow is `workflow_dispatch` only, runs on a self-hosted runner on the default branch, builds and verifies the image, then pushes `:<sha>` and `:latest` to GHCR and checks that the digests match.
- **Generated files are excluded.** `report.pdf`, `MediTrack.zip`, `meditrack-evidence.json`, `*.db`, and `Healthcare-Proj-Req.pdf` are gitignored.
- **Synthetic data only.** Names, phones, national IDs, clinical notes, and vitals are fabricated for the course demo.

## Where to start reading

- **New to the project:** run the Compose demo, then read `02_sql/schema.sql` and `04_hybrid/integration.py`. Those two files explain most of the system’s behavior.
- **Changing scheduling or billing:** read the triggers in `02_sql/schema.sql`, then `02_sql/transactions.sql` and `scripts/sqlite_demo.py::demonstrate_transactions`. Rerun the demo after every trigger change.
- **Changing the clinical record:** start with `01_design/mongo_schema.md`, then `03_mongodb/insert_data.js` (validator and seed) and `03_mongodb/queries.js` (M2–M8).
- **Changing H1:** `04_hybrid/integration.py::morning_list` plus the H1 assertions in `scripts/demo.py::capture_evidence`.
- **Changing permissions:** `02_sql/security.sql`, `02_sql/grants.sql`, `03_mongodb/security.js`, and `scripts/verify_roles.py` together. The verification script is the executable specification of who may do what.

## Team and assignment context

`contribution.md` records the workstream ownership and peer-review coverage for the three team members:

| Member | Workstream |
| --- | --- |
| Mohamed Amin | SQL architecture: ERD, normalization, SQLite schema, seed, queries, transactions, H1, B4. |
| Wafaa samir Aboudief | NoSQL engineering: MongoDB schema, seed, queries, aggregations, indexes. |
| Abdallah Mostafa | Security and integration: views, grants, audit, research projection. |

The implementation is AI-assisted, as stated in `contribution.md`. The generated `report.pdf` contains the design write-up, captured query results, privacy analysis, and lessons; this file focuses on navigating and running the repository.
