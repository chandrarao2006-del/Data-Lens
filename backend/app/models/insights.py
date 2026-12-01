from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.models.analytics import GlobalFilterSpec, TimeGrainType
from app.models.common import AuditMetadata


class PeriodCompareRequest(BaseModel):
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    aggregation: Literal["sum", "avg", "count"] = "sum"
    grain: TimeGrainType = "month"
    current_period: Optional[str] = None
    previous_period: Optional[str] = None
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class ParetoItem(BaseModel):
    label: str
    value: float
    share_pct: float
    cumulative_pct: float
    in_top_80: bool


class DriverContribution(BaseModel):
    dimension: str
    segment: str
    previous_value: float
    current_value: float
    delta: float
    statement: str


class PeriodCompareResponse(BaseModel):
    available: bool
    unavailable_reason: Optional[str] = None
    required_roles: list[str] = Field(default_factory=lambda: ["date", "numeric measure"])
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    grain: TimeGrainType = "month"
    available_periods: list[str] = Field(default_factory=list)
    current_period: Optional[str] = None
    previous_period: Optional[str] = None
    current_value: Optional[float] = None
    previous_value: Optional[float] = None
    absolute_diff: Optional[float] = None
    pct_change: Optional[float] = None
    pct_change_note: str = ""
    pareto_dimension: Optional[str] = None
    pareto_items: list[ParetoItem] = Field(default_factory=list)
    pareto_top_count: int = 0
    pareto_top_share_pct: float = 0.0
    drivers: list[DriverContribution] = Field(default_factory=list)
    meta: AuditMetadata


class InsightCard(BaseModel):
    insight_id: str
    category: Literal["quality", "distribution", "correlation", "concentration", "trend", "anomaly", "domain"]
    title: str
    supporting_numbers: dict[str, Any]
    explanation: str
    business_implication: str
    suggested_action: str
    evidence_note: str
    confidence: Literal["high", "medium", "low"]
    required_roles: list[str]


class SkippedInsightRule(BaseModel):
    rule_id: str
    label: str
    required_roles: list[str]
    reason: str


class InsightsRequest(BaseModel):
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class InsightsResponse(BaseModel):
    insights: list[InsightCard]
    skipped_rules: list[SkippedInsightRule] = Field(default_factory=list)
    meta: AuditMetadata
