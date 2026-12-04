PRAGMA foreign_keys = ON;
BEGIN;

-- SQLite view projections are useful for reporting. File access is an administrator capability.
CREATE VIEW v_reception AS
SELECT a.appointment_id, a.starts_at, a.status, d.full_name AS doctor, p.first_name, p.last_name, p.phone
FROM appointments AS a JOIN doctors AS d USING (doctor_id) JOIN patients AS p USING (patient_id);

CREATE VIEW v_doctor_patients AS
SELECT DISTINCT a.doctor_id, p.patient_id, p.first_name, p.last_name,
       p.phone, p.date_of_birth, p.gender, p.blood_type
FROM appointments AS a JOIN patients AS p USING (patient_id)
WHERE a.status IN ('Scheduled', 'Completed');

CREATE VIEW v_accounting AS
SELECT b.bill_id, b.appointment_id, b.amount_cents AS billed_cents, b.status,
       p.payment_id, p.amount_cents AS payment_cents, p.method, p.paid_at
FROM bills AS b LEFT JOIN payments AS p USING (bill_id);

CREATE TABLE patient_research_ids (
    patient_id INTEGER PRIMARY KEY REFERENCES patients ON DELETE CASCADE,
    research_id TEXT NOT NULL UNIQUE DEFAULT (lower(hex(randomblob(16))))
) STRICT;

INSERT INTO patient_research_ids (patient_id) SELECT patient_id FROM patients;

CREATE TRIGGER patients_assign_research_id AFTER INSERT ON patients
BEGIN
    INSERT INTO patient_research_ids (patient_id) VALUES (NEW.patient_id);
END;

CREATE VIEW v_research_patients AS
WITH ages AS (
    SELECT r.research_id, p.gender, p.city, p.blood_type,
           CAST(strftime('%Y', 'now') AS INTEGER) - CAST(strftime('%Y', p.date_of_birth) AS INTEGER)
           - (strftime('%m-%d', 'now') < strftime('%m-%d', p.date_of_birth)) AS age
    FROM patient_research_ids AS r JOIN patients AS p USING (patient_id)
)
SELECT research_id,
       CASE WHEN age < 18 THEN '0–17' WHEN age < 40 THEN '18–39'
            WHEN age < 60 THEN '40–59' ELSE '60+' END AS age_band,
       gender, city, blood_type
FROM ages;

-- Full snapshots contain personal data. Keep the base SQLite file and backups administrator-only.
CREATE TABLE audit_log (
    audit_id INTEGER PRIMARY KEY,
    table_name TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('UPDATE', 'DELETE')),
    old_values TEXT NOT NULL CHECK (json_valid(old_values)),
    new_values TEXT CHECK (new_values IS NULL OR json_valid(new_values)),
    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE TRIGGER patients_audit_update AFTER UPDATE ON patients
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_values, new_values)
    VALUES (
        'patients', OLD.patient_id, 'UPDATE',
        json_object('patient_id', OLD.patient_id, 'national_id', OLD.national_id,
                    'first_name', OLD.first_name, 'last_name', OLD.last_name, 'phone', OLD.phone,
                    'date_of_birth', OLD.date_of_birth, 'gender', OLD.gender, 'city', OLD.city,
                    'blood_type', OLD.blood_type),
        json_object('patient_id', NEW.patient_id, 'national_id', NEW.national_id,
                    'first_name', NEW.first_name, 'last_name', NEW.last_name, 'phone', NEW.phone,
                    'date_of_birth', NEW.date_of_birth, 'gender', NEW.gender, 'city', NEW.city,
                    'blood_type', NEW.blood_type)
    );
END;

CREATE TRIGGER patients_audit_delete AFTER DELETE ON patients
BEGIN
    INSERT INTO audit_log (table_name, record_id, action, old_values, new_values)
    VALUES (
        'patients', OLD.patient_id, 'DELETE',
        json_object('patient_id', OLD.patient_id, 'national_id', OLD.national_id,
                    'first_name', OLD.first_name, 'last_name', OLD.last_name, 'phone', OLD.phone,
                    'date_of_birth', OLD.date_of_birth, 'gender', OLD.gender, 'city', OLD.city,
                    'blood_type', OLD.blood_type),
        NULL
    );
END;

COMMIT;
