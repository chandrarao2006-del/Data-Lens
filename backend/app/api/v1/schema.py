from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.schema import MappingUpdateRequest, TableProfileResponse
from app.services.profiling.service import build_table_profile, save_mapping_overrides

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}", tags=["profiling"])


@router.get("/profile", response_model=TableProfileResponse)
def get_table_profile(
    session_id: str,
    table_id: str,
    _session: dict = Depends(require_session),
) -> TableProfileResponse:
    """Return full column profile, Data Quality Score breakdown, semantic mapping, and capabilities."""
    return build_table_profile(session_id, table_id)


@router.patch("/mapping", response_model=TableProfileResponse)
def update_table_mapping(
    session_id: str,
    table_id: str,
    payload: MappingUpdateRequest,
    _session: dict = Depends(require_session),
) -> TableProfileResponse:
    """Persist user overrides for column types/roles or dataset domain and recompute capabilities."""
    save_mapping_overrides(session_id, table_id, payload)
    return build_table_profile(session_id, table_id)
