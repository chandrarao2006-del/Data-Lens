from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from app.models.common import AuditMetadata


SupportedFormat = Literal["csv", "tsv", "txt", "xlsx", "xls", "xlsm", "json", "parquet", "zip"]


class DateAmbiguityInfo(BaseModel):
    column_name: str
    sample_values: list[str]
    suggested_order: Literal["DMY", "MDY"] = "DMY"


class InspectedSourceItem(BaseModel):
    item_id: str
    filename: str
    size_bytes: int
    detected_format: SupportedFormat
    encoding: Optional[str] = None
    delimiter: Optional[str] = None
    sheets: list[str] = Field(default_factory=list)
    archive_files: list[str] = Field(default_factory=list)
    suggested_header_row: int = 0
    date_ambiguities: list[DateAmbiguityInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class InspectUploadResponse(BaseModel):
    session_id: str
    staged_upload_id: str
    items: list[InspectedSourceItem]


class CommitItemOption(BaseModel):
    item_id: str
    selected_sheets: list[str] = Field(default_factory=list)
    load_sheets_separately: bool = True
    selected_archive_files: list[str] = Field(default_factory=list)
    header_row: Optional[int] = None
    date_order: Literal["auto", "DMY", "MDY"] = "auto"


class CommitUploadRequest(BaseModel):
    staged_upload_id: str
    options: list[CommitItemOption] = Field(default_factory=list)


class ChangeLogEntry(BaseModel):
    entry_id: str
    timestamp: str
    action: str
    description: str
    column: Optional[str] = None
    reversible: bool = True
    snapshot_version: int = 0


class ColumnBasicInfo(BaseModel):
    name: str
    normalized_name: str
    dtype: str
    physical_type_hint: Optional[str] = None
    missing_count: int = 0
    unique_count: int = 0


class LoadedTableSummary(BaseModel):
    table_id: str
    display_name: str
    source_filename: str
    source_format: str
    row_count: int
    column_count: int
    columns: list[ColumnBasicInfo]
    preview_rows: list[dict[str, Any]]
    changelog: list[ChangeLogEntry] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    is_demo_data: bool = False
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class CommitUploadResponse(BaseModel):
    tables: list[LoadedTableSummary]
    meta: AuditMetadata


class SessionTablesResponse(BaseModel):
    tables: list[LoadedTableSummary]
    meta: AuditMetadata
