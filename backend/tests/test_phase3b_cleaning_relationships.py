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


def test_cleaning_preview_apply_and_undo_lifecycle(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    csv_text = (
        "id,amount,category\n"
        "1,100,A\n"
        "1,100,A\n"
        "2,110,B\n"
        "3,105,A\n"
        "4,,B\n"
        "5,115,A\n"
        "6,9000,B\n"
    )
    tid = _upload_csv(client, sid, "dirty.csv", csv_text)

    prof_before = client.get(
        f"/api/v1/sessions/{sid}/tables/{tid}/profile",
        headers={"X-Session-Id": sid},
    ).json()
    score_before = prof_before["quality"]["overall_score"]
    assert prof_before["row_count"] == 7

    # 1. Preview remove_duplicates must NOT mutate stored table
    prev = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/preview",
        json={"action": "remove_duplicates"},
        headers={"X-Session-Id": sid},
    )
    assert prev.status_code == 200
    assert prev.json()["rows_before"] == 7
    assert prev.json()["rows_after"] == 6
    assert prev.json()["rows_affected"] == 1

    still_7 = client.get(
        f"/api/v1/sessions/{sid}/tables/{tid}/profile",
        headers={"X-Session-Id": sid},
    ).json()
    assert still_7["row_count"] == 7

    # 2. Apply remove_duplicates
    app1 = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/apply",
        json={"action": "remove_duplicates"},
        headers={"X-Session-Id": sid},
    )
    assert app1.status_code == 200
    assert app1.json()["table"]["row_count"] == 6

    # 3. Apply fill_median on amount
    app2 = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/apply",
        json={"action": "handle_missing", "columns": ["amount"], "missing_strategy": "fill_median"},
        headers={"X-Session-Id": sid},
    )
    assert app2.status_code == 200

    # 4. Apply cap_iqr outlier treatment on amount
    app3 = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/apply",
        json={"action": "treat_outliers", "columns": ["amount"], "outlier_strategy": "cap_iqr"},
        headers={"X-Session-Id": sid},
    )
    assert app3.status_code == 200

    prof_after = client.get(
        f"/api/v1/sessions/{sid}/tables/{tid}/profile",
        headers={"X-Session-Id": sid},
    ).json()
    assert prof_after["quality"]["overall_score"] > score_before
    assert prof_after["quality"]["duplicate_rows"] == 0

    # 5. Undo all 3 steps cleanly
    for _ in range(3):
        undo_resp = client.post(
            f"/api/v1/sessions/{sid}/tables/{tid}/clean/undo",
            headers={"X-Session-Id": sid},
        )
        assert undo_resp.status_code == 200

    prof_restored = client.get(
        f"/api/v1/sessions/{sid}/tables/{tid}/profile",
        headers={"X-Session-Id": sid},
    ).json()
    assert prof_restored["row_count"] == 7
    assert prof_restored["quality"]["overall_score"] == score_before

    # 4th undo has nothing left to revert
    no_more = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/undo",
        headers={"X-Session-Id": sid},
    )
    assert no_more.status_code == 400
    assert no_more.json()["error"]["code"] == "nothing_to_undo"


def test_cleaning_rename_convert_and_drop_columns(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    tid = _upload_csv(client, sid, "cols.csv", "a,b,unused\n10,20.5,\n30,40.0,\n")

    r_ren = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/apply",
        json={"action": "rename_column", "columns": ["a"], "new_name": "units"},
        headers={"X-Session-Id": sid},
    )
    assert r_ren.status_code == 200
    assert "units" in [c["name"] for c in r_ren.json()["table"]["columns"]]

    r_drop = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/clean/apply",
        json={"action": "drop_columns", "columns": ["unused"]},
        headers={"X-Session-Id": sid},
    )
    assert r_drop.status_code == 200
    assert [c["name"] for c in r_drop.json()["table"]["columns"]] == ["units", "b"]


def test_exact_duckdb_relationship_detection_and_safe_1n_join(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    orders_csv = (
        "order_id,customer_unique_id,order_total\n"
        "ORD-1,CU-1,100.0\n"
        "ORD-2,CU-2,250.0\n"
        "ORD-3,CU-1,150.0\n"
    )
    # 1:N payments (ORD-1 paid in 2 installments, ORD-2 in 1)
    payments_csv = (
        "order_id,payment_seq,payment_value\n"
        "ORD-1,1,60.0\n"
        "ORD-1,2,40.0\n"
        "ORD-2,1,250.0\n"
        "ORD-3,1,150.0\n"
    )
    orders_id = _upload_csv(client, sid, "orders.csv", orders_csv)
    payments_id = _upload_csv(client, sid, "order_payments.csv", payments_csv)

    rel_resp = client.get(
        f"/api/v1/sessions/{sid}/relationships",
        headers={"X-Session-Id": sid},
    )
    assert rel_resp.status_code == 200
    rel_data = rel_resp.json()
    assert len(rel_data["tables"]) == 2
    assert len(rel_data["relationships"]) >= 1

    top_rel = rel_data["relationships"][0]
    assert top_rel["left_table_id"] == orders_id
    assert top_rel["right_table_id"] == payments_id
    assert top_rel["left_key"] == "order_id"
    assert top_rel["right_key"] == "order_id"
    assert top_rel["cardinality"] == "1:N"
    assert top_rel["exact_overlap_keys"] == 3
    assert top_rel["recommended_pre_aggregate"] is True

    # Safe pre-aggregated join preserves SUM(order_total) == 500.0
    safe_join = client.post(
        f"/api/v1/sessions/{sid}/relationships/join",
        json={
            "left_table_id": orders_id,
            "right_table_id": payments_id,
            "left_key": "order_id",
            "right_key": "order_id",
            "join_type": "left",
            "pre_aggregate_many": True,
            "output_table_name": "orders_with_payments_safe",
        },
        headers={"X-Session-Id": sid},
    )
    assert safe_join.status_code == 200
    sj = safe_join.json()
    assert sj["pre_aggregated_right"] is True
    assert sj["audit_passed"] is True
    assert sj["joined_table"]["row_count"] == 3
    order_total_audit = next(m for m in sj["measure_audit"] if m["column"] == "order_total")
    assert order_total_audit["sum_before"] == 500.0
    assert order_total_audit["sum_after"] == 500.0
    assert order_total_audit["conserved"] is True

    # Disabling pre-aggregation on 1:N join inflates SUM(order_total) and triggers audit failure warning
    unsafe_join = client.post(
        f"/api/v1/sessions/{sid}/relationships/join",
        json={
            "left_table_id": orders_id,
            "right_table_id": payments_id,
            "left_key": "order_id",
            "right_key": "order_id",
            "join_type": "left",
            "pre_aggregate_many": False,
            "output_table_name": "orders_with_payments_unsafe",
        },
        headers={"X-Session-Id": sid},
    )
    assert unsafe_join.status_code == 200
    uj = unsafe_join.json()
    assert uj["audit_passed"] is False
    assert len(uj["warnings"]) >= 1
