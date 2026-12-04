PRAGMA foreign_keys = ON;
BEGIN;

INSERT INTO departments VALUES
    (1, 'Cardiology', 65000), (2, 'Pediatrics', 45000),
    (3, 'Endocrinology', 55000), (4, 'Dermatology', 40000);

INSERT INTO doctors VALUES
    (1, 1, 'Youssef Nassar', 'Cardiology'), (2, 1, 'Mariam Farouk', 'Cardiology'),
    (3, 2, 'Salma Fawzy', 'Pediatrics'), (4, 2, 'Omar Shawky', 'Pediatrics'),
    (5, 3, 'Nour Refaat', 'Endocrinology'), (6, 3, 'Karim Galal', 'Endocrinology'),
    (7, 4, 'Dina Kamal', 'Dermatology'), (8, 4, 'Hassan Amin', 'Dermatology');

WITH RECURSIVE patient_numbers(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM patient_numbers WHERE n < 52
)
INSERT INTO patients
SELECT n, printf('0%013d', n),
       CASE n % 8 WHEN 0 THEN 'Mona' WHEN 1 THEN 'Tarek' WHEN 2 THEN 'Aya'
                  WHEN 3 THEN 'Lina' WHEN 4 THEN 'Adam' WHEN 5 THEN 'Dalia'
                  WHEN 6 THEN 'Hana' ELSE 'Ziad' END,
       CASE n % 9 WHEN 0 THEN 'Nabil' WHEN 1 THEN 'Younis' WHEN 2 THEN 'Hassan'
                  WHEN 3 THEN 'Fouad' WHEN 4 THEN 'Mansour' WHEN 5 THEN 'Said'
                  WHEN 6 THEN 'Ibrahim' WHEN 7 THEN 'Maher' ELSE 'Atef' END,
       printf('000%08d', n),
       date('now', printf('-%d years', 5 + (n * 7) % 76), printf('-%d months', n % 11)),
       CASE WHEN n % 8 IN (0, 2, 3, 5, 6) THEN 'Female' ELSE 'Male' END,
       CASE n % 4 WHEN 0 THEN 'Damanhour' WHEN 1 THEN 'Alexandria'
                  WHEN 2 THEN 'Alexandria' ELSE 'Rosetta' END,
       CASE n % 19 % 8 WHEN 0 THEN 'A+' WHEN 1 THEN 'O+' WHEN 2 THEN 'B+'
                       WHEN 3 THEN 'AB+' WHEN 4 THEN 'A-' WHEN 5 THEN 'O-'
                       WHEN 6 THEN 'B-' ELSE 'AB-' END
FROM patient_numbers;

WITH RECURSIVE visit_numbers(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM visit_numbers WHERE n < 105
)
INSERT INTO appointments
SELECT n, (n - 1) % 48 + 1,
       CASE WHEN n % 10 = 0 THEN 7 ELSE (n - 1) % 6 + 1 END,
       datetime('now', 'start of day', printf('-%d days', 116 - n), '+9 hours'),
       'Completed'
FROM visit_numbers ORDER BY n;

WITH RECURSIVE booking_numbers(n) AS (
    SELECT 106 UNION ALL SELECT n + 1 FROM booking_numbers WHERE n < 150
)
INSERT INTO appointments
SELECT n, CASE WHEN n IN (131, 132) THEN 11 ELSE (n - 106) % 51 + 1 END,
       CASE WHEN n % 9 = 0 THEN 8 ELSE (n - 106) % 6 + 1 END,
       CASE WHEN n < 130
            THEN datetime('now', 'start of day', printf('+%d days', 1 + (n - 106) / 5),
                          printf('+%d hours', 9 + n % 5))
            ELSE datetime('now', 'start of day', printf('-%d days', 1 + n - 130), '+15 hours')
        END,
       CASE WHEN n < 130 THEN 'Scheduled' WHEN n < 140 THEN 'No-Show' ELSE 'Cancelled' END
FROM booking_numbers;

INSERT INTO medications VALUES
    (1, 'Paracetamol', 2500), (2, 'Ibuprofen', 3800), (3, 'Amoxicillin', 8200),
    (4, 'Amlodipine', 6400), (5, 'Metformin', 7500), (6, 'Cetirizine', 3900),
    (7, 'Salbutamol', 11000), (8, 'Omeprazole', 5500), (9, 'Atorvastatin', 12500),
    (10, 'Clotrimazole', 4800), (11, 'Hydrocortisone cream', 5700),
    (12, 'Iron sulfate', 4200), (13, 'Vitamin D3', 4600),
    (14, 'Oral rehydration salts', 1700), (15, 'Azithromycin', 9100);

INSERT INTO prescriptions (appointment_id, medication_id, directions)
SELECT appointment_id, (appointment_id - 1) % 15 + 1, 'Synthetic directions for the database demo'
FROM appointments WHERE status = 'Completed' AND appointment_id % 17 <> 0;

INSERT INTO prescriptions (appointment_id, medication_id, directions)
SELECT appointment_id, 5, 'Synthetic supplemental prescription'
FROM appointments WHERE status = 'Completed' AND appointment_id % 9 = 0;

INSERT INTO payments (bill_id, amount_cents, method, paid_at)
SELECT bill_id,
       CASE WHEN appointment_id % 5 = 0 THEN amount_cents / 2 ELSE amount_cents END,
       CASE appointment_id % 3 WHEN 0 THEN 'Insurance' WHEN 1 THEN 'Cash' ELSE 'Card' END,
       datetime(a.starts_at, '+1 hour')
FROM bills JOIN appointments AS a USING (appointment_id)
WHERE a.doctor_id <> 7 AND appointment_id <= 85 AND appointment_id % 4 <> 0;

INSERT INTO payments (bill_id, amount_cents, method, paid_at)
SELECT bill_id, amount_cents - amount_cents / 2, 'Card', datetime(a.starts_at, '+1 day')
FROM bills JOIN appointments AS a USING (appointment_id)
WHERE a.doctor_id <> 7 AND appointment_id <= 85
  AND appointment_id % 4 <> 0 AND appointment_id % 5 = 0 AND appointment_id % 3 <> 0;

COMMIT;
