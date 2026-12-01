from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.models.common import AuditMetadata


PhysicalType = Literal[
    "integer",
    "float",
    "currency",
    "percentage",
    "boolean",
    "datetime",
    "category",
    "text",
    "identifier",
    "geography",
    "contact",
    "empty",
]

SemanticRole = Literal[
    "date",
    "entity_id",
    "transaction_id",
    "measure",
    "revenue",
    "cost",
    "profit",
    "price",
    "quantity",
    "discount",
    "dimension",
    "category",
    "geography",
    "status",
    "rating",
    "duration",
    "target",
    "text_note",
]

DatasetDomain = Literal[
    "ecommerce_retail",
    "finance_accounting",
    "hr_workforce",
    "healthcare",
    "education",
    "marketing_web",
    "operations_logistics",
    "iot_sensor",
    "survey_feedback",
    "generic",
]


class TopValueItem(BaseModel):
    value: str
    count: int
    share: float


class ColumnProfile(BaseModel):
    name: str
    normalized_name: str
    physical_type: PhysicalType
    semantic_role: SemanticRole
    role_confidence: float = Field(ge=0.0, le=1.0)
    user_overridden: bool = False
    missing_count: int
    missing_pct: float
    unique_count: int
    is_empty: bool = False
    is_high_cardinality: bool = False
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    q1: Optional[float] = None
    q3: Optional[float] = None
    iqr_outlier_count: int = 0
    zscore_outlier_count: int = 0
    date_min: Optional[str] = None
    date_max: Optional[str] = None
    top_values: list[TopValueItem] = Field(default_factory=list)


class QualityIssue(BaseModel):
    severity: Literal["info", "warning", "critical"]
    category: Literal["completeness", "uniqueness", "validity", "consistency"]
    column: Optional[str] = None
    message: str


class QualityBreakdown(BaseModel):
    overall_score: float
    grade: Literal["Excellent", "Good", "Fair", "Needs Attention"]
    completeness_score: float
    uniqueness_score: float
    validity_score: float
    consistency_score: float
    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "completeness": 0.35,
            "uniqueness": 0.25,
            "validity": 0.25,
            "consistency": 0.15,
        }
    )
    formula_description: str
    duplicate_rows: int = 0
    empty_columns: list[str] = Field(default_factory=list)
    outlier_columns: list[str] = Field(default_factory=list)
    issues: list[QualityIssue] = Field(default_factory=list)


class DomainDetection(BaseModel):
    domain: DatasetDomain
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    user_overridden: bool = False
    matched_signals: list[str] = Field(default_factory=list)


class CapabilityItem(BaseModel):
    module_id: str
    tier: Literal["tier_1", "tier_2", "tier_3", "domain", "ml"]
    label: str
    enabled: bool
    requires: list[str]
    missing_roles: list[str] = Field(default_factory=list)
    reason: str


class CapabilityMatrix(BaseModel):
    tier_1_ready: bool
    tier_2_ready: bool
    tier_3_ready: bool
    summary_highlights: list[str]
    modules: list[CapabilityItem]


class TableProfileResponse(BaseModel):
    table_id: str
    display_name: str
    row_count: int
    column_count: int
    is_demo_data: bool = False
    domain: DomainDetection
    quality: QualityBreakdown
    capabilities: CapabilityMatrix
    columns: list[ColumnProfile]
    meta: AuditMetadata


class ColumnMappingOverride(BaseModel):
    column_name: str
    physical_type: Optional[PhysicalType] = None
    semantic_role: Optional[SemanticRole] = None


class MappingUpdateRequest(BaseModel):
    domain_override: Optional[DatasetDomain] = None
    column_overrides: list[ColumnMappingOverride] = Field(default_factory=list)
