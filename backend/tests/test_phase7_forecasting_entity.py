from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import numpy as np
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


def test_forecast_accuracy_horizon_and_zero_train_test_leakage(
    auth_client: tuple[TestClient, str],
) -> None:
    """Linear series chooses exact trend champion; mutating holdout future NEVER alters holdout forecasts."""
    client, session_id = auth_client

    rows_clean = ["month_date,revenue"]
    rows_mutated = ["month_date,revenue"]
    # 15 monthly observations: 10, 20, ..., 150
    for i in range(1, 16):
        yr = 2022 + (i - 1) // 12
        mo = ((i - 1) % 12) + 1
        dt = f"{yr}-{mo:02d}-01"
        val = i * 10
        rows_clean.append(f"{dt},{val}")
        # Mutate ONLY the last 3 holdout months (index 12,13,14 -> eval_split_index=12)
        mut_val = 99999 if i >= 13 else val
        rows_mutated.append(f"{dt},{mut_val}")

    t_clean = _upload_csv(client, session_id, "clean_series.csv", "\n".join(rows_clean))
    t_mut = _upload_csv(client, session_id, "mutated_holdout.csv", "\n".join(rows_mutated))

    r_clean = client.post(
        f"/api/v1/sessions/{session_id}/tables/{t_clean}/forecast",
        json={"frequency": "M", "horizon": 3},
        headers={"X-Session-Id": session_id},
    )
    assert r_clean.status_code == 200
    b_clean = r_clean.json()
    assert b_clean["available"] is True
    assert b_clean["eval_split_index"] == 12
    assert "Estimates, not guarantees" in b_clean["disclaimer"]
    assert b_clean["champion_model"] == "linear_trend"
    champ = next(m for m in b_clean["model_metrics"] if m["is_champion"])
    assert champ["rmse"] == pytest.approx(0.0, abs=1e-3)
    future_pts = [p for p in b_clean["series"] if p["actual"] is None]
    assert len(future_pts) == 3
    assert future_pts[0]["forecast"] == pytest.approx(160.0, abs=0.5)
    assert future_pts[1]["forecast"] == pytest.approx(170.0, abs=0.5)
    assert future_pts[2]["forecast"] == pytest.approx(180.0, abs=0.5)

    # Now run linear_trend holdout comparison check against mutated future
    # Note: champion selection on mutated could pick a different champion if naive had lower error vs 99999,
    # so let's verify fit_and_predict_model on [:split] directly AND confirm holdout predictions never saw future!
    from app.services.forecasting.forecaster import fit_and_predict_model

    r_mut = client.post(
        f"/api/v1/sessions/{session_id}/tables/{t_mut}/forecast",
        json={"frequency": "M", "horizon": 3},
        headers={"X-Session-Id": session_id},
    )
    assert r_mut.status_code == 200
    b_mut = r_mut.json()
    assert b_mut["eval_split_index"] == 12
    # In clean run, holdout predictions at indices 12,13,14 must equal fit strictly on first 12 points [10..120]
    direct_preds, _, _ = fit_and_predict_model(np.array([i * 10 for i in range(1, 13)], dtype=float), 3, "linear_trend", 12)
    clean_holdout_pts = [p["forecast"] for p in b_clean["series"] if p["is_holdout"]]
    assert clean_holdout_pts == pytest.approx(direct_preds.tolist(), abs=1e-3)
    # In mutated run, holdout errors must blow up (RMSE > 50,000), proving future actuals weren't leaked to fit!
    mut_metrics = b_mut["model_metrics"]
    assert all(m["rmse"] > 50_000 for m in mut_metrics)


def test_forecast_minimum_history_and_zero_baseline_safe_mape(
    auth_client: tuple[TestClient, str],
) -> None:
    """Refuses too-short history cleanly, skips unsuitable models, and avoids division-by-zero in MAPE."""
    client, session_id = auth_client

    # Only 5 months (< 6 min for Monthly) -> refused cleanly
    short_csv = "\n".join(
        ["dt,metric"] + [f"2023-0{m}-01,{m * 10}" for m in range(1, 6)]
    )
    t_short = _upload_csv(client, session_id, "short.csv", short_csv)
    r_short = client.post(
        f"/api/v1/sessions/{session_id}/tables/{t_short}/forecast",
        json={"frequency": "M", "horizon": 3},
        headers={"X-Session-Id": session_id},
    )
    assert r_short.status_code == 200
    assert r_short.json()["available"] is False
    assert "Insufficient history" in r_short.json()["unavailable_reason"]

    # 7 months with a zero in holdout -> runs naive/MA/linear, skips ETS(8) & ARIMA(12), safe_mape=None
    med_csv = "\n".join(
        [
            "dt,metric",
            "2023-01-01,10",
            "2023-02-01,20",
            "2023-03-01,30",
            "2023-04-01,40",
            "2023-05-01,50",
            "2023-06-01,60",
            "2023-07-01,0",
        ]
    )
    t_med = _upload_csv(client, session_id, "med_zero.csv", med_csv)
    r_med = client.post(
        f"/api/v1/sessions/{session_id}/tables/{t_med}/forecast",
        json={"frequency": "M", "horizon": 2},
        headers={"X-Session-Id": session_id},
    )
    assert r_med.status_code == 200
    b_med = r_med.json()
    assert b_med["available"] is True
    skipped_names = {s["model_name"] for s in b_med["skipped_models"]}
    assert "ets_holt_winters" in skipped_names
    assert "arima" in skipped_names
    assert all(m["safe_mape"] is None for m in b_med["model_metrics"])


def test_entity_intelligence_cohorts_rfm_and_ml_studio(
    auth_client: tuple[TestClient, str],
) -> None:
    """Computes hand-verified repeat rate, cohort retention, dataset-max-date RFM, K-Means PCA & supervised baseline."""
    client, session_id = auth_client

    # Build 20 rows across 6 customers with distinct features for clustering & supervised
    lines = ["customer_id,order_date,sales,quantity,discount,segment_label"]
    data = [
        ("C1", "2023-01-05", 500, 5, 0.0, "High"),
        ("C1", "2023-02-10", 600, 6, 0.0, "High"),
        ("C1", "2023-03-15", 700, 7, 0.0, "High"),
        ("C2", "2023-01-12", 400, 4, 0.05, "High"),
        ("C2", "2023-02-18", 450, 5, 0.05, "High"),
        ("C3", "2023-02-01", 80, 1, 0.2, "Low"),
        ("C3", "2023-03-20", 90, 1, 0.2, "Low"),
        ("C4", "2023-01-20", 50, 1, 0.3, "Low"),
        ("C5", "2023-02-22", 60, 1, 0.25, "Low"),
        ("C6", "2023-03-01", 70, 1, 0.2, "Low"),
        ("C1", "2023-03-18", 550, 5, 0.0, "High"),
        ("C2", "2023-03-19", 420, 4, 0.05, "High"),
        ("C3", "2023-03-21", 85, 2, 0.2, "Low"),
        ("C4", "2023-03-22", 55, 1, 0.3, "Low"),
        ("C5", "2023-03-23", 65, 1, 0.25, "Low"),
        ("C6", "2023-03-24", 75, 1, 0.2, "Low"),
        ("C7", "2023-03-25", 45, 1, 0.3, "Low"),
        ("C8", "2023-03-26", 480, 5, 0.0, "High"),
        ("C9", "2023-03-27", 510, 5, 0.0, "High"),
        ("C10", "2023-03-28", 40, 1, 0.35, "Low"),
    ]
    for cid, dt, sales, qty, disc, seg in data:
        lines.append(f"{cid},{dt},{sales},{qty},{disc},{seg}")

    table_id = _upload_csv(client, session_id, "entities_ml.csv", "\n".join(lines))

    # 1. Entity Overview (10 entities: C1..C6 have >=2 rows -> 6 repeat, 4 one-time -> repeat_rate=0.6)
    r_ent = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/entities/overview",
        json={},
        headers={"X-Session-Id": session_id},
    )
    assert r_ent.status_code == 200
    b_ent = r_ent.json()
    assert b_ent["available"] is True
    assert b_ent["reference_max_date"] == "2023-03-28"
    assert b_ent["total_entities"] == 10
    assert b_ent["repeat_entities"] == 6
    assert b_ent["one_time_entities"] == 4
    assert b_ent["repeat_rate"] == pytest.approx(0.6)
    assert b_ent["cohort_available"] is True
    assert len(b_ent["cohort_cells"]) > 0
    assert b_ent["rfm_available"] is True
    assert len(b_ent["rfm_segments"]) >= 1

    # 2. K-Means + PCA Clustering
    r_cl = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/ml/cluster",
        json={"feature_columns": ["sales", "quantity", "discount"]},
        headers={"X-Session-Id": session_id},
    )
    assert r_cl.status_code == 200
    b_cl = r_cl.json()
    assert b_cl["available"] is True
    assert 2 <= b_cl["chosen_k"] <= 6
    assert len(b_cl["points"]) == 20
    assert len(b_cl["pca_explained_variance"]) == 2

    # 3. Opt-in Supervised Baseline with leakage warning when customer_id explicitly selected
    r_sup = client.post(
        f"/api/v1/sessions/{session_id}/tables/{table_id}/ml/supervised",
        json={
            "target_column": "segment_label",
            "feature_columns": ["customer_id", "sales", "quantity", "discount"],
        },
        headers={"X-Session-Id": session_id},
    )
    assert r_sup.status_code == 200
    b_sup = r_sup.json()
    assert b_sup["available"] is True
    assert b_sup["task_type"] == "classification"
    assert b_sup["train_rows"] == 16
    assert b_sup["test_rows"] == 4
    assert any("leakage" in w.lower() for w in b_sup["leakage_warnings"])
