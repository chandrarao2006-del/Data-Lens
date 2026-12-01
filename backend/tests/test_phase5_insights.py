from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture()
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, str]:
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


def test_hand_computed_period_comparison_pareto_and_drivers(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    # Jan total = 100 (Tech=80, Furn=20); Feb total = 150 (Tech=140, Furn=10)
    csv_text = (
        "order_date,category,region,sales\n"
        "2023-01-05,Technology,East,80\n"
        "2023-01-12,Furniture,West,20\n"
        "2023-02-04,Technology,East,140\n"
        "2023-02-15,Furniture,West,10\n"
        "2023-02-20,Office,South,0\n"
    )
    tid = _upload_csv(client, sid, "compare.csv", csv_text)

    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/compare",
        json={"grain": "month", "metric_column": "sales", "aggregation": "sum"},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["previous_period"] == "2023-01-01"
    assert data["current_period"] == "2023-02-01"
    assert data["previous_value"] == 100.0
    assert data["current_value"] == 150.0
    assert data["absolute_diff"] == 50.0
    assert data["pct_change"] == 50.0

    # Pareto check: Technology = 220/250 = 88%, Furniture = 30/250 = 12%
    pareto = {p["label"]: p for p in data["pareto_items"]}
    assert pareto["Technology"]["share_pct"] == 88.0
    assert pareto["Technology"]["in_top_80"] is True
    assert pareto["Furniture"]["cumulative_pct"] == 100.0

    # Driver attribution: Technology delta = +60, Furniture delta = -10 (sum = +50 == total diff)
    cat_drivers = [d for d in data["drivers"] if d["dimension"] == "category"]
    assert sum(d["delta"] for d in cat_drivers) == 50.0
    for d in data["drivers"]:
        assert "associated with" in d["statement"].lower()
        assert "caused" not in d["statement"].lower()


def test_zero_baseline_period_comparison_handles_undefined_pct(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    csv_text = (
        "order_date,sales\n"
        "2023-01-05,0\n"
        "2023-02-10,80\n"
    )
    tid = _upload_csv(client, sid, "zero_base.csv", csv_text)

    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/compare",
        json={"grain": "month", "metric_column": "sales"},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["previous_value"] == 0.0
    assert data["current_value"] == 80.0
    assert data["absolute_diff"] == 80.0
    assert data["pct_change"] is None
    assert "baseline" in data["pct_change_note"].lower()


def test_role_gated_smart_insights_on_hr_and_no_date_tables(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    hr_csv = (
        "employee_id,department,salary,bonus,attrition\n"
        "E1,Sales,5000,500,Yes\n"
        "E2,Sales,5200,520,Yes\n"
        "E3,Engineering,9000,900,No\n"
        "E4,Engineering,9500,950,No\n"
    )
    tid = _upload_csv(client, sid, "hr_nodate.csv", hr_csv)

    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/insights",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    idata = resp.json()

    ids = {i["insight_id"] for i in idata["insights"]}
    skipped_ids = {s["rule_id"] for s in idata["skipped_rules"]}

    # Correlation & HR attrition disparity should run; period trend skipped (no date)
    assert "correlation_association" in ids
    assert "domain_target_disparity" in ids
    assert "period_trend_shift" in skipped_ids

    for card in idata["insights"]:
        assert card["title"]
        assert card["explanation"]
        assert card["business_implication"]
        assert card["suggested_action"]
        assert card["evidence_note"]
        assert "caused by" not in card["explanation"].lower()
