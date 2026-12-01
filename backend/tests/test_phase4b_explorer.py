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


def test_raw_grid_pagination_search_and_sort(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    csv_text = (
        "Order_ID,Order_Date,Category,Region,Sales,Profit\n"
        "O1,2022-01-10,Technology,East,500,120\n"
        "O2,2022-01-15,Office Supplies,East,100,20\n"
        "O3,2022-02-05,Furniture,West,300,-30\n"
        "O4,2022-02-18,Technology,West,400,80\n"
        "O5,2022-03-02,Furniture,East,200,40\n"
    )
    tid = _upload_csv(client, sid, "grid.csv", csv_text)

    # Page 1, page_size 2, sorted by Sales desc
    r1 = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/query",
        json={"mode": "raw", "page": 1, "page_size": 2, "sort_by": "Sales", "sort_dir": "desc"},
        headers={"X-Session-Id": sid},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["total_rows"] == 5
    assert [row["Order_ID"] for row in d1["rows"]] == ["O1", "O4"]

    # Search for "Furniture"
    r2 = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/query",
        json={"mode": "raw", "search": "furniture"},
        headers={"X-Session-Id": sid},
    )
    assert r2.status_code == 200
    assert r2.json()["total_rows"] == 2


def test_groupby_pivot_and_invalid_agg_guard(auth_client: tuple[TestClient, str]) -> None:
    client, sid = auth_client
    csv_text = (
        "Order_ID,Order_Date,Category,Region,Sales,Profit\n"
        "O1,2022-01-10,Technology,East,500,120\n"
        "O2,2022-01-15,Office Supplies,East,100,20\n"
        "O3,2022-02-05,Furniture,West,300,-30\n"
        "O4,2022-02-18,Technology,West,400,80\n"
        "O5,2022-03-02,Furniture,East,200,40\n"
    )
    tid = _upload_csv(client, sid, "pivot_data.csv", csv_text)

    # Group by Category SUM(Sales)
    gb = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/query",
        json={
            "mode": "group_by",
            "group_by": ["Category"],
            "metric_column": "Sales",
            "aggregation": "sum",
        },
        headers={"X-Session-Id": sid},
    )
    assert gb.status_code == 200
    gb_map = {r["Category"]: r["sum_Sales"] for r in gb.json()["rows"]}
    assert gb_map == {"Technology": 900.0, "Furniture": 500.0, "Office Supplies": 100.0}

    # Pivot: Category (rows) x Region (cols), SUM(Sales)
    piv = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/query",
        json={
            "mode": "pivot",
            "group_by": ["Category"],
            "pivot_column": "Region",
            "metric_column": "Sales",
            "aggregation": "sum",
        },
        headers={"X-Session-Id": sid},
    )
    assert piv.status_code == 200
    piv_rows = {r["Category"]: r for r in piv.json()["rows"]}
    assert piv_rows["Technology"]["East"] == 500.0
    assert piv_rows["Technology"]["West"] == 400.0
    assert piv_rows["Furniture"]["East"] == 200.0
    assert piv_rows["Office Supplies"]["West"] == 0.0

    # Reject SUM on non-numeric string column
    bad = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/query",
        json={
            "mode": "group_by",
            "group_by": ["Region"],
            "metric_column": "Category",
            "aggregation": "sum",
        },
        headers={"X-Session-Id": sid},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_aggregation_type"


def test_correlations_and_csv_export_formula_injection_guard(
    auth_client: tuple[TestClient, str],
) -> None:
    client, sid = auth_client
    csv_text = (
        "label,metric_x,metric_y\n"
        '"=CMD|\'/C calc\'!A0",10,20\n'
        '"@SUM(1,2)",20,40\n'
        "Normal,30,60\n"
    )
    tid = _upload_csv(client, sid, "corr_inject.csv", csv_text)

    corr = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/correlations",
        json={},
        headers={"X-Session-Id": sid},
    )
    assert corr.status_code == 200
    cdata = corr.json()
    assert cdata["numeric_columns"] == ["metric_x", "metric_y"]
    assert pytest.approx(cdata["matrix"]["metric_x"]["metric_y"], rel=1e-4) == 1.0
    assert len(cdata["distributions"]) == 2

    exp = client.post(
        f"/api/v1/sessions/{sid}/tables/{tid}/export/csv",
        json={"query": {"mode": "raw"}, "export_all_filtered": True},
        headers={"X-Session-Id": sid},
    )
    assert exp.status_code == 200
    assert "text/csv" in exp.headers["content-type"]
    csv_body = exp.text
    assert "'=CMD|'/C calc'!A0" in csv_body
    assert "'@SUM(1,2)" in csv_body
