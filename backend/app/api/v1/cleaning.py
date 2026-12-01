from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.cleaning import (
    CleaningActionRequest,
    CleaningApplyResponse,
    CleaningPreviewResponse,
    CleaningUndoResponse,
)
from app.models.common import AuditMetadata
from app.services.cleaning.cleaner import apply_cleaning, preview_cleaning, undo_last_cleaning

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}/clean", tags=["cleaning"])


@router.post("/preview", response_model=CleaningPreviewResponse)
def preview_clean_action(
    session_id: str,
    table_id: str,
    payload: CleaningActionRequest,
    _session: dict = Depends(require_session),
) -> CleaningPreviewResponse:
    """Preview row and value impact of a cleaning action without modifying stored Parquet."""
    return preview_cleaning(session_id, table_id, payload)


@router.post("/apply", response_model=CleaningApplyResponse)
def apply_clean_action(
    session_id: str,
    table_id: str,
    payload: CleaningActionRequest,
    _session: dict = Depends(require_session),
) -> CleaningApplyResponse:
    """Snapshot current data, apply cleaning action, and append to reversible changelog."""
    updated, snap_version = apply_cleaning(session_id, table_id, payload)
    return CleaningApplyResponse(
        table=updated,
        snapshot_version=snap_version,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=updated.row_count,
            total_rows=updated.row_count,
            columns_used=payload.columns,
            calculation_description=f"Applied cleaning action '{payload.action}' (snapshot v{snap_version} saved for undo).",
            is_demo_data=updated.is_demo_data,
        ),
    )


@router.post("/undo", response_model=CleaningUndoResponse)
def undo_clean_action(
    session_id: str,
    table_id: str,
    _session: dict = Depends(require_session),
) -> CleaningUndoResponse:
    """Revert the most recent cleaning action using the saved pre-change snapshot."""
    restored, reverted_desc = undo_last_cleaning(session_id, table_id)
    return CleaningUndoResponse(
        table=restored,
        reverted_action=reverted_desc,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=restored.row_count,
            total_rows=restored.row_count,
            columns_used=[c.name for c in restored.columns],
            calculation_description=f"Reverted cleaning step: {reverted_desc}",
            is_demo_data=restored.is_demo_data,
        ),
    )
