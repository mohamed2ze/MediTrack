PRAGMA foreign_keys = ON;

-- Q1 | Assigned reviewer: Mohamed Amin | Personal author: pending
SELECT first_name, last_name, city
FROM patients WHERE city = 'Alexandria'
ORDER BY last_name, first_name, patient_id;

-- Q2 | Assigned reviewer: Mohamed Amin | Personal author: pending
SELECT blood_type, COUNT(*) AS patient_count
FROM patients GROUP BY blood_type ORDER BY patient_count DESC, blood_type;

-- Q3 | Assigned reviewer: Mohamed Amin | Personal author: pending
SELECT d.full_name AS doctor, d.specialty, dep.name AS department
FROM doctors AS d JOIN departments AS dep USING (department_id)
ORDER BY department, doctor;

-- Q4 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
SELECT a.starts_at, p.first_name || ' ' || p.last_name AS patient,
       d.full_name AS doctor, a.status
FROM appointments AS a JOIN patients AS p USING (patient_id) JOIN doctors AS d USING (doctor_id)
WHERE a.starts_at >= date('now', '-15 days') AND a.starts_at < date('now', '-15 days', '+1 month')
ORDER BY a.starts_at, a.appointment_id;

-- Q5 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
SELECT d.full_name AS doctor, COUNT(a.appointment_id) AS completed_visits
FROM doctors AS d LEFT JOIN appointments AS a ON a.doctor_id = d.doctor_id AND a.status = 'Completed'
GROUP BY d.doctor_id ORDER BY completed_visits DESC, doctor;

-- Q6 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
SELECT dep.name AS department, COUNT(*) AS appointments
FROM departments AS dep JOIN doctors AS d USING (department_id)
JOIN appointments AS a USING (doctor_id)
GROUP BY dep.department_id HAVING COUNT(*) > 20 ORDER BY appointments DESC, department;

-- Q7 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
SELECT p.patient_id, p.first_name, p.last_name
FROM patients AS p
WHERE NOT EXISTS (SELECT 1 FROM appointments AS a WHERE a.patient_id = p.patient_id)
ORDER BY p.patient_id;

-- Q8 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
SELECT dep.name AS department, COALESCE(SUM(p.amount_cents), 0) AS collected_cents
FROM departments AS dep LEFT JOIN doctors AS d USING (department_id)
LEFT JOIN appointments AS a USING (doctor_id)
LEFT JOIN bills AS b USING (appointment_id) LEFT JOIN payments AS p USING (bill_id)
GROUP BY dep.department_id ORDER BY collected_cents DESC, department;

-- Q9 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
SELECT m.name AS medication, COUNT(*) AS prescriptions
FROM medications AS m JOIN prescriptions AS p USING (medication_id)
GROUP BY m.medication_id ORDER BY prescriptions DESC, medication LIMIT 3;

-- Q10 | Assigned reviewer: Mohamed Amin | Personal author: pending
WITH ages AS (
    SELECT patient_id, first_name, last_name,
           CAST(strftime('%Y', 'now') AS INTEGER) - CAST(strftime('%Y', date_of_birth) AS INTEGER)
           - (strftime('%m-%d', 'now') < strftime('%m-%d', date_of_birth)) AS age
    FROM patients
)
SELECT first_name, last_name, age FROM ages WHERE age >= 60 ORDER BY age DESC, patient_id;

-- Q11 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
WITH counts AS (
    SELECT d.doctor_id, d.full_name, COUNT(a.appointment_id) AS appointments
    FROM doctors AS d LEFT JOIN appointments AS a USING (doctor_id) GROUP BY d.doctor_id
)
SELECT full_name AS doctor, appointments FROM counts
WHERE appointments > (SELECT AVG(appointments) FROM counts)
ORDER BY appointments DESC, doctor;

-- Q12 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
WITH paid AS (
    SELECT bill_id, SUM(amount_cents) AS paid_cents FROM payments GROUP BY bill_id
)
SELECT p.patient_id, p.first_name || ' ' || p.last_name AS patient,
       COUNT(*) AS unpaid_bills, SUM(b.amount_cents - COALESCE(paid.paid_cents, 0)) AS outstanding_cents
FROM patients AS p JOIN appointments AS a USING (patient_id)
JOIN bills AS b USING (appointment_id) LEFT JOIN paid USING (bill_id)
WHERE b.status = 'Unpaid' AND a.status = 'Completed'
GROUP BY p.patient_id ORDER BY outstanding_cents DESC, p.patient_id;

-- Q13 | Assigned reviewer: Mohamed Amin | Personal author: pending
SELECT p.patient_id, p.first_name || ' ' || p.last_name AS patient,
       SUM(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END) AS no_shows,
       ROUND(100.0 * SUM(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END) / COUNT(*), 2) AS no_show_pct
FROM patients AS p JOIN appointments AS a USING (patient_id)
GROUP BY p.patient_id HAVING SUM(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END) >= 2
ORDER BY no_show_pct DESC, p.patient_id;

-- Q14 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
WITH visit_counts AS (
    SELECT d.department_id, d.full_name AS doctor, COUNT(a.appointment_id) AS completed_visits
    FROM doctors AS d LEFT JOIN appointments AS a ON a.doctor_id = d.doctor_id AND a.status = 'Completed'
    GROUP BY d.doctor_id
)
SELECT dep.name AS department, doctor, completed_visits,
       RANK() OVER (PARTITION BY department_id ORDER BY completed_visits DESC) AS department_rank
FROM visit_counts JOIN departments AS dep USING (department_id)
ORDER BY department, department_rank, doctor;

-- Q15 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
CREATE VIEW IF NOT EXISTS v_patient_summary AS
WITH paid AS (
    SELECT bill_id, SUM(amount_cents) AS paid_cents FROM payments GROUP BY bill_id
)
SELECT p.patient_id, p.first_name || ' ' || p.last_name AS patient,
       COUNT(a.appointment_id) AS total_visits, MAX(a.starts_at) AS last_visit,
       COALESCE(SUM(b.amount_cents), 0) AS total_billed_cents,
       COALESCE(SUM(paid.paid_cents), 0) AS total_paid_cents
FROM patients AS p LEFT JOIN appointments AS a ON a.patient_id = p.patient_id AND a.status = 'Completed'
LEFT JOIN bills AS b USING (appointment_id) LEFT JOIN paid USING (bill_id)
GROUP BY p.patient_id;
SELECT * FROM v_patient_summary ORDER BY patient_id;
