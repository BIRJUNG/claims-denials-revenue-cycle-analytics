from __future__ import annotations

from pathlib import Path

import duckdb

SCHEMAS = ("raw", "bronze", "silver", "gold", "sim", "mart", "ml", "dq")


def connect(database_path: Path) -> duckdb.DuckDBPyConnection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(database_path))
    con.execute("SET timezone='UTC'")
    return con


def create_schemas(con: duckdb.DuckDBPyConnection) -> None:
    for schema in SCHEMAS:
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")


def table_exists(con: duckdb.DuckDBPyConnection, schema: str, table: str) -> bool:
    result = con.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_schema = ? AND table_name = ?
        """,
        [schema, table],
    ).fetchone()[0]
    return result > 0


def replace_table(
    con: duckdb.DuckDBPyConnection,
    qualified_name: str,
    select_sql: str,
) -> None:
    con.execute(f"CREATE OR REPLACE TABLE {qualified_name} AS {select_sql}")


def row_count(con: duckdb.DuckDBPyConnection, qualified_name: str) -> int:
    return int(con.execute(f"SELECT COUNT(*) FROM {qualified_name}").fetchone()[0])
