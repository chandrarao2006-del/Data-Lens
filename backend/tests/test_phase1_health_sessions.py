from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "test_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    get_settings.cache_clear()


def test_health_check(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["ai_mode"] == "builtin"
    assert payload["gemini_model"] == "gemini-3.5-flash-lite"
    assert payload["duckdb_version"]


def test_session_cookie_lifecycle_and_validation(client: TestClient) -> None:
    # Unauthenticated / missing cookie must be rejected
    missing_resp = client.get("/api/v1/sessions/current")
    assert missing_resp.status_code == 401

    # Creating session sets httpOnly cookie and returns unguessable session_id
    create_resp = client.post("/api/v1/sessions")
    assert create_resp.status_code == 200
    data = create_resp.json()
    session_id = data["session_id"]
    assert len(session_id) >= 20

    set_cookie_header = create_resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie_header
    assert "datalens_session_token=" in set_cookie_header

    # Valid cookie + matching X-Session-Id passes
    current_resp = client.get(
        "/api/v1/sessions/current",
        headers={"X-Session-Id": session_id},
    )
    assert current_resp.status_code == 200
    assert current_resp.json()["session_id"] == session_id

    # Mismatched X-Session-Id is rejected
    mismatch_resp = client.get(
        "/api/v1/sessions/current",
        headers={"X-Session-Id": "forged-session-id"},
    )
    assert mismatch_resp.status_code == 401

    # Deleting session requires valid matching cookie and removes session
    del_resp = client.delete(f"/api/v1/sessions/{session_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    # Subsequent check fails cleanly
    after_del = client.get("/api/v1/sessions/current")
    assert after_del.status_code == 401


def test_default_session_dir_is_outside_workspace() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    resolved = settings.resolved_session_dir
    assert Path(tempfile.gettempdir()) in resolved.parents or resolved.parent == Path(tempfile.gettempdir())


def test_production_cookie_secure_and_samesite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "prod_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "prod_sessions"))
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as prod_client:
        resp = prod_client.post("/api/v1/sessions")
        assert resp.status_code == 200
        cookie_hdr = resp.headers.get("set-cookie", "")
        assert "HttpOnly" in cookie_hdr
        assert "SameSite=lax" in cookie_hdr or "samesite=lax" in cookie_hdr.lower()
        assert "Secure" in cookie_hdr

    get_settings.cache_clear()
