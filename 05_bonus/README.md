# B4 concurrent booking

Run `python3 05_bonus/concurrency.py` from the project root. It seeds a temporary SQLite database, opens two independent SQLite sessions, and races both for one doctor and time slot.

The first session holds an immediate writer reservation. The second still reads committed state, then gets `SQLITE_BUSY` when it attempts to start its write while the first writer holds the reservation. Once it retries, the duplicate-slot guard sees the newly committed booking and rolls back. The unique doctor-and-time constraint provides a database-level backstop. The demo checks that only one appointment and one quote remain.
