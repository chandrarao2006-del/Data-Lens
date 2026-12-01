from collections import defaultdict
import time
from typing import Any

import sqlglot
from sqlglot import exp

from app.core.exceptions import DataLensError
from app.models.analytics import GlobalFilterSpec
from app.models.assistant import PlanFilter, QueryPlan
from app.models.schema import ColumnProfile, TableProfileResponse
from app.services.analytics.query_engine import build_where_clause, quote_ident

# Sliding-window rate limit tracker: session_id -> list[monotonic_timestamp]
_RATE_LIMIT_BUCKETS: dict[str, list[float]] = defaultdict(list)

FORBIDDEN_FUNCTIONS = {
    "read_parquet",
    "read_csv",
    "read_csv_auto",
    "read_json",
    "read_json_auto",
    "sqlite_scan",
    "sqlite_attach",
    "postgres_scan",
    "http_get",
    "getenv",
    "system",
    "copy",
    "export_database",
}


def enforce_rate_limit(session_id: str, limit_per_min: int) -> None:
    """Enforce sliding-window AI/assistant rate limit per session."""
    if limit_per_min <= 0:
        return
    now = time.monotonic()
    cutoff = now - 60.0
    bucket = [ts for ts in _RATE_LIMIT_BUCKETS[session_id] if ts >= cutoff]
    if len(bucket) >= limit_per_min:
        _RATE_LIMIT_BUCKETS[session_id] = bucket
        raise DataLensError(
            f"Rate limit exceeded ({limit_per_min} assistant requests per minute). Please wait a moment.",
            status_code=429,
            code="rate_limit_exceeded",
        )
    bucket.append(now)
    _RATE_LIMIT_BUCKETS[session_id] = bucket


def clear_rate_limits() -> None:
    """Reset in-memory rate limit buckets (used in tests)."""
    _RATE_LIMIT_BUCKETS.clear()


def validate_readonly_sql(sql: str, allowed_columns: set[str], max_limit: int = 100) -> str:
    """Validate SQL via sqlglot AST: single SELECT on active_table, whitelisted columns only."""
    cleaned = sql.strip()
    if not cleaned:
        raise DataLensError("Empty SQL statement is not allowed.", status_code=400, code="unsafe_sql")

    try:
        statements = sqlglot.parse(cleaned, read="duckdb")
    except Exception as exc:
        raise DataLensError(f"SQL syntax rejected by guard: {exc}", status_code=400, code="unsafe_sql") from exc

    if len(statements) != 1 or statements[0] is None:
        raise DataLensError(
            "Only a single read-only SELECT statement is allowed.",
            status_code=400,
            code="unsafe_sql",
        )

    tree = statements[0]
    if not isinstance(tree, exp.Select):
        raise DataLensError(
            "Blocked non-SELECT SQL statement.",
            status_code=400,
            code="unsafe_sql",
        )

    # Disallow dangerous statement/expression types inside AST
    forbidden_nodes = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Merge,
        exp.Command,
        exp.Union,
    )
    for node in tree.walk():
        if isinstance(node, forbidden_nodes):
            raise DataLensError(
                f"Blocked disallowed SQL operation: {type(node).__name__}",
                status_code=400,
                code="unsafe_sql",
            )
        if isinstance(node, exp.Anonymous):
            fn_name = node.name.lower() if node.name else ""
            if fn_name in FORBIDDEN_FUNCTIONS:
                raise DataLensError(
                    f"Blocked disallowed SQL function: {fn_name}",
                    status_code=400,
                    code="unsafe_sql",
                )
        if isinstance(node, exp.Table):
            tbl_name = (node.name or "").strip().lower()
            if tbl_name != "active_table":
                raise DataLensError(
                    f"Blocked table reference '{node.name}'. Only 'active_table' is permitted.",
                    status_code=400,
                    code="unsafe_sql",
                )

    # Collect aliases defined in projection so ORDER BY / GROUP BY alias isn't flagged as missing column
    aliases = {alias.alias.lower() for alias in tree.find_all(exp.Alias) if alias.alias}
    allowed_lower = {c.lower() for c in allowed_columns}

    for col_node in tree.find_all(exp.Column):
        col_name = (col_node.name or "").strip()
        if not col_name or col_name == "*":
            continue
        if col_name.lower() not in allowed_lower and col_name.lower() not in aliases:
            raise DataLensError(
                f"SQL references unknown or unauthorized column '{col_name}'.",
                status_code=400,
                code="invalid_plan_column",
            )

    # Enforce safe LIMIT
    limit_node = tree.args.get("limit")
    if limit_node is None:
        tree = tree.limit(max_limit)
    else:
        limit_expr = limit_node.expression
        if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
            val = int(limit_expr.this)
            if val > max_limit or val < 1:
                tree = tree.limit(max_limit)
        else:
            tree = tree.limit(max_limit)

    return tree.sql(dialect="duckdb")


def validate_query_plan(plan: QueryPlan, profile: TableProfileResponse) -> QueryPlan:
    """Verify every column referenced in QueryPlan belongs to the dataset schema."""
    allowed = {col.name for col in profile.columns}
    if plan.metric_column and plan.metric_column not in allowed:
        raise DataLensError(
            f"QueryPlan referenced unknown metric column '{plan.metric_column}'.",
            status_code=400,
            code="invalid_plan_column",
        )
    if plan.group_by and plan.group_by not in allowed:
        raise DataLensError(
            f"QueryPlan referenced unknown group_by column '{plan.group_by}'.",
            status_code=400,
            code="invalid_plan_column",
        )
    if plan.date_column and plan.date_column not in allowed:
        raise DataLensError(
            f"QueryPlan referenced unknown date column '{plan.date_column}'.",
            status_code=400,
            code="invalid_plan_column",
        )
    for flt in plan.filters:
        if flt.column not in allowed:
            raise DataLensError(
                f"QueryPlan filter referenced unknown column '{flt.column}'.",
                status_code=400,
                code="invalid_plan_column",
            )
    if plan.sql_override:
        validated_sql = validate_readonly_sql(plan.sql_override, allowed)
        plan = plan.model_copy(update={"sql_override": validated_sql})
    return plan


def _compile_plan_filters(
    plan_filters: list[PlanFilter],
    columns_by_name: dict[str, ColumnProfile],
) -> tuple[list[str], list[Any], list[str]]:
    clauses: list[str] = []
    params: list[Any] = []
    cols_used: list[str] = []

    for flt in plan_filters:
        col = columns_by_name[flt.column]
        qcol = quote_ident(col.name)
        cols_used.append(col.name)
        op = flt.operator
        if op == "eq":
            clauses.append(f"LOWER(CAST({qcol} AS VARCHAR)) = LOWER(?)")
            params.append(str(flt.value))
        elif op == "neq":
            clauses.append(f"LOWER(CAST({qcol} AS VARCHAR)) != LOWER(?)")
            params.append(str(flt.value))
        elif op == "contains":
            clauses.append(f"LOWER(CAST({qcol} AS VARCHAR)) LIKE LOWER(?)")
            params.append(f"%{flt.value}%")
        elif op == "in" and isinstance(flt.value, list) and flt.value:
            placeholders = ", ".join(["?"] * len(flt.value))
            clauses.append(f"CAST({qcol} AS VARCHAR) IN ({placeholders})")
            params.extend([str(v) for v in flt.value])
        elif op in {"gt", "gte", "lt", "lte"}:
            sql_op = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[op]
            clauses.append(f"TRY_CAST({qcol} AS DOUBLE) {sql_op} ?")
            params.append(float(flt.value))
    return clauses, params, cols_used


def compile_plan_sql(
    plan: QueryPlan,
    profile: TableProfileResponse,
    global_filters: GlobalFilterSpec,
) -> tuple[str, list[Any], list[str], dict[str, Any]]:
    """Compile a validated QueryPlan to parameterized DuckDB SQL over active_table."""
    columns_by_name = {c.name: c for c in profile.columns}
    allowed_cols = set(columns_by_name.keys())

    base_where, base_params, base_cols, applied_desc = build_where_clause(global_filters, columns_by_name)
    plan_clauses, plan_params, plan_cols = _compile_plan_filters(plan.filters, columns_by_name)

    all_clauses: list[str] = []
    if base_where.startswith("WHERE "):
        all_clauses.append(base_where[6:])
    all_clauses.extend(plan_clauses)
    where_sql = f"WHERE {' AND '.join(all_clauses)}" if all_clauses else ""

    params = [*base_params, *plan_params]
    cols_used = list(dict.fromkeys([*base_cols, *plan_cols]))
    if plan.filters:
        applied_desc["question_filters"] = [f.model_dump() for f in plan.filters]

    if plan.sql_override:
        validated = validate_readonly_sql(plan.sql_override, allowed_cols)
        return validated, [], cols_used, applied_desc

    agg_fn = plan.aggregation.upper()
    if plan.intent == "metric_summary":
        if plan.metric_column and agg_fn != "COUNT":
            qm = quote_ident(plan.metric_column)
            cols_used.append(plan.metric_column)
            sql = (
                f"SELECT COUNT(*) AS row_count, "
                f"ROUND(SUM(TRY_CAST({qm} AS DOUBLE)), 4) AS total_value, "
                f"ROUND(AVG(TRY_CAST({qm} AS DOUBLE)), 4) AS avg_value, "
                f"ROUND(MIN(TRY_CAST({qm} AS DOUBLE)), 4) AS min_value, "
                f"ROUND(MAX(TRY_CAST({qm} AS DOUBLE)), 4) AS max_value "
                f"FROM active_table {where_sql}"
            )
        else:
            sql = f"SELECT COUNT(*) AS row_count FROM active_table {where_sql}"
        validated = validate_readonly_sql(sql, allowed_cols, max_limit=10)
        return validated, params, list(dict.fromkeys(cols_used)), applied_desc

    if plan.intent in {"groupby_aggregate", "top_n"}:
        assert plan.group_by is not None
        qg = quote_ident(plan.group_by)
        cols_used.append(plan.group_by)
        order_kw = "ASC" if plan.sort_dir == "asc" else "DESC"
        if plan.metric_column and agg_fn != "COUNT":
            qm = quote_ident(plan.metric_column)
            cols_used.append(plan.metric_column)
            metric_expr = f"ROUND({agg_fn}(TRY_CAST({qm} AS DOUBLE)), 4)"
            alias_name = quote_ident(f"{plan.aggregation}_{plan.metric_column}")
        else:
            metric_expr = "COUNT(*)"
            alias_name = quote_ident("row_count")
        sql = (
            f"SELECT COALESCE(CAST({qg} AS VARCHAR), '(Missing)') AS {quote_ident(plan.group_by)}, "
            f"{metric_expr} AS {alias_name}, COUNT(*) AS record_count "
            f"FROM active_table {where_sql} "
            f"GROUP BY 1 ORDER BY 2 {order_kw} NULLS LAST LIMIT {plan.limit}"
        )
        validated = validate_readonly_sql(sql, allowed_cols, max_limit=plan.limit)
        return validated, params, list(dict.fromkeys(cols_used)), applied_desc

    if plan.intent == "time_trend":
        assert plan.date_column is not None
        qd = quote_ident(plan.date_column)
        cols_used.append(plan.date_column)
        grain_map = {"day": "day", "week": "week", "month": "month", "quarter": "quarter", "year": "year"}
        grain = grain_map.get(plan.time_grain, "month")
        extra_non_null = f"TRY_CAST({qd} AS TIMESTAMP) IS NOT NULL"
        trend_where = f"{where_sql} AND {extra_non_null}" if where_sql else f"WHERE {extra_non_null}"
        if plan.metric_column and agg_fn != "COUNT":
            qm = quote_ident(plan.metric_column)
            cols_used.append(plan.metric_column)
            metric_expr = f"ROUND({agg_fn}(TRY_CAST({qm} AS DOUBLE)), 4)"
            alias_name = quote_ident(f"{plan.aggregation}_{plan.metric_column}")
        else:
            metric_expr = "COUNT(*)"
            alias_name = quote_ident("row_count")
        sql = (
            f"SELECT STRFTIME(DATE_TRUNC('{grain}', TRY_CAST({qd} AS TIMESTAMP)), '%Y-%m-%d') AS period, "
            f"{metric_expr} AS {alias_name} "
            f"FROM active_table {trend_where} "
            f"GROUP BY 1 ORDER BY 1 ASC LIMIT {plan.limit}"
        )
        validated = validate_readonly_sql(sql, allowed_cols, max_limit=plan.limit)
        return validated, params, list(dict.fromkeys(cols_used)), applied_desc

    # Default read-only sample
    sql = f"SELECT * FROM active_table {where_sql} LIMIT {plan.limit}"
    validated = validate_readonly_sql(sql, allowed_cols, max_limit=plan.limit)
    return validated, params, list(dict.fromkeys(cols_used)), applied_desc
