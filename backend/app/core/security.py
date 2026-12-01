from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
import re
import secrets
from typing import Optional

from fastapi import Header, Request

from app.core.config import get_settings
from app.core.database import get_db_connection
from app.core.exceptions import SessionAuthError


SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> object:
    """Neutralize spreadsheet formula injection payloads on CSV export."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" ")
    if stripped.startswith(FORMULA_PREFIXES):
        return f"'{value}"
    return value


def sanitize_dataframe_for_csv(df):
    """Apply CSV formula-injection guarding across all string/object columns before export."""
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object or str(out[col].dtype) == "string":
            out[col] = out[col].map(sanitize_csv_cell)
    return out


def generate_session_id() -> str:
    """Generate an unguessable URL-safe session identifier."""
    return secrets.token_urlsafe(18)


def generate_session_token() -> str:
    """Generate a high-entropy secret token stored only in an httpOnly cookie."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Hash a session token with SHA-256 before storing in SQLite."""
    secret = get_settings().session_secret.encode("utf-8")
    return hmac.new(secret, token.encode("utf-8"), hashlib.sha256).hexdigest()


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal and unsafe characters from uploaded filenames."""
    base = Path(filename).name
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "uploaded_file"


def validate_session_request(
    request: Request,
    expected_session_id: Optional[str] = None,
    x_session_id: Optional[str] = None,
) -> dict:
    """Validate the httpOnly session cookie and optional session ID against SQLite."""
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise SessionAuthError("Missing active session cookie. Please start a new session.")

    candidate_hash = hash_token(token)
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT session_id, token_hash, created_at, expires_at, is_saved FROM sessions WHERE token_hash = ?",
            (candidate_hash,),
        ).fetchone()

    if row is None or not hmac.compare_digest(candidate_hash, row["token_hash"]):
        raise SessionAuthError("Invalid or unrecognized session token.")

    target_id = expected_session_id or x_session_id
    if target_id and target_id != row["session_id"]:
        raise SessionAuthError("Session identifier does not match the active session cookie.")

    expires_at = datetime.fromisoformat(row["expires_at"])
    if expires_at < datetime.now(timezone.utc):
        raise SessionAuthError("Your session has expired. Please start a fresh session.")

    return {
        "session_id": row["session_id"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "is_saved": bool(row["is_saved"]),
    }


def require_session(
    request: Request,
    x_session_id: Optional[str] = Header(default=None, alias="X-Session-Id"),
) -> dict:
    """FastAPI dependency enforcing an active validated httpOnly session cookie."""
    path_session_id = request.path_params.get("session_id")
    return validate_session_request(
        request=request,
        expected_session_id=path_session_id,
        x_session_id=x_session_id,
    )
