"""Render the MediTrack SQLite Crow's Foot diagram."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CANVAS = (1900, 1440)
INK = "#162b41"
MUTED = "#38516a"
TEAL = "#087a71"
LINE = "#486178"
FONT_ROOT = Path("/usr/share/fonts/truetype/dejavu")


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    system = FONT_ROOT / name
    return ImageFont.truetype(str(system if system.exists() else name), size)


def relationship(draw, points, left, right):
    draw.line(points, fill=LINE, width=4, joint="curve")

    def ending(point, toward, cardinality):
        x, y = point
        dx = 0 if x == toward[0] else (1 if x < toward[0] else -1)
        dy = 0 if y == toward[1] else (1 if y < toward[1] else -1)

        def at(distance, side=0):
            return x + dx * distance - dy * side, y + dy * distance + dx * side

        if cardinality.endswith("many"):
            for branch in (-13, 0, 13):
                draw.line([at(3, branch), at(24)], fill=LINE, width=4)
        else:
            draw.line([at(11, -12), at(11, 12)], fill=LINE, width=4)
        if cardinality.startswith("0"):
            center_x, center_y = at(36)
            draw.ellipse((center_x - 8, center_y - 8, center_x + 8, center_y + 8),
                         fill="#f6f9fb", outline=LINE, width=4)
        else:
            draw.line([at(31, -12), at(31, 12)], fill=LINE, width=4)

    ending(points[0], points[1], left)
    ending(points[-1], points[-2], right)


def main():
    image = Image.new("RGB", CANVAS, "#f6f9fb")
    draw = ImageDraw.Draw(image)
    draw.text((80, 35), "MediTrack  /  Relational design", font=font(55, True), fill=INK)
    draw.text((82, 108), "SQLite • Crow's Foot notation • arrows resolved through keys", font=font(25), fill=MUTED)

    entities = {
        "patients": (80, 183, ["PK patient_id", "UQ national_id", "first_name, last_name", "phone, date_of_birth",
                               "gender, city, blood_type"]),
        "doctors": (700, 183, ["PK doctor_id", "FK department_id", "full_name", "specialty"]),
        "departments": (1320, 183, ["PK department_id", "UQ name", "visit_fee_cents"]),
        "patient_research_ids": (80, 540, ["PK, FK patient_id", "UQ research_id (random 128-bit)"]),
        "appointments": (700, 540, ["PK appointment_id", "FK patient_id", "FK doctor_id", "starts_at, status",
                                    "UQ (doctor_id, starts_at)"]),
        "medications": (1320, 540, ["PK medication_id", "UQ name", "price_cents"]),
        "audit_log": (80, 903, ["PK audit_id", "table_name, record_id", "action, occurred_at",
                               "old_values, new_values (JSON)"]),
        "bills": (700, 903, ["PK bill_id", "FK, UQ appointment_id", "amount_cents, status"]),
        "prescriptions": (1320, 903, ["PK prescription_id", "FK appointment_id", "FK medication_id", "directions"]),
        "payments": (700, 1210, ["PK payment_id", "FK bill_id", "amount_cents, method, paid_at"]),
    }
    width = 500
    header = 54
    line_height = 34

    def bottom(name):
        _, y, fields = entities[name]
        return y + header + (len(fields) + 1) * line_height

    relationship(draw, [(1200, 263), (1320, 263)], "0many", "1one")
    relationship(draw, [(950, bottom("doctors")), (950, 540)], "1one", "0many")
    relationship(draw, [(580, 335), (638, 335), (638, 633), (700, 633)], "1one", "0many")
    relationship(draw, [(320, bottom("patients")), (320, 540)], "1one", "1one")
    relationship(draw, [(950, bottom("appointments")), (950, 903)], "1one", "0one")
    relationship(draw, [(1570, bottom("medications")), (1570, 903)], "1one", "0many")
    relationship(draw, [(1200, 660), (1260, 660), (1260, 1000), (1320, 1000)], "1one", "0many")
    relationship(draw, [(950, bottom("bills")), (950, 1210)], "1one", "0many")

    for name, (x, y, fields) in entities.items():
        draw.rounded_rectangle((x, y, x + width, bottom(name)), 12, fill="white", outline="#9ab1c2", width=2)
        draw.rounded_rectangle((x, y, x + width, y + header), 12, fill=TEAL)
        draw.rectangle((x, y + header - 15, x + width, y + header), fill=TEAL)
        draw.text((x + 20, y + 9), name, font=font(28, True), fill="white")
        for row, field in enumerate(fields):
            draw.text((x + 22, y + header + 13 + row * line_height), field, font=font(24), fill=INK)

    draw.text((92, 1125), "Audit snapshots survive patient deletion.", font=font(23), fill=MUTED)
    draw.text((92, 1160), "record_id is intentionally not a foreign key.", font=font(23), fill=MUTED)
    draw.text((1332, 1160), "Prescriptions resolve the M:N", font=font(23), fill=MUTED)
    draw.text((1332, 1194), "relationship between visits and medications.", font=font(23), fill=MUTED)
    draw.text((82, 1320), "PK  primary key    FK  foreign key    UQ  unique", font=font(22, True), fill=INK)
    draw.text((82, 1355), "Circle  optional    Bar  one    Fork  many", font=font(22), fill=MUTED)
    draw.text((1328, 1300), "Each Completed visit has one bill.", font=font(23, True), fill=INK)
    draw.text((1328, 1335), "Scheduled visits may carry an unpaid quote.", font=font(23), fill=MUTED)
    image.save(ROOT / "01_design" / "ERD.png", optimize=True)


if __name__ == "__main__":
    main()
