"""Create the papers table from simplified_schema.sql if it does not exist."""

from __future__ import annotations

from pathlib import Path

from db_connection import connect

SCHEMA_PATH = Path(__file__).resolve().parent / "simplified_schema.sql"


def create_papers_table() -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(schema_sql)
        conn.commit()
        exists = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = 'papers'
            )
            """
        ).fetchone()[0]
    if not exists:
        raise RuntimeError("papers table was not created.")
    print("papers table is ready.")


if __name__ == "__main__":
    create_papers_table()
