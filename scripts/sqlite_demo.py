"""Initialize and exercise SQLite through the submitted SQL scripts."""

from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "02_sql"


def connect(path):
    con = sqlite3.connect(path, timeout=5, isolation_level=None)
    con.execute("PRAGMA foreign_keys = ON")
    con.row_factory = sqlite3.Row
    return con


def statements(script):
    candidate = ""
    for line in script.splitlines(keepends=True):
        candidate += line
        if sqlite3.complete_statement(candidate):
            yield candidate
            candidate = ""
    if any(line.strip() and not line.lstrip().startswith("--") for line in candidate.splitlines()):
        raise ValueError("Incomplete SQL statement")


def run_marked_script(path, pattern):
    blocks = re.split(pattern, path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return {label: list(statements(body)) for label, body in zip(blocks[1::2], blocks[2::2])}


@contextmanager
def immediate(con):
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def create_database(path):
    if path.exists():
        raise FileExistsError(f"Refusing to replace {path}")
    with closing(connect(path)) as con:
        for name in ("schema", "data", "security"):
            con.executescript((SQL / f"{name}.sql").read_text(encoding="utf-8"))


def run_queries(con):
    queries = run_marked_script(SQL / "queries.sql", r"^-- (Q\d+) \|[^\n]*\n")
    evidence = {}
    for label, commands in queries.items():
        for command in commands:
            cursor = con.execute(command)
            if cursor.description is not None:
                rows = [list(row) for row in cursor]
                assert rows, f"{label} returned no rows"
                evidence[label] = {
                    "columns": [field[0] for field in cursor.description],
                    "count": len(rows), "rows": rows,
                }
    assert len(evidence) == 15
    return evidence


def book(con, patient_id, doctor_id, starts_at, *, after_begin=None):
    parameters = {"patient_id": patient_id, "doctor_id": doctor_id, "starts_at": starts_at}
    commands = run_marked_script(SQL / "transactions.sql", r"^-- (T\d+)\n")["T1"]
    with immediate(con):
        if after_begin:
            after_begin()
        appointment = con.execute(commands[0], parameters).lastrowid
        con.execute(commands[1], parameters)
    return appointment


def pay(con, bill, amount, method):
    parameters = {"bill_id": bill, "amount_cents": amount, "method": method}
    commands = run_marked_script(SQL / "transactions.sql", r"^-- (T\d+)\n")["T2"]
    with immediate(con):
        con.execute(commands[0], parameters)


def next_demo_slot():
    target = datetime.now(UTC) + timedelta(days=28)
    return target.replace(hour=16, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")


def fixture_counts(con):
    minima = {"departments": 4, "doctors": 8, "patients": 50, "appointments": 150,
              "medications": 15, "prescriptions": 100, "bills": 1, "payments": 60}
    counts = {}
    for name, minimum in minima.items():
        counts[name] = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        assert counts[name] >= minimum, f"{name} seed minimum"
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    assert con.execute("SELECT COUNT(*) FROM appointments WHERE status = 'Completed'").fetchone()[0] == counts["bills"]
    assert {row[0] for row in con.execute("SELECT DISTINCT status FROM appointments")} == {
        "Scheduled", "Completed", "Cancelled", "No-Show"}
    assert con.execute("""
        SELECT bill_id FROM payments GROUP BY bill_id HAVING COUNT(*) > 1
        """).fetchone() is not None
    assert con.execute("SELECT COUNT(*) FROM bills WHERE status = 'Unpaid'").fetchone()[0] > 0
    assert con.execute("SELECT COUNT(*) FROM bills WHERE status = 'Paid'").fetchone()[0] > 0
    assert {row[0] for row in con.execute("SELECT DISTINCT age_band FROM v_research_patients")} == {
        "0–17", "18–39", "40–59", "60+"}
    return counts


def confirm_rejected(con, statement, values=()):
    try:
        con.execute(statement, values)
    except sqlite3.IntegrityError:
        return
    raise AssertionError(f"SQLite accepted an invalid statement: {statement}")


def demonstrate_transactions(con):
    starts_at = next_demo_slot()
    appointment = book(con, 1, 8, starts_at)
    bill, amount, quote_status = con.execute(
        "SELECT bill_id, amount_cents, status FROM bills WHERE appointment_id = ?", (appointment,)
    ).fetchone()
    before = tuple(con.execute("SELECT (SELECT COUNT(*) FROM appointments), (SELECT COUNT(*) FROM bills)").fetchone())
    try:
        book(con, 2, 8, starts_at)
    except sqlite3.IntegrityError as error:
        duplicate_error = str(error)
    else:
        raise AssertionError("Double booking committed")
    after = tuple(con.execute("SELECT (SELECT COUNT(*) FROM appointments), (SELECT COUNT(*) FROM bills)").fetchone())
    assert before == after and quote_status == "Unpaid" and not con.in_transaction

    # Payments apply to completed visits. Completion preserves the amount quoted at booking.
    confirm_rejected(con, "INSERT INTO payments (bill_id, amount_cents, method) VALUES (?, 1, 'Card')", (bill,))
    con.execute("UPDATE appointments SET status = 'Completed' WHERE appointment_id = ?", (appointment,))
    pay(con, bill, amount // 2, "Cash")
    partial_status = con.execute("SELECT status FROM bills WHERE bill_id = ?", (bill,)).fetchone()[0]
    try:
        pay(con, bill, amount, "Card")
    except sqlite3.IntegrityError as error:
        payment_error = str(error)
    else:
        raise AssertionError("Overpayment committed")
    partial_count = con.execute("SELECT COUNT(*) FROM payments WHERE bill_id = ?", (bill,)).fetchone()[0]
    assert partial_count == 1 and not con.in_transaction
    pay(con, bill, amount - amount // 2, "Card")
    final_status, paid, payments = con.execute("""
        SELECT b.status, SUM(p.amount_cents), COUNT(p.payment_id)
        FROM bills AS b JOIN payments AS p USING (bill_id) WHERE b.bill_id = ?
        """, (bill,)).fetchone()
    assert partial_status == "Unpaid" and final_status == "Paid" and paid == amount and payments == 2
    confirm_rejected(con, "DELETE FROM bills WHERE bill_id = ?", (bill,))
    confirm_rejected(con, "INSERT OR REPLACE INTO bills (bill_id, appointment_id, amount_cents) VALUES (?, ?, ?)",
                     (bill, appointment, amount))
    booked_to_cancel = book(con, 2, 7, starts_at)
    con.execute("UPDATE appointments SET status = 'Cancelled' WHERE appointment_id = ?", (booked_to_cancel,))
    assert con.execute("SELECT bill_id FROM bills WHERE appointment_id = ?", (booked_to_cancel,)).fetchone() is None
    return {
        "T1": {"appointment": appointment, "bill": bill, "quote_status": quote_status, "cents": amount,
               "duplicate_error": duplicate_error, "before": before, "after": after},
        "T2": {"partial_status": partial_status, "overpayment_error": payment_error,
               "payments_after_rollback": partial_count, "paid_cents": paid,
               "final_status": final_status, "final_payment_count": payments},
    }


def demonstrate_audit(con):
    patient = con.execute("""
        SELECT p.patient_id, p.phone, r.research_id FROM patients AS p
        JOIN patient_research_ids AS r USING (patient_id)
        WHERE NOT EXISTS (SELECT 1 FROM appointments AS a WHERE a.patient_id = p.patient_id)
        ORDER BY p.patient_id DESC LIMIT 1
        """).fetchone()
    patient_id, phone, research_id = tuple(patient)
    con.execute("UPDATE patients SET phone = ? WHERE patient_id = ?", ("00012345678", patient_id))
    stable = con.execute("SELECT research_id FROM patient_research_ids WHERE patient_id = ?", (patient_id,)).fetchone()[0]
    assert stable == research_id and len(research_id) == 32
    remaining = con.execute("SELECT patient_id FROM patients WHERE patient_id = ?", (patient_id,)).fetchone()
    assert remaining is not None
    con.execute("DELETE FROM patients WHERE patient_id = ?", (patient_id,))
    rows = con.execute("""
        SELECT action, old_values, new_values, occurred_at FROM audit_log
        WHERE table_name = 'patients' AND record_id = ? ORDER BY audit_id
        """, (patient_id,)).fetchall()
    assert len(rows) == 2 and rows[0]["action"] == "UPDATE" and rows[1]["action"] == "DELETE"
    assert json.loads(rows[0]["old_values"])["phone"] == phone
    assert json.loads(rows[0]["new_values"])["phone"] == "00012345678" and rows[1]["new_values"] is None
    assert con.execute("SELECT 1 FROM patient_research_ids WHERE patient_id = ?", (patient_id,)).fetchone() is None
    return {
        "record_id": patient_id, "events": [
            {"action": row["action"], "old_phone": json.loads(row["old_values"])["phone"],
             "new_phone": json.loads(row["new_values"])["phone"] if row["new_values"] else None,
             "timestamp": row["occurred_at"]}
            for row in rows
        ],
    }


def export_visits(con, manifest):
    rows = con.execute("""
        SELECT a.appointment_id, a.patient_id, a.doctor_id,
               strftime('%Y-%m-%dT%H:%M:%SZ', a.starts_at) AS visit_date, d.specialty
        FROM appointments AS a JOIN doctors AS d USING (doctor_id)
        WHERE a.status = 'Completed' ORDER BY a.appointment_id
        """)
    fixtures = [dict(row) for row in rows]
    manifest.write_text(json.dumps(fixtures), encoding="utf-8")
    return fixtures
