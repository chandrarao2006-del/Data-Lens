from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app
from app.models.assistant import QueryPlan
from app.services.assistant.planner import clear_rate_limits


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


def test_measure_priority_ranks_sales_before_quantity_everywhere(
    auth_client: tuple[TestClient, str],
) -> None:
    """Quantity must NEVER beat Sales/Revenue/Profit/Price in KPIs, suggestions, or assistant."""
    clear_rate_limits()
    client, sid = auth_client
    # Intentionally put Quantity FIRST in CSV headers before Sales, Profit, Price
    csv_text = (
        "order_date,category,Quantity,Price,Profit,Sales\n"
        "2023-01-05,Tech,5,100,40,200\n"
        "2023-02-05,Office,3,50,15,100\n"
    )
    tid = _upload_csv(client, sid, "qty_first.csv", csv_text)

    ov = client.post(f"/api/v1/sessions/{sid}/tables/{tid}/overview", json={}, headers={"X-Session-Id": sid}).json()
    measure_kpis = [k for k in ov["kpis"] if k["label"] != "Records"]
    assert "Sales" in measure_kpis[0]["label"]
    assert "Sales" in ov["charts"][0]["title"]
    assert "Sales" in ov["charts"][0]["columns_used"]

    cmp_res = client.post(f"/api/v1/sessions/{sid}/tables/{tid}/compare", json={}, headers={"X-Session-Id": sid}).json()
    assert cmp_res["metric_column"] == "Sales"

    sug = client.get(f"/api/v1/sessions/{sid}/tables/{tid}/assistant/suggestions", headers={"X-Session-Id": sid}).json()
    assert "Sales" in sug["suggestions"][0]["question"]

    pdf = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/reports/pdf",
        json={"include_insights": True, "include_forecast": False},
        headers={"X-Session-Id": sid},
    )
    assert pdf.status_code == 200
    assert pdf.content[:5] == b"%PDF-"
    assert b"Poppins-Bold" in pdf.content
    assert b"NunitoSans" in pdf.content


def test_assistant_typo_fuzzy_match_and_no_silent_column_swap(
    auth_client: tuple[TestClient, str],
) -> None:
    """On sample_retail_sales.csv totaling 1,273,502.59, total/how many/typo queries all return 1,273,502.59."""
    clear_rate_limits()
    client, sid = auth_client
    sample_csv = (
        "order_date,category,Quantity,Sales\n"
        "2023-01-01,Tech,2,500000.00\n"
        "2023-02-01,Office,5,400000.25\n"
        "2023-03-01,Furniture,3,373502.34\n"
    )
    tid = _upload_csv(client, sid, "sample_retail_sales.csv", sample_csv)

    for q in ["total sales", "how many sales", "HWO MANY SALEYS"]:
        r = client.post(
            f"/api/v1/sessions/{sid}/tables/{tid}/assistant/ask",
            json={"question": q},
            headers={"X-Session-Id": sid},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["available"] is True
        assert body["query_plan"]["metric_column"] == "Sales"
        assert body["rows"][0]["total_value"] == pytest.approx(1273502.59)
        assert "1,273,502.59" in body["answer"]

    # Unknown column must NEVER silently substitute Sales
    missing_q = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/assistant/ask",
        json={"question": "total widgets"},
        headers={"X-Session-Id": sid},
    )
    assert missing_q.status_code == 200
    assert missing_q.json()["available"] is False
    assert "widgets" in missing_q.json()["answer"].lower()


def test_single_table_relationships_never_self_pairs_and_preset_renamed(
    auth_client: tuple[TestClient, str],
) -> None:
    """Single table returns zero self-pairs, and retail preset is named 'Retail Sales (sample data)'."""
    client, sid = auth_client
    presets = client.get("/api/v1/presets").json()
    retail = next(p for p in presets if p["preset_id"] == "superstore_retail")
    assert retail["title"] == "Retail Sales (sample data)"

    loaded = client.post(
        f"/api/v1/sessions/{sid}/presets/superstore_retail",
        headers={"X-Session-Id": sid},
    )
    assert loaded.status_code == 200
    tid = loaded.json()["tables"][0]["table_id"]

    # Verify preset totals 1,273,502.59
    ask = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/assistant/ask",
        json={"question": "total sales"},
        headers={"X-Session-Id": sid},
    ).json()
    assert ask["rows"][0]["total_value"] == pytest.approx(1273502.59)

    rels = client.get(f"/api/v1/sessions/{sid}/relationships", headers={"X-Session-Id": sid}).json()
    assert rels["relationships"] == []

    # Self-join explicitly blocked
    self_join = client.post(
        f"/api/v1/sessions/{sid}/relationships/join",
        json={"left_table_id": tid, "right_table_id": tid, "left_key": "Order ID", "right_key": "Order ID"},
        headers={"X-Session-Id": sid},
    )
    assert self_join.status_code == 400


def test_forecast_flat_trend_note_when_top_models_within_one_pct(
    auth_client: tuple[TestClient, str],
) -> None:
    """Constant/flat series puts naive and moving_average within 1% RMSE and triggers plain flat-trend message."""
    client, sid = auth_client
    rows = ["dt,sales"] + [f"2023-{m:02d}-01,100" for m in range(1, 10)]
    tid = _upload_csv(client, sid, "flat_series.csv", "\n".join(rows))

    fc = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/forecast",
        json={"frequency": "M", "horizon": 3},
        headers={"X-Session-Id": sid},
    )
    assert fc.status_code == 200
    body = fc.json()
    assert body["available"] is True
    assert body["trend_note"] == "We did not find a clear trend, so the prediction is almost flat."


def test_mocked_gemini_and_friendly_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini reads key/model from env, executes validated plan when ok, and falls back with notice when failing."""
    clear_rate_limits()
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "test_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key-not-real")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        sid = client.post("/api/v1/sessions").json()["session_id"]
        tid = _upload_csv(client, sid, "gem.csv", "cat,Sales\nA,50\nB,150\n")

        mock_plan = QueryPlan(intent="metric_summary", metric_column="Sales", aggregation="sum", chart_type="table")
        with (
            patch("app.services.assistant.provider.GeminiProvider.generate_query_plan", return_value=mock_plan),
            patch("app.services.assistant.provider.GeminiProvider.narrate_result", return_value=None),
        ):
            ok_res = client.post(
                f"/api/v1/sessions/{sid}/tables/{tid}/assistant/ask",
                json={"question": "total sales"},
                headers={"X-Session-Id": sid},
            )
            assert ok_res.status_code == 200
            assert ok_res.json()["mode"] == "gemini"
            assert ok_res.json()["rows"][0]["total_value"] == pytest.approx(200.0)

        with patch("app.services.assistant.provider.GeminiProvider.generate_query_plan", return_value=None):
            fb_res = client.post(
                f"/api/v1/sessions/{sid}/tables/{tid}/assistant/ask",
                json={"question": "total sales"},
                headers={"X-Session-Id": sid},
            )
            assert fb_res.status_code == 200
            assert fb_res.json()["mode"] == "builtin"
            assert fb_res.json()["fallback_notice"] is not None

    get_settings.cache_clear()
