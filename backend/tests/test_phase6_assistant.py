from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.exceptions import DataLensError
from app.main import create_app
from app.models.assistant import PlanFilter, QueryPlan
from app.services.assistant.planner import (
    clear_rate_limits,
    enforce_rate_limit,
    validate_query_plan,
    validate_readonly_sql,
)
from app.services.profiling.service import build_table_profile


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


def test_builtin_mode_questions_and_followups_hand_computed(
    auth_client: tuple[TestClient, str],
) -> None:
    """Built-in rule engine works with NO API key and returns exact DuckDB results + follow-ups."""
    clear_rate_limits()
    client, session_id = auth_client
    csv_data = (
        "order_date,category,region,sales\n"
        "2023-01-05,Technology,West,100\n"
        "2023-01-12,Furniture,West,50\n"
        "2023-02-04,Technology,East,200\n"
        "2023-02-15,Office,East,30\n"
        "2023-02-20,Furniture,West,20\n"
    )
    table_id = _upload_csv(client, session_id, "retail_assistant.csv", csv_data)

    sug_resp = client.get(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/suggestions",
        headers={"X-Session-Id": session_id},
    )
    assert sug_resp.status_code == 200
    sug_body = sug_resp.json()
    assert sug_body["mode"] == "builtin"
    assert sug_body["ai_label"] == "Built-in mode"
    assert len(sug_body["suggestions"]) >= 3
    assert any("sales" in item["question"].lower() for item in sug_body["suggestions"])

    # 1. Total and average: 100+50+200+30+20 = 400; avg = 80
    r1 = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "What is the total and average sales?"},
        headers={"X-Session-Id": session_id},
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["available"] is True
    assert b1["ai_label"] == "Built-in mode"
    assert b1["rows"][0]["total_value"] == pytest.approx(400.0)
    assert b1["rows"][0]["avg_value"] == pytest.approx(80.0)
    assert b1["meta"]["rows_used"] == 5
    conv_id = b1["conversation_id"]

    # 2. Top 2 category: Technology (300), Furniture (70)
    r2 = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "Top 2 category by total sales", "conversation_id": conv_id},
        headers={"X-Session-Id": session_id},
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["chart_type"] == "bar"
    assert len(b2["rows"]) == 2
    assert b2["rows"][0]["category"] == "Technology"
    assert b2["rows"][0]["sum_sales"] == pytest.approx(300.0)
    assert b2["rows"][1]["category"] == "Furniture"
    assert b2["rows"][1]["sum_sales"] == pytest.approx(70.0)

    # 3. Follow-up inheriting metric_column=sales: "what about by region" -> East=230, West=170
    r3 = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "what about by region", "conversation_id": conv_id},
        headers={"X-Session-Id": session_id},
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["query_plan"]["metric_column"] == "sales"
    assert b3["query_plan"]["group_by"] == "region"
    assert b3["rows"][0]["region"] == "East"
    assert b3["rows"][0]["sum_sales"] == pytest.approx(230.0)
    assert b3["rows"][1]["region"] == "West"
    assert b3["rows"][1]["sum_sales"] == pytest.approx(170.0)

    # 4. Filtered breakdown for West: Technology=100, Furniture=70 -> total 170
    r4 = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "Total sales by category for West", "conversation_id": conv_id},
        headers={"X-Session-Id": session_id},
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["rows"][0]["category"] == "Technology"
    assert b4["rows"][0]["sum_sales"] == pytest.approx(100.0)
    assert b4["rows"][1]["category"] == "Furniture"
    assert b4["rows"][1]["sum_sales"] == pytest.approx(70.0)

    # 5. Monthly trend: Jan=150, Feb=250
    r5 = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "Monthly trend of sales over order_date", "conversation_id": conv_id},
        headers={"X-Session-Id": session_id},
    )
    assert r5.status_code == 200
    b5 = r5.json()
    assert b5["chart_type"] == "line"
    assert b5["rows"][0]["period"] == "2023-01-01"
    assert b5["rows"][0]["sum_sales"] == pytest.approx(150.0)
    assert b5["rows"][1]["period"] == "2023-02-01"
    assert b5["rows"][1]["sum_sales"] == pytest.approx(250.0)


def test_hr_no_date_role_gating_in_assistant(
    auth_client: tuple[TestClient, str],
) -> None:
    """Time-trend questions on datasets without date columns return explicit role-gated empty state."""
    clear_rate_limits()
    client, session_id = auth_client
    hr_csv = (
        "emp_id,department,monthly_income,attrition\n"
        "101,Engineering,9000,No\n"
        "102,Sales,5500,Yes\n"
    )
    table_id = _upload_csv(client, session_id, "hr_nodate.csv", hr_csv)
    resp = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/assistant/ask",
        json={"question": "Monthly trend of monthly_income over time"},
        headers={"X-Session-Id": session_id},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is False
    assert "date" in body["required_roles"]
    assert "Requires: date" in (body["unavailable_reason"] or "")


def test_malicious_queryplan_and_sql_injection_rejected(
    auth_client: tuple[TestClient, str],
) -> None:
    """sqlglot guard & schema whitelist block SQL injection, unknown columns, and non-SELECT ops."""
    clear_rate_limits()
    client, session_id = auth_client
    csv_data = "category,sales\nA,10\nB,20\n"
    table_id = _upload_csv(client, session_id, "guard.csv", csv_data)
    profile = build_table_profile(session_id, table_id)
    allowed = {"category", "sales"}

    malicious_sqls = [
        "DROP TABLE active_table",
        "SELECT sales FROM active_table; DROP TABLE active_table",
        "DELETE FROM active_table WHERE sales > 0",
        "SELECT * FROM read_parquet('/etc/passwd')",
        "SELECT * FROM secret_other_table",
        "SELECT password_hash FROM active_table",
        "SELECT sales FROM active_table UNION SELECT sales FROM active_table",
        "COPY active_table TO 'evil.csv'",
    ]
    for bad_sql in malicious_sqls:
        with pytest.raises(DataLensError) as exc_info:
            validate_readonly_sql(bad_sql, allowed)
        assert exc_info.value.status_code == 400

    good_sql = validate_readonly_sql(
        "SELECT category, SUM(sales) AS total_sales FROM active_table GROUP BY category",
        allowed,
    )
    assert "LIMIT" in good_sql.upper()

    bad_plans = [
        QueryPlan(intent="metric_summary", metric_column="nonexistent_col"),
        QueryPlan(intent="groupby_aggregate", metric_column="sales", group_by="secret_col"),
        QueryPlan(
            intent="metric_summary",
            metric_column="sales",
            filters=[PlanFilter(column="injected; DROP TABLE", operator="eq", value="1")],
        ),
        QueryPlan(
            intent="metric_summary",
            metric_column="sales",
            sql_override="SELECT * FROM read_csv_auto('secret.csv')",
        ),
    ]
    for bad_plan in bad_plans:
        with pytest.raises(DataLensError):
            validate_query_plan(bad_plan, profile)

    for _ in range(3):
        enforce_rate_limit("rate-test-session", 3)
    with pytest.raises(DataLensError) as rate_exc:
        enforce_rate_limit("rate-test-session", 3)
    assert rate_exc.value.status_code == 429
    clear_rate_limits()
