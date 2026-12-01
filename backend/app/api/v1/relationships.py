from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.relationship import (
    JoinExecuteResponse,
    JoinPlanRequest,
    RelationshipsInspectResponse,
)
from app.services.relationships.detector import (
    detect_session_relationships,
    execute_safe_join,
)

router = APIRouter(prefix="/sessions/{session_id}/relationships", tags=["relationships"])


@router.get("", response_model=RelationshipsInspectResponse)
def get_relationships(
    session_id: str,
    _session: dict = Depends(require_session),
) -> RelationshipsInspectResponse:
    """Detect table grains and confirm candidate keys/cardinalities via exact DuckDB queries."""
    return detect_session_relationships(session_id)


@router.post("/join", response_model=JoinExecuteResponse)
def run_confirmed_join(
    session_id: str,
    payload: JoinPlanRequest,
    _session: dict = Depends(require_session),
) -> JoinExecuteResponse:
    """Execute user-confirmed join plan with optional many-side pre-aggregation and measure audit."""
    return execute_safe_join(session_id, payload)
