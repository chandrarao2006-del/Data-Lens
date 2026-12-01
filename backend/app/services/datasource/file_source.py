from typing import Any

import duckdb

from app.core.exceptions import DataLensError
from app.services.datasource.base import DataSource
from app.services.ingestion.session_store import get_session_paths, list_session_tables


class FileDataSource(DataSource):
    """Level 1 DuckDB-backed DataSource operating on isolated session Parquet files."""

    def list_tables(self, session_id: str) -> list[dict[str, Any]]:
        return [tbl.model_dump() for tbl in list_session_tables(session_id)]

    def get_schema(self, session_id: str, table_id: str) -> list[dict[str, Any]]:
        paths = get_session_paths(session_id)
        parquet_path = paths["processed"] / f"{table_id}.parquet"
        if not parquet_path.exists():
            raise DataLensError(f"Table '{table_id}' does not exist.", status_code=404, code="table_not_found")

        conn = duckdb.connect(database=":memory:")
        try:
            rows = conn.execute(f"DESCRIBE SELECT * FROM read_parquet('{parquet_path.as_posix()}')").fetchall()
            return [{"column_name": r[0], "column_type": r[1]} for r in rows]
        finally:
            conn.close()

    def query(
        self,
        session_id: str,
        table_id: str,
        sql: str,
        params: list[Any] | None = None,
    ) -> list[dict[str, Any]]:
        paths = get_session_paths(session_id)
        parquet_path = paths["processed"] / f"{table_id}.parquet"
        if not parquet_path.exists():
            raise DataLensError(f"Table '{table_id}' does not exist.", status_code=404, code="table_not_found")

        conn = duckdb.connect(database=":memory:")
        try:
            conn.execute(
                f"CREATE OR REPLACE VIEW active_table AS SELECT * FROM read_parquet('{parquet_path.as_posix()}')"
            )
            cursor = conn.execute(sql, params or [])
            cols = [desc[0] for desc in (cursor.description or [])]
            return [dict(zip(cols, row)) for row in cursor.fetchall()]
        finally:
            conn.close()
