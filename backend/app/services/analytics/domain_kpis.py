from typing import Literal, Optional

import duckdb

from app.models.analytics import (
    GlobalFilterSpec,
    KPICardData,
    LockedFeatureNotice,
    OverviewAnalyticsResponse,
    OverviewChartData,
)
from app.models.common import AuditMetadata
from app.models.schema import ColumnProfile
from app.services.analytics.query_engine import (
    build_where_clause,
    fetch_date_bounds,
    fetch_filter_facets,
    get_parquet_path,
    quote_ident,
)
from app.services.profiling.service import build_table_profile


def _format_metric(val: Optional[float], fmt: Literal["integer", "float", "currency", "percentage"]) -> str:
    if val is None:
        return "—"
    if fmt == "percentage":
        return f"{val * 100:.2f}%"
    if fmt == "integer":
        return f"{int(round(val)):,}"
    if fmt == "currency":
        return f"{val:,.2f}"
    return f"{val:,.2f}"


def _format_hint_for_col(col: ColumnProfile) -> Literal["integer", "float", "currency", "percentage"]:
    if col.physical_type == "percentage":
        return "percentage"
    if col.physical_type == "currency":
        return "currency"
    if col.physical_type == "integer":
        return "integer"
    return "float"


def _pick_primary_date(columns: list[ColumnProfile], requested_date: Optional[str]) -> Optional[ColumnProfile]:
    if requested_date:
        for col in columns:
            if col.name == requested_date:
                return col
    for col in columns:
        if not col.is_empty and (col.semantic_role == "date" or col.physical_type == "datetime"):
            return col
    return None


def _measure_priority(col: ColumnProfile) -> tuple[int, str]:
    name_l = col.name.lower()
    if "sales" in name_l or "revenue" in name_l:
        return (0, name_l)
    if col.semantic_role == "revenue":
        return (1, name_l)
    if "profit" in name_l or col.semantic_role == "profit":
        return (2, name_l)
    if "price" in name_l or col.semantic_role == "price":
        return (3, name_l)
    if "cost" in name_l or col.semantic_role == "cost":
        return (4, name_l)
    if "quantity" in name_l or "qty" in name_l or col.semantic_role == "quantity":
        return (8, name_l)
    role_priority = {
        "measure": 5,
        "rating": 6,
        "duration": 7,
        "discount": 9,
        "target": 10,
    }
    return (role_priority.get(col.semantic_role, 6), name_l)


def _pick_numeric_measures(columns: list[ColumnProfile]) -> list[ColumnProfile]:
    """Rank measures: sales/revenue first, then profit, price, cost, other measures, quantity last."""
    numeric = [
        c
        for c in columns
        if not c.is_empty
        and c.physical_type in {"integer", "float", "currency", "percentage"}
        and c.semantic_role not in {"entity_id", "transaction_id", "date"}
    ]
    numeric.sort(key=_measure_priority)
    return numeric


def _pick_primary_dimension(columns: list[ColumnProfile]) -> Optional[ColumnProfile]:
    dims = [
        c
        for c in columns
        if not c.is_empty
        and (
            c.semantic_role in {"category", "geography", "dimension", "status", "target"}
            or c.physical_type in {"category", "geography", "boolean"}
        )
        and 1 <= c.unique_count <= 50
    ]
    priority = {"category": 0, "geography": 1, "status": 2, "target": 3, "dimension": 4}
    dims.sort(key=lambda c: (priority.get(c.semantic_role, 9), c.unique_count))
    return dims[0] if dims else None


def compute_overview_analytics(
    session_id: str,
    table_id: str,
    filters: GlobalFilterSpec,
) -> OverviewAnalyticsResponse:
    """Compute domain-adaptive KPI cards and overview charts deterministically in DuckDB."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    pq_lit = pq_path.as_posix().replace("'", "''")

    cols_by_name = {c.name: c for c in profile.columns}
    primary_date = _pick_primary_date(profile.columns, filters.date_column)
    effective_filters = filters.model_copy()
    if effective_filters.date_column is None and primary_date is not None:
        effective_filters.date_column = primary_date.name

    where_sql, params, filter_cols_used, applied_desc = build_where_clause(
        effective_filters, cols_by_name
    )

    conn = duckdb.connect(database=":memory:")
    try:
        date_bounds = (
            fetch_date_bounds(conn, pq_lit, primary_date.name)
            if primary_date is not None
            else None
        )
        facets = fetch_filter_facets(conn, pq_lit, profile.columns)

        count_row = conn.execute(
            f"SELECT COUNT(*) FROM read_parquet('{pq_lit}') {where_sql}",
            params,
        ).fetchone()
        rows_matched = int(count_row[0]) if count_row else 0

        if rows_matched == 0:
            return OverviewAnalyticsResponse(
                table_id=table_id,
                display_name=profile.display_name,
                domain_code=profile.domain.domain,
                domain_label=profile.domain.label,
                rows_matched=0,
                total_rows=profile.row_count,
                empty_state_reason=(
                    "No records match the active filters. Clear or broaden filters to view KPIs and charts."
                    if profile.row_count > 0
                    else "This dataset contains 0 rows."
                ),
                date_bounds=date_bounds,
                filter_facets=facets,
                kpis=[],
                locked_features=[],
                charts=[],
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=0,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=filter_cols_used,
                    calculation_description="0 rows matched the active filters; returned explicit empty state.",
                    is_demo_data=profile.is_demo_data,
                ),
            )

        kpis: list[KPICardData] = []
        locked: list[LockedFeatureNotice] = []
        charts: list[OverviewChartData] = []
        all_cols_used: list[str] = list(filter_cols_used)

        # Always-available KPI 1: Matching Record Count
        kpis.append(
            KPICardData(
                kpi_id="record_count",
                label="Records" if not applied_desc else "Filtered Records",
                value=float(rows_matched),
                formatted_value=_format_metric(float(rows_matched), "integer"),
                format_hint="integer",
                required_roles=["Any non-empty table"],
                columns_used=filter_cols_used,
                rows_used=rows_matched,
                calculation_description=f"COUNT(*) over '{profile.display_name}' ({rows_matched:,} of {profile.row_count:,} rows).",
            )
        )

        # Transaction ID distinct count (if transaction_id exists)
        tx_col = next((c for c in profile.columns if c.semantic_role == "transaction_id" and not c.is_empty), None)
        if tx_col is not None:
            qtx = quote_ident(tx_col.name)
            row = conn.execute(
                f"SELECT COUNT(DISTINCT {qtx}) FROM read_parquet('{pq_lit}') {where_sql}",
                params,
            ).fetchone()
            tx_cnt = float(row[0]) if row and row[0] is not None else 0.0
            all_cols_used.append(tx_col.name)
            kpis.append(
                KPICardData(
                    kpi_id=f"distinct_{tx_col.normalized_name}",
                    label=f"Unique {tx_col.name}",
                    value=tx_cnt,
                    formatted_value=_format_metric(tx_cnt, "integer"),
                    format_hint="integer",
                    required_roles=["transaction_id"],
                    columns_used=[tx_col.name],
                    rows_used=rows_matched,
                    calculation_description=f"COUNT(DISTINCT {tx_col.name}) across {rows_matched:,} matched rows.",
                )
            )

        # Entity ID distinct count (if entity_id exists)
        ent_col = next((c for c in profile.columns if c.semantic_role == "entity_id" and not c.is_empty), None)
        if ent_col is not None:
            qent = quote_ident(ent_col.name)
            row = conn.execute(
                f"SELECT COUNT(DISTINCT {qent}) FROM read_parquet('{pq_lit}') {where_sql}",
                params,
            ).fetchone()
            ent_cnt = float(row[0]) if row and row[0] is not None else 0.0
            all_cols_used.append(ent_col.name)
            kpis.append(
                KPICardData(
                    kpi_id=f"distinct_{ent_col.normalized_name}",
                    label=f"Unique {ent_col.name}",
                    value=ent_cnt,
                    formatted_value=_format_metric(ent_cnt, "integer"),
                    format_hint="integer",
                    required_roles=["entity_id"],
                    columns_used=[ent_col.name],
                    rows_used=rows_matched,
                    calculation_description=f"COUNT(DISTINCT {ent_col.name}) across {rows_matched:,} matched rows.",
                )
            )

        # Numeric Measures: compute adaptive KPIs strictly from the dataset's real column names
        measures = _pick_numeric_measures(profile.columns)
        if measures:
            primary_m = measures[0]
            qm = quote_ident(primary_m.name)
            m_fmt = _format_hint_for_col(primary_m)
            agg_row = conn.execute(
                f"""
                SELECT
                    SUM(CAST({qm} AS DOUBLE)),
                    AVG(CAST({qm} AS DOUBLE)),
                    MEDIAN(CAST({qm} AS DOUBLE))
                FROM read_parquet('{pq_lit}') {where_sql}
                """,
                params,
            ).fetchone()
            m_sum = float(agg_row[0]) if agg_row and agg_row[0] is not None else 0.0
            m_avg = float(agg_row[1]) if agg_row and agg_row[1] is not None else 0.0
            all_cols_used.append(primary_m.name)

            # Percentage columns shouldn't display SUM; show AVG instead
            if primary_m.physical_type != "percentage" and primary_m.semantic_role != "rating":
                kpis.append(
                    KPICardData(
                        kpi_id=f"sum_{primary_m.normalized_name}",
                        label=f"Total {primary_m.name}",
                        value=round(m_sum, 4),
                        formatted_value=_format_metric(m_sum, "float" if m_fmt == "integer" else m_fmt),
                        format_hint="float" if m_fmt == "integer" else m_fmt,
                        required_roles=[primary_m.semantic_role],
                        columns_used=[primary_m.name],
                        rows_used=rows_matched,
                        calculation_description=f"SUM({primary_m.name}) across {rows_matched:,} matched rows.",
                    )
                )

            kpis.append(
                KPICardData(
                    kpi_id=f"avg_{primary_m.normalized_name}",
                    label=f"Avg {primary_m.name}",
                    value=round(m_avg, 4),
                    formatted_value=_format_metric(m_avg, "percentage" if m_fmt == "percentage" else "float"),
                    format_hint="percentage" if m_fmt == "percentage" else "float",
                    required_roles=[primary_m.semantic_role],
                    columns_used=[primary_m.name],
                    rows_used=rows_matched,
                    calculation_description=f"AVG({primary_m.name}) across non-null values in {rows_matched:,} matched rows.",
                )
            )

            # Secondary measure (e.g., profit or cost or second metric)
            if len(measures) >= 2:
                sec_m = measures[1]
                qs = quote_ident(sec_m.name)
                s_fmt = _format_hint_for_col(sec_m)
                s_row = conn.execute(
                    f"SELECT SUM(CAST({qs} AS DOUBLE)), AVG(CAST({qs} AS DOUBLE)) FROM read_parquet('{pq_lit}') {where_sql}",
                    params,
                ).fetchone()
                s_sum = float(s_row[0]) if s_row and s_row[0] is not None else 0.0
                s_avg = float(s_row[1]) if s_row and s_row[1] is not None else 0.0
                all_cols_used.append(sec_m.name)

                if sec_m.physical_type == "percentage" or sec_m.semantic_role in {"rating", "duration"}:
                    kpis.append(
                        KPICardData(
                            kpi_id=f"avg_{sec_m.normalized_name}",
                            label=f"Avg {sec_m.name}",
                            value=round(s_avg, 4),
                            formatted_value=_format_metric(s_avg, s_fmt if s_fmt == "percentage" else "float"),
                            format_hint=s_fmt if s_fmt == "percentage" else "float",
                            required_roles=[sec_m.semantic_role],
                            columns_used=[sec_m.name],
                            rows_used=rows_matched,
                            calculation_description=f"AVG({sec_m.name}) across {rows_matched:,} matched rows.",
                        )
                    )
                else:
                    kpis.append(
                        KPICardData(
                            kpi_id=f"sum_{sec_m.normalized_name}",
                            label=f"Total {sec_m.name}",
                            value=round(s_sum, 4),
                            formatted_value=_format_metric(s_sum, "float" if s_fmt == "integer" else s_fmt),
                            format_hint="float" if s_fmt == "integer" else s_fmt,
                            required_roles=[sec_m.semantic_role],
                            columns_used=[sec_m.name],
                            rows_used=rows_matched,
                            calculation_description=f"SUM({sec_m.name}) across {rows_matched:,} matched rows.",
                        )
                    )
        else:
            locked.append(
                LockedFeatureNotice(
                    feature_id="numeric_measure_kpis",
                    label="Numeric Measure KPIs",
                    required_roles=["measure / revenue / cost / profit / price"],
                    reason="No numeric measure column found. Map a numeric column in Data Explorer to unlock sum/average KPIs.",
                )
            )

        # Target outcome rate (e.g., attrition = Yes, churn = 1/True) when target column exists
        target_col = next((c for c in profile.columns if c.semantic_role == "target" and not c.is_empty), None)
        if target_col is not None:
            qtar = quote_ident(target_col.name)
            t_row = conn.execute(
                f"""
                SELECT
                    AVG(CASE WHEN LOWER(TRIM(CAST({qtar} AS VARCHAR))) IN ('yes', 'true', '1', 'y', 'churned') THEN 1.0 ELSE 0.0 END)
                FROM read_parquet('{pq_lit}') {where_sql}
                """,
                params,
            ).fetchone()
            t_rate = float(t_row[0]) if t_row and t_row[0] is not None else 0.0
            all_cols_used.append(target_col.name)
            kpis.append(
                KPICardData(
                    kpi_id=f"rate_{target_col.normalized_name}",
                    label=f"{target_col.name} Positive Rate",
                    value=round(t_rate, 6),
                    formatted_value=_format_metric(t_rate, "percentage"),
                    format_hint="percentage",
                    required_roles=["target"],
                    columns_used=[target_col.name],
                    rows_used=rows_matched,
                    calculation_description=(
                        f"Share of matched rows where '{target_col.name}' is positive (Yes/True/1) over {rows_matched:,} rows."
                    ),
                )
            )

        # Chart 1: Time-Series Trend (only when Date + Numeric Measure exist)
        if primary_date is not None and measures:
            primary_m = measures[0]
            qdate = quote_ident(primary_date.name)
            qm = quote_ident(primary_m.name)
            agg_fn = "AVG" if (primary_m.physical_type == "percentage" or primary_m.semantic_role == "rating") else "SUM"
            grain = "month" if (date_bounds and date_bounds.min_date[:7] != date_bounds.max_date[:7]) else "day"
            trunc_unit = "MONTH" if grain == "month" else "DAY"

            date_filter_extra = f"({qdate} IS NOT NULL)"
            trend_where = f"{where_sql} AND {date_filter_extra}" if where_sql else f"WHERE {date_filter_extra}"

            trend_rows = conn.execute(
                f"""
                SELECT
                    STRFTIME(DATE_TRUNC('{trunc_unit}', CAST({qdate} AS TIMESTAMP)), '%Y-%m-%d') AS period,
                    {agg_fn}(CAST({qm} AS DOUBLE)) AS metric_value
                FROM read_parquet('{pq_lit}')
                {trend_where}
                GROUP BY period
                ORDER BY period ASC
                LIMIT 200
                """,
                params,
            ).fetchall()

            if trend_rows:
                all_cols_used.extend([primary_date.name, primary_m.name])
                y_fmt = _format_hint_for_col(primary_m)
                charts.append(
                    OverviewChartData(
                        chart_id="primary_time_trend",
                        title=f"{primary_m.name} over {primary_date.name} ({grain}ly)",
                        chart_type="line",
                        x_key="period",
                        y_key="value",
                        x_label=primary_date.name,
                        y_label=f"{agg_fn}({primary_m.name})",
                        y_format_hint="percentage" if y_fmt == "percentage" else "float",
                        data=[
                            {"period": str(r[0]), "value": round(float(r[1]), 4) if r[1] is not None else 0.0}
                            for r in trend_rows
                        ],
                        columns_used=[primary_date.name, primary_m.name],
                        rows_used=rows_matched,
                        calculation_description=(
                            f"Grouped '{primary_date.name}' by {trunc_unit.lower()} and computed {agg_fn}({primary_m.name}) "
                            f"across {rows_matched:,} matched rows."
                        ),
                    )
                )
        else:
            missing = []
            if primary_date is None:
                missing.append("date")
            if not measures:
                missing.append("numeric measure")
            locked.append(
                LockedFeatureNotice(
                    feature_id="time_series_chart",
                    label="Time-Series Trend Chart",
                    required_roles=["date", "numeric measure"],
                    reason=f"Requires {', '.join(missing)}. Map column roles in Data Explorer to unlock.",
                )
            )

        # Chart 2: Dimension Breakdown (using dataset's own dimension & measure or record count)
        primary_dim = _pick_primary_dimension(profile.columns)
        if primary_dim is not None:
            qdim = quote_ident(primary_dim.name)
            if measures:
                primary_m = measures[0]
                qm = quote_ident(primary_m.name)
                agg_fn = "AVG" if (primary_m.physical_type == "percentage" or primary_m.semantic_role == "rating") else "SUM"
                y_label = f"{agg_fn}({primary_m.name})"
                y_fmt = _format_hint_for_col(primary_m)
                expr = f"{agg_fn}(CAST({qm} AS DOUBLE))"
                used = [primary_dim.name, primary_m.name]
            else:
                y_label = "Record Count"
                y_fmt = "integer"
                expr = "COUNT(*)"
                used = [primary_dim.name]

            dim_filter_extra = f"({qdim} IS NOT NULL)"
            dim_where = f"{where_sql} AND {dim_filter_extra}" if where_sql else f"WHERE {dim_filter_extra}"

            dim_rows = conn.execute(
                f"""
                SELECT
                    CAST({qdim} AS VARCHAR) AS label,
                    {expr} AS metric_value
                FROM read_parquet('{pq_lit}')
                {dim_where}
                GROUP BY label
                ORDER BY metric_value DESC, label ASC
                LIMIT 12
                """,
                params,
            ).fetchall()

            if dim_rows:
                all_cols_used.extend(used)
                charts.append(
                    OverviewChartData(
                        chart_id="dimension_breakdown",
                        title=f"{y_label} by {primary_dim.name}",
                        chart_type="bar",
                        x_key="label",
                        y_key="value",
                        x_label=primary_dim.name,
                        y_label=y_label,
                        y_format_hint="percentage" if y_fmt == "percentage" else ("integer" if y_fmt == "integer" else "float"),
                        data=[
                            {"label": str(r[0]), "value": round(float(r[1]), 4) if r[1] is not None else 0.0}
                            for r in dim_rows
                        ],
                        columns_used=used,
                        rows_used=rows_matched,
                        calculation_description=(
                            f"Grouped by '{primary_dim.name}' and computed {y_label} across {rows_matched:,} matched rows."
                        ),
                    )
                )

    finally:
        conn.close()

    unique_cols_used = list(dict.fromkeys(all_cols_used))
    return OverviewAnalyticsResponse(
        table_id=table_id,
        display_name=profile.display_name,
        domain_code=profile.domain.domain,
        domain_label=profile.domain.label,
        rows_matched=rows_matched,
        total_rows=profile.row_count,
        empty_state_reason=None,
        date_bounds=date_bounds,
        filter_facets=facets,
        kpis=kpis,
        locked_features=locked,
        charts=charts,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=rows_matched,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=unique_cols_used,
            calculation_description=(
                f"Computed {len(kpis)} adaptive KPI(s) and {len(charts)} chart(s) in DuckDB "
                f"across {rows_matched:,} of {profile.row_count:,} row(s)."
            ),
            is_demo_data=profile.is_demo_data,
        ),
    )
