"""B4: race two independent connections for the same doctor slot."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from threading import Event
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sqlite_demo import book, connect, create_database, next_demo_slot


def race(db_path):
    first_locked = Event()
    second_started = Event()
    second_blocked = Event()
    starts_at = next_demo_slot()
    doctor_id = 6
    baseline_session = None

    def take_slot(patient_id, pause_under_lock=None):
        with closing(connect(db_path)) as con:
            start = monotonic()
            try:
                appointment = book(con, patient_id, doctor_id, starts_at, after_begin=pause_under_lock)
            except sqlite3.IntegrityError as error:
                return {"patient": patient_id, "outcome": "rolled_back", "reason": str(error),
                        "elapsed_ms": round((monotonic() - start) * 1000)}
            return {"patient": patient_id, "outcome": "committed", "appointment": appointment,
                    "elapsed_ms": round((monotonic() - start) * 1000)}

    def hold_write_lock():
        first_locked.set()
        if not second_started.wait(5) or not second_blocked.wait(5):
            raise RuntimeError("The two SQLite sessions did not overlap")

    def try_while_busy():
        nonlocal baseline_session
        if not first_locked.wait(5):
            raise RuntimeError("First session never acquired the write lock")
        second_started.set()
        with closing(connect(db_path)) as con:
            con.execute("PRAGMA busy_timeout = 50")
            baseline_session = con.execute(
                "SELECT COUNT(*) FROM appointments WHERE doctor_id = ? AND starts_at = ?",
                (doctor_id, starts_at),
            ).fetchone()[0]
            try:
                con.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
                second_blocked.set()
            else:
                con.execute("ROLLBACK")
                raise AssertionError("Second writer acquired a lock held by the first")
        return take_slot(4)

    with ThreadPoolExecutor(max_workers=2) as jobs:
        winner = jobs.submit(take_slot, 3, hold_write_lock)
        loser = jobs.submit(try_while_busy)
        outcomes = [winner.result(), loser.result()]

    with closing(connect(db_path)) as con:
        rows = con.execute("""
            SELECT COUNT(*), COUNT(b.bill_id) FROM appointments AS a
            LEFT JOIN bills AS b USING (appointment_id) WHERE a.doctor_id = ? AND a.starts_at = ?
            """, (doctor_id, starts_at)).fetchone()
    assert [record["outcome"] for record in outcomes] == ["committed", "rolled_back"]
    assert baseline_session == 0 and tuple(rows) == (1, 1)
    return {"slot": starts_at, "competing_lock": "SQLITE_BUSY", "slots_visible_before_commit": baseline_session,
            "final_appointments": rows[0], "final_bills": rows[1], "sessions": outcomes}


if __name__ == "__main__":
    import json
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="meditrack-b4-") as temporary:
        database = Path(temporary) / "clinic.db"
        create_database(database)
        print(json.dumps(race(database), indent=2))
