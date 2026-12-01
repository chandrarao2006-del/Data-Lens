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


def _upload_csv(client: TestClient, session_id: str, filename: str, content: str, date_order: str = "DMY") -> str:
    inspect_resp = client.post(
        "/api/v1/upload/inspect",
        files={"files": (filename, content.encode("utf-8"), "text/csv")},
        headers={"X-Session-Id": session_id},
    )
    assert inspect_resp.status_code == 200
    inspected = inspect_resp.json()
    commit_resp = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": inspected["staged_upload_id"],
            "options": [{"item_id": inspected["items"][0]["item_id"], "date_order": date_order}],
        },
        headers={"X-Session-Id": session_id},
    )
    assert commit_resp.status_code == 200
    return commit_resp.json()["tables"][0]["table_id"]


def test_semantic_role_domain_and_quality_on_retail_fixture(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    rows = ["order_id,order_date,customer_id,category,price,review_score"]
    for i in range(1, 16):
        rows.append(f"ORD-{i:03d},2024-01-{i:02d},CUST-{i % 5},Electronics,{100 + i * 5},5")
    tid = _upload_csv(client, sid, "retail_orders.csv", "\n".join(rows))

    resp = client.get(f"/api/v1/sessions/{sid}/tables/{tid}/profile", headers={"X-Session-Id": sid})
    assert resp.status_code == 200
    prof = resp.json()

    assert prof["domain"]["domain"] == "ecommerce_retail"
    roles = {c["name"]: c["semantic_role"] for c in prof["columns"]}
    assert roles["order_id"] == "transaction_id"
    assert roles["order_date"] == "date"
    assert roles["customer_id"] == "entity_id"
    assert roles["category"] == "category"
    assert roles["price"] == "price"
    assert roles["review_score"] == "rating"

    assert prof["capabilities"]["tier_1_ready"] is True
    assert prof["capabilities"]["tier_2_ready"] is True
    assert prof["capabilities"]["tier_3_ready"] is True

    q = prof["quality"]
    expected = round(
        0.35 * q["completeness_score"]
        + 0.25 * q["uniqueness_score"]
        + 0.25 * q["validity_score"]
        + 0.15 * q["consistency_score"],
        2,
    )
    assert pytest.approx(q["overall_score"], abs=0.02) == expected
    assert q["overall_score"] >= 95.0


def test_semantic_role_domain_on_hr_fixture_zero_ecommerce_leakage(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    hr_csv = (
        "employee_id,hire_date,department,monthly_salary,tenure_years,attrition\n"
        "E101,2020-02-10,Engineering,9500,4,No\n"
        "E102,2019-06-15,Sales,6200,5,Yes\n"
        "E103,2021-09-01,Operations,5800,3,No\n"
        "E104,2022-01-20,Engineering,10200,2,No\n"
    )
    tid = _upload_csv(client, sid, "hr_attrition.csv", hr_csv)

    resp = client.get(f"/api/v1/sessions/{sid}/tables/{tid}/profile", headers={"X-Session-Id": sid})
    assert resp.status_code == 200
    prof = resp.json()

    assert prof["domain"]["domain"] == "hr_workforce"
    roles = {c["name"]: c["semantic_role"] for c in prof["columns"]}
    assert roles["employee_id"] == "entity_id"
    assert roles["hire_date"] == "date"
    assert roles["department"] == "category"
    assert roles["tenure_years"] == "duration"
    assert roles["attrition"] == "target"

    module_ids = {m["module_id"] for m in prof["capabilities"]["modules"]}
    assert "domain_hr" in module_ids
    assert "domain_ecommerce" not in module_ids


def test_semantic_role_domain_and_quality_on_messy_fixture(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    messy_csv = (
        "Monthly Expense Export\n"
        "\n"
        "record_date;expense_amount;expense_amount;tax_rate;region\n"
        "03/04/2024;€1.234,56;$100.00;12.5%;North\n"
        "05/06/2024;€2.000,00;$200.00;5%;north\n"
        "07/08/2024;€1.500,00;N/A;10%;South\n"
        "Grand Total;€4.734,56;$300.00;27.5%;\n"
    )
    tid = _upload_csv(client, sid, "messy_finance.csv", messy_csv, date_order="DMY")

    resp = client.get(f"/api/v1/sessions/{sid}/tables/{tid}/profile", headers={"X-Session-Id": sid})
    assert resp.status_code == 200
    prof = resp.json()
    ptypes = {c["name"]: c["physical_type"] for c in prof["columns"]}
    roles = {c["name"]: c["semantic_role"] for c in prof["columns"]}
    assert ptypes["record_date"] == "datetime"
    assert ptypes["tax_rate"] == "percentage"
    assert ptypes["region"] == "geography"
    assert roles["record_date"] == "date"
    assert roles["expense_amount"] == "cost"
    # Consistency penalty triggered by disambiguated duplicate header
    assert prof["quality"]["consistency_score"] < 100.0


def test_no_date_generic_and_mapping_override_recomputes(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    csv_text = (
        "station_code,recorded_day,metric_alpha,metric_beta\n"
        "S1,2024-05-01,10.5,20.0\n"
        "S2,2024-05-02,11.0,21.5\n"
        "S2,2024-05-02,11.0,21.5\n"
    )
    tid = _upload_csv(client, sid, "generic_metrics.csv", csv_text)
    patch_lock = client.patch(
        f"/api/v1/sessions/{sid}/tables/{tid}/mapping",
        json={
            "domain_override": "iot_sensor",
            "column_overrides": [
                {"column_name": "recorded_day", "physical_type": "text", "semantic_role": "text_note"}
            ],
        },
        headers={"X-Session-Id": sid},
    )
    assert patch_lock.status_code == 200
    locked = patch_lock.json()
    assert locked["domain"]["domain"] == "iot_sensor"
    assert locked["capabilities"]["tier_2_ready"] is False
    assert locked["quality"]["duplicate_rows"] == 1

    patch_unlock = client.patch(
        f"/api/v1/sessions/{sid}/tables/{tid}/mapping",
        json={
            "column_overrides": [
                {"column_name": "recorded_day", "physical_type": "datetime", "semantic_role": "date"}
            ]
        },
        headers={"X-Session-Id": sid},
    )
    assert patch_unlock.status_code == 200
    assert patch_unlock.json()["capabilities"]["tier_2_ready"] is True
