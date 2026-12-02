from difflib import SequenceMatcher
import re
from typing import Any, Literal, Optional

from app.models.analytics import TimeGrainType
from app.models.assistant import PlanFilter, QueryPlan, SuggestedQuestion
from app.models.schema import ColumnProfile, TableProfileResponse
from app.services.analytics.domain_kpis import _measure_priority

MEASURE_ROLES = {
    "measure",
    "revenue",
    "cost",
    "profit",
    "price",
    "quantity",
    "discount",
    "rating",
    "duration",
    "target",
}
DIMENSION_ROLES = {"dimension", "category", "geography", "status", "entity_id"}
NUMERIC_TYPES = {"integer", "float", "currency", "percentage"}

GENERIC_ROW_NOUNS = {"row", "rows", "record", "records", "entry", "entries", "order", "orders", "item", "items"}
STOPWORDS = {
    "what", "is", "the", "total", "sum", "of", "average", "avg", "mean", "min", "minimum",
    "max", "maximum", "how", "hwo", "many", "mny", "much", "count", "number", "show", "me",
    "give", "find", "tell", "about", "for", "by", "per", "across", "each", "top", "bottom",
    "highest", "lowest", "best", "worst", "largest", "smallest", "trend", "over", "time",
    "monthly", "weekly", "daily", "quarterly", "yearly", "compare", "previous", "latest",
    "month", "year", "week", "day", "quarter", "with", "from", "and", "only", "just",
}


def _is_measure(col: ColumnProfile) -> bool:
    return col.semantic_role in MEASURE_ROLES or (
        col.physical_type in NUMERIC_TYPES and col.semantic_role not in {"entity_id", "transaction_id", "date"}
    )


def _is_dimension(col: ColumnProfile) -> bool:
    return col.semantic_role in DIMENSION_ROLES or (
        col.physical_type in {"category", "geography", "boolean"} and col.semantic_role not in {"transaction_id", "date"}
    )


def _is_date(col: ColumnProfile) -> bool:
    return col.semantic_role == "date" or col.physical_type == "datetime"


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _match_column_with_fuzzy(
    question_norm: str,
    candidates: list[ColumnProfile],
    prefer_exact_only: bool = False,
) -> tuple[Optional[ColumnProfile], str, Optional[str]]:
    """Match a column by exact name, token overlap, or close typo fuzzy match."""
    best: Optional[ColumnProfile] = None
    best_score = 0
    q_tokens = [tok for tok in question_norm.split() if tok]
    q_token_set = set(q_tokens)

    for col in candidates:
        col_norm = _normalize(col.name)
        if not col_norm:
            continue
        if f" {col_norm} " in f" {question_norm} ":
            score = 100 + len(col_norm)
            if score > best_score:
                best_score = score
                best = col
            continue
        if prefer_exact_only:
            continue
        c_tokens = [tok for tok in col_norm.split() if len(tok) >= 3]
        overlap = sum(1 for tok in c_tokens if tok in q_token_set)
        if overlap > 0:
            score = overlap * 20
            if score > best_score:
                best_score = score
                best = col

    if best is not None:
        return best, "exact", None
    if prefer_exact_only:
        return None, "none", None

    # Fuzzy typo match on non-stopword tokens >= 4 chars (e.g. "saleys" -> "Sales")
    fuzzy_best: Optional[ColumnProfile] = None
    fuzzy_ratio = 0.0
    fuzzy_token: Optional[str] = None
    for tok in q_tokens:
        if len(tok) < 4 or tok in STOPWORDS:
            continue
        for col in candidates:
            col_norm = _normalize(col.name)
            for target_tok in [col_norm, *[t for t in col_norm.split() if len(t) >= 3]]:
                ratio = SequenceMatcher(None, tok, target_tok).ratio()
                if ratio >= 0.72 and ratio > fuzzy_ratio:
                    fuzzy_ratio = ratio
                    fuzzy_best = col
                    fuzzy_token = tok

    if fuzzy_best is not None:
        return fuzzy_best, "fuzzy", fuzzy_token
    return None, "none", None


def _extract_unmatched_target_noun(question_lower: str) -> Optional[str]:
    """Detect if the user explicitly named a noun after metric keywords (e.g. 'total widgets')."""
    patterns = [
        r"\b(?:total|sum of|average|avg|mean|min|max)\s+([a-z0-9_]+)\b",
        r"\b(?:how many|hwo many)\s+([a-z0-9_]+)\b",
    ]
    for pat in patterns:
        m = re.search(pat, question_lower)
        if m:
            word = m.group(1).strip()
            if word not in STOPWORDS and word not in GENERIC_ROW_NOUNS:
                return word
    return None


def _extract_limit(question_lower: str) -> tuple[int, bool]:
    top_match = re.search(r"\b(?:top|bottom|highest|lowest|first|last)\s+(\d{1,3})\b", question_lower)
    if top_match:
        val = max(1, min(100, int(top_match.group(1))))
        return val, True
    if any(word in question_lower for word in ["top ", "highest", "most ", "best ", "largest", "biggest"]):
        return 10, True
    if any(word in question_lower for word in ["bottom ", "lowest", "least ", "worst ", "smallest"]):
        return 10, True
    return 10, False


def _extract_sort_dir(question_lower: str) -> Literal["asc", "desc"]:
    if any(word in question_lower for word in ["bottom", "lowest", "least ", "worst ", "smallest", "ascending"]):
        return "asc"
    return "desc"


def _extract_aggregation(question_lower: str, has_matched_measure: bool) -> Literal["sum", "avg", "count", "min", "max"]:
    if any(word in question_lower for word in ["average", "avg", "mean"]):
        return "avg"
    if any(word in question_lower for word in ["minimum", "min ", "smallest value"]):
        return "min"
    if any(word in question_lower for word in ["maximum", "max ", "largest value"]):
        return "max"
    if any(word in question_lower for word in ["count", "number of rows", "number of records"]):
        return "count"
    if any(word in question_lower for word in ["how many", "hwo many"]):
        # "how many sales" / "HWO MANY SALEYS" asks for the total measure; "how many rows/orders" counts records
        return "sum" if has_matched_measure else "count"
    return "sum"


def _extract_time_grain(question_lower: str) -> TimeGrainType:
    if any(word in question_lower for word in ["daily", "by day", "per day"]):
        return "day"
    if any(word in question_lower for word in ["weekly", "by week", "per week"]):
        return "week"
    if any(word in question_lower for word in ["quarterly", "by quarter", "per quarter"]):
        return "quarter"
    if any(word in question_lower for word in ["yearly", "annual", "by year", "per year"]):
        return "year"
    return "month"


def _extract_value_filters(
    question_raw: str,
    dimensions: list[ColumnProfile],
    exclude_col: Optional[str] = None,
) -> list[PlanFilter]:
    q_lower = question_raw.lower()
    detected: list[PlanFilter] = []
    for col in dimensions:
        if col.name == exclude_col:
            continue
        for tv in col.top_values:
            val_str = str(tv.value).strip()
            if len(val_str) < 2:
                continue
            pattern = rf"(?<![a-z0-9]){re.escape(val_str.lower())}(?![a-z0-9])"
            if re.search(pattern, q_lower):
                detected.append(PlanFilter(column=col.name, operator="eq", value=val_str))
                break
    return detected


def build_rule_based_query_plan(
    question: str,
    profile: TableProfileResponse,
    follow_up_context: Optional[dict[str, Any]] = None,
) -> QueryPlan:
    """Deterministically map a plain question into a validated QueryPlan with typo tolerance."""
    q_raw = question.strip()
    q_lower = q_raw.lower()
    q_norm = _normalize(q_raw)
    ctx = follow_up_context or {}

    measures = sorted([c for c in profile.columns if _is_measure(c)], key=_measure_priority)
    dimensions = [c for c in profile.columns if _is_dimension(c)]
    dates = [c for c in profile.columns if _is_date(c)]

    default_measure = measures[0].name if measures else None
    default_dim = dimensions[0].name if dimensions else None
    default_date = dates[0].name if dates else None

    matched_measure, m_kind, m_tok = _match_column_with_fuzzy(q_norm, measures)
    other_measures = [c.name for c in measures if not matched_measure or c.name != matched_measure.name]

    # Schema / quality info questions
    if any(kw in q_lower for kw in ["what columns", "schema", "quality score", "how clean", "describe this dataset", "data quality"]):
        return QueryPlan(
            intent="schema_info",
            chart_type="table",
            explanation="Checked dataset columns and data cleanliness score.",
        )

    # Smart insights shortcut
    if any(kw in q_lower for kw in ["insight", "anomal", "outlier", "key finding", "what stands out"]):
        return QueryPlan(
            intent="insights",
            chart_type="none",
            explanation="Checked data for key trends, standouts, and unusual values.",
        )

    # Resolve metric column without silently picking a wrong column when user explicitly named a missing one
    matched_note: Optional[str] = None
    explicit_noun = _extract_unmatched_target_noun(q_lower)
    is_row_count_ask = any(f"how many {n}" in q_lower or f"hwo many {n}" in q_lower for n in GENERIC_ROW_NOUNS)

    if matched_measure is not None:
        metric_col: Optional[str] = matched_measure.name
        if m_kind == "fuzzy" and m_tok:
            matched_note = f"Matched '{m_tok}' to '{matched_measure.name}'."
    elif explicit_noun and not is_row_count_ask and not _match_column_with_fuzzy(q_norm, dimensions)[0]:
        avail_names = [c.name for c in measures[:5]] + [c.name for c in dimensions[:3]]
        return QueryPlan(
            intent="unsupported",
            required_roles=[],
            alternative_columns=avail_names,
            explanation=(
                f"We could not find a column matching '{explicit_noun}'. "
                f"Try asking about: {', '.join(avail_names)}."
            ),
        )
    else:
        metric_col = ctx.get("metric_column") if isinstance(ctx.get("metric_column"), str) else default_measure
        if metric_col and not is_row_count_ask and len(measures) > 1 and not any(
            w in q_lower for w in ["what about", "and by", "instead", "only for"]
        ):
            matched_note = f"Used '{metric_col}' (main number column)."

    # Check explicit "by <dimension>" or "per <dimension>" first
    by_match = re.search(r"\b(?:by|per|across|for each|broken down by)\s+([a-z0-9_ ]+)", q_lower)
    matched_group: Optional[ColumnProfile] = None
    if by_match:
        matched_group, _, _ = _match_column_with_fuzzy(_normalize(by_match.group(1)), dimensions)
    if matched_group is None:
        matched_group, _, _ = _match_column_with_fuzzy(q_norm, dimensions, prefer_exact_only=False)

    is_followup = any(
        phrase in q_lower
        for phrase in ["what about", "and by", "instead", "only for", "filter to", "just ", "now show", "break that down"]
    )
    group_col = matched_group.name if matched_group is not None else (ctx.get("group_by") if is_followup else None)

    matched_date, _, _ = _match_column_with_fuzzy(q_norm, dates)
    date_col = matched_date.name if matched_date is not None else default_date

    aggregation = _extract_aggregation(q_lower, has_matched_measure=(matched_measure is not None and not is_row_count_ask))
    limit, has_top_hint = _extract_limit(q_lower)
    sort_dir = _extract_sort_dir(q_lower)
    grain = _extract_time_grain(q_lower)

    filters = _extract_value_filters(q_raw, dimensions, exclude_col=matched_group.name if matched_group else None)
    if is_followup and not filters and isinstance(ctx.get("filters"), list):
        for f in ctx["filters"]:
            if isinstance(f, dict) and f.get("column"):
                filters.append(PlanFilter.model_validate(f))

    # Pareto 80/20
    if any(kw in q_lower for kw in ["pareto", "80/20", "80 20", "concentrat", "top contributors"]):
        if not metric_col or not (group_col or default_dim):
            return QueryPlan(
                intent="unsupported",
                required_roles=["numeric measure", "categorical dimension"],
                explanation="Add both a number column and a category column to see top contributors.",
            )
        return QueryPlan(
            intent="pareto",
            metric_column=metric_col,
            aggregation="sum",
            group_by=group_col or default_dim,
            filters=filters,
            chart_type="bar",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"Top contributors (80/20) of {metric_col} by {group_col or default_dim}.",
        )

    # Period comparison
    if any(kw in q_lower for kw in ["compare", "period over period", "month over month", "growth", "vs previous", "change over"]):
        if not date_col or not metric_col:
            missing = []
            if not date_col:
                missing.append("date")
            if not metric_col:
                missing.append("number column")
            return QueryPlan(
                intent="unsupported",
                required_roles=missing,
                explanation=f"This needs a {', '.join(missing)} column to compare time periods.",
            )
        return QueryPlan(
            intent="period_compare",
            metric_column=metric_col,
            aggregation="sum" if aggregation == "count" else aggregation,
            date_column=date_col,
            time_grain=grain,
            filters=filters,
            chart_type="bar",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"Compared latest {grain} against previous {grain} for {metric_col}.",
        )

    # Time trend
    if any(kw in q_lower for kw in ["trend", "over time", "monthly", "weekly", "daily", "quarterly", "yearly", "by month", "by year"]):
        if not date_col:
            return QueryPlan(
                intent="unsupported",
                required_roles=["date"],
                explanation="Requires: date column to show changes over time.",
            )
        return QueryPlan(
            intent="time_trend",
            metric_column=metric_col,
            aggregation="count" if not metric_col else aggregation,
            date_column=date_col,
            time_grain=grain,
            filters=filters,
            sort_dir="asc",
            limit=100,
            chart_type="line",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"{aggregation.title()} of {metric_col or 'rows'} by {grain} using {date_col}.",
        )

    # Top N or grouped breakdown
    if has_top_hint or matched_group is not None or (is_followup and group_col):
        target_group = group_col or default_dim
        if not target_group:
            return QueryPlan(
                intent="unsupported",
                required_roles=["category"],
                explanation="Needs a category column to group or rank items.",
            )
        eff_agg: Literal["sum", "avg", "count", "min", "max"] = (
            "count" if (not metric_col or aggregation == "count") else aggregation
        )
        return QueryPlan(
            intent="top_n" if has_top_hint else "groupby_aggregate",
            metric_column=metric_col,
            aggregation=eff_agg,
            group_by=target_group,
            filters=filters,
            sort_dir=sort_dir,
            limit=limit,
            chart_type="bar",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"Computed {eff_agg} of {metric_col or 'rows'} grouped by {target_group}.",
        )

    # Overall metric summary (including "total sales", "how many sales", "HWO MANY SALEYS")
    if matched_measure is not None or metric_col or aggregation == "count" or any(
        w in q_lower for w in ["total", "sum", "average", "avg", "count", "rows", "overall", "how many", "hwo many"]
    ):
        eff_sum_agg: Literal["sum", "avg", "count", "min", "max"] = (
            "count" if (not metric_col or is_row_count_ask) else aggregation
        )
        return QueryPlan(
            intent="metric_summary",
            metric_column=None if eff_sum_agg == "count" else metric_col,
            aggregation=eff_sum_agg,
            filters=filters,
            limit=1,
            chart_type="table",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"Computed overall {eff_sum_agg} of {metric_col or 'rows'} across matching records.",
        )

    if ctx.get("group_by") and metric_col:
        return QueryPlan(
            intent="groupby_aggregate",
            metric_column=metric_col,
            aggregation="sum",
            group_by=str(ctx["group_by"]),
            filters=filters,
            chart_type="bar",
            matched_note=matched_note,
            alternative_columns=other_measures[:4],
            explanation=f"Grouped {metric_col} by {ctx['group_by']} using previous question.",
        )

    return QueryPlan(
        intent="schema_info",
        chart_type="table",
        explanation="Showed your columns and data cleanliness overview.",
    )


def generate_suggested_questions(profile: TableProfileResponse) -> list[SuggestedQuestion]:
    """Generate schema-driven suggested questions with Sales/Revenue prioritized over Quantity."""
    measures = sorted([c for c in profile.columns if _is_measure(c)], key=_measure_priority)
    dimensions = [c for c in profile.columns if _is_dimension(c)]
    dates = [c for c in profile.columns if _is_date(c)]

    suggestions: list[SuggestedQuestion] = []
    m_name = measures[0].name if measures else None
    d_name = dimensions[0].name if dimensions else None
    dt_name = dates[0].name if dates else None

    if m_name and d_name:
        suggestions.append(
            SuggestedQuestion(
                question=f"Top 5 {d_name} by total {m_name}",
                category="Top Items",
            )
        )
        suggestions.append(
            SuggestedQuestion(
                question=f"Which {d_name} make up 80% of {m_name}?",
                category="Top Contributors",
            )
        )
    if m_name and dt_name:
        suggestions.append(
            SuggestedQuestion(
                question=f"Monthly trend of {m_name} over {dt_name}",
                category="Over Time",
            )
        )
        suggestions.append(
            SuggestedQuestion(
                question=f"Compare latest month {m_name} vs previous month",
                category="Compare",
            )
        )
    if m_name:
        suggestions.append(
            SuggestedQuestion(
                question=f"What is the total and average {m_name}?",
                category="Summary",
            )
        )
    if len(dimensions) > 1 and m_name:
        suggestions.append(
            SuggestedQuestion(
                question=f"Average {m_name} by {dimensions[1].name}",
                category="Breakdown",
            )
        )
    suggestions.append(
        SuggestedQuestion(
            question="What columns are in this file and how clean is it?",
            category="Overview",
        )
    )
    return suggestions[:6]
