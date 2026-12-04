"""Run and verify the MediTrack submission against isolated databases."""

import argparse
from contextlib import closing
from datetime import UTC, datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from pymongo import MongoClient

from sqlite_demo import (
    ROOT, connect, create_database, demonstrate_audit, demonstrate_transactions, export_visits,
    fixture_counts, run_queries,
)
from verify_roles import clinical_uri, mongo_admin_uri, verify_mongo_roles, verify_postgres_roles

sys.path.insert(0, str(ROOT / "04_hybrid"))
from integration import morning_list


def execute_mongosh(script_name, env):
    command = ["mongosh", "--norc", "--quiet", mongo_admin_uri(),
               "--file", str(ROOT / "03_mongodb" / f"{script_name}.js")]
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=45, check=False)
    if result.returncode:
        output = (result.stderr + result.stdout).replace(mongo_admin_uri(), "[redacted Mongo URI]")
        raise RuntimeError(f"mongosh failed in {script_name}: {output.strip()}")
    return json.loads(next(line.removeprefix("EVIDENCE ") for line in result.stdout.splitlines()
                           if line.startswith("EVIDENCE "))) if script_name != "security" else {}


def reconcile(expected, records):
    fields = {"_id": 0, "appointment_id": 1, "patient_id": 1, "doctor_id": 1, "visit_date": 1, "specialty": 1}
    def linked_fields(record):
        return (record["appointment_id"], record["patient_id"], record["doctor_id"],
                record["visit_date"], record["specialty"])
    actual = []
    for row in records.find({}, fields).sort("appointment_id", 1):
        row["visit_date"] = row["visit_date"].strftime("%Y-%m-%dT%H:%M:%SZ")
        actual.append(linked_fields(row))
    expected_rows = [linked_fields(row) for row in expected]
    assert actual == expected_rows, "SQLite completed visits and MongoDB medical records disagree"
    return {"completed_visits": len(expected), "matching_documents": len(actual), "mismatches": 0}


def run_bonus(db_path):
    spec = importlib.util.spec_from_file_location("concurrency", ROOT / "05_bonus" / "concurrency.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.race(db_path)


def capture_evidence(workdir):
    today = datetime.now(UTC).replace(microsecond=0)
    database = workdir / "clinic.db"
    manifest = workdir / "completed_visits.json"
    create_database(database)
    with closing(connect(database)) as source:
        counts = fixture_counts(source)
        queries = run_queries(source)
        expected = export_visits(source, manifest)
        # Keep untouched seed data for hybrid verification and an isolated SQLite backup for write demos.
        copy = workdir / "transaction_demo.db"
        with closing(connect(copy)) as target:
            source.backup(target)

    env = dict(os.environ, MEDITRACK_VISITS=str(manifest), MEDITRACK_AS_OF=today.isoformat())
    mongodb = {}
    for script in ("insert_data", "queries", "aggregations", "security"):
        mongodb.update(execute_mongosh(script, env))
    assert mongodb["M1"]["visits"] >= 100 and mongodb["M1"]["patients"] >= 40
    assert mongodb["M4"]["count"] > 0 and mongodb["M4"]["count"] < mongodb["M1"]["visits"]
    assert mongodb["M6"]["record"]["lab_results"][0]["test"] == "LDL cholesterol"
    before, after = (mongodb["M8"][key] for key in ("before", "after"))
    assert before["returned"] == after["returned"] > 0 and after["docs"] < before["docs"]
    assert "COLLSCAN" in before["stages"] and "IXSCAN" in after["stages"]
    assert len(mongodb["A2"]) > 0 and len(mongodb["A3"]) > 0

    with MongoClient(clinical_uri(), serverSelectionTimeoutMS=5000) as client:
        records = client.meditrack.medical_records
        linked = reconcile(expected, records)
        rows, candidates = morning_list(database, records, today)
        assert candidates > len(rows) > 0
        # Patient 2 has an earlier high result but a normal latest result.
        assert not any(row["patient"] == "Aya Hassan" for row in rows)
        assert any(row["patient"] == "Tarek Younis" and row["latest_hba1c"] == 7.4 for row in rows)
        uri = dict(os.environ, MEDITRACK_MONGO_URI=clinical_uri())
        cli = subprocess.run(
            [sys.executable, str(ROOT / "04_hybrid" / "integration.py"), "--sqlite", str(database),
             "--as-of", today.isoformat(), "--json"], env=uri, check=True, text=True, capture_output=True, timeout=20,
        )
        assert json.loads(cli.stdout) == rows

    with closing(connect(copy)) as target:
        transactions = demonstrate_transactions(target)
        audit = demonstrate_audit(target)
    return {
        "as_of": today.isoformat(), "counts": counts, "queries": queries, "mongo": mongodb,
        "cross_store": linked, "H1": {"candidates": candidates, "matches": rows},
        "transactions": transactions, "audit": audit, "B4": run_bonus(copy),
        "mongo_roles": verify_mongo_roles(), "postgresql_roles": verify_postgres_roles(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=Path("/tmp/meditrack-evidence.json"))
    args = parser.parse_args()
    with TemporaryDirectory(prefix="meditrack-") as temporary:
        evidence = capture_evidence(Path(temporary))
    args.evidence.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Verified SQLite Q1–Q15, T1/T2, audit, and concurrency B4.")
    print(f"Verified MongoDB M1–M8, A1–A3, roles, and {evidence['cross_store']['matching_documents']} visit links.")
    print(f"Verified PostgreSQL {evidence['postgresql_roles']['server_version']} role permissions.")
    print(f"H1 returned {len(evidence['H1']['matches'])} bookings from {evidence['H1']['candidates']} candidate patients.")
    for match in evidence["H1"]["matches"]:
        print(f'  {match["patient"]} | {match["appointment_utc"]} UTC | {match["doctor"]} | HbA1c {match["latest_hba1c"]:.1f}%')
    print(f"Evidence written to {args.evidence}")


if __name__ == "__main__":
    main()
