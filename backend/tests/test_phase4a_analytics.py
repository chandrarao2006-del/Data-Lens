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


def _upload_csv(client: TestClient, session_id: str, filename: str, content: bytes) -> str:
    insp = client.post(
        "/api/v1/upload/inspect",
        files={"files": (filename, content, "text/csv")},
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


def test_hand_computed_superstore_kpis_and_filter_propagation(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    csv_text = (
        "Order_ID,Order_Date,Category,Region,Sales,Profit\n"
        "O1,2022-01-10,Technology,East,500.00,120.00\n"
        "O1,2022-01-10,Office Supplies,East,100.00,20.00\n"
        "O2,2022-02-05,Furniture,West,300.00,-30.00\n"
        "O3,2022-02-18,Technology,West,400.00,80.00\n"
        "O4,2022-03-02,Furniture,East,200.00,40.00\n"
        "O5,2022-03-20,Office Supplies,South,150.00,30.00\n"
    ).encode("utf-8")
    tid = _upload_csv(client, sid, "mini_superstore.csv", csv_text)

    # 1. Unfiltered hand-computed verification
    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["rows_matched"] == 6
    assert data["total_rows"] == 6
    assert data["date_bounds"]["min_date"] == "2022-01-10"
    assert data["date_bounds"]["max_date"] == "2022-03-20"  # Dataset max date, never today

    kpis = {k["kpi_id"]: k for k in data["kpis"]}
    assert kpis["record_count"]["value"] == 6.0
    assert kpis["distinct_order_id"]["value"] == 5.0
    assert pytest.approx(kpis["sum_sales"]["value"], rel=1e-5) == 1650.0
    assert pytest.approx(kpis["avg_sales"]["value"], rel=1e-5) == 275.0
    assert pytest.approx(kpis["sum_profit"]["value"], rel=1e-5) == 260.0

    # Verify audit metadata
    assert data["meta"]["rows_used"] == 6
    assert data["meta"]["total_rows"] == 6
    assert "Sales" in data["meta"]["columns_used"]

    charts = {c["chart_id"]: c for c in data["charts"]}
    assert charts["primary_time_trend"]["data"] == [
        {"period": "2022-01-01", "value": 600.0},
        {"period": "2022-02-01", "value": 700.0},
        {"period": "2022-03-01", "value": 350.0},
    ]
    assert charts["dimension_breakdown"]["data"] == [
        {"label": "Technology", "value": 900.0},
        {"label": "Furniture", "value": 500.0},
        {"label": "Office Supplies", "value": 250.0},
    ]

    # 2. Filtered: Region=East AND Order_Date in [2022-02-01, 2022-03-31] -> ONLY Row 5 matches
    f_resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={
            "date_column": "Order_Date",
            "date_start": "2022-02-01",
            "date_end": "2022-03-31",
            "categorical_filters": {"Region": ["East"]},
        },
        headers={"X-Session-Id": sid},
    )
    assert f_resp.status_code == 200
    fdata = f_resp.json()

    assert fdata["rows_matched"] == 1
    assert fdata["meta"]["rows_used"] == 1
    assert fdata["meta"]["filters_applied"]["categorical"] == {"Region": ["East"]}

    fkpis = {k["kpi_id"]: k for k in fdata["kpis"]}
    assert fkpis["record_count"]["value"] == 1.0
    assert fkpis["distinct_order_id"]["value"] == 1.0
    assert pytest.approx(fkpis["sum_sales"]["value"], rel=1e-5) == 200.0
    assert pytest.approx(fkpis["avg_sales"]["value"], rel=1e-5) == 200.0
    assert pytest.approx(fkpis["sum_profit"]["value"], rel=1e-5) == 40.0

    fcharts = {c["chart_id"]: c for c in fdata["charts"]}
    assert fcharts["primary_time_trend"]["data"] == [{"period": "2022-03-01", "value": 200.0}]
    assert fcharts["dimension_breakdown"]["data"] == [{"label": "Furniture", "value": 200.0}]


def test_optional_real_superstore_total_sales(auth_client: tuple[TestClient, str]) -> None:
    candidates = [
        Path("data/raw/Sample - Superstore.csv"),
        Path("../data/raw/Sample - Superstore.csv"),
        Path("data/raw/Superstore.csv"),
        Path("../data/raw/Superstore.csv"),
    ]
    found = next((p for p in candidates if p.exists()), None)
    if found is None:
        pytest.skip("Optional 9,994-row Sample - Superstore.csv not present in data/raw/")

    client, sid = auth_client
    tid = _upload_csv(client, sid, found.name, found.read_bytes())
    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()
    kpis = {k["kpi_id"]: k for k in data["kpis"]}
    assert pytest.approx(kpis["sum_sales"]["value"], abs=0.5) == 2297200.86


def test_hr_kpis_use_dataset_column_labels_no_ecommerce_words(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    hr_csv = (
        "employee_id,hire_date,department,monthly_salary,attrition\n"
        "E101,2021-01-10,Engineering,10000,No\n"
        "E102,2021-01-20,Sales,6000,Yes\n"
        "E103,2021-02-05,Sales,8000,Yes\n"
        "E104,2021-02-15,Operations,5000,No\n"
        "E105,2021-03-01,Engineering,11000,No\n"
    ).encode("utf-8")
    tid = _upload_csv(client, sid, "hr_team.csv", hr_csv)

    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()

    kpis = {k["kpi_id"]: k for k in data["kpis"]}
    assert kpis["distinct_employee_id"]["label"] == "Unique employee_id"
    assert kpis["distinct_employee_id"]["value"] == 5.0
    assert kpis["sum_monthly_salary"]["label"] == "Total monthly_salary"
    assert kpis["sum_monthly_salary"]["value"] == 40000.0
    assert kpis["avg_monthly_salary"]["value"] == 8000.0
    assert kpis["rate_attrition"]["label"] == "attrition Positive Rate"
    assert pytest.approx(kpis["rate_attrition"]["value"], rel=1e-4) == 0.4

    # Ensure no hardcoded e-commerce words leak into KPIs or charts
    serialized = str(data["kpis"] + data["charts"]).lower()
    assert "revenue" not in serialized
    assert "customer" not in serialized


def test_empty_filter_result_and_missing_role_locked_notices(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    # Dataset with NO date and NO numeric measure
    text_csv = b"ticket_code,status,team\nT1,Open,Infra\nT2,Closed,Data\n"
    tid = _upload_csv(client, sid, "tickets.csv", text_csv)

    resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert resp.status_code == 200
    data = resp.json()
    locked_ids = {lk["feature_id"] for lk in data["locked_features"]}
    assert "numeric_measure_kpis" in locked_ids
    assert "time_series_chart" in locked_ids
    # Bar chart falls back to Record Count by status
    assert data["charts"][0]["y_label"] == "Record Count"

    # Impossible filter -> 0 matched rows -> explicit empty state, zero fake KPIs/charts
    empty_resp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/overview",
        json={"categorical_filters": {"status": ["NonExistentStatus"]}},
        headers={"X-Session-Id": sid},
    )
    assert empty_resp.status_code == 200
    edata = empty_resp.json()
    assert edata["rows_matched"] == 0
    assert edata["kpis"] == []
    assert edata["charts"] == []
    assert edata["empty_state_reason"]
