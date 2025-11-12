"""Load department master data from a CSV file into SQL Server."""

import csv
import os
import sys
from pathlib import Path


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app
from extensions import db
from models import Department


CSV_PATH = Path("data/departments.csv")


def load_rows():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV file not found: {CSV_PATH}")

    with CSV_PATH.open(encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        required = {"code", "name", "org", "gm", "dm"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV is missing columns: {', '.join(sorted(missing))}")

        for row in reader:
            yield {
                "code": row["code"].strip(),
                "name": row["name"].strip(),
                "org": row["org"].strip(),
                "gm": row["gm"].strip(),
                "dm": row["dm"].strip(),
            }


def main():
    app = create_app()
    with app.app_context():
        count = 0
        for payload in load_rows():
            dept = Department.query.filter_by(code=payload["code"]).first()
            if dept:
                dept.name = payload["name"]
                dept.org = payload["org"]
                dept.gm = payload["gm"]
                dept.dm = payload["dm"]
            else:
                db.session.add(Department(**payload))
            count += 1
        db.session.commit()
        print(f"Processed {count} department records from {CSV_PATH}")


if __name__ == "__main__":
    main()
