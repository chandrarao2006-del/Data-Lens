from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app
from app.models.assistant import QueryPlan
from app.services.assistant.planner import clear_rate_limits
from app.services.assistant.provider import _PREFERRED_ROUTE, GeminiProvider, _normalize_plan_payload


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


def test_gemini_status_accepts_aq_and_aiza_native_endpoint_and_never_logs_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """AQ. and AIza keys hit native generativelanguage.googleapis.com, map error codes, and never expose keys."""
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "status_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(tmp_path / "status_sessions"))

    secret_aq = "AQ.test_secret_token_98765"
    monkeypatch.setenv("GEMINI_API_KEY", secret_aq)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    get_settings.cache_clear()
    _PREFERRED_ROUTE.clear()

    from google import genai
    from google.genai import errors

    real_client = genai.Client(api_key=secret_aq, vertexai=False)
    assert "generativelanguage.googleapis.com" in str(real_client._api_client._http_options.base_url)
    assert "x-goog-api-key" in (real_client._api_client._http_options.headers or {})

    app = create_app()
    with TestClient(app) as client:
        # 1. Method (a) fails 401, Method (b) fails 401, Method (c) Vertex Express succeeds!
        ok_client = type(
            "MockClient",
            (),
            {
                "models": type(
                    "MockModels",
                    (),
                    {"generate_content": staticmethod(lambda **_kw: type("Resp", (), {"text": "ok"})())},
                )()
            },
        )()

        def _raise_401(**_kw: object) -> None:
            raise errors.APIError(
                401,
                {"error": {"status": "UNAUTHENTICATED", "message": f"Invalid key {secret_aq} for Developer API"}},
            )

        bad_client = type("BadClient", (), {"models": type("BadModels", (), {"generate_content": staticmethod(_raise_401)})()})()

        with (
            patch.object(GeminiProvider, "_build_client", return_value=bad_client),
            patch.object(
                GeminiProvider,
                "_call_httpx_rest",
                side_effect=_raise_401,
            ),
            patch.object(GeminiProvider, "_build_vertex_client", return_value=ok_client),
        ):
            res_ok = client.get("/api/v1/assistant/status")
            assert res_ok.status_code == 200
            body_ok = res_ok.json()
            assert body_ok["mode"] == "ai"
            assert body_ok["model"] == "gemini-2.5-flash"
            assert body_ok["reason"] == "ok"
            assert body_ok["auth_method_tried"] == "sdk_vertex_express"
            assert body_ok["key_prefix_kind"] == "AQ."
            assert len(body_ok["attempts"]) == 3
            assert body_ok["attempts"][0]["ok"] is False
            assert body_ok["attempts"][1]["ok"] is False
            assert body_ok["attempts"][2]["ok"] is True
            assert secret_aq not in res_ok.text

        # 2. All 3 methods fail -> returns real sanitized http_status, error_code, error_message, key_prefix_kind
        caplog.clear()
        cases = [
            (errors.APIError(401, {"error": {"status": "UNAUTHENTICATED", "message": f"Bad key {secret_aq}"}}), "invalid_key", 401),
            (errors.APIError(404, {"error": {"status": "NOT_FOUND", "message": "Model not found"}}), "model_not_found", 404),
            (errors.APIError(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded"}}), "quota", 429),
            (TimeoutError("Request timed out"), "timeout", None),
        ]
        for exc, expected_reason, expected_status in cases:
            def _raise(error: Exception = exc, **_kw: object) -> None:
                raise error

            mock_client = type("MockClient", (), {"models": type("MockModels", (), {"generate_content": staticmethod(_raise)})()})()
            with (
                patch.object(GeminiProvider, "_build_client", return_value=mock_client),
                patch.object(GeminiProvider, "_call_httpx_rest", side_effect=exc),
                patch.object(GeminiProvider, "_build_vertex_client", return_value=mock_client),
            ):
                r = client.get("/api/v1/assistant/status")
                assert r.status_code == 200
                body = r.json()
                assert body["mode"] == "basic"
                assert body["model"] == "gemini-2.5-flash"
                assert body["reason"] == expected_reason
                assert body["http_status"] == expected_status
                assert body["key_prefix_kind"] == "AQ."
                assert body["error_code"]
                assert body["error_message"]
                assert secret_aq not in r.text
                assert len(body["attempts"]) >= 3

        assert secret_aq not in caplog.text
        assert any("http_status=401" in rec.message for rec in caplog.records)
        assert any("http_status=404" in rec.message for rec in caplog.records)
        assert any("http_status=429" in rec.message for rec in caplog.records)
        assert any("reason=timeout" in rec.message for rec in caplog.records)

        # 3. Legacy model returns 404 -> automatically falls back to gemini-3.5-flash-lite
        def _fallback_gen(**kw: object) -> object:
            if kw.get("model") == "gemini-2.5-flash":
                raise errors.APIError(
                    404,
                    {"error": {"status": "NOT_FOUND", "message": "Deprecated. Use gemini-3.5-flash-lite."}},
                )
            return type("Resp", (), {"text": "ok"})()

        fb_client = type("FbClient", (), {"models": type("FbModels", (), {"generate_content": staticmethod(_fallback_gen)})()})()
        _PREFERRED_ROUTE.clear()
        with (
            patch.object(GeminiProvider, "_build_client", return_value=fb_client),
            patch.object(
                GeminiProvider,
                "_call_httpx_rest",
                side_effect=errors.APIError(404, {"error": {"status": "NOT_FOUND", "message": "Deprecated"}}),
            ),
            patch.object(GeminiProvider, "_build_vertex_client", return_value=bad_client),
        ):
            r_fb = client.get("/api/v1/assistant/status")
            assert r_fb.status_code == 200
            fb_body = r_fb.json()
            assert fb_body["mode"] == "ai"
            assert fb_body["model"] == "gemini-3.5-flash-lite"
            assert fb_body["auth_method_tried"] == "sdk_developer"
            assert fb_body["reason"] == "ok"

    _PREFERRED_ROUTE.clear()
    get_settings.cache_clear()


def test_normalize_plan_payload_handles_gemini_list_and_null_quirks() -> None:
    """Gemini JSON quirks (list group_by, null time_grain/filters/limit) normalize cleanly into QueryPlan."""
    norm = _normalize_plan_payload(
        {
            "intent": "groupby_aggregate",
            "metric_column": "Sales",
            "aggregation": "average",
            "group_by": ["Category"],
            "time_grain": None,
            "filters": None,
            "limit": None,
            "chart_type": None,
            "sql_override": "DROP TABLE active_table",
        }
    )
    plan = QueryPlan.model_validate(norm)
    assert plan.group_by == "Category"
    assert plan.aggregation == "avg"
    assert plan.time_grain == "month"
    assert plan.filters == []
    assert plan.limit == 10
    assert plan.chart_type == "bar"
    assert plan.sql_override is None


def test_id_columns_skip_outliers_and_plain_outlier_wording(
    auth_client: tuple[TestClient, str],
) -> None:
    """ID columns such as order_item_id skip outlier checks; numeric measures use plain unusual-values wording."""
    client, sid = auth_client
    rows = ["order_item_id,amount"]
    for i in range(1, 35):
        seq = 1 if i <= 30 else i
        amt = (100.0 + (i % 5) * 10.0) if i < 34 else 50000.0
        rows.append(f"{seq},{amt}")
    tid = _upload_csv(client, sid, "id_outlier_check.csv", "\n".join(rows))

    prof = client.get(
        f"/api/v1/sessions/{sid}/tables/{tid}/profile",
        headers={"X-Session-Id": sid},
    )
    assert prof.status_code == 200
    body = prof.json()
    cols = {c["name"]: c for c in body["columns"]}
    assert cols["order_item_id"]["iqr_outlier_count"] == 0
    assert cols["order_item_id"]["zscore_outlier_count"] == 0
    assert cols["amount"]["iqr_outlier_count"] > 0

    msgs = [iss["message"] for iss in body["quality"]["issues"]]
    assert not any("order_item_id" in m for m in msgs)
    assert any("unusual" in m and "found in amount" in m and "IQR" not in m for m in msgs)

    presets = client.get("/api/v1/presets").json()
    joined_preset_text = " ".join(f"{p['title']} {p['description']}" for p in presets)
    for tech_word in ["1:N", "RFM", "relational", "Olist", "customer_unique_id", "Attrition"]:
        assert tech_word not in joined_preset_text
