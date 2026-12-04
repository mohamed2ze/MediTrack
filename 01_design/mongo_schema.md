# Clinical record design

`meditrack.medical_records` contains one independent document per completed SQLite appointment. The unique `appointment_id` index prevents two clinical documents for a visit. The seed manifest is created directly from SQLite completed visits. Verification compares the complete set of appointment, patient, doctor, date, and specialty tuples with the MongoDB documents.

| Field | Type and purpose |
| --- | --- |
| `appointment_id` | BSON integer matching the completed SQLite appointment |
| `patient_id`, `doctor_id` | BSON integers matching the SQLite appointment's patient and doctor |
| `visit_date` | BSON Date created with `ISODate`, stored as UTC |
| `specialty` | String from the treating doctor |
| `vitals` | Embedded systolic and diastolic pressure, pulse, temperature and weight |
| `diagnoses` | Array of embedded ICD-10 code and description pairs |
| `lab_results` | Array of test, numeric value, unit, reference range and N/H/L flag |
| `notes` | Clinical free text |
| `ecg`, `growth`, `skin_exam` | Embedded sections for cardiology, pediatrics, or dermatology |
| `follow_up_date` | Optional BSON Date added in M6 |

A visit is the read and write boundary. Vitals, diagnoses, and labs are normally read with their visit and have no independent lifecycle, so embedding avoids separate lookups and lets a visit update atomically as a document. Storing visits separately supports date indexes and specialty-specific fields without growing a single patient document indefinitely or putting all visits behind one write lock. `patient_id` and `appointment_id` are logical cross-store references enforced by the export and reconciliation checks.

M8 adds `{patient_id: 1, visit_date: -1}` so M2 can seek one patient's ordered visit range. On repeat executions the baseline uses a natural scan and the indexed plan uses the named index. The research view exposes specialty, month, diagnosis codes, and lab flags. It omits direct identifiers, exact dates, and free text. The general read-only role is used by the trusted integration demo. Each doctor login can receive a separate view and role for its own doctor ID.

All data are synthetic. No personal patient identifiers are copied from SQLite to MongoDB beyond the numeric relationship keys needed for integration.
