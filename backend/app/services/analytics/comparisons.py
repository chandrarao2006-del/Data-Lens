from typing import Optional

import duckdb

from app.core.exceptions import DataLensError
from app.models.common import AuditMetadata
from app.models.insights import (
    DriverContribution,
    ParetoItem,
    PeriodCompareRequest,
    PeriodCompareResponse,
)
from app.services.analytics.domain_kpis import (
    _pick_numeric_measures,
    _pick_primary_date,
    _pick_primary_dimension,
)
from app.services.analytics.query_engine import (
    build_where_clause,
    get_parquet_path,
    quote_ident,
)
from app.services.profiling.service import build_table_profile


TRUNC_MAP = {
    "day": "DAY",
    "week": "WEEK",
    "month": "MONTH",
    "quarter": "QUARTER",
    "year": "YEAR",
}


def compute_period_comparison_and_pareto(
    session_id: str,
    table_id: str,
    req: PeriodCompareRequest,
) -> PeriodCompareResponse:
    """Compute chronological period-over-period delta, Pareto 80/20, and driver associations."""
    profile = build_table_profile(session_id, table_id)
    pq_lit = get_parquet_path(session_id, table_id).as_posix().replace("'", "''")
    cols_by_name = {c.name: c for c in profile.columns}

    date_col = _pick_primary_date(profile.columns, req.date_column)
    measures = _pick_numeric_measures(profile.columns)
    metric_col = cols_by_name.get(req.metric_column) if req.metric_column else (measures[0] if measures else None)
    dim_col = _pick_primary_dimension(profile.columns)

    if req.date_column and date_col is None:
        raise DataLensError(f"Date column '{req.date_column}' not found.", status_code=400, code="invalid_date_column")
    if req.metric_column and metric_col is None:
        raise DataLensError(f"Metric column '{req.metric_column}' not found.", status_code=400, code="invalid_metric_column")

    eff_filters = req.filters.model_copy()
    if eff_filters.date_column is None and date_col is not None:
        eff_filters.date_column = date_col.name

    where_sql, params, filter_cols, applied_desc = build_where_clause(eff_filters, cols_by_name)

    conn = duckdb.connect(database=":memory:")
    try:
        cnt_row = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{pq_lit}') {where_sql}", params).fetchone()
        rows_matched = int(cnt_row[0]) if cnt_row else 0

        # Compute Pareto even if date column is absent (when dim + measure/count exist)
        pareto_items: list[ParetoItem] = []
        pareto_top_count = 0
        pareto_top_share = 0.0
        if dim_col is not None and rows_matched > 0:
            qdim = quote_ident(dim_col.name)
            if metric_col is not None and req.aggregation != "count":
                qm = quote_ident(metric_col.name)
                agg_expr = f"{req.aggregation.upper()}(CAST({qm} AS DOUBLE))"
            else:
                agg_expr = "COUNT(*)"

            p_rows = conn.execute(
                f"""
                SELECT COALESCE(CAST({qdim} AS VARCHAR), '(Missing)') AS lbl, {agg_expr} AS val
                FROM read_parquet('{pq_lit}')
                {where_sql}
                GROUP BY lbl
                HAVING val > 0
                ORDER BY val DESC, lbl ASC
                LIMIT 50
                """,
                params,
            ).fetchall()

            total_pos = sum(float(r[1]) for r in p_rows)
            if total_pos > 0:
                cum = 0.0
                threshold_crossed = False
                for lbl, raw_v in p_rows:
                    val = float(raw_v)
                    share = (val / total_pos) * 100.0
                    cum += share
                    in_top = not threshold_crossed
                    if in_top:
                        pareto_top_count += 1
                        pareto_top_share = cum
                    if cum >= 80.0:
                        threshold_crossed = True
                    pareto_items.append(
                        ParetoItem(
                            label=str(lbl),
                            value=round(val, 4),
                            share_pct=round(share, 2),
                            cumulative_pct=round(min(100.0, cum), 2),
                            in_top_80=in_top,
                        )
                    )

        if date_col is None or (metric_col is None and req.aggregation != "count"):
            missing_roles = []
            if date_col is None:
                missing_roles.append("date")
            if metric_col is None and req.aggregation != "count":
                missing_roles.append("numeric measure")
            return PeriodCompareResponse(
                available=False,
                unavailable_reason=f"Period comparison requires: {', '.join(missing_roles)}.",
                required_roles=["date", "numeric measure"],
                pareto_dimension=dim_col.name if dim_col else None,
                pareto_items=pareto_items,
                pareto_top_count=pareto_top_count,
                pareto_top_share_pct=round(pareto_top_share, 2),
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=rows_matched,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=filter_cols,
                    calculation_description="Period comparison unavailable due to missing date/measure role.",
                    is_demo_data=profile.is_demo_data,
                ),
            )

        qdate = quote_ident(date_col.name)
        unit = TRUNC_MAP[req.grain]
        if req.aggregation == "count" or metric_col is None:
            agg_sql = "COUNT(*)"
            metric_label = "record_count"
        else:
            qm = quote_ident(metric_col.name)
            agg_sql = f"{req.aggregation.upper()}(CAST({qm} AS DOUBLE))"
            metric_label = metric_col.name

        date_not_null = f"{qdate} IS NOT NULL"
        p_where = f"{where_sql} AND {date_not_null}" if where_sql else f"WHERE {date_not_null}"

        period_rows = conn.execute(
            f"""
            SELECT
                STRFTIME(DATE_TRUNC('{unit}', CAST({qdate} AS TIMESTAMP)), '%Y-%m-%d') AS p_key,
                {agg_sql} AS p_val
            FROM read_parquet('{pq_lit}')
            {p_where}
            GROUP BY p_key
            ORDER BY p_key ASC
            """,
            params,
        ).fetchall()

        periods = [(str(r[0]), float(r[1]) if r[1] is not None else 0.0) for r in period_rows]
        available_periods = [p[0] for p in periods]

        if len(periods) < 2:
            return PeriodCompareResponse(
                available=False,
                unavailable_reason=(
                    f"Only {len(periods)} {req.grain} period(s) found in '{date_col.name}'. "
                    "At least 2 periods are required for period-over-period comparison."
                ),
                date_column=date_col.name,
                metric_column=metric_label,
                grain=req.grain,
                available_periods=available_periods,
                pareto_dimension=dim_col.name if dim_col else None,
                pareto_items=pareto_items,
                pareto_top_count=pareto_top_count,
                pareto_top_share_pct=round(pareto_top_share, 2),
                meta=AuditMetadata(
                    session_id=session_id,
                    table_id=table_id,
                    rows_used=rows_matched,
                    total_rows=profile.row_count,
                    filters_applied=applied_desc,
                    columns_used=list(dict.fromkeys([*filter_cols, date_col.name, metric_label])),
                    calculation_description="Insufficient distinct time periods for comparison.",
                    is_demo_data=profile.is_demo_data,
                ),
            )

        period_map = dict(periods)
        curr_p = req.current_period if req.current_period in period_map else available_periods[-1]
        if req.previous_period and req.previous_period in period_map:
            prev_p = req.previous_period
        else:
            curr_idx = available_periods.index(curr_p)
            prev_p = available_periods[curr_idx - 1] if curr_idx > 0 else available_periods[0]

        curr_v = period_map[curr_p]
        prev_v = period_map[prev_p]
        abs_diff = round(curr_v - prev_v, 4)

        pct_change: Optional[float]
        if prev_v == 0.0:
            pct_change = None
            pct_note = f"Baseline period ({prev_p}) is 0; percentage change is undefined."
        else:
            pct_change = round(((curr_v - prev_v) / abs(prev_v)) * 100.0, 2)
            direction = "increase" if abs_diff >= 0 else "decrease"
            pct_note = f"{abs(pct_change):.2f}% {direction} from {prev_p} to {curr_p}."

        # Driver analysis across up to 3 categorical/dimension columns (strictly associative wording)
        drivers: list[DriverContribution] = []
        cat_dims = [
            c
            for c in profile.columns
            if not c.is_empty
            and (
                c.semantic_role in {"category", "geography", "status", "dimension", "target"}
                or c.physical_type in {"category", "geography", "boolean"}
            )
            and 1 < c.unique_count <= 30
        ][:3]

        for dcol in cat_dims:
            qd = quote_ident(dcol.name)
            d_rows = conn.execute(
                f"""
                SELECT
                    COALESCE(CAST({qd} AS VARCHAR), '(Missing)') AS seg,
                    STRFTIME(DATE_TRUNC('{unit}', CAST({qdate} AS TIMESTAMP)), '%Y-%m-%d') AS p_key,
                    {agg_sql} AS p_val
                FROM read_parquet('{pq_lit}')
                {p_where}
                GROUP BY seg, p_key
                """,
                params,
            ).fetchall()

            seg_map: dict[str, dict[str, float]] = {}
            for seg, pk, pv in d_rows:
                pk_s = str(pk)
                if pk_s not in {curr_p, prev_p}:
                    continue
                seg_map.setdefault(str(seg), {})[pk_s] = float(pv) if pv is not None else 0.0

            for seg, pvals in seg_map.items():
                pv_prev = pvals.get(prev_p, 0.0)
                pv_curr = pvals.get(curr_p, 0.0)
                delta = round(pv_curr - pv_prev, 4)
                if delta == 0:
                    continue
                verb = "higher" if delta > 0 else "lower"
                drivers.append(
                    DriverContribution(
                        dimension=dcol.name,
                        segment=seg,
                        previous_value=round(pv_prev, 4),
                        current_value=round(pv_curr, 4),
                        delta=delta,
                        statement=(
                            f"{dcol.name} = '{seg}' was associated with {abs(delta):,.2f} "
                            f"{verb} {metric_label} ({pv_prev:,.2f} -> {pv_curr:,.2f})."
                        ),
                    )
                )

        drivers.sort(key=lambda d: abs(d.delta), reverse=True)
        drivers = drivers[:10]

    finally:
        conn.close()

    used_cols = list(
        dict.fromkeys(
            [*filter_cols, date_col.name, metric_label, *([dim_col.name] if dim_col else [])]
        )
    )
    return PeriodCompareResponse(
        available=True,
        date_column=date_col.name,
        metric_column=metric_label,
        grain=req.grain,
        available_periods=available_periods,
        current_period=curr_p,
        previous_period=prev_p,
        current_value=round(curr_v, 4),
        previous_value=round(prev_v, 4),
        absolute_diff=abs_diff,
        pct_change=pct_change,
        pct_change_note=pct_note,
        pareto_dimension=dim_col.name if dim_col else None,
        pareto_items=pareto_items,
        pareto_top_count=pareto_top_count,
        pareto_top_share_pct=round(pareto_top_share, 2),
        drivers=drivers,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=rows_matched,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=used_cols,
            calculation_description=(
                f"Compared {req.aggregation}({metric_label}) between '{prev_p}' and '{curr_p}' "
                f"by {req.grain} on '{date_col.name}' across {rows_matched:,} matched rows."
            ),
            is_demo_data=profile.is_demo_data,
        ),
    )
