PRAGMA foreign_keys = ON;
BEGIN;

CREATE TABLE departments (
    department_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    visit_fee_cents INTEGER NOT NULL CHECK (visit_fee_cents > 0)
) STRICT;

CREATE TABLE doctors (
    doctor_id INTEGER PRIMARY KEY,
    department_id INTEGER NOT NULL REFERENCES departments,
    full_name TEXT NOT NULL,
    specialty TEXT NOT NULL
) STRICT;

CREATE TABLE patients (
    patient_id INTEGER PRIMARY KEY,
    national_id TEXT NOT NULL UNIQUE
        CHECK (length(national_id) = 14 AND national_id NOT GLOB '*[^0-9]*'),
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    date_of_birth TEXT NOT NULL CHECK (date(date_of_birth, '+0 days') IS date_of_birth),
    gender TEXT NOT NULL CHECK (gender IN ('Female', 'Male', 'Other')),
    city TEXT NOT NULL,
    blood_type TEXT NOT NULL CHECK (blood_type IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'))
) STRICT;

CREATE TABLE appointments (
    appointment_id INTEGER PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients,
    doctor_id INTEGER NOT NULL REFERENCES doctors,
    starts_at TEXT NOT NULL CHECK (datetime(starts_at, '+0 seconds') IS starts_at),
    status TEXT NOT NULL DEFAULT 'Scheduled'
        CHECK (status IN ('Scheduled', 'Completed', 'Cancelled', 'No-Show')),
    UNIQUE (doctor_id, starts_at)
) STRICT;

CREATE TABLE medications (
    medication_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    price_cents INTEGER NOT NULL CHECK (price_cents > 0)
) STRICT;

CREATE TABLE prescriptions (
    prescription_id INTEGER PRIMARY KEY,
    appointment_id INTEGER NOT NULL REFERENCES appointments,
    medication_id INTEGER NOT NULL REFERENCES medications,
    directions TEXT NOT NULL
) STRICT;

CREATE TABLE bills (
    bill_id INTEGER PRIMARY KEY,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    status TEXT NOT NULL DEFAULT 'Unpaid' CHECK (status IN ('Unpaid', 'Paid'))
) STRICT;

CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    bill_id INTEGER NOT NULL REFERENCES bills,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    method TEXT NOT NULL CHECK (method IN ('Cash', 'Card', 'Insurance')),
    paid_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        CHECK (datetime(paid_at, '+0 seconds') IS paid_at)
) STRICT;

CREATE INDEX appointments_by_patient ON appointments(patient_id);
CREATE INDEX appointments_by_status_time ON appointments(status, starts_at);
CREATE INDEX prescriptions_by_appointment ON prescriptions(appointment_id);
CREATE INDEX payments_by_bill ON payments(bill_id);

-- Guard against implicit deletion through INSERT/UPDATE OR REPLACE, whose delete
-- hooks depend on SQLite's connection-level recursive_triggers switch.
CREATE TRIGGER patients_no_duplicate_insert BEFORE INSERT ON patients
WHEN EXISTS (SELECT 1 FROM patients WHERE patient_id = NEW.patient_id OR national_id = NEW.national_id)
BEGIN
    SELECT RAISE(ABORT, 'Duplicate patient ID or national ID');
END;

CREATE TRIGGER patients_no_duplicate_update BEFORE UPDATE OF patient_id, national_id ON patients
WHEN EXISTS (
    SELECT 1 FROM patients WHERE patient_id <> OLD.patient_id
      AND (patient_id = NEW.patient_id OR national_id = NEW.national_id)
)
BEGIN
    SELECT RAISE(ABORT, 'Duplicate patient ID or national ID');
END;

CREATE TRIGGER appointments_no_duplicate_insert BEFORE INSERT ON appointments
WHEN EXISTS (SELECT 1 FROM appointments WHERE appointment_id = NEW.appointment_id)
BEGIN
    SELECT RAISE(ABORT, 'Duplicate appointment ID');
END;

CREATE TRIGGER appointments_no_conflicting_replace BEFORE INSERT ON appointments
WHEN EXISTS (SELECT 1 FROM appointments WHERE doctor_id = NEW.doctor_id AND starts_at = NEW.starts_at)
BEGIN
    SELECT RAISE(ABORT, 'This doctor already has an appointment in the requested slot');
END;

CREATE TRIGGER appointments_no_duplicate_update BEFORE UPDATE OF appointment_id, doctor_id, starts_at ON appointments
WHEN EXISTS (
    SELECT 1 FROM appointments WHERE appointment_id <> OLD.appointment_id
      AND (appointment_id = NEW.appointment_id OR (doctor_id = NEW.doctor_id AND starts_at = NEW.starts_at))
)
BEGIN
    SELECT RAISE(ABORT, 'Duplicate appointment ID or doctor slot');
END;

CREATE TRIGGER appointments_finalize_once BEFORE UPDATE OF status ON appointments
WHEN OLD.status <> 'Scheduled' AND NEW.status <> OLD.status
BEGIN
    SELECT RAISE(ABORT, 'An appointment in a terminal status cannot be reopened');
END;

-- Recording a completed visit directly issues its bill. Completing a booked visit keeps its quote.
CREATE TRIGGER appointments_insert_completed AFTER INSERT ON appointments
WHEN NEW.status = 'Completed'
BEGIN
    INSERT INTO bills (appointment_id, amount_cents)
    SELECT NEW.appointment_id, dep.visit_fee_cents
    FROM doctors AS doc JOIN departments AS dep USING (department_id)
    WHERE doc.doctor_id = NEW.doctor_id;
END;

CREATE TRIGGER appointments_complete AFTER UPDATE OF status ON appointments
WHEN OLD.status = 'Scheduled' AND NEW.status = 'Completed'
     AND NOT EXISTS (SELECT 1 FROM bills WHERE appointment_id = NEW.appointment_id)
BEGIN
    INSERT INTO bills (appointment_id, amount_cents)
    SELECT NEW.appointment_id, dep.visit_fee_cents
    FROM doctors AS doc JOIN departments AS dep USING (department_id)
    WHERE doc.doctor_id = NEW.doctor_id;
END;

CREATE TRIGGER appointments_release_quote AFTER UPDATE OF status ON appointments
WHEN OLD.status = 'Scheduled' AND NEW.status IN ('Cancelled', 'No-Show')
BEGIN
    DELETE FROM bills WHERE appointment_id = NEW.appointment_id;
END;

CREATE TRIGGER bills_validate_insert BEFORE INSERT ON bills
WHEN NEW.status <> 'Unpaid' OR NOT EXISTS (
    SELECT 1 FROM appointments AS a
    JOIN doctors AS doc USING (doctor_id)
    JOIN departments AS dep USING (department_id)
    WHERE a.appointment_id = NEW.appointment_id AND a.status IN ('Scheduled', 'Completed')
      AND dep.visit_fee_cents = NEW.amount_cents
)
BEGIN
    SELECT RAISE(ABORT, 'A new bill must be unpaid and match the eligible visit fee');
END;

CREATE TRIGGER bills_no_duplicate_insert BEFORE INSERT ON bills
WHEN EXISTS (SELECT 1 FROM bills WHERE bill_id = NEW.bill_id OR appointment_id = NEW.appointment_id)
BEGIN
    SELECT RAISE(ABORT, 'A visit may only have one bill');
END;

CREATE TRIGGER bills_preserve_visit BEFORE DELETE ON bills
WHEN (SELECT status FROM appointments WHERE appointment_id = OLD.appointment_id) = 'Completed'
BEGIN
    SELECT RAISE(ABORT, 'A completed visit must retain its bill');
END;

CREATE TRIGGER bills_preserve_amount BEFORE UPDATE OF bill_id, appointment_id, amount_cents ON bills
WHEN NEW.bill_id <> OLD.bill_id OR NEW.appointment_id <> OLD.appointment_id OR NEW.amount_cents <> OLD.amount_cents
BEGIN
    SELECT RAISE(ABORT, 'The original bill and visit association must be retained');
END;

CREATE TRIGGER appointments_preserve_billed_doctor BEFORE UPDATE OF doctor_id ON appointments
WHEN NEW.doctor_id <> OLD.doctor_id
     AND EXISTS (SELECT 1 FROM bills WHERE appointment_id = OLD.appointment_id)
BEGIN
    SELECT RAISE(ABORT, 'A billed visit cannot change doctors');
END;

CREATE TRIGGER bills_validate_status BEFORE UPDATE OF status ON bills
WHEN NEW.status <> CASE
    WHEN NEW.amount_cents = COALESCE(
        (SELECT SUM(amount_cents) FROM payments WHERE bill_id = OLD.bill_id), 0
    ) THEN 'Paid' ELSE 'Unpaid' END
BEGIN
    SELECT RAISE(ABORT, 'Bill status must agree with collected payments');
END;

CREATE TRIGGER prescriptions_insert_completed BEFORE INSERT ON prescriptions
WHEN NOT EXISTS (
    SELECT 1 FROM appointments WHERE appointment_id = NEW.appointment_id AND status = 'Completed'
)
BEGIN
    SELECT RAISE(ABORT, 'Prescriptions require a completed visit');
END;

CREATE TRIGGER prescriptions_update_completed BEFORE UPDATE OF appointment_id ON prescriptions
WHEN NOT EXISTS (
    SELECT 1 FROM appointments WHERE appointment_id = NEW.appointment_id AND status = 'Completed'
)
BEGIN
    SELECT RAISE(ABORT, 'Prescriptions require a completed visit');
END;

CREATE TRIGGER payments_require_balance BEFORE INSERT ON payments
WHEN NOT EXISTS (
    SELECT 1 FROM bills AS b JOIN appointments AS a USING (appointment_id)
    WHERE b.bill_id = NEW.bill_id AND a.status = 'Completed'
      AND NEW.amount_cents + COALESCE(
          (SELECT SUM(amount_cents) FROM payments WHERE bill_id = b.bill_id), 0
      ) <= b.amount_cents
)
BEGIN
    SELECT RAISE(ABORT, 'Payments require a completed visit and cannot exceed the unpaid balance');
END;

CREATE TRIGGER payments_no_duplicate_insert BEFORE INSERT ON payments
WHEN EXISTS (SELECT 1 FROM payments WHERE payment_id = NEW.payment_id)
BEGIN
    SELECT RAISE(ABORT, 'Duplicate payment ID');
END;

CREATE TRIGGER payments_update_bill AFTER INSERT ON payments
BEGIN
    UPDATE bills
    SET status = CASE
        WHEN amount_cents = (SELECT SUM(amount_cents) FROM payments WHERE bill_id = NEW.bill_id)
        THEN 'Paid' ELSE 'Unpaid' END
    WHERE bill_id = NEW.bill_id;
END;

CREATE TRIGGER payments_preserve_update BEFORE UPDATE ON payments
BEGIN
    SELECT RAISE(ABORT, 'Payment ledger entries are immutable');
END;

CREATE TRIGGER payments_preserve_delete BEFORE DELETE ON payments
BEGIN
    SELECT RAISE(ABORT, 'Payment ledger entries are immutable');
END;

COMMIT;
