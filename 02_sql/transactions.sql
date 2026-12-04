PRAGMA foreign_keys = ON;

-- T1: the CLI binds :patient_id, :doctor_id, :starts_at and executes these two statements
-- inside BEGIN IMMEDIATE / COMMIT. A failed statement triggers explicit ROLLBACK.
-- BEGIN IMMEDIATE;
-- T1
INSERT INTO appointments (patient_id, doctor_id, starts_at)
VALUES (:patient_id, :doctor_id, :starts_at);
INSERT INTO bills (appointment_id, amount_cents)
SELECT a.appointment_id, dep.visit_fee_cents
FROM appointments AS a JOIN doctors AS d USING (doctor_id) JOIN departments AS dep USING (department_id)
WHERE a.appointment_id = last_insert_rowid();
-- COMMIT;

-- T2: bind :bill_id, :amount_cents, :method. The same transaction executes the status
-- update through payments_update_bill. Partial payments leave the bill Unpaid.
-- BEGIN IMMEDIATE;
-- T2
INSERT INTO payments (bill_id, amount_cents, method)
VALUES (:bill_id, :amount_cents, :method);
-- COMMIT;
