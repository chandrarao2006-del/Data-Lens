from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.assistant import AskRequest, AskResponse, SuggestionsResponse
from app.services.assistant.orchestrator import ask_data_lens, get_suggestions

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}/assistant", tags=["assistant"])


@router.get("/suggestions", response_model=SuggestionsResponse)
def assistant_suggestions(
    session_id: str,
    table_id: str,
    _session_id: str = Depends(require_session),
) -> SuggestionsResponse:
    return get_suggestions(session_id, table_id)


@router.post("/ask", response_model=AskResponse)
def assistant_ask(
    session_id: str,
    table_id: str,
    payload: AskRequest,
    _session_id: str = Depends(require_session),
) -> AskResponse:
    return ask_data_lens(session_id, table_id, payload)
