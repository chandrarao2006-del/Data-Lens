import duckdb
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import get_db_connection
from app.models.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Verify API, SQLite metadata store, and DuckDB readiness."""
    settings = get_settings()

    with get_db_connection() as conn:
        conn.execute("SELECT 1").fetchone()

    duck_conn = duckdb.connect(database=":memory:")
    try:
        row = duck_conn.execute("SELECT version()").fetchone()
        duck_version = row[0] if row is not None else "unknown"
    finally:
        duck_conn.close()

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        ai_mode=settings.ai_mode,
        gemini_model=settings.cleaned_gemini_model,
        duckdb_version=str(duck_version),
        session_ttl_minutes=settings.session_ttl_minutes,
    )
