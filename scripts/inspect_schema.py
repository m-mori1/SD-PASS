from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, inspect

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import Config


TARGET_TABLES = {
    "applications": [
        "doc_name",
        "applicant",
        "app_type",
        "status",
        "description",
        "attachment",
    ],
    "projects": [
        "code",
        "fiscal_year",
        "dev_type",
        "name",
        "description",
        "owner",
    ],
    "departments": [
        "code",
        "name",
        "org",
        "gm",
        "dm",
    ],
    "system_owners": [
        "entra_id",
        "name",
        "is_admin",
    ],
}


def main():
    engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, future=True)
    inspector = inspect(engine)

    for table, columns in TARGET_TABLES.items():
        print(f"=== {table} ===")
        cols = inspector.get_columns(table)
        col_map = {col["name"]: col for col in cols}
        for column in columns:
            col = col_map.get(column)
            if not col:
                print(f"  {column}: <missing>")
                continue
            type_ = col["type"]
            nullable = col.get("nullable")
            default = col.get("default")
            print(f"  {column}: {type_} nullable={nullable} default={default}")
        print()


if __name__ == "__main__":
    main()
