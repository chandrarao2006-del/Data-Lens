from collections.abc import Generator
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.main import create_app
from scripts.generate_test_fixtures import generate_large_parquet, generate_wide_csv


@pytest.fixture()
def auth_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, str, Path], None, None]:
    sess_dir = tmp_path / "sessions"
    monkeypatch.setenv("METADATA_DB_PATH", str(tmp_path / "test_meta.db"))
    monkeypatch.setenv("SESSION_STORAGE_DIR", str(sess_dir))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        sess = client.post("/api/v1/sessions")
        assert sess.status_code == 200
        yield client, sess.json()["session_id"], sess_dir

    get_settings.cache_clear()


def test_olist_multi_table_demo_preset_and_1n_join_invariant(
    auth_client: tuple[TestClient, str, Path],
) -> None:
    """Olist multi-table preset preserves is_demo_data, detects 1:N FKs, and conserves SUM(price) on join."""
    client, sid, _ = auth_client

    presets_resp = client.get("/api/v1/presets")
    assert presets_resp.status_code == 200
    assert any(p["preset_id"] == "olist_ecommerce" and p["is_demo_data"] for p in presets_resp.json())

    load_resp = client.post(
        f"/api/v1/sessions/{sid}/presets/olist_ecommerce",
        headers={"X-Session-Id": sid},
    )
    assert load_resp.status_code == 200
    tables = load_resp.json()["tables"]
    assert len(tables) == 3
    assert all(t["is_demo_data"] is True for t in tables)

    by_name = {t["display_name"]: t for t in tables}
    orders_id = by_name[next(k for k in by_name if "orders" in k)]["table_id"]
    items_id = by_name[next(k for k in by_name if "order_items" in k)]["table_id"]

    # Detect DuckDB relationships across the 3 tables
    rel_resp = client.get(f"/api/v1/sessions/{sid}/relationships", headers={"X-Session-Id": sid})
    assert rel_resp.status_code == 200
    rels = rel_resp.json()["relationships"]
    assert any(
        {r["left_table_id"], r["right_table_id"]} == {orders_id, items_id}
        and r["left_key"] == "order_id"
        for r in rels
    )

    # Pre-aggregated 1:N join conserves SUM(price)
    join_resp = client.post(
        f"/api/v1/sessions/{sid}/relationships/join",
        json={
            "left_table_id": orders_id,
            "right_table_id": items_id,
            "left_key": "order_id",
            "right_key": "order_id",
            "join_type": "left",
            "pre_aggregate_many": True,
            "output_table_name": "olist_orders_items_safe",
        },
        headers={"X-Session-Id": sid},
    )
    assert join_resp.status_code == 200
    jbody = join_resp.json()
    assert jbody["audit_passed"] is True
    assert jbody["pre_aggregated_right"] is True
    assert jbody["joined_table"]["row_count"] == by_name[next(k for k in by_name if "orders" in k)]["row_count"]
    assert jbody["joined_table"]["is_demo_data"] is True

    # Verify exact SUM(price) conservation between raw order_items and joined_table via DuckDB assistant/summary
    raw_items_q = client.post(
        f"/api/v1/sessions/{sid}/tables/{items_id}/assistant/ask",
        json={"question": "What is the total price?"},
        headers={"X-Session-Id": sid},
    )
    joined_tid = jbody["joined_table"]["table_id"]
    joined_cols = [c["name"] for c in jbody["joined_table"]["columns"]]
    price_col = "price_sum" if "price_sum" in joined_cols else "price"
    joined_q = client.post(
        f"/api/v1/sessions/{sid}/tables/{joined_tid}/assistant/ask",
        json={"question": f"What is the total {price_col}?"},
        headers={"X-Session-Id": sid},
    )
    assert raw_items_q.status_code == 200 and joined_q.status_code == 200
    assert raw_items_q.json()["rows"][0]["total_value"] == pytest.approx(
        joined_q.json()["rows"][0]["total_value"]
    )


def test_generated_wide_220_cols_and_large_1m_rows_performance(
    auth_client: tuple[TestClient, str, Path],
    tmp_path: Path,
) -> None:
    """Generated 220-col CSV and 1,000,000-row Parquet ingest and query via DuckDB quickly."""
    client, sid, _ = auth_client

    wide_path = generate_wide_csv(tmp_path / "wide_220.csv", rows=150, cols=220)
    insp_w = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("wide_220.csv", wide_path.read_bytes(), "text/csv")},
        headers={"X-Session-Id": sid},
    )
    assert insp_w.status_code == 200
    comm_w = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": insp_w.json()["staged_upload_id"],
            "options": [{"item_id": insp_w.json()["items"][0]["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": sid},
    )
    assert comm_w.status_code == 200
    assert comm_w.json()["tables"][0]["column_count"] == 220

    # Large 1M-row Parquet stress test
    t0 = time.perf_counter()
    large_path = generate_large_parquet(tmp_path / "large_1m.parquet", rows=1_000_000)
    insp_l = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("large_1m.parquet", large_path.read_bytes(), "application/octet-stream")},
        headers={"X-Session-Id": sid},
    )
    assert insp_l.status_code == 200
    comm_l = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": insp_l.json()["staged_upload_id"],
            "options": [{"item_id": insp_l.json()["items"][0]["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": sid},
    )
    assert comm_l.status_code == 200
    large_tid = comm_l.json()["tables"][0]["table_id"]
    assert comm_l.json()["tables"][0]["row_count"] == 1_000_000

    ov = client.post(
        f"/api/v1/sessions/{sid}/tables/{large_tid}/overview",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert ov.status_code == 200
    assert ov.json()["meta"]["total_rows"] == 1_000_000
    elapsed = time.perf_counter() - t0
    assert elapsed < 25.0


def test_tiny_edge_dataset_and_security_privacy_audit(
    auth_client: tuple[TestClient, str, Path],
) -> None:
    """Tiny no-date fixture degrades cleanly across modules; cross-session access & cleanup are enforced."""
    client, sid_a, sess_dir = auth_client

    # Upload 3-row edge table without dates to session A
    insp = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("tiny.csv", b"label,score\nA,10\nB,20\nC,30\n", "text/csv")},
        headers={"X-Session-Id": sid_a},
    )
    assert insp.status_code == 200
    comm = client.post(
        "/api/v1/upload/commit",
        json={
            "staged_upload_id": insp.json()["staged_upload_id"],
            "options": [{"item_id": insp.json()["items"][0]["item_id"], "date_order": "DMY"}],
        },
        headers={"X-Session-Id": sid_a},
    )
    assert comm.status_code == 200
    tid_a = comm.json()["tables"][0]["table_id"]

    # Every analytical module degrades gracefully without 500s on tiny no-date table
    assert client.post(f"/api/v1/sessions/{sid_a}/tables/{tid_a}/overview", json={}, headers={"X-Session-Id": sid_a}).status_code == 200
    fc = client.post(f"/api/v1/sessions/{sid_a}/tables/{tid_a}/forecast", json={}, headers={"X-Session-Id": sid_a})
    assert fc.status_code == 200 and fc.json()["available"] is False
    ent = client.post(f"/api/v1/sessions/{sid_a}/tables/{tid_a}/entities/overview", json={}, headers={"X-Session-Id": sid_a})
    assert ent.status_code == 200 and ent.json()["available"] is False
    pdf = client.post(
        f"/api/v1/sessions/{sid_a}/tables/{tid_a}/reports/pdf",
        json={"include_insights": True, "include_forecast": True},
        headers={"X-Session-Id": sid_a},
    )
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"

    # Security audit: Create isolated session B and verify it CANNOT access session A's table
    sess_b = client.post("/api/v1/sessions")
    assert sess_b.status_code == 200
    sid_b = sess_b.json()["session_id"]

    # Even with cookie of session B or mismatched X-Session-Id, cross-session read is blocked (403/401/404)
    cross_read = client.get(
        f"/api/v1/sessions/{sid_a}/tables/{tid_a}/profile",
        headers={"X-Session-Id": sid_b},
    )
    assert cross_read.status_code in {401, 403}

    # Explicit CORS origins never wildcard when credentials are allowed
    settings = get_settings()
    assert "*" not in settings.cors_origin_list

    # Session cleanup deletes temporary Parquet folder from disk
    assert (sess_dir / sid_a).exists()
    # Cross-session delete of sid_a using sid_b cookie must be rejected (401/403)
    del_resp = client.delete(f"/api/v1/sessions/{sid_a}", headers={"X-Session-Id": sid_a})
    assert del_resp.status_code in {401, 403}
    # Upload into sid_b then delete sid_b and verify its Parquet folder is wiped
    insp_b = client.post(
        "/api/v1/upload/inspect",
        files={"files": ("b.csv", b"x,y\n1,2\n", "text/csv")},
        headers={"X-Session-Id": sid_b},
    )
    assert insp_b.status_code == 200
    assert (sess_dir / sid_b).exists()
    del_b = client.delete(f"/api/v1/sessions/{sid_b}", headers={"X-Session-Id": sid_b})
    assert del_b.status_code == 200
    assert not (sess_dir / sid_b).exists()
