from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.security import require_session
from app.models.assistant import (
    AskRequest,
    AskResponse,
    AssistantStatusResponse,
    SuggestionsResponse,
)
from app.services.assistant.orchestrator import ask_data_lens, get_suggestions
from app.services.assistant.provider import GeminiProvider

status_router = APIRouter(prefix="/assistant", tags=["assistant"])
router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}/assistant", tags=["assistant"])


@status_router.get("/status", response_model=AssistantStatusResponse)
def assistant_status() -> AssistantStatusResponse:
    """Verify live Gemini connectivity via one tiny test call; never expose the API key."""
    settings = get_settings()
    provider = GeminiProvider(settings)
    mode, model, reason = provider.test_connection()
    return AssistantStatusResponse(mode=mode, model=model, reason=reason)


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
