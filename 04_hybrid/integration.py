"""H1: combine the next seven days of bookings with each patient's latest HbA1c."""

import argparse
from contextlib import closing
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import sqlite3

from pymongo import MongoClient
from pymongo.errors import PyMongoError


UPCOMING_APPOINTMENTS = """
SELECT p.patient_id, p.first_name || ' ' || p.last_name AS patient,
       a.starts_at, d.full_name AS doctor
FROM appointments AS a JOIN patients AS p USING (patient_id)
JOIN doctors AS d USING (doctor_id)
WHERE a.status = 'Scheduled' AND a.starts_at >= ? AND a.starts_at < ?
ORDER BY a.starts_at, a.appointment_id
"""


def morning_list(db_path, records, as_of):
    """Return reported rows and the number of SQL candidate patients."""
    as_of = as_of.astimezone(UTC)
    end = as_of + timedelta(days=7)
    sql_parameters = (as_of.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S"))
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        con.execute("PRAGMA foreign_keys = ON")
        con.row_factory = sqlite3.Row
        bookings = con.execute(UPCOMING_APPOINTMENTS, sql_parameters).fetchall()

    patient_ids = sorted({row["patient_id"] for row in bookings})
    if not patient_ids:
        return [], 0

    latest_hba1c = records.aggregate([
        {"$match": {"patient_id": {"$in": patient_ids}, "visit_date": {"$lte": as_of}, "lab_results.test": "HbA1c"}},
        {"$unwind": {"path": "$lab_results", "includeArrayIndex": "lab_index"}},
        {"$match": {"lab_results.test": "HbA1c"}},
        {"$sort": {"patient_id": 1, "visit_date": -1, "appointment_id": -1, "lab_index": -1}},
        {"$group": {"_id": "$patient_id", "latest_hba1c": {"$first": "$lab_results.value"}}},
        {"$match": {"latest_hba1c": {"$gte": 6.5}}},
    ])
    values = {row["_id"]: row["latest_hba1c"] for row in latest_hba1c}
    return [
        {"patient": row["patient"], "appointment_utc": row["starts_at"],
         "doctor": row["doctor"], "latest_hba1c": float(values[row["patient_id"]])}
        for row in bookings if row["patient_id"] in values
    ], len(patient_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=Path("meditrack.db"))
    parser.add_argument("--as-of", help="ISO 8601 reference time with a time zone. Defaults to now.")
    parser.add_argument("--json", action="store_true", help="Print the H1 rows as JSON.")
    args = parser.parse_args()
    uri = os.environ.get("MEDITRACK_MONGO_URI")
    if not uri:
        parser.error("set MEDITRACK_MONGO_URI to a clinical read-only MongoDB connection URI")
    try:
        as_of = datetime.fromisoformat(args.as_of) if args.as_of else datetime.now(UTC)
        if as_of.tzinfo is None:
            parser.error("--as-of must include a time zone")
        with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
            rows, candidates = morning_list(args.sqlite, client.meditrack.medical_records, as_of)
    except ValueError:
        parser.error("--as-of must be a valid ISO 8601 time with a time zone")
    except (sqlite3.Error, PyMongoError) as error:
        parser.exit(1, f"H1 database error ({type(error).__name__}). Check access and service health.\n")

    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"Patient | Appointment (UTC) | Doctor | Latest HbA1c (%) [{candidates} candidate patients]")
        for row in rows:
            print(f'{row["patient"]} | {row["appointment_utc"]} | {row["doctor"]} | {row["latest_hba1c"]:.1f}')
        if not rows:
            print("No matching scheduled appointments.")


if __name__ == "__main__":
    main()
