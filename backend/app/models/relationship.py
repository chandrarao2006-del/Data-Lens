from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.models.common import AuditMetadata
from app.models.ingestion import LoadedTableSummary


CardinalityType = Literal["1:1", "1:N", "N:1", "N:M"]


class TableGrainInfo(BaseModel):
    table_id: str
    display_name: str
    row_count: int
    unique_key_candidates: list[str] = Field(default_factory=list)
    grain_description: str


class RelationshipCandidate(BaseModel):
    relationship_id: str
    left_table_id: str
    left_table_name: str
    left_key: str
    right_table_id: str
    right_table_name: str
    right_key: str
    cardinality: CardinalityType
    left_distinct_keys: int
    right_distinct_keys: int
    exact_overlap_keys: int
    overlap_ratio: float
    confidence: float
    recommended_pre_aggregate: bool
    pre_aggregate_reason: str


class RelationshipsInspectResponse(BaseModel):
    tables: list[TableGrainInfo]
    relationships: list[RelationshipCandidate]
    meta: AuditMetadata


class JoinPlanRequest(BaseModel):
    left_table_id: str
    right_table_id: str
    left_key: str
    right_key: str
    join_type: Literal["left", "inner"] = "left"
    pre_aggregate_many: bool = True
    output_table_name: Optional[str] = None


class MeasureAuditEntry(BaseModel):
    column: str
    source_table: str
    sum_before: float
    sum_after: float
    difference: float
    conserved: bool


class JoinExecuteResponse(BaseModel):
    joined_table: LoadedTableSummary
    cardinality_detected: CardinalityType
    pre_aggregated_right: bool
    measure_audit: list[MeasureAuditEntry]
    audit_passed: bool
    warnings: list[str] = Field(default_factory=list)
    meta: AuditMetadata
