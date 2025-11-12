from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config  # noqa: E402


ALTER_STATEMENTS = [
    "ALTER TABLE applications ALTER COLUMN doc_name NVARCHAR(255) NOT NULL",
    "ALTER TABLE applications ALTER COLUMN applicant NVARCHAR(120) NOT NULL",
    "ALTER TABLE applications ALTER COLUMN app_type NVARCHAR(120) NOT NULL",
    "ALTER TABLE applications ALTER COLUMN status NVARCHAR(20) NOT NULL",
    "ALTER TABLE applications ALTER COLUMN description NVARCHAR(MAX) NULL",
    "ALTER TABLE applications ALTER COLUMN attachment NVARCHAR(255) NULL",
    "ALTER TABLE applications ALTER COLUMN next_approver NVARCHAR(120) NULL",
]


def main():
    engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, future=True)
    with engine.begin() as conn:
        for stmt in ALTER_STATEMENTS:
            print(f"Executing: {stmt}")
            conn.execute(text(stmt))
    print("Done.")


if __name__ == "__main__":
    main()
