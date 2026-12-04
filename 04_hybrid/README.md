# Run the hybrid query

![The H1 morning-list data flow](../docs/images/morning-list.png)

From the project root, run the full demo to initialize both stores, verify their relationships, and print H1.

```sh
docker compose up --build --abort-on-container-exit --exit-code-from app
```

To run H1 directly against an existing initialized SQLite database and MongoDB server, install the pinned runtime requirements. Set `MEDITRACK_MONGO_URI` to the authorized medical-record reader's connection URI, then run the Python CLI.

```sh
python3 -m pip install -r requirements.txt
python3 04_hybrid/integration.py --sqlite /path/to/clinic.db
```

Use `--json` for machine-readable rows or `--as-of 2026-12-04T09:00:00+00:00` to replay a reference time against a corresponding snapshot. The query starts at that time, ends before seven days later, and ignores visit records after the reference time. SQL yields the candidates. MongoDB filters to those patient IDs, chooses each candidate's latest HbA1c, and applies the threshold to that latest reading. Python joins the qualified results back to appointment rows.

The relational database can also be initialized locally with `scripts/sqlite_demo.py` functions or with SQLite 3.37+ by reading `schema.sql`, `data.sql`, and `security.sql` in that order. Enable `PRAGMA foreign_keys = ON;` for every SQLite session.
