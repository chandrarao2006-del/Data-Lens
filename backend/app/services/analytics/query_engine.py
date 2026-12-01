from pathlib import Path
from typing import Any, Optional

import duckdb

from app.core.exceptions import DataLensError
from app.models.analytics import DateBounds, FilterFacet, GlobalFilterSpec
from app.models.schema import ColumnProfile
from app.services.ingestion.session_store import get_session_paths


def quote_ident(name: str) -> str:
    """Safely quote a validated DuckDB column identifier."""
    return '"' + name.replace('"', '""') + '"'


def get_parquet_path(session_id: str, table_id: str) -> Path:
    paths = get_session_paths(session_id)
    pq_path = paths["processed"] / f"{table_id}.parquet"
    if not pq_path.exists():
        raise DataLensError(
            f"Table '{table_id}' was not found in the active session.",
            status_code=404,
            code="table_not_found",
        )
    return pq_path


def build_where_clause(
    filters: GlobalFilterSpec,
    columns_by_name: dict[str, ColumnProfile],
) -> tuple[str, list[Any], list[str], dict[str, Any]]:
    """Build a parameterized DuckDB WHERE clause strictly from whitelisted column names."""
    clauses: list[str] = []
    params: list[Any] = []
    cols_used: list[str] = []
    applied_desc: dict[str, Any] = {}

    if filters.date_column and (filters.date_start or filters.date_end):
        col_prof = columns_by_name.get(filters.date_column)
        if col_prof is None:
            raise DataLensError(
                f"Filter date column '{filters.date_column}' does not exist.",
                status_code=400,
                code="invalid_filter_column",
            )
        qcol = quote_ident(col_prof.name)
        cols_used.append(col_prof.name)
        if filters.date_start:
            clauses.append(f"CAST({qcol} AS DATE) >= CAST(? AS DATE)")
            params.append(filters.date_start[:10])
        if filters.date_end:
            clauses.append(f"CAST({qcol} AS DATE) <= CAST(? AS DATE)")
            params.append(filters.date_end[:10])
        applied_desc["date_range"] = {
            "column": col_prof.name,
            "start": filters.date_start,
            "end": filters.date_end,
        }

    if filters.categorical_filters:
        cat_applied: dict[str, list[str]] = {}
        for col_name, values in filters.categorical_filters.items():
            clean_vals = [str(v) for v in values if v is not None and str(v) != ""]
            if not clean_vals:
                continue
            col_prof = columns_by_name.get(col_name)
            if col_prof is None:
                raise DataLensError(
                    f"Filter column '{col_name}' does not exist.",
                    status_code=400,
                    code="invalid_filter_column",
                )
            qcol = quote_ident(col_prof.name)
            cols_used.append(col_prof.name)
            placeholders = ", ".join(["?"] * len(clean_vals))
            clauses.append(f"CAST({qcol} AS VARCHAR) IN ({placeholders})")
            params.extend(clean_vals)
            cat_applied[col_prof.name] = clean_vals
        if cat_applied:
            applied_desc["categorical"] = cat_applied

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params, list(dict.fromkeys(cols_used)), applied_desc


def fetch_date_bounds(
    conn: duckdb.DuckDBPyConnection,
    parquet_lit: str,
    date_col: str,
) -> Optional[DateBounds]:
    """Read exact dataset min and max dates (never today's wall-clock date)."""
    qcol = quote_ident(date_col)
    row = conn.execute(
        f"""
        SELECT
            CAST(MIN(CAST({qcol} AS DATE)) AS VARCHAR) AS min_d,
            CAST(MAX(CAST({qcol} AS DATE)) AS VARCHAR) AS max_d
        FROM read_parquet('{parquet_lit}')
        WHERE {qcol} IS NOT NULL
        """
    ).fetchone()
    if row is None or row[0] is None or row[1] is None:
        return None
    return DateBounds(column=date_col, min_date=str(row[0]), max_date=str(row[1]))


def fetch_filter_facets(
    conn: duckdb.DuckDBPyConnection,
    parquet_lit: str,
    columns: list[ColumnProfile],
    max_facets: int = 4,
    max_values: int = 30,
) -> list[FilterFacet]:
    """Fetch top distinct categorical values for global filter controls."""
    facets: list[FilterFacet] = []
    candidates = [
        c
        for c in columns
        if not c.is_empty
        and (
            c.physical_type in {"category", "geography", "boolean"}
            or c.semantic_role in {"category", "dimension", "geography", "status", "target"}
        )
        and 1 <= c.unique_count <= 200
    ]
    # Prefer semantic category/geography/status over free text
    candidates.sort(key=lambda c: (0 if c.semantic_role in {"category", "geography", "status"} else 1, c.unique_count))

    for col in candidates[:max_facets]:
        qcol = quote_ident(col.name)
        rows = conn.execute(
            f"""
            SELECT CAST({qcol} AS VARCHAR) AS val, COUNT(*) AS cnt
            FROM read_parquet('{parquet_lit}')
            WHERE {qcol} IS NOT NULL AND TRIM(CAST({qcol} AS VARCHAR)) <> ''
            GROUP BY val
            ORDER BY cnt DESC, val ASC
            LIMIT {max_values}
            """
        ).fetchall()
        vals = [str(r[0]) for r in rows]
        if vals:
            facets.append(
                FilterFacet(
                    column=col.name,
                    values=vals,
                    total_distinct=col.unique_count,
                )
            )
    return facets
