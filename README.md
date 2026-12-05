# MediTrack

MediTrack is a DS 411 hybrid database project for a fictional clinic in Alexandria. SQLite stores clinic operations. MongoDB stores visit-level clinical records. A Python program combines the two for the doctor's upcoming appointment list.

## Architecture

![MediTrack morning-list data flow between SQLite, Python, and MongoDB](docs/images/morning-list.png)

SQLite finds patients with upcoming appointments. MongoDB returns the most recent HbA1c for those patients, and Python combines the qualifying results. PostgreSQL exercises the role grants against a separate demo database.

## Run the demo

Use Docker Engine with Docker Compose and run from the project root.

```sh
docker compose up --build --abort-on-container-exit --exit-code-from app
docker compose cp app:/tmp/meditrack-evidence.json ./meditrack-evidence.json
docker compose down
```

The app creates an isolated SQLite seed, initializes MongoDB, runs the numbered exercises, checks the completed-visit links, and demonstrates account permissions using PostgreSQL 17 and MongoDB 8. Both service databases use temporary storage on a private Compose network. The demo exits when verification completes and prints the doctor's list. Default credentials in Compose are for this synthetic demo. They can be overridden with the corresponding environment variables.

Pull the public image before starting Compose. GitHub Container Registry allows anonymous pulls for this package.

```sh
docker pull ghcr.io/mohamed2ze/meditrack:latest
MEDITRACK_IMAGE=ghcr.io/mohamed2ze/meditrack:latest docker compose up --no-build --abort-on-container-exit --exit-code-from app
```

## Relational design

![Crow’s Foot entity relationship diagram for the MediTrack SQLite database](01_design/ERD.png)

The appointment connects the patient and doctor to prescriptions and billing. The visit identifier also links each completed appointment to its MongoDB document.

## Project files

| Path | Contents |
| --- | --- |
| `01_design/` | Crow's Foot ERD and clinical document design |
| `02_sql/` | SQLite schema, seed, Q1–Q15, transactions, role views, audit, and PostgreSQL grants |
| `03_mongodb/` | Seed, M1–M8, A1–A3, and MongoDB security |
| `04_hybrid/` | H1 Python CLI and run instructions |
| `05_bonus/` | B4 concurrent booking demo |
| `report.pdf` | Design, captured results, privacy analysis, and lessons |
| `contribution.md` | Team roster, assigned review coverage, and signature lines |

The fixtures are synthetic. Appointment times are in UTC, seed dates follow the UTC run date, and all relational money values are integer hundredths of EGP. Booking creates an unpaid quote in T1. Completing the visit preserves that quote, while cancellation or a no-show releases it. Completed visits always have a bill. Payments are applied after completion, and the final payment settles the balance.

## Package the submission

```sh
python3 scripts/package_submission.py --team XX
```

Replace `XX` with the assigned team number and fill in the third student's details when available. The contribution record lists each student's assigned review coverage. The brief also requires each student to personally write queries and confirm authorship and sign.

The design image and report can be rebuilt from the captured evidence with `scripts/build_erd.py` and `scripts/build_report.py`. Their Python dependencies are Pillow and ReportLab, respectively.

`report.pdf` is a generated build artifact (gitignored, like `*.zip` and `meditrack-evidence.json`); it is not edited by hand. To regenerate it you need the full verification pipeline: MongoDB and PostgreSQL running, the `mongosh` shell, and Python packages `pymongo`, `psycopg`, `psycopg2-binary`, and `reportlab`.

```sh
# Start MongoDB (with auth) and PostgreSQL, then export evidence:
python3 scripts/demo.py --evidence /tmp/meditrack-evidence.json
# Rebuild the report from that evidence:
python3 scripts/build_report.py /tmp/meditrack-evidence.json
```
`demo.py` verifies SQLite Q1–Q15 / T1–T2, MongoDB M1–M8 / A1–A3 / roles, PostgreSQL grants, the hybrid H1 query, and bonus B4, then writes the evidence JSON that `build_report.py` consumes.
