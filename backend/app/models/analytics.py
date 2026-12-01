from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.models.common import AuditMetadata


class GlobalFilterSpec(BaseModel):
    date_column: Optional[str] = None
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    categorical_filters: dict[str, list[str]] = Field(default_factory=dict)


class DateBounds(BaseModel):
    column: str
    min_date: str
    max_date: str


class FilterFacet(BaseModel):
    column: str
    values: list[str]
    total_distinct: int


class KPICardData(BaseModel):
    kpi_id: str
    label: str
    value: Optional[float] = None
    formatted_value: str
    format_hint: Literal["integer", "float", "currency", "percentage"] = "float"
    required_roles: list[str]
    columns_used: list[str]
    rows_used: int
    calculation_description: str


class LockedFeatureNotice(BaseModel):
    feature_id: str
    label: str
    required_roles: list[str]
    reason: str


class OverviewChartData(BaseModel):
    chart_id: str
    title: str
    chart_type: Literal["line", "bar"]
    x_key: str
    y_key: str
    x_label: str
    y_label: str
    y_format_hint: Literal["integer", "float", "currency", "percentage"] = "float"
    data: list[dict[str, Any]]
    columns_used: list[str]
    rows_used: int
    calculation_description: str


class OverviewAnalyticsResponse(BaseModel):
    table_id: str
    display_name: str
    domain_code: str
    domain_label: str
    rows_matched: int
    total_rows: int
    empty_state_reason: Optional[str] = None
    date_bounds: Optional[DateBounds] = None
    filter_facets: list[FilterFacet] = Field(default_factory=list)
    kpis: list[KPICardData] = Field(default_factory=list)
    locked_features: list[LockedFeatureNotice] = Field(default_factory=list)
    charts: list[OverviewChartData] = Field(default_factory=list)
    meta: AuditMetadata


AggregationType = Literal["sum", "avg", "count", "count_distinct", "min", "max", "median"]
TimeGrainType = Literal["day", "week", "month", "quarter", "year"]


class ExplorerQueryRequest(BaseModel):
    mode: Literal["raw", "group_by", "pivot"] = "raw"
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)
    search: Optional[str] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=200)
    sort_by: Optional[str] = None
    sort_dir: Literal["asc", "desc"] = "asc"
    group_by: list[str] = Field(default_factory=list)
    pivot_column: Optional[str] = None
    metric_column: Optional[str] = None
    aggregation: AggregationType = "count"
    time_grain: Optional[TimeGrainType] = None
    limit: int = Field(default=50, ge=1, le=500)


class ExplorerQueryResponse(BaseModel):
    mode: Literal["raw", "group_by", "pivot"]
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    page: int
    page_size: int
    meta: AuditMetadata


class HistogramBin(BaseModel):
    bin_label: str
    count: int


class NumericDistribution(BaseModel):
    column: str
    min_value: float
    q1: float
    median: float
    q3: float
    max_value: float
    bins: list[HistogramBin]


class CorrelationMatrixResponse(BaseModel):
    numeric_columns: list[str]
    matrix: dict[str, dict[str, Optional[float]]]
    distributions: list[NumericDistribution]
    meta: AuditMetadata


class CsvExportRequest(BaseModel):
    query: ExplorerQueryRequest = Field(default_factory=ExplorerQueryRequest)
    export_all_filtered: bool = True
