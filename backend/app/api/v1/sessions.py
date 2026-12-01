from datetime import datetime, timedelta, timezone
import shutil

from fastapi import APIRouter, Depends, Response

from app.core.config import get_settings
from app.core.database import get_db_connection
from app.core.security import (
    generate_session_id,
    generate_session_token,
    hash_token,
    require_session,
)
from app.models.common import AuditMetadata, SessionCreateResponse, SessionStatusResponse
from app.models.ingestion import SessionTablesResponse
from app.services.ingestion.session_store import delete_session_table, list_session_tables

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", response_model=SessionCreateResponse)
def create_session(response: Response) -> SessionCreateResponse:
    """Create an isolated session workspace and issue an httpOnly session token cookie."""
    settings = get_settings()
    session_id = generate_session_id()
    raw_token = generate_session_token()
    token_hash = hash_token(raw_token)

    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.session_ttl_minutes)

    session_dir = settings.resolved_session_dir / session_id
    (session_dir / "raw").mkdir(parents=True, exist_ok=True)
    (session_dir / "processed").mkdir(parents=True, exist_ok=True)

    with get_db_connection() as conn:
        conn.execute(
            """
            INSERT INTO sessions (session_id, token_hash, created_at, expires_at, is_saved, settings_json)
            VALUES (?, ?, ?, ?, 0, '{}')
            """,
            (session_id, token_hash, now.isoformat(), expires.isoformat()),
        )
        conn.commit()

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=settings.effective_cookie_secure,
        max_age=settings.session_ttl_minutes * 60,
        path="/",
    )

    return SessionCreateResponse(
        session_id=session_id,
        created_at=now.isoformat(),
        expires_at=expires.isoformat(),
        is_saved=False,
    )


@router.get("/current", response_model=SessionStatusResponse)
def get_current_session(session: dict = Depends(require_session)) -> SessionStatusResponse:
    """Validate the active httpOnly session cookie and return session metadata."""
    tables = list_session_tables(session["session_id"])

    return SessionStatusResponse(
        session_id=session["session_id"],
        created_at=session["created_at"],
        expires_at=session["expires_at"],
        is_saved=session["is_saved"],
        table_count=len(tables),
    )


@router.get("/{session_id}/tables", response_model=SessionTablesResponse)
def get_session_tables(
    session_id: str,
    session: dict = Depends(require_session),
) -> SessionTablesResponse:
    """List all uploaded/normalized tables in the active session."""
    tables = list_session_tables(session["session_id"])
    total_rows = sum(t.row_count for t in tables)
    return SessionTablesResponse(
        tables=tables,
        meta=AuditMetadata(
            session_id=session_id,
            rows_used=total_rows,
            total_rows=total_rows,
            columns_used=[c.name for t in tables for c in t.columns],
            calculation_description=f"Listed {len(tables)} table(s) in active session.",
            is_demo_data=any(t.is_demo_data for t in tables),
        ),
    )


@router.post("/{session_id}/save")
def save_session(
    session_id: str,
    session: dict = Depends(require_session),
) -> dict:
    """Opt-in persist session data beyond the ephemeral TTL window."""
    with get_db_connection() as conn:
        conn.execute("UPDATE sessions SET is_saved = 1 WHERE session_id = ?", (session["session_id"],))
        conn.commit()
    return {"saved": True, "session_id": session_id}


@router.delete("/{session_id}/tables/{table_id}")
def remove_session_table(
    session_id: str,
    table_id: str,
    session: dict = Depends(require_session),
) -> dict:
    """Delete a single table from the active session."""
    delete_session_table(session["session_id"], table_id)
    return {"deleted": True, "session_id": session_id, "table_id": table_id}


@router.delete("/{session_id}")
def delete_session(
    session_id: str,
    response: Response,
    session: dict = Depends(require_session),
) -> dict:
    """Delete an active session's temporary storage and invalidate its cookie."""
    settings = get_settings()
    session_dir = settings.resolved_session_dir / session["session_id"]
    if session_dir.exists():
        shutil.rmtree(session_dir, ignore_errors=True)

    with get_db_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE session_id = ?", (session["session_id"],))
        conn.commit()

    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return {"deleted": True, "session_id": session_id}
