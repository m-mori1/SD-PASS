#!/usr/bin/env python3
"""
Export routine master/detail records from the `routine` database into a JSON bundle
for the IIS page to consume.

Usage:
  python scripts/export_routines.py
  python scripts/export_routines.py --dsn "mssql+pyodbc://..." --master-table RoutineMaster --detail-table RoutineDetail
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = BASE_DIR / "routine_app" / "data" / "routine_data.json"
DEFAULT_DSN = os.environ.get(
    "ROUTINE_DATABASE_URL",
    "mssql+pyodbc://bi:bi@mercury/routine?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes",
)


def fetch_routines(connection, table_name: str) -> list[dict]:
    query = text(
        f"""
        SELECT
            RoutineNo AS routine_no,
            StartMonth AS start_month,
            Frequency AS frequency,
            WeekNum AS week_num,
            Title AS title,
            Assignee AS assignee,
            Summary AS summary,
            CreatedAt AS created_at,
            UpdatedAt AS updated_at
        FROM {table_name}
        ORDER BY RoutineNo
        """
    )
    return [dict(row) for row in connection.execute(query).mappings().all()]


def fetch_details(connection, table_name: str) -> list[dict]:
    query = text(
        f"""
        SELECT
            DetailId AS id,
            RoutineNo AS routine_no,
            Status AS status,
            Note AS note
        FROM {table_name}
        ORDER BY RoutineNo, DetailId
        """
    )
    return [dict(row) for row in connection.execute(query).mappings().all()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Export routine master/detail to JSON.")
    parser.add_argument(
        "--dsn",
        help="SQLAlchemy connection string (overrides ROUTINE_DATABASE_URL).",
        default=DEFAULT_DSN,
    )
    parser.add_argument(
        "--master-table",
        help="Table that contains routine master fields.",
        default="RoutineMaster",
    )
    parser.add_argument(
        "--detail-table",
        help="Table that contains routine detail rows.",
        default="RoutineDetail",
    )
    parser.add_argument(
        "--output",
        help="Path to write the JSON file.",
        default=str(DEFAULT_OUTPUT),
    )
    args = parser.parse_args()

    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(args.dsn)
    with engine.connect() as conn:
        routines = fetch_routines(conn, args.master_table)
        details = fetch_details(conn, args.detail_table)

    payload = {
        "routines": routines,
        "details": details,
        "exported_at": Path(output_path).stat().st_mtime if output_path.exists() else None,
    }

    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    print(f"Routine JSON exported to {output_path}")


if __name__ == "__main__":
    main()
