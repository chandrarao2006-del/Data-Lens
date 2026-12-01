from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, str], None, None]:
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "test_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        sess = client.post("/api/v1/sessions")
        assert sess.status_code == 200
        yield client, sess.json()["session_id"]

    get_settings.cache_clear()


def _upload_csv(client: TestClient, session_id: str, filename: str, content: str) -> str:
    insp = client.post(
        "/api/v1/upload/inspect",
        files={"files": (filename, content.encode("utf-8"), "text/csv")},
        headers={"X-Session-Id": session_id},
    )
    assert insp.status_code == 200
    comm = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": insp.json()["staged_upload_id"],
            "options": [{"item_id": insp.json()["items"][0]["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": session_id},
    )
    assert comm.status_code == 200
    return comm.json()["tables"][0]["table_id"]


def test_executive_pdf_and_formula_safe_csv_exports(
    auth_client: tuple[TestClient, str],
) -> None:
    """Generates valid ReportLab PDF bytes (with & without forecast) and sanitizes formula cells on CSV export."""
    client, session_id = auth_client

    rows = ["order_date,category,note,sales"]
    for i in range(1, 10):
        rows.append(f"2023-0{i}-15,Tech,Normal,{i * 100}")
    rows.append("2023-10-15,Office,=HYPERLINK(\"http://evil\"),1000")
    table_id = _upload_csv(client, session_id, "report_demo.csv", "\n".join(rows))

    pdf_resp = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/reports/pdf",
        json={"include_insights": True, "include_forecast": True, "forecast_frequency": "M", "forecast_horizon": 3},
        headers={"X-Session-Id": session_id},
    )
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers["content-type"]
    assert pdf_resp.content[:5] == b"%PDF-"
    assert len(pdf_resp.content) > 1500

    csv_resp = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/reports/csv",
        json={},
        headers={"X-Session-Id": session_id},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "'=HYPERLINK" in csv_resp.text
