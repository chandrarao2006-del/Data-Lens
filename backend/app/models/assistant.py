from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.models.analytics import GlobalFilterSpec, TimeGrainType
from app.models.common import AuditMetadata


class PlanFilter(BaseModel):
    column: str
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "in", "contains"] = "eq"
    value: Any


class QueryPlan(BaseModel):
    intent: Literal[
        "metric_summary",
        "groupby_aggregate",
        "top_n",
        "time_trend",
        "period_compare",
        "pareto",
        "insights",
        "schema_info",
        "unsupported",
    ]
    metric_column: Optional[str] = None
    aggregation: Literal["sum", "avg", "count", "min", "max"] = "sum"
    group_by: Optional[str] = None
    date_column: Optional[str] = None
    time_grain: TimeGrainType = "month"
    filters: list[PlanFilter] = Field(default_factory=list)
    sort_dir: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=10, ge=1, le=100)
    sql_override: Optional[str] = None
    chart_type: Literal["none", "bar", "line", "table"] = "none"
    explanation: str = ""
    required_roles: list[str] = Field(default_factory=list)
    matched_note: Optional[str] = None
    alternative_columns: list[str] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)
    conversation_id: Optional[str] = None


class SuggestedQuestion(BaseModel):
    question: str
    category: str


class SuggestionsResponse(BaseModel):
    session_id: str
    table_id: str
    mode: Literal["gemini", "builtin"]
    ai_label: Literal["AI mode", "Built-in mode"]
    suggestions: list[SuggestedQuestion]


class AuthMethodAttempt(BaseModel):
    method: str
    ok: bool
    reason: str
    http_status: Optional[int] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class AssistantStatusResponse(BaseModel):
    mode: Literal["ai", "basic"]
    model: str
    reason: str
    http_status: Optional[int] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    auth_method_tried: Optional[str] = None
    key_prefix_kind: Literal["AQ.", "AIza", "other"] = "other"
    attempts: list[AuthMethodAttempt] = Field(default_factory=list)


class AskResponse(BaseModel):
    session_id: str
    table_id: str
    conversation_id: str
    question: str
    mode: Literal["gemini", "builtin"]
    ai_label: Literal["AI mode", "Built-in mode"]
    answer: str
    query_plan: QueryPlan
    sql_executed: str
    chart_type: Literal["none", "bar", "line", "table"]
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    available: bool = True
    unavailable_reason: Optional[str] = None
    required_roles: list[str] = Field(default_factory=list)
    matched_note: Optional[str] = None
    alternative_columns: list[str] = Field(default_factory=list)
    fallback_notice: Optional[str] = None
    follow_up_context: dict[str, Any] = Field(default_factory=dict)
    meta: AuditMetadata
