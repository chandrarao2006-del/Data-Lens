from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.ingestion import CommitUploadResponse
from app.services.presets.demo_loader import DemoPresetInfo, list_presets, load_demo_preset

router = APIRouter(tags=["presets"])


@router.get("/presets", response_model=list[DemoPresetInfo])
def get_demo_presets() -> list[DemoPresetInfo]:
    return list_presets()


@router.post("/sessions/{session_id}/presets/{preset_id}", response_model=CommitUploadResponse)
def load_preset_into_session(
    session_id: str,
    preset_id: str,
    _session_id: str = Depends(require_session),
) -> CommitUploadResponse:
    return load_demo_preset(session_id, preset_id)
