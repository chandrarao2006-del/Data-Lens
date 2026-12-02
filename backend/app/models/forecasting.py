from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.models.analytics import GlobalFilterSpec
from app.models.common import AuditMetadata


ForecastFrequency = Literal["D", "W", "M"]


class ForecastRequest(BaseModel):
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    frequency: ForecastFrequency = "M"
    horizon: int = Field(default=6, ge=1, le=24)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class ForecastPoint(BaseModel):
    period: str
    actual: Optional[float] = None
    forecast: Optional[float] = None
    lower_95: Optional[float] = None
    upper_95: Optional[float] = None
    is_holdout: bool = False


class ModelMetricResult(BaseModel):
    model_name: str
    mae: float
    rmse: float
    smape: float
    safe_mape: Optional[float] = None
    mape_note: str = ""
    folds_evaluated: int = 1
    is_champion: bool = False


class SkippedForecastModel(BaseModel):
    model_name: str
    reason: str
    min_required_periods: int
    actual_periods: int


class DecompositionPoint(BaseModel):
    period: str
    observed: float
    trend: Optional[float] = None
    seasonal: Optional[float] = None
    residual: Optional[float] = None


class ForecastResponse(BaseModel):
    available: bool
    unavailable_reason: Optional[str] = None
    required_roles: list[str] = Field(default_factory=lambda: ["date", "numeric measure"])
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    frequency: ForecastFrequency = "M"
    history_periods: int = 0
    eval_split_index: int = 0
    leakage_check_note: str = ""
    champion_model: Optional[str] = None
    trend_note: Optional[str] = None
    model_metrics: list[ModelMetricResult] = Field(default_factory=list)
    skipped_models: list[SkippedForecastModel] = Field(default_factory=list)
    series: list[ForecastPoint] = Field(default_factory=list)
    decomposition: list[DecompositionPoint] = Field(default_factory=list)
    disclaimer: str = (
        "Estimates, not guarantees. Statistical forecasts assume historical patterns continue without major external shocks."
    )
    meta: AuditMetadata
