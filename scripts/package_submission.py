"""Package the requested MediTrack submission and its runnable Docker entry point."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "01_design/ERD.png", "01_design/mongo_schema.md",
    "02_sql/schema.sql", "02_sql/data.sql", "02_sql/queries.sql", "02_sql/transactions.sql",
    "02_sql/security.sql", "02_sql/grants.sql",
    "03_mongodb/insert_data.js", "03_mongodb/queries.js", "03_mongodb/aggregations.js",
    "03_mongodb/security.js", "04_hybrid/integration.py", "04_hybrid/README.md",
    "05_bonus/concurrency.py", "05_bonus/README.md", "report.pdf", "contribution.md",
    "README.md", "docs/images/morning-list.png", "Dockerfile", "compose.yaml", "requirements.txt", ".dockerignore",
    "scripts/sqlite_demo.py", "scripts/verify_roles.py", "scripts/demo.py",
    "scripts/build_erd.py", "scripts/build_report.py", "scripts/package_submission.py",
)


def main():
    stem = "MediTrack"
    target = ROOT / f"{stem}.zip"
    missing = [name for name in FILES if not (ROOT / name).is_file()]
    if missing:
        raise FileNotFoundError("missing submission files: " + ", ".join(missing))
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for relative in FILES:
            archive.write(ROOT / relative, f"{stem}/{relative}")
    with ZipFile(target) as archive:
        bad_file = archive.testzip()
        if bad_file:
            raise RuntimeError(f"Invalid ZIP entry {bad_file}")
    print(target)


if __name__ == "__main__":
    main()
