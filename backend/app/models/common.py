from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class AuditMetadata(BaseModel):
    """Mandatory audit metadata attached to every analytical response."""

    session_id: str
    table_id: Optional[str] = None
    rows_used: int = 0
    total_rows: int = 0
    filters_applied: dict[str, Any] = Field(default_factory=dict)
    columns_used: list[str] = Field(default_factory=list)
    calculation_description: str = ""
    is_demo_data: bool = False


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app_name: str
    environment: str
    ai_mode: Literal["gemini", "builtin"]
    gemini_model: str
    duckdb_version: str
    session_ttl_minutes: int


class SessionCreateResponse(BaseModel):
    session_id: str
    created_at: str
    expires_at: str
    is_saved: bool = False


class SessionStatusResponse(BaseModel):
    session_id: str
    created_at: str
    expires_at: str
    is_saved: bool
    table_count: int = 0
