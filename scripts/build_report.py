"""Build the DS 411 report from actual Docker verification output."""

import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parents[1]
NAVY = colors.HexColor("#142d43")
TEAL = colors.HexColor("#08776d")
SLATE = colors.HexColor("#425b70")
BORDER = colors.HexColor("#dbe5ec")
TINT = colors.HexColor("#f2f7fa")
WIDTH = A4[0] - 84
GDPR = "https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/"

TITLE = ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=32, leading=36, textColor=NAVY,
                       spaceAfter=10)
HEADING = ParagraphStyle("Heading", fontName="Helvetica-Bold", fontSize=24, leading=28, textColor=NAVY,
                         spaceAfter=11)
KICKER = ParagraphStyle("Kicker", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=TEAL,
                        spaceAfter=8)
SUB = ParagraphStyle("Sub", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY,
                     spaceBefore=9, spaceAfter=4)
BODY = ParagraphStyle("Body", fontName="Helvetica", fontSize=10.3, leading=14, textColor=NAVY,
                      spaceAfter=8)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=9, leading=12, textColor=SLATE, spaceAfter=6)
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=8.5, leading=10.5, spaceAfter=0, alignment=TA_LEFT)
COLUMN = ParagraphStyle("Column", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
Q_LABEL = ParagraphStyle("Query", parent=SMALL, fontName="Helvetica-Bold", textColor=NAVY,
                         spaceBefore=6, spaceAfter=3)


def p(text, style=BODY):
    return Paragraph(text, style)


def grid(header, rows, widths=None):
    display = [[p(escape(str(value)), COLUMN) for value in header]]
    display.extend(
        [p(escape(str(value)) if value is not None else "NULL", CELL) for value in row] for row in rows
    )
    table = Table(display, colWidths=widths or [WIDTH / len(header)] * len(header), repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, TINT]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def section(number, title):
    return [p(number, KICKER), p(title, HEADING)]


def val_text(value):
    return str(value).replace("–", "-")


def source(value):
    return escape(val_text(value))


def frame(canvas, document):
    width, height = A4
    canvas.setFillColor(TEAL)
    canvas.rect(0, height - 11, width, 11, fill=1, stroke=0)
    canvas.setStrokeColor(BORDER)
    canvas.line(42, 43, width - 42, 43)
    canvas.setFillColor(SLATE)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(42, 27, "MediTrack  |  DS 411 Final Project  |  Pharos University")
    canvas.drawRightString(width - 42, 27, f"{document.page:02}")


def report(evidence):
    as_of = datetime.fromisoformat(evidence["as_of"])
    building = [
        p("DS 411 FINAL PROJECT  /  TEAM XX", KICKER),
        p("MediTrack", TITLE),
        p("A hybrid database for clinic operations and clinical records", BODY),
        grid(["Team member", "Student ID", "Area"], [
            ["Mohamed Amin", "202303372", "SQL architecture"],
            ["Abdallah Mostafa", "202203005", "MongoDB"],
            ["[Third student name]", "[Student ID]", "Security and integration"],
        ], [176, 106, WIDTH - 282]),
        Spacer(1, 17),
        *section("01  /  DESIGN", "Relational model"),
        p("The clinic books one doctor per appointment and records its revenue in a payment ledger. The visit is the link between operations and clinical records."),
        Image(str(ROOT / "01_design" / "ERD.png"), width=WIDTH, height=WIDTH * 1440 / 1900),
        p("Figure 1. All relational keys and cardinalities. The prescription table resolves the visit-to-medication many-to-many relationship.", SMALL),
        PageBreak(),
        *section("01-02  /  DESIGN AND DATA PLACEMENT", "What each database owns"),
        p("Normalization to third normal form", SUB),
        p("A single appointment table with department name and visit fee would repeat facts about its doctor and department. Appointment ID determines doctor ID, doctor ID determines department ID, and department ID determines the current fee. A fee change would require updating many appointment rows. The relational design places each dependency on its own table."),
        p("A bill preserves the amount quoted at booking as a transaction-time fact. Current department fees can change without rewriting issued quotes. A payment belongs to a bill. Summaries aggregate payments by bill first so split receipts never multiply visit or bill totals."),
        p("Business rules enforced in SQLite", SUB),
        grid(["Rule", "Enforcement"], [
            ["Patients and doctors", "The unique national ID is exactly 14 digits. A doctor references exactly one department."],
            ["Appointments", "Unique doctor/time pair, required patient and doctor, and four permitted states. Only Scheduled can transition to a terminal status."],
            ["Prescriptions and bills", "A prescription requires a completed visit and a catalog medication. Completion creates or retains exactly one bill."],
            ["Payments", "Positive ledger entries reference completed-visit bills, cannot overpay, and update settlement status within the transaction."],
        ], [170, WIDTH - 170]),
        p("Why MongoDB owns the clinical record", SUB),
        p("A visit is the unit usually loaded and amended. Embedding vitals, diagnoses, and lab results avoids joins and lets a clinician update one document atomically. Every clinical document represents one visit. This keeps a busy patient's history from growing into a single large document and allows an index by patient and visit date."),
        p("Cardiology records contain ECG measurements. Pediatrics records contain growth measurements. Dermatology adds a skin examination. BSON Dates preserve chronological comparisons, and a unique appointment ID covers one document per visit. M1 reads the completed-visit manifest exported directly from SQLite."),
        p("Seed row counts for the captured demonstration", SUB),
        grid(["Departments", "Doctors", "Patients", "Appointments", "Medications", "Prescriptions", "Bills", "Payments"],
             [list(evidence["counts"].values())], [68, 49, 52, 76, 69, 78, 47, WIDTH - 439]),
        p(f"Run timestamp {as_of:%Y-%m-%d %H:%M:%S} UTC. All records and personal details in the fixtures are synthetic.", SMALL),
        PageBreak(),
    ]

    query_names = [
        "Alexandria patients", "Blood type counts", "Doctor directory", "One-month schedule",
        "Completed visits per doctor", "Departments with more than 20 appointments",
        "Patients without a booking", "Collected revenue by department", "Most prescribed medications",
        "Patients aged 60 and above", "Doctors above average appointment volume",
        "Unpaid completed-visit balances", "Repeat no-shows", "Department ranking", "Patient summary view",
    ]
    headers = {
        "first_name": "First name", "last_name": "Last name", "blood_type": "Blood type",
        "patient_count": "Patients", "starts_at": "Starts at (UTC)", "completed_visits": "Completed",
        "patient_id": "Patient ID", "collected_cents": "Collected cents", "unpaid_bills": "Unpaid bills",
        "outstanding_cents": "Outstanding cents", "no_shows": "No-shows", "no_show_pct": "No-show %",
        "department_rank": "Rank", "total_visits": "Visits", "last_visit": "Last visit (UTC)",
        "total_billed_cents": "Billed cents", "total_paid_cents": "Paid cents",
    }
    for first, last in ((1, 8), (9, 15)):
        building.extend(section("03  /  QUERY RESULTS", f"SQLite Q{first}-Q{last}"))
        building.append(p("Selected rows copied from the verified SQLite run. Full outputs are in the run evidence. Monetary columns use hundredths of EGP.", SMALL))
        for number in range(first, last + 1):
            label = f"Q{number}"
            result = evidence["queries"][label]
            samples = result["rows"][:2]
            if number in (5, 8):
                samples = result["rows"][:1] + result["rows"][-1:]
            if number == 9:
                samples = result["rows"]
            columns = [headers.get(name, name.capitalize()) for name in result["columns"]]
            widths = None
            if number == 15:
                widths = [61, 100, 50, 119, 87, WIDTH - 417]
            count = result["count"]
            unit = "row" if count == 1 else "rows"
            building.extend([
                p(f"{label}  {query_names[number - 1]}  ({count} {unit})", Q_LABEL),
                grid(columns, samples, widths),
            ])
        building.append(PageBreak())

    mongo = evidence["mongo"]
    m2 = mongo["M2"][0]
    m6 = mongo["M6"]["record"]
    building.extend([
        *section("03  /  QUERY RESULTS", "MongoDB and its index"),
        grid(["Query", "Captured result"], [
            ["M1", f"insertMany inserted {mongo['M1']['inserted']} visit documents for {mongo['M1']['patients']} patients."],
            ["M2", f"{len(mongo['M2'])} visits for patient 1. Latest {m2['visit_date'][:10]}, {m2['specialty']}, {m2['diagnoses'][0]['code']}."],
            ["M3", f"{mongo['M3']['count']} visits above 140 mmHg systolic. Visit {mongo['M3']['example']['appointment_id']} has 141 mmHg."],
            ["M4", f"{mongo['M4']['count']} visits with HbA1c >= 6.5%. Visit 1 has 7.4%. Both conditions match the same lab array element."],
            ["M5", f"{mongo['M5']['count']} visits with an E11 prefix. First example uses E11.9."],
            ["M6", f"Appended LDL cholesterol to visit {m6['appointment_id']}. Follow-up date stored as {m6['follow_up_date'][:10]}."],
            ["M7", f"{mongo['M7']['count']} visits contain an ECG section. Visit 1 records sinus rhythm."],
        ], [50, WIDTH - 50]),
        p("M8 executionStats for the M2 patient history", SUB),
        grid(["Plan", "Returned", "Documents", "Keys", "Time (ms)"], [
            [", ".join(mongo["M8"][stage]["stages"]), *(mongo["M8"][stage][key]
              for key in ("returned", "docs", "keys", "ms"))]
            for stage in ("before", "after")
        ], [WIDTH - 230, 55, 63, 48, 64]),
        p("The baseline scans all documents and sorts in memory. The compound patient-and-date index locates just this patient's visits and already provides the required sort order. Millisecond readings fluctuate on this small fixture.", SMALL),
        p("A1  Six-month averages by patient", SUB),
        grid(["Patient", "Mean systolic", "Mean diastolic"],
             [[row["_id"], row["systolic"], row["diastolic"]] for row in mongo["A1"]["leading"]]),
        p(f"First three rows from {mongo['A1']['patient_count']} grouped patients, highest systolic first.", SMALL),
        p("A2  Five most common diagnoses", SUB),
        grid(["Code", "Description", "Count"],
             [[row["code"], row["description"], row["count"]] for row in mongo["A2"]], [83, WIDTH - 145, 62]),
        p("A3  High-flag results by test", SUB),
        grid(["Test", "High results", "Distinct patients"],
             [[row["test"], row["results"], row["distinct_patients"]] for row in mongo["A3"]]),
        PageBreak(),
    ])

    t1 = evidence["transactions"]["T1"]
    t2 = evidence["transactions"]["T2"]
    h1 = evidence["H1"]
    linked = evidence["cross_store"]
    building.extend([
        *section("04-05  /  TRANSACTIONS AND INTEGRATION", "Billing and the morning list"),
        p("T1  Book an appointment with a quote", SUB),
        p(f"One BEGIN IMMEDIATE transaction wrote appointment {t1['appointment']} and bill {t1['bill']}. The bill was {t1['quote_status']} for EGP {t1['cents'] / 100:,.2f}, the visit fee for this doctor's department. A second booking for the same slot raised a duplicate error and rolled back."),
        grid(["", "Appointment rows", "Bill rows"], [["Before duplicate", *t1["before"]],
             ["After rollback", *t1["after"]]]),
        p("T2  Apply a split payment", SUB),
        p(f"The first payment left the status {t2['partial_status']}. An overpayment failed and rolled back, leaving {t2['payments_after_rollback']} recorded payment. The final payment brought the total to EGP {t2['paid_cents'] / 100:,.2f} across {t2['final_payment_count']} rows and changed the bill to {t2['final_status']}."),
        p("Without transaction boundaries, contemporaneous work could see a booking without a quote, or a recorded receipt with a stale bill status. The appointment constraint, write transaction, and payment triggers protect these state changes."),
        p("H1  Scheduled in the next seven days", SUB),
        p(f"SQLite selected {h1['candidates']} patients. MongoDB received those patient IDs, chose their latest HbA1c by visit time, then applied the 6.5% threshold. Python joined the results to the scheduled appointments."),
        grid(["Patient", "Appointment (UTC)", "Doctor", "HbA1c (%)"], [
            [row["patient"], row["appointment_utc"], row["doctor"], f"{row['latest_hba1c']:.1f}"]
            for row in h1["matches"]
        ], [133, 126, 145, WIDTH - 404]),
        p("One candidate had an older high reading and a newer normal reading. That candidate was excluded.", SMALL),
        p("Consistency between the stores", SUB),
        p(f"Reconciliation matched all {linked['matching_documents']} completed appointments with {linked['mismatches']} mismatches in the patient, doctor, date, and specialty fields. A production writer would need a durable SQL outbox or equivalent event log, idempotent writes keyed by appointment ID, and recurring reconciliation. A crash after SQL completion can leave a missing clinical document. Delayed clinical corrections can also temporarily change which patients appear in H1."),
        PageBreak(),
    ])

    pg = evidence["postgresql_roles"]
    audited = evidence["audit"]
    building.extend([
        *section("06  /  SECURITY AND PRIVACY", "Access controls and audit"),
        p("SQLite views expose permitted columns. SQLite has file-based access, so role enforcement uses PostgreSQL views and narrow routines plus MongoDB's authenticated roles and views."),
        grid(["Role", f"PostgreSQL {pg['server_version']} checks"], [
            ["Reception", pg["reception"]], ["Doctor", pg["doctors"]],
            ["Accounting", pg["accounting"]], ["Researcher", pg["researcher"]],
        ], [105, WIDTH - 105]),
        p("grants.sql also ran in the online PostgreSQL-compatible dbfiddle.dev PGlite sandbox. Six allow and deny privilege expressions returned their expected results.", SMALL),
        p("MongoDB read-only access", SUB),
        grid(["Login", "Verified permissions"], [
            ["Clinical reader", evidence["mongo_roles"]["clinical_reader"]],
            ["Research reader", evidence["mongo_roles"]["research_reader"]],
            ["Doctor 1", evidence["mongo_roles"]["doctor_1"]],
        ], [105, WIDTH - 105]),
        p(f"Audit excerpt for synthetic patient {audited['record_id']}", SUB),
        grid(["Action", "Old phone", "New phone", "Timestamp (UTC)"], [
            [row["action"], row["old_phone"], row["new_phone"], row["timestamp"]]
            for row in audited["events"]
        ], [70, 119, 103, WIDTH - 292]),
        p("Audit rows preserve old and new snapshots in JSON, with no new snapshot after a delete. Access to these snapshots stays with the database owner.", SMALL),
        p("GDPR implementation mapping", SUB),
        grid(["Principle", "Implementation", "Project location"], [
            ["Data minimisation", "Role views release only needed fields. Birth dates become age bands.",
             "security.sql, security.js"],
            ["Purpose limitation", "Reporting, clinical reading and payment actions are scoped to their intended roles.",
             "grants.sql, security.js"],
            ["Accountability", "Update and delete triggers capture record ID, action, before/after values and time.",
             "security.sql"],
            ["Pseudonymisation", "Random 128-bit research IDs have a separately stored private mapping. Combinations of quasi-identifiers still carry re-identification risk.",
             "patient_research_ids, v_research_patients"],
        ], [114, 263, WIDTH - 377]),
        p(f'<link href="{GDPR}" color="#08776d">GDPR, Articles 4(5), 5(1)(b), 5(1)(c) and 5(2) (EUR-Lex)</link>', SMALL),
        PageBreak(),
    ])

    b4 = evidence["B4"]
    building.extend([
        *section("07-08  /  BONUS AND LESSONS", "When two bookings race"),
        p(f"B4 tested two independent SQLite sessions against one doctor and time slot ({b4['slot']} UTC). Session A reserved the writer lock with BEGIN IMMEDIATE. While it held that lock, session B could query committed state and saw {b4['slots_visible_before_commit']} bookings for that slot. Its concurrent write attempt received {b4['competing_lock']}."),
        grid(["Session", "Observed outcome"], [
            ["A", f"Committed appointment {b4['sessions'][0]['appointment']} and its quote."],
            ["B", "Retried after the writer released its lock. The duplicate-slot check failed and B rolled back."],
            ["Final state", f"{b4['final_appointments']} appointment and {b4['final_bills']} bill remain for the slot."],
        ], [105, WIDTH - 105]),
        p("The writer lock serializes updates. The duplicate guard and unique key protect the slot once the waiting session can write. SQLite's read isolation kept the first writer's work invisible to the second before commit."),
        p("Lessons learned", SUB),
        p("<b>Make lifecycle constraints executable.</b> Guarding completed visit billing in the schema protects callers that create a visit outside the demo transaction. Base collections and private audit data need stronger controls than views alone."),
        p("<b>Match within arrays before aggregating across visits.</b> HbA1c filters need one matching lab result element. The hybrid threshold belongs after selecting the latest result so past high readings cannot qualify a current normal reading."),
        p("<b>Use exact money arithmetic and verify the link.</b> Integer cents preserve settlement arithmetic and pre-aggregation avoids split-payment duplication. Comparing cross-store keys and dates exposes partial completion and stale clinical records."),
        p("Source and reproducibility", SUB),
        p("Assignment source is the DS 411 MediTrack student brief, physical pages 1-7 of the distributed requirements PDF. Every displayed output is a copy or excerpt from the Docker Compose verification. JSON evidence can be exported with docker compose cp. Team XX is the submission-number placeholder.", SMALL),
    ])
    return building


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="JSON produced by scripts/demo.py.")
    parser.add_argument("--output", default=ROOT / "report.pdf", type=Path)
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    pdf = SimpleDocTemplate(str(args.output), pagesize=A4, leftMargin=42, rightMargin=42,
                           topMargin=41, bottomMargin=55, title="MediTrack - DS 411 Final Project",
                           author="MediTrack DS 411 Team")
    pdf.build(report(evidence), onFirstPage=frame, onLaterPages=frame)
    print(args.output)


if __name__ == "__main__":
    main()
