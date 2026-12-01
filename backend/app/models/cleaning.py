from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.models.common import AuditMetadata
from app.models.ingestion import LoadedTableSummary


CleaningActionType = Literal[
    "remove_duplicates",
    "handle_missing",
    "convert_type",
    "rename_column",
    "drop_columns",
    "treat_outliers",
]


class CleaningActionRequest(BaseModel):
    action: CleaningActionType
    columns: list[str] = Field(default_factory=list)
    missing_strategy: Literal["drop_rows", "fill_mean", "fill_median", "fill_mode", "fill_value"] = "drop_rows"
    fill_value: Optional[Any] = None
    target_type: Optional[Literal["integer", "float", "datetime", "category", "text", "boolean"]] = None
    new_name: Optional[str] = None
    outlier_strategy: Literal["cap_iqr", "remove_iqr"] = "cap_iqr"


class CleaningPreviewResponse(BaseModel):
    table_id: str
    action: CleaningActionType
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    rows_affected: int
    description: str
    warnings: list[str] = Field(default_factory=list)
    preview_rows: list[dict[str, Any]] = Field(default_factory=list)


class CleaningApplyResponse(BaseModel):
    table: LoadedTableSummary
    snapshot_version: int
    meta: AuditMetadata


class CleaningUndoResponse(BaseModel):
    table: LoadedTableSummary
    reverted_action: str
    meta: AuditMetadata
