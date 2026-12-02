from collections import defaultdict
from typing import Any, Literal
import uuid

import duckdb

from app.core.config import get_settings
from app.models.analytics import GlobalFilterSpec
from app.models.assistant import (
    AskRequest,
    AskResponse,
    QueryPlan,
    SuggestionsResponse,
)
from app.models.common import AuditMetadata
from app.models.insights import InsightsRequest, PeriodCompareRequest
from app.services.analytics.comparisons import compute_period_comparison_and_pareto
from app.services.analytics.query_engine import get_parquet_path
from app.services.assistant.planner import (
    compile_plan_sql,
    enforce_rate_limit,
    validate_query_plan,
)
from app.services.assistant.provider import GeminiProvider
from app.services.assistant.rule_fallback import (
    build_rule_based_query_plan,
    generate_suggested_questions,
)
from app.services.insights.engine import generate_smart_insights
from app.services.profiling.service import build_table_profile

# Session-scoped follow-up state: (session_id, table_id, conversation_id) -> context dict
_CONVERSATION_STATE: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(dict)


def _format_num(val: Any) -> str:
    if isinstance(val, bool) or val is None:
        return str(val)
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, float):
        return f"{val:,.2f}"
    return str(val)


def _build_deterministic_answer(
    plan: QueryPlan,
    rows: list[dict[str, Any]],
    columns: list[str],
    calc_desc: str,
) -> str:
    if not rows:
        return f"No matching records were found for this query ({calc_desc})."

    base_ans = f"Found {len(rows)} results from your data."
    if plan.intent == "metric_summary":
        r = rows[0]
        if "total_value" in r and plan.metric_column:
            base_ans = (
                f"Across {r['row_count']:,} rows, total {plan.metric_column} is "
                f"{_format_num(r['total_value'])} (average {_format_num(r['avg_value'])}, "
                f"from {_format_num(r['min_value'])} up to {_format_num(r['max_value'])})."
            )
        else:
            base_ans = f"There are {r.get('row_count', 0):,} matching rows."
    elif plan.intent in {"groupby_aggregate", "top_n"} and len(columns) >= 2:
        dim_col, val_col = columns[0], columns[1]
        preview = ", ".join(
            f"{row.get(dim_col)} ({_format_num(row.get(val_col))})" for row in rows[:5]
        )
        base_ans = f"Here is {val_col} by {dim_col} (top {len(rows)}): {preview}."
    elif plan.intent == "time_trend" and len(columns) >= 2:
        val_col = columns[1]
        first = rows[0]
        last = rows[-1]
        base_ans = (
            f"Across {len(rows)} {plan.time_grain} periods, {val_col} went from "
            f"{_format_num(first[val_col])} ({first['period']}) to {_format_num(last[val_col])} ({last['period']})."
        )

    if plan.matched_note:
        return f"{plan.matched_note} {base_ans}"
    return base_ans


def get_suggestions(session_id: str, table_id: str) -> SuggestionsResponse:
    settings = get_settings()
    profile = build_table_profile(session_id, table_id)
    mode: Literal["gemini", "builtin"] = settings.ai_mode
    ai_label: Literal["AI mode", "Built-in mode"] = "AI mode" if mode == "gemini" else "Built-in mode"
    return SuggestionsResponse(
        session_id=session_id,
        table_id=table_id,
        mode=mode,
        ai_label=ai_label,
        suggestions=generate_suggested_questions(profile),
    )


def ask_data_lens(session_id: str, table_id: str, req: AskRequest) -> AskResponse:
    """Answer a natural-language question using LLM/Rule QueryPlan + DuckDB execution."""
    settings = get_settings()
    enforce_rate_limit(session_id, settings.ai_rate_limit_per_min)

    profile = build_table_profile(session_id, table_id)
    pq_lit = get_parquet_path(session_id, table_id).as_posix().replace("'", "''")
    conv_id = req.conversation_id or str(uuid.uuid4())[:12]
    state_key = (session_id, table_id, conv_id)
    follow_ctx = _CONVERSATION_STATE.get(state_key, {})

    provider = GeminiProvider(settings)
    mode: Literal["gemini", "builtin"] = "gemini" if provider.is_configured() else "builtin"
    ai_label: Literal["AI mode", "Built-in mode"] = "AI mode" if mode == "gemini" else "Built-in mode"
    fallback_notice: str | None = None

    plan: QueryPlan | None = None
    if mode == "gemini":
        plan = provider.generate_query_plan(req.question, profile, follow_ctx)
        if plan is None:
            # Graceful operational fallback if Gemini API call failed/unavailable
            mode = "builtin"
            ai_label = "Built-in mode"
            if provider.last_http_status or provider.last_error_code:
                err_tag = f"error {provider.last_http_status}" if provider.last_http_status else (provider.last_error_code or provider.last_error_reason)
                fallback_notice = (
                    f"Could not reach Gemini AI right now ({err_tag}), so we switched to Basic mode."
                )
            else:
                fallback_notice = "Could not reach Gemini AI right now, so we switched to Basic mode."

    if plan is None:
        plan = build_rule_based_query_plan(req.question, profile, follow_ctx)

    # Validate QueryPlan strictly against active schema (raises 400 on unknown/malicious columns or SQL)
    plan = validate_query_plan(plan, profile)

    # Handle unsupported / role-gated intents cleanly without inventing numbers
    if plan.intent == "unsupported":
        return AskResponse(
            session_id=session_id,
            table_id=table_id,
            conversation_id=conv_id,
            question=req.question,
            mode=mode,
            ai_label=ai_label,
            answer=plan.explanation or f"Requires: {', '.join(plan.required_roles)}",
            query_plan=plan,
            sql_executed="-- Blocked by role-gating check (missing required column roles)",
            chart_type="none",
            columns=[],
            rows=[],
            available=False,
            unavailable_reason=plan.explanation,
            required_roles=plan.required_roles,
            matched_note=plan.matched_note,
            alternative_columns=plan.alternative_columns,
            fallback_notice=fallback_notice,
            follow_up_context=follow_ctx,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                filters_applied={},
                columns_used=[],
                calculation_description=plan.explanation,
            ),
        )

    # Handle schema_info directly from verified TableProfileResponse
    if plan.intent == "schema_info":
        schema_rows = [
            {
                "column": c.name,
                "type": c.physical_type,
                "semantic_role": c.semantic_role,
                "missing_pct": round(c.missing_pct * 100.0, 2),
                "unique_count": c.unique_count,
            }
            for c in profile.columns
        ]
        q = profile.quality
        answer = (
            f"Dataset '{profile.display_name}' has {profile.row_count:,} rows and {profile.column_count} columns "
            f"(domain: {profile.domain.label}). Overall Data Quality Score is {q.overall_score:.1f}/100 "
            f"(Completeness {q.completeness_score:.1f}, Uniqueness {q.uniqueness_score:.1f}, "
            f"Validity {q.validity_score:.1f}, Consistency {q.consistency_score:.1f})."
        )
        return AskResponse(
            session_id=session_id,
            table_id=table_id,
            conversation_id=conv_id,
            question=req.question,
            mode=mode,
            ai_label=ai_label,
            answer=answer,
            query_plan=plan,
            sql_executed="-- Served from verified TableProfile metadata",
            chart_type="table",
            columns=["column", "type", "semantic_role", "missing_pct", "unique_count"],
            rows=schema_rows,
            available=True,
            follow_up_context=follow_ctx,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=profile.row_count,
                total_rows=profile.row_count,
                filters_applied={},
                columns_used=[c.name for c in profile.columns],
                calculation_description="Read verified schema profile and Data Quality breakdown.",
            ),
        )

    # Delegate period comparison & Pareto to Phase 5 deterministic analytics module
    if plan.intent in {"period_compare", "pareto"}:
        eff_global = _merge_plan_filters_into_global(req.filters, plan)
        comp_agg: Literal["sum", "avg", "count"] = (
            "avg" if plan.aggregation == "avg" else ("count" if plan.aggregation == "count" else "sum")
        )
        comp_resp = compute_period_comparison_and_pareto(
            session_id,
            table_id,
            PeriodCompareRequest(
                date_column=plan.date_column,
                metric_column=plan.metric_column,
                aggregation=comp_agg,
                grain=plan.time_grain,
                filters=eff_global,
            ),
        )
        if plan.intent == "period_compare":
            if not comp_resp.available:
                return AskResponse(
                    session_id=session_id,
                    table_id=table_id,
                    conversation_id=conv_id,
                    question=req.question,
                    mode=mode,
                    ai_label=ai_label,
                    answer=comp_resp.unavailable_reason or "Period comparison unavailable.",
                    query_plan=plan,
                    sql_executed="-- Requires date + numeric measure roles",
                    chart_type="none",
                    columns=[],
                    rows=[],
                    available=False,
                    unavailable_reason=comp_resp.unavailable_reason,
                    required_roles=comp_resp.required_roles,
                    follow_up_context=follow_ctx,
                    meta=comp_resp.meta,
                )
            rows = [
                {
                    "period": comp_resp.previous_period,
                    "role": "previous",
                    "value": comp_resp.previous_value,
                },
                {
                    "period": comp_resp.current_period,
                    "role": "latest",
                    "value": comp_resp.current_value,
                },
            ]
            pct_str = f"{comp_resp.pct_change:+.2f}%" if comp_resp.pct_change is not None else "N/A (zero baseline)"
            answer = (
                f"Latest {comp_resp.grain} ({comp_resp.current_period}) {comp_resp.metric_column} is "
                f"{_format_num(comp_resp.current_value)} vs previous ({comp_resp.previous_period}) "
                f"{_format_num(comp_resp.previous_value)}: change {_format_num(comp_resp.absolute_diff)} ({pct_str})."
            )
            chart_type: Literal["none", "bar", "line", "table"] = "bar"
            cols = ["period", "role", "value"]
        else:
            rows = [
                {
                    "segment": item.label,
                    "value": item.value,
                    "share_pct": round(item.share_pct, 2),
                    "cumulative_pct": round(item.cumulative_pct, 2),
                    "in_top_80": item.in_top_80,
                }
                for item in comp_resp.pareto_items
            ]
            answer = (
                f"Pareto 80/20 on {comp_resp.pareto_dimension}: top {comp_resp.pareto_top_count} segment(s) "
                f"account for {comp_resp.pareto_top_share_pct:.1f}% of {comp_resp.metric_column}."
            )
            chart_type = "bar"
            cols = ["segment", "value", "share_pct", "cumulative_pct", "in_top_80"]

        new_ctx = {
            "intent": plan.intent,
            "metric_column": comp_resp.metric_column,
            "group_by": comp_resp.pareto_dimension,
            "date_column": comp_resp.date_column,
            "filters": [f.model_dump() for f in plan.filters],
        }
        _CONVERSATION_STATE[state_key] = new_ctx
        return AskResponse(
            session_id=session_id,
            table_id=table_id,
            conversation_id=conv_id,
            question=req.question,
            mode=mode,
            ai_label=ai_label,
            answer=answer,
            query_plan=plan,
            sql_executed=f"-- Delegated to Phase 5 DuckDB engine: {comp_resp.meta.calculation_description}",
            chart_type=chart_type,
            columns=cols,
            rows=rows,
            available=True,
            follow_up_context=new_ctx,
            meta=comp_resp.meta,
        )

    # Delegate Smart Insights
    if plan.intent == "insights":
        ins_resp = generate_smart_insights(session_id, table_id, InsightsRequest(filters=req.filters))
        rows = [
            {
                "category": card.category,
                "title": card.title,
                "confidence": card.confidence,
                "explanation": card.explanation,
                "suggested_action": card.suggested_action,
            }
            for card in ins_resp.insights
        ]
        top_titles = "; ".join(card.title for card in ins_resp.insights[:3])
        answer = (
            f"Generated {len(ins_resp.insights)} verified Smart Insights"
            + (f": {top_titles}." if top_titles else " (no significant anomalies detected).")
        )
        return AskResponse(
            session_id=session_id,
            table_id=table_id,
            conversation_id=conv_id,
            question=req.question,
            mode=mode,
            ai_label=ai_label,
            answer=answer,
            query_plan=plan,
            sql_executed="-- Delegated to deterministic Smart Insights engine",
            chart_type="table",
            columns=["category", "title", "confidence", "explanation", "suggested_action"],
            rows=rows,
            available=True,
            follow_up_context=follow_ctx,
            meta=ins_resp.meta,
        )

    # Compile & execute validated SQL on active_table TEMP VIEW inside DuckDB
    sql_query, params, cols_used, applied_desc = compile_plan_sql(plan, profile, req.filters)
    conn = duckdb.connect(":memory:")
    try:
        conn.execute(f"CREATE OR REPLACE TEMP VIEW active_table AS SELECT * FROM read_parquet('{pq_lit}')")
        cur = conn.execute(sql_query, params)
        col_names = [desc[0] for desc in cur.description] if cur.description else []
        raw_rows = cur.fetchall()
    finally:
        conn.close()

    rows_out: list[dict[str, Any]] = []
    for raw in raw_rows:
        row_dict: dict[str, Any] = {}
        for idx, cname in enumerate(col_names):
            val = raw[idx]
            if isinstance(val, (int, float, str, bool)) or val is None:
                row_dict[cname] = val
            else:
                row_dict[cname] = str(val)
        rows_out.append(row_dict)

    # Accurately compute rows_used if record_count or row_count returned, else total_rows
    if rows_out and "row_count" in rows_out[0] and plan.intent == "metric_summary":
        rows_used_val = int(rows_out[0]["row_count"] or 0)
    elif rows_out and "record_count" in rows_out[0]:
        rows_used_val = sum(int(r.get("record_count") or 0) for r in rows_out)
    else:
        rows_used_val = profile.row_count

    calc_desc = plan.explanation or f"Executed validated DuckDB query ({plan.intent}) on active_table."
    answer = _build_deterministic_answer(plan, rows_out, col_names, calc_desc)
    if mode == "gemini":
        llm_narration = provider.narrate_result(req.question, plan, rows_out, calc_desc)
        if llm_narration:
            answer = llm_narration

    new_ctx = {
        "intent": plan.intent,
        "metric_column": plan.metric_column,
        "group_by": plan.group_by,
        "date_column": plan.date_column,
        "filters": [f.model_dump() for f in plan.filters],
    }
    _CONVERSATION_STATE[state_key] = new_ctx

    return AskResponse(
        session_id=session_id,
        table_id=table_id,
        conversation_id=conv_id,
        question=req.question,
        mode=mode,
        ai_label=ai_label,
        answer=answer,
        query_plan=plan,
        sql_executed=sql_query,
        chart_type=plan.chart_type,
        columns=col_names,
        rows=rows_out,
        available=True,
        matched_note=plan.matched_note,
        alternative_columns=plan.alternative_columns,
        fallback_notice=fallback_notice,
        follow_up_context=new_ctx,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=rows_used_val,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=cols_used,
            calculation_description=calc_desc,
        ),
    )


def _merge_plan_filters_into_global(global_filters: GlobalFilterSpec, plan: QueryPlan) -> GlobalFilterSpec:
    merged_cats = dict(global_filters.categorical_filters)
    for pf in plan.filters:
        if pf.operator == "eq":
            merged_cats[pf.column] = [str(pf.value)]
        elif pf.operator == "in" and isinstance(pf.value, list):
            merged_cats[pf.column] = [str(v) for v in pf.value]
    return GlobalFilterSpec(
        date_column=global_filters.date_column,
        date_start=global_filters.date_start,
        date_end=global_filters.date_end,
        categorical_filters=merged_cats,
    )
