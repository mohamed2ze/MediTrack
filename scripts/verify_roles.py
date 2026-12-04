"""Positive and negative checks against authenticated MongoDB and PostgreSQL."""

from contextlib import contextmanager
import os
from urllib.parse import quote

import psycopg
from pymongo import MongoClient
from pymongo.errors import OperationFailure

from sqlite_demo import SQL


def mongo_uri(user, password, auth_source):
    host = os.environ.get("MONGO_HOST", "mongo")
    return f"mongodb://{quote(user, safe='')}:{quote(password, safe='')}@{host}:27017/{auth_source}"


def mongo_admin_uri():
    return mongo_uri(os.environ["MONGO_ADMIN_USER"], os.environ["MONGO_ADMIN_PASSWORD"], "admin")


def clinical_uri():
    return mongo_uri("demo_clinical", os.environ["MONGO_CLINICAL_PASSWORD"], "meditrack")


def mongo_denied(operation):
    try:
        operation()
    except OperationFailure as error:
        assert error.code == 13, error
    else:
        raise AssertionError("MongoDB granted a forbidden operation")


def verify_mongo_roles():
    with MongoClient(clinical_uri(), serverSelectionTimeoutMS=5000) as client:
        records = client.meditrack.medical_records
        assert records.find_one({"appointment_id": 1}) is not None
        mongo_denied(lambda: records.update_one({"appointment_id": -1}, {"$set": {"notes": "forbidden"}}))
    researcher = mongo_uri("demo_research", os.environ["MONGO_RESEARCH_PASSWORD"], "meditrack")
    with MongoClient(researcher, serverSelectionTimeoutMS=5000) as client:
        clinic = client.meditrack
        row = clinic.research_visits.find_one()
        assert set(row) == {"specialty", "visit_month", "diagnosis_codes", "lab_flags"}
        mongo_denied(lambda: clinic.medical_records.find_one())
        mongo_denied(lambda: clinic.doctor_1_visits.find_one())
    doctor = mongo_uri("demo_doctor_1", os.environ["MONGO_DOCTOR_PASSWORD"], "meditrack")
    with MongoClient(doctor, serverSelectionTimeoutMS=5000) as client:
        clinic = client.meditrack
        own = list(clinic.doctor_1_visits.find({}, {"doctor_id": 1}))
        assert own and all(doc["doctor_id"] == 1 for doc in own)
        mongo_denied(lambda: clinic.medical_records.find_one())
        mongo_denied(lambda: clinic.doctor_2_visits.find_one())
    return {
        "clinical_reader": "read allowed; write denied",
        "research_reader": f"view fields {', '.join(sorted(row))}; raw and doctor views denied",
        "doctor_1": f"{len(own)} own visits; raw and other doctor's view denied",
    }


@contextmanager
def as_postgres_user(connection, username):
    # Each name is a local fixture role, quoted as an SQL identifier.
    with connection.transaction():
        connection.execute(psycopg.sql.SQL("SET SESSION AUTHORIZATION {}").format(psycopg.sql.Identifier(username)))
        try:
            yield
        finally:
            connection.execute("RESET SESSION AUTHORIZATION")


def pg_denied(connection, statement, *, sqlstate="42501"):
    try:
        with connection.transaction():
            connection.execute(statement)
    except psycopg.DatabaseError as error:
        assert error.sqlstate == sqlstate, error
    else:
        raise AssertionError(f"PostgreSQL granted a forbidden operation: {statement}")


def verify_postgres_roles():
    sql = (SQL / "grants.sql").read_text(encoding="utf-8")
    # Apply the whole role script inside an outer rollback to keep verification repeatable.
    body = sql.split("BEGIN;", 1)[1].rsplit("COMMIT;", 1)[0]
    with psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "postgres"),
        dbname=os.environ.get("POSTGRES_DB", "meditrack_grants"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
    ) as connection:
        connection.execute(body)
        with as_postgres_user(connection, "mt_reception_demo"):
            assert connection.execute("SELECT count(*) FROM staff.v_reception").fetchone()[0] == 2
            latest = connection.execute("SELECT staff.book_appointment(1, 1, CURRENT_TIMESTAMP)").fetchone()[0]
            connection.execute("SELECT staff.cancel_appointment(%s)", (latest,))
            assert connection.execute(
                "SELECT status FROM staff.v_reception WHERE appointment_id = %s", (latest,)
            ).fetchone() == ("Cancelled",)
            pg_denied(connection, "SELECT * FROM staff.v_accounting")
            pg_denied(connection, "SELECT * FROM clinic.payments")
        with as_postgres_user(connection, "mt_doctor_demo"):
            assert connection.execute("SELECT patient_id FROM staff.v_doctor_patients").fetchall() == [(1,)]
            connection.execute("SELECT staff.write_prescription(1, 1, 'Synthetic directions')")
            pg_denied(connection, "SELECT staff.write_prescription(2, 1, 'Forbidden')", sqlstate="P0001")
            pg_denied(connection, "SELECT * FROM staff.v_accounting")
        with as_postgres_user(connection, "mt_doctor_2_demo"):
            assert connection.execute("SELECT patient_id FROM staff.v_doctor_patients").fetchall() == [(2,)]
            pg_denied(connection, "SELECT staff.write_prescription(1, 1, 'Forbidden')", sqlstate="P0001")
        with as_postgres_user(connection, "mt_accounting_demo"):
            assert connection.execute("SELECT count(*) FROM staff.v_accounting").fetchone()[0] == 2
            connection.execute("SELECT staff.record_payment(1, 65000, 'Card')")
            assert connection.execute(
                "SELECT status, paid_cents FROM staff.v_accounting WHERE bill_id = 1"
            ).fetchone() == ("Paid", 65000)
            pg_denied(connection, "SELECT * FROM clinic.patients")
            pg_denied(connection, "SELECT * FROM clinic.audit_log")
        with as_postgres_user(connection, "mt_research_demo"):
            rows = connection.execute("SELECT * FROM staff.v_research_patients")
            assert len(rows.fetchall()) == 2
            assert {col.name for col in rows.description} == {"research_id", "age_band", "gender", "city", "blood_type"}
            pg_denied(connection, "SELECT * FROM clinic.patients")
            pg_denied(connection, "SELECT * FROM clinic.research_keys")
            pg_denied(connection, "SELECT * FROM clinic.audit_log")
            pg_denied(connection, "SELECT staff.record_payment(2, 45000, 'Card')")
        version = connection.execute("SHOW server_version").fetchone()[0]
        connection.rollback()
    return {
        "server_version": version,
        "reception": "schedule, book, cancel allowed; billing view and raw payments denied",
        "doctors": "each sees own patient; own prescription allowed; cross-doctor writes denied",
        "accounting": "bill view and atomic payment allowed; raw patients and audit denied",
        "researcher": "five approved columns; identity mapping, audit, base data and writes denied",
    }
