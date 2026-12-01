from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.models.analytics import GlobalFilterSpec
from app.models.common import AuditMetadata


class EntityOverviewRequest(BaseModel):
    entity_column: Optional[str] = None
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class CohortCell(BaseModel):
    cohort: str
    period_offset: int
    active_entities: int
    cohort_size: int
    retention_rate: float


class RfmSegmentSummary(BaseModel):
    segment: str
    entity_count: int
    share_pct: float
    avg_recency_days: float
    avg_frequency: float
    avg_monetary: float


class EntitySampleRow(BaseModel):
    entity_id: str
    recency_days: Optional[float] = None
    frequency: int
    monetary: Optional[float] = None
    rfm_segment: Optional[str] = None


class EntityOverviewResponse(BaseModel):
    available: bool
    unavailable_reason: Optional[str] = None
    required_roles: list[str] = Field(default_factory=lambda: ["entity_id"])
    entity_column: Optional[str] = None
    date_column: Optional[str] = None
    metric_column: Optional[str] = None
    reference_max_date: Optional[str] = None
    total_entities: int = 0
    repeat_entities: int = 0
    one_time_entities: int = 0
    repeat_rate: float = 0.0
    cohort_available: bool = False
    cohort_unavailable_reason: Optional[str] = None
    cohort_cells: list[CohortCell] = Field(default_factory=list)
    rfm_available: bool = False
    rfm_unavailable_reason: Optional[str] = None
    rfm_segments: list[RfmSegmentSummary] = Field(default_factory=list)
    top_entities: list[EntitySampleRow] = Field(default_factory=list)
    meta: AuditMetadata


class ClusterRequest(BaseModel):
    feature_columns: Optional[list[str]] = None
    n_clusters: Optional[int] = Field(default=None, ge=2, le=8)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class ClusterProfile(BaseModel):
    cluster_id: int
    size: int
    share_pct: float
    centroid_means: dict[str, float]


class ClusterPoint(BaseModel):
    pc1: float
    pc2: float
    cluster_id: int
    label: str


class ClusterResponse(BaseModel):
    available: bool
    unavailable_reason: Optional[str] = None
    required_roles: list[str] = Field(default_factory=lambda: ["2+ numeric measures"])
    features_used: list[str] = Field(default_factory=list)
    chosen_k: int = 0
    silhouette_score: float = 0.0
    pca_explained_variance: list[float] = Field(default_factory=list)
    profiles: list[ClusterProfile] = Field(default_factory=list)
    points: list[ClusterPoint] = Field(default_factory=list)
    meta: AuditMetadata


class SupervisedRequest(BaseModel):
    target_column: str
    feature_columns: Optional[list[str]] = None
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


class FeatureImportanceItem(BaseModel):
    feature: str
    importance: float


class SupervisedResponse(BaseModel):
    available: bool
    unavailable_reason: Optional[str] = None
    target_column: str
    task_type: Literal["classification", "regression"] = "regression"
    model_name: str = ""
    train_rows: int = 0
    test_rows: int = 0
    metrics: dict[str, float] = Field(default_factory=dict)
    feature_importances: list[FeatureImportanceItem] = Field(default_factory=list)
    leakage_warnings: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Exploratory ML baseline split strictly 80/20 before preprocessing; inspect leakage warnings before acting."
    )
    meta: AuditMetadata
