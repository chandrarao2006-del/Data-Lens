from datetime import date, datetime
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from app.core.exceptions import DataLensError
from app.models.analytics import (
    AggregationType,
    CorrelationMatrixResponse,
    ExplorerQueryRequest,
    ExplorerQueryResponse,
    HistogramBin,
    NumericDistribution,
)
from app.models.common import AuditMetadata
from app.models.schema import ColumnProfile
from app.services.analytics.query_engine import (
    build_where_clause,
    get_parquet_path,
    quote_ident,
)
from app.services.profiling.service import build_table_profile


NUMERIC_TYPES = {"integer", "float", "currency", "percentage"}
NUMERIC_AGGS = {"sum", "avg", "median"}


def _serialize_val(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (pd.Timestamp, datetime, date)):
        return val.isoformat()
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        if np.isnan(val):
            return None
        return round(float(val), 6)
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    return val


def _build_agg_sql(agg: AggregationType, metric_col: str | None, cols_by_name: dict[str, ColumnProfile]) -> str:
    if agg == "count" or metric_col is None:
        return "COUNT(*)"
    prof = cols_by_name.get(metric_col)
    if prof is None:
        raise DataLensError(f"Metric column '{metric_col}' not found.", status_code=400, code="invalid_metric_column")
    if agg in NUMERIC_AGGS and prof.physical_type not in NUMERIC_TYPES:
        raise DataLensError(
            f"Aggregation '{agg}' requires a numeric column, but '{metric_col}' is '{prof.physical_type}'.",
            status_code=400,
            code="invalid_aggregation_type",
        )
    qm = quote_ident(metric_col)
    if agg == "count_distinct":
        return f"COUNT(DISTINCT {qm})"
    if agg == "sum":
        return f"SUM(CAST({qm} AS DOUBLE))"
    if agg == "avg":
        return f"AVG(CAST({qm} AS DOUBLE))"
    if agg == "median":
        return f"MEDIAN(CAST({qm} AS DOUBLE))"
    if agg == "min":
        return f"MIN({qm})"
    if agg == "max":
        return f"MAX({qm})"
    raise DataLensError(f"Unsupported aggregation '{agg}'.", status_code=400, code="unsupported_aggregation")


def _apply_search_clause(
    where_sql: str,
    params: list[Any],
    search: str | None,
    columns: list[ColumnProfile],
) -> tuple[str, list[Any]]:
    if not search or not search.strip():
        return where_sql, params
    searchable = [c for c in columns if not c.is_empty][:12]
    if not searchable:
        return where_sql, params
    term = f"%{search.strip().lower()}%"
    or_parts = [f"LOWER(COALESCE(CAST({quote_ident(c.name)} AS VARCHAR), '')) LIKE ?" for c in searchable]
    search_clause = f"({' OR '.join(or_parts)})"
    next_params = [*params, *([term] * len(searchable))]
    next_where = f"{where_sql} AND {search_clause}" if where_sql else f"WHERE {search_clause}"
    return next_where, next_params


def run_explorer_query(
    session_id: str,
    table_id: str,
    req: ExplorerQueryRequest,
    export_unlimited: bool = False,
) -> ExplorerQueryResponse:
    """Execute paginated raw grid, group-by, or pivot queries deterministically in DuckDB."""
    profile = build_table_profile(session_id, table_id)
    pq_lit = get_parquet_path(session_id, table_id).as_posix().replace("'", "''")
    cols_by_name = {c.name: c for c in profile.columns}

    where_sql, params, filter_cols, applied_desc = build_where_clause(req.filters, cols_by_name)
    where_sql, params = _apply_search_clause(where_sql, params, req.search, profile.columns)

    conn = duckdb.connect(database=":memory:")
    try:
        cnt_row = conn.execute(
            f"SELECT COUNT(*) FROM read_parquet('{pq_lit}') {where_sql}",
            params,
        ).fetchone()
        matched_rows = int(cnt_row[0]) if cnt_row else 0

        if req.mode == "raw":
            col_names = [c.name for c in profile.columns]
            order_sql = ""
            if req.sort_by:
                if req.sort_by not in cols_by_name:
                    raise DataLensError(f"Sort column '{req.sort_by}' not found.", status_code=400, code="invalid_sort_column")
                direction = "DESC" if req.sort_dir == "desc" else "ASC"
                order_sql = f"ORDER BY {quote_ident(req.sort_by)} {direction} NULLS LAST"

            if export_unlimited:
                sql = f"SELECT * FROM read_parquet('{pq_lit}') {where_sql} {order_sql}"
                cursor = conn.execute(sql, params)
            else:
                offset = (req.page - 1) * req.page_size
                sql = f"SELECT * FROM read_parquet('{pq_lit}') {where_sql} {order_sql} LIMIT ? OFFSET ?"
                cursor = conn.execute(sql, [*params, req.page_size, offset])

            out_cols = [d[0] for d in (cursor.description or [])] or col_names
            rows = [
                {col: _serialize_val(val) for col, val in zip(out_cols, rec)}
                for rec in cursor.fetchall()
            ]
            return ExplorerQueryResponse(
                mode="raw",
                columns=out_cols,
                rows=rows,
                total_rows=matched_rows,
                page=req.page,
                page_size=req.page_size,
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=matched_rows,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=list(dict.fromkeys(filter_cols + ([req.sort_by] if req.sort_by else []))),
                    calculation_description=f"Queried raw records in DuckDB ({matched_rows:,} matched of {profile.row_count:,}).",
                    is_demo_data=profile.is_demo_data,
                ),
            )

        if req.mode == "group_by":
            if not req.group_by:
                raise DataLensError("Select at least 1 column to group by.", status_code=400, code="missing_group_by")
            for g in req.group_by:
                if g not in cols_by_name:
                    raise DataLensError(f"Group-by column '{g}' not found.", status_code=400, code="invalid_group_column")

            select_dims: list[str] = []
            group_exprs: list[str] = []
            dim_labels: list[str] = []

            for g in req.group_by:
                prof = cols_by_name[g]
                qg = quote_ident(g)
                if req.time_grain and (prof.physical_type == "datetime" or prof.semantic_role == "date"):
                    trunc_map = {
                        "day": "DAY",
                        "week": "WEEK",
                        "month": "MONTH",
                        "quarter": "QUARTER",
                        "year": "YEAR",
                    }
                    unit = trunc_map[req.time_grain]
                    expr = f"STRFTIME(DATE_TRUNC('{unit}', CAST({qg} AS TIMESTAMP)), '%Y-%m-%d')"
                    alias = f"{g} ({req.time_grain})"
                    select_dims.append(f"{expr} AS {quote_ident(alias)}")
                    group_exprs.append(quote_ident(alias))
                    dim_labels.append(alias)
                else:
                    select_dims.append(f"COALESCE(CAST({qg} AS VARCHAR), '(Missing)') AS {qg}")
                    group_exprs.append(qg)
                    dim_labels.append(g)

            agg_sql = _build_agg_sql(req.aggregation, req.metric_column, cols_by_name)
            metric_label = (
                "record_count"
                if req.aggregation == "count" or not req.metric_column
                else f"{req.aggregation}_{req.metric_column}"
            )
            order_col = quote_ident(metric_label) if not req.sort_by else quote_ident(req.sort_by)
            order_dir = "ASC" if req.sort_dir == "asc" and req.sort_by else "DESC"

            sql = f"""
                SELECT {', '.join(select_dims)}, {agg_sql} AS {quote_ident(metric_label)}
                FROM read_parquet('{pq_lit}')
                {where_sql}
                GROUP BY {', '.join(group_exprs)}
                ORDER BY {order_col} {order_dir}
                LIMIT ?
            """
            cursor = conn.execute(sql, [*params, req.limit])
            out_cols = [*dim_labels, metric_label]
            rows = [
                {col: _serialize_val(val) for col, val in zip(out_cols, rec)}
                for rec in cursor.fetchall()
            ]
            used = list(dict.fromkeys([*filter_cols, *req.group_by, *([req.metric_column] if req.metric_column else [])]))
            return ExplorerQueryResponse(
                mode="group_by",
                columns=out_cols,
                rows=rows,
                total_rows=len(rows),
                page=1,
                page_size=len(rows) or req.page_size,
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=matched_rows,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=used,
                    calculation_description=(
                        f"Grouped by {', '.join(dim_labels)} computing {metric_label} across {matched_rows:,} matched rows."
                    ),
                    is_demo_data=profile.is_demo_data,
                ),
            )

        # Pivot mode: row_dim x pivot_column -> metric aggregation
        if not req.group_by or not req.pivot_column:
            raise DataLensError(
                "Pivot mode requires both a row dimension (group_by) and a pivot_column.",
                status_code=400,
                code="invalid_pivot_request",
            )
        row_dim = req.group_by[0]
        piv_col = req.pivot_column
        if row_dim not in cols_by_name or piv_col not in cols_by_name:
            raise DataLensError("Selected pivot column was not found.", status_code=400, code="invalid_pivot_column")
        if row_dim == piv_col:
            raise DataLensError("Row dimension and Pivot column must be different.", status_code=400, code="invalid_pivot_request")

        agg_sql = _build_agg_sql(req.aggregation, req.metric_column, cols_by_name)
        qr = quote_ident(row_dim)
        qp = quote_ident(piv_col)

        raw_piv = conn.execute(
            f"""
            SELECT
                COALESCE(CAST({qr} AS VARCHAR), '(Missing)') AS r_key,
                COALESCE(CAST({qp} AS VARCHAR), '(Missing)') AS c_key,
                {agg_sql} AS val
            FROM read_parquet('{pq_lit}')
            {where_sql}
            GROUP BY r_key, c_key
            """,
            params,
        ).fetchall()

        if not raw_piv:
            return ExplorerQueryResponse(
                mode="pivot",
                columns=[row_dim],
                rows=[],
                total_rows=0,
                page=1,
                page_size=req.page_size,
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=matched_rows,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=list(dict.fromkeys([*filter_cols, row_dim, piv_col])),
                    calculation_description="Pivot produced 0 cells for the active filters.",
                    is_demo_data=profile.is_demo_data,
                ),
            )

        piv_df = pd.DataFrame(raw_piv, columns=["r_key", "c_key", "val"])
        # Limit wide pivot columns to top 15 by frequency/total so UI stays responsive
        top_c_keys = (
            piv_df.groupby("c_key")["val"]
            .sum(numeric_only=True)
            .sort_values(ascending=False)
            .head(15)
            .index.tolist()
        )
        piv_df = piv_df[piv_df["c_key"].isin(top_c_keys)]
        pivoted = piv_df.pivot(index="r_key", columns="c_key", values="val").fillna(0)
        pivoted = pivoted.reset_index().rename(columns={"r_key": row_dim})

        out_cols = [str(c) for c in pivoted.columns]
        rows = [
            {col: _serialize_val(row[col]) for col in out_cols}
            for row in pivoted.head(req.limit).to_dict(orient="records")
        ]
        used = list(dict.fromkeys([*filter_cols, row_dim, piv_col, *([req.metric_column] if req.metric_column else [])]))
        return ExplorerQueryResponse(
            mode="pivot",
            columns=out_cols,
            rows=rows,
            total_rows=len(rows),
            page=1,
            page_size=len(rows) or req.page_size,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=matched_rows,
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                columns_used=used,
                calculation_description=(
                    f"Pivoted '{row_dim}' (rows) × '{piv_col}' (columns) with "
                    f"{req.aggregation}({req.metric_column or '*'}) across {matched_rows:,} matched rows."
                ),
                is_demo_data=profile.is_demo_data,
            ),
        )
    finally:
        conn.close()


def compute_correlations_and_distributions(
    session_id: str,
    table_id: str,
    filters_dict: dict[str, Any] | None = None,
) -> CorrelationMatrixResponse:
    """Compute Pearson correlation matrix and binned distributions for numeric columns."""
    from app.models.analytics import GlobalFilterSpec

    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)

    applied_desc: dict[str, Any] = {}
    if filters_dict:
        spec = GlobalFilterSpec.model_validate(filters_dict)
        if spec.date_column and spec.date_column in df.columns:
            dt_col = pd.to_datetime(df[spec.date_column], errors="coerce")
            if spec.date_start:
                df = df[dt_col >= pd.to_datetime(spec.date_start)]
            if spec.date_end:
                df = df[dt_col <= pd.to_datetime(spec.date_end)]
            applied_desc["date_range"] = {"column": spec.date_column, "start": spec.date_start, "end": spec.date_end}
        if spec.categorical_filters:
            for col_n, vals in spec.categorical_filters.items():
                if vals and col_n in df.columns:
                    df = df[df[col_n].astype(str).isin(vals)]
            applied_desc["categorical"] = spec.categorical_filters

    num_cols = [
        c.name
        for c in profile.columns
        if not c.is_empty
        and c.physical_type in NUMERIC_TYPES
        and c.semantic_role not in {"entity_id", "transaction_id"}
        and c.name in df.columns
    ][:15]

    matrix: dict[str, dict[str, float | None]] = {}
    if len(num_cols) >= 2 and len(df) >= 2:
        corr_df = df[num_cols].astype("float64").corr(method="pearson")
        for col_a in num_cols:
            matrix[col_a] = {}
            for col_b in num_cols:
                raw_v = corr_df.loc[col_a, col_b]
                matrix[col_a][col_b] = None if pd.isna(raw_v) else round(float(raw_v), 4)

    distributions: list[NumericDistribution] = []
    for col in num_cols[:8]:
        series = df[col].dropna().astype("float64")
        if len(series) == 0:
            continue
        counts, edges = np.histogram(series, bins=min(10, max(3, int(series.nunique()))))
        bins = [
            HistogramBin(
                bin_label=f"{edges[i]:.2f}–{edges[i + 1]:.2f}",
                count=int(counts[i]),
            )
            for i in range(len(counts))
        ]
        distributions.append(
            NumericDistribution(
                column=col,
                min_value=round(float(series.min()), 4),
                q1=round(float(series.quantile(0.25)), 4),
                median=round(float(series.median()), 4),
                q3=round(float(series.quantile(0.75)), 4),
                max_value=round(float(series.max()), 4),
                bins=bins,
            )
        )

    return CorrelationMatrixResponse(
        numeric_columns=num_cols,
        matrix=matrix,
        distributions=distributions,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=len(df),
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=num_cols,
            calculation_description=(
                f"Computed Pearson correlation matrix and quartile/histogram distributions across {len(num_cols)} numeric column(s)."
            ),
            is_demo_data=profile.is_demo_data,
        ),
    )
