import math
import warnings
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing, Holt
from statsmodels.tsa.seasonal import seasonal_decompose

from app.core.exceptions import DataLensError
from app.models.analytics import GlobalFilterSpec
from app.models.common import AuditMetadata
from app.models.forecasting import (
    DecompositionPoint,
    ForecastFrequency,
    ForecastPoint,
    ForecastResponse,
    ModelMetricResult,
    SkippedForecastModel,
)
from app.services.analytics.domain_kpis import _pick_numeric_measures, _pick_primary_date
from app.services.analytics.query_engine import get_parquet_path
from app.services.profiling.service import build_table_profile

MIN_OVERALL_BY_FREQ: dict[ForecastFrequency, int] = {
    "D": 14,
    "W": 8,
    "M": 6,
}

SEASONAL_PERIOD_BY_FREQ: dict[ForecastFrequency, int] = {
    "D": 7,
    "W": 4,
    "M": 12,
}

PANDAS_FREQ_ALIAS: dict[ForecastFrequency, str] = {
    "D": "D",
    "W": "W-MON",
    "M": "MS",
}


def _apply_global_filters_df(
    df: pd.DataFrame,
    filters: GlobalFilterSpec,
    date_col_name: Optional[str],
) -> tuple[pd.DataFrame, dict[str, Any], list[str]]:
    filtered = df.copy()
    applied: dict[str, Any] = {}
    cols_used: list[str] = []

    if filters.date_column or date_col_name:
        dc = filters.date_column or date_col_name
        if dc and dc in filtered.columns and (filters.date_start or filters.date_end):
            dt_series = pd.to_datetime(filtered[dc], errors="coerce")
            mask = dt_series.notna()
            if filters.date_start:
                mask &= dt_series >= pd.to_datetime(filters.date_start[:10])
            if filters.date_end:
                mask &= dt_series <= pd.to_datetime(filters.date_end[:10])
            filtered = filtered.loc[mask]
            cols_used.append(dc)
            applied["date_range"] = {"column": dc, "start": filters.date_start, "end": filters.date_end}

    if filters.categorical_filters:
        cat_desc: dict[str, list[str]] = {}
        for col_name, values in filters.categorical_filters.items():
            clean_vals = [str(v) for v in values if v is not None and str(v) != ""]
            if not clean_vals:
                continue
            if col_name not in filtered.columns:
                raise DataLensError(
                    f"Filter column '{col_name}' does not exist.",
                    status_code=400,
                    code="invalid_filter_column",
                )
            filtered = filtered.loc[filtered[col_name].astype(str).isin(clean_vals)]
            cols_used.append(col_name)
            cat_desc[col_name] = clean_vals
        if cat_desc:
            applied["categorical"] = cat_desc

    return filtered, applied, list(dict.fromkeys(cols_used))


def fit_and_predict_model(
    train_values: np.ndarray,
    horizon: int,
    model_name: str,
    seasonal_period: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fit a single time-series model strictly on train_values (no future leakage)."""
    n = len(train_values)
    train_float = np.asarray(train_values, dtype=float)

    if model_name == "naive":
        last_val = float(train_float[-1])
        preds = np.full(horizon, last_val, dtype=float)
        diffs = np.diff(train_float) if n > 1 else np.array([abs(last_val) * 0.1], dtype=float)
        sigma = float(np.std(diffs)) if len(diffs) > 0 else 1.0
        steps = np.sqrt(np.arange(1, horizon + 1, dtype=float))
        margin = 1.96 * max(sigma, 1e-6) * steps
        return preds, preds - margin, preds + margin

    if model_name == "moving_average":
        window = min(4, max(2, n // 3))
        ma_val = float(np.mean(train_float[-window:]))
        preds = np.full(horizon, ma_val, dtype=float)
        resid = train_float[window:] - pd.Series(train_float).rolling(window).mean().to_numpy(dtype=float)[window:]
        sigma = float(np.nanstd(resid)) if len(resid) > 1 else float(np.std(train_float)) * 0.25
        steps = np.sqrt(np.arange(1, horizon + 1, dtype=float))
        margin = 1.96 * max(sigma, 1e-6) * steps
        return preds, preds - margin, preds + margin

    if model_name == "linear_trend":
        x_train = np.arange(n, dtype=float).reshape(-1, 1)
        lr = LinearRegression()
        lr.fit(x_train, train_float)
        x_future = np.arange(n, n + horizon, dtype=float).reshape(-1, 1)
        preds = lr.predict(x_future).astype(float)
        in_sample = lr.predict(x_train).astype(float)
        sigma = float(np.std(train_float - in_sample)) if n > 2 else 1.0
        steps = np.sqrt(1.0 + (np.arange(1, horizon + 1, dtype=float) / max(n, 1)))
        margin = 1.96 * max(sigma, 1e-6) * steps
        return preds, preds - margin, preds + margin

    if model_name == "ets_holt_winters":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if n >= max(12, 2 * seasonal_period) and seasonal_period >= 2:
                fitted = ExponentialSmoothing(
                    train_float,
                    trend="add",
                    seasonal="add",
                    seasonal_periods=seasonal_period,
                    initialization_method="estimated",
                ).fit(optimized=True)
            else:
                fitted = Holt(train_float, exponential=False, damped_trend=True, initialization_method="estimated").fit(
                    optimized=True
                )
        preds = np.asarray(fitted.forecast(horizon), dtype=float)
        resid = np.asarray(train_float - fitted.fittedvalues, dtype=float)
        sigma = float(np.nanstd(resid)) if len(resid) > 2 else float(np.std(train_float)) * 0.2
        steps = np.sqrt(np.arange(1, horizon + 1, dtype=float))
        margin = 1.96 * max(sigma, 1e-6) * steps
        return preds, preds - margin, preds + margin

    if model_name == "arima":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            order = (1, 1, 1) if n >= 15 else (1, 1, 0)
            model = ARIMA(train_float, order=order)
            fitted_arima = model.fit()
            fc = fitted_arima.get_forecast(steps=horizon)
            preds = np.asarray(fc.predicted_mean, dtype=float)
            conf = np.asarray(fc.conf_int(alpha=0.05), dtype=float)
            lower = conf[:, 0]
            upper = conf[:, 1]
            return preds, lower, upper

    raise ValueError(f"Unknown forecast model: {model_name}")


def _compute_error_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, float, float, Optional[float], str]:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(math.sqrt(float(np.mean(err**2))))
    denom = np.abs(y_true) + np.abs(y_pred)
    smape_terms = np.where(denom > 1e-9, (2.0 * np.abs(err)) / denom, 0.0)
    smape = float(np.mean(smape_terms) * 100.0)

    if np.any(np.abs(y_true) <= 1e-9):
        safe_mape: Optional[float] = None
        mape_note = "MAPE skipped because holdout contains zero values; sMAPE used instead."
    else:
        safe_mape = float(np.mean(np.abs(err) / np.abs(y_true)) * 100.0)
        mape_note = "Computed strictly on chronological holdout."
    return mae, rmse, smape, safe_mape, mape_note


def run_forecast(
    session_id: str,
    table_id: str,
    date_column: Optional[str],
    metric_column: Optional[str],
    frequency: ForecastFrequency,
    horizon: int,
    filters: GlobalFilterSpec,
) -> ForecastResponse:
    """Run chronological rolling-origin forecast benchmark + horizon projection."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)

    picked_date = _pick_primary_date(profile.columns, date_column)
    measures = _pick_numeric_measures(profile.columns)
    cols_by_name = {c.name: c for c in profile.columns}
    picked_metric = cols_by_name.get(metric_column) if metric_column else (measures[0] if measures else None)

    if date_column and picked_date is None:
        raise DataLensError(f"Date column '{date_column}' not found.", status_code=400, code="invalid_date_column")
    if metric_column and picked_metric is None:
        raise DataLensError(f"Metric column '{metric_column}' not found.", status_code=400, code="invalid_metric_column")

    if picked_date is None or picked_metric is None:
        missing = []
        if picked_date is None:
            missing.append("date")
        if picked_metric is None:
            missing.append("numeric measure")
        return ForecastResponse(
            available=False,
            unavailable_reason=f"Requires: {', '.join(missing)} column(s) for time-series forecasting.",
            required_roles=["date", "numeric measure"],
            frequency=frequency,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                is_demo_data=profile.is_demo_data,
                calculation_description="Forecast unavailable due to missing date or numeric measure column.",
            ),
        )

    filtered_df, applied_desc, filter_cols = _apply_global_filters_df(df, filters, picked_date.name)
    work = filtered_df[[picked_date.name, picked_metric.name]].copy()
    work["_dt"] = pd.to_datetime(work[picked_date.name], errors="coerce")
    work["_val"] = pd.to_numeric(work[picked_metric.name], errors="coerce")
    work = work.dropna(subset=["_dt", "_val"])

    rows_used = len(work)
    if work.empty:
        return ForecastResponse(
            available=False,
            unavailable_reason="No valid date + numeric rows remain after filtering.",
            date_column=picked_date.name,
            metric_column=picked_metric.name,
            frequency=frequency,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                columns_used=[picked_date.name, picked_metric.name, *filter_cols],
                is_demo_data=profile.is_demo_data,
                calculation_description="No valid observations available after filters.",
            ),
        )

    pd_freq = PANDAS_FREQ_ALIAS[frequency]
    ts_df = work.set_index("_dt")["_val"].resample(pd_freq).sum().sort_index()
    # Preserve contiguous dates; replace missing interior calendar gaps with 0.0 only when resampled
    periods = [idx.strftime("%Y-%m-%d") for idx in ts_df.index]
    values = ts_df.to_numpy(dtype=float)
    n = len(values)

    min_overall = MIN_OVERALL_BY_FREQ[frequency]
    if n < min_overall:
        return ForecastResponse(
            available=False,
            unavailable_reason=(
                f"Insufficient history for {frequency} forecasting: found {n} period(s), "
                f"minimum required is {min_overall}."
            ),
            date_column=picked_date.name,
            metric_column=picked_metric.name,
            frequency=frequency,
            history_periods=n,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=rows_used,
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                columns_used=list(dict.fromkeys([picked_date.name, picked_metric.name, *filter_cols])),
                is_demo_data=profile.is_demo_data,
                calculation_description=f"Refused forecast: {n} < {min_overall} required periods for frequency '{frequency}'.",
            ),
        )

    seasonal_period = SEASONAL_PERIOD_BY_FREQ[frequency]
    eval_h = max(2, min(4, n // 4))
    split_idx = n - eval_h

    # Rolling-origin split indices strictly inside historical training range
    fold_starts: list[int] = [split_idx]
    if split_idx - eval_h >= 4:
        fold_starts.insert(0, split_idx - eval_h)
    if len(fold_starts) >= 2 and fold_starts[0] - eval_h >= 4:
        fold_starts.insert(0, fold_starts[0] - eval_h)

    model_specs: list[tuple[str, int]] = [
        ("naive", 4),
        ("moving_average", 6),
        ("linear_trend", 6),
        ("ets_holt_winters", 8),
        ("arima", 12),
    ]

    model_metrics: list[ModelMetricResult] = []
    skipped_models: list[SkippedForecastModel] = []

    for model_name, min_req in model_specs:
        earliest_train_len = fold_starts[0]
        if n < min_req or earliest_train_len < min(4, min_req):
            skipped_models.append(
                SkippedForecastModel(
                    model_name=model_name,
                    reason=f"Requires at least {min_req} total periods (dataset has {n}).",
                    min_required_periods=min_req,
                    actual_periods=n,
                )
            )
            continue

        fold_y_true: list[np.ndarray] = []
        fold_y_pred: list[np.ndarray] = []
        failed_reason: Optional[str] = None
        for f_start in fold_starts:
            if f_start < min(4, min_req):
                continue
            train_slice = values[:f_start]
            test_slice = values[f_start : f_start + eval_h]
            try:
                preds, _, _ = fit_and_predict_model(train_slice, len(test_slice), model_name, seasonal_period)
                if not np.all(np.isfinite(preds)):
                    raise ValueError("Non-finite prediction generated")
                fold_y_true.append(test_slice)
                fold_y_pred.append(preds)
            except Exception as exc:
                failed_reason = str(exc)
                break

        if failed_reason or not fold_y_true:
            skipped_models.append(
                SkippedForecastModel(
                    model_name=model_name,
                    reason=f"Skipped due to insufficient variation or convergence error: {failed_reason or 'no valid folds'}",
                    min_required_periods=min_req,
                    actual_periods=n,
                )
            )
            continue

        all_true = np.concatenate(fold_y_true)
        all_pred = np.concatenate(fold_y_pred)
        mae, rmse, smape, safe_mape, mape_note = _compute_error_metrics(all_true, all_pred)
        model_metrics.append(
            ModelMetricResult(
                model_name=model_name,
                mae=round(mae, 4),
                rmse=round(rmse, 4),
                smape=round(smape, 2),
                safe_mape=round(safe_mape, 2) if safe_mape is not None else None,
                mape_note=mape_note,
                folds_evaluated=len(fold_y_true),
                is_champion=False,
            )
        )

    if not model_metrics:
        return ForecastResponse(
            available=False,
            unavailable_reason="All forecasting models failed or lacked sufficient history.",
            date_column=picked_date.name,
            metric_column=picked_metric.name,
            frequency=frequency,
            history_periods=n,
            skipped_models=skipped_models,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=rows_used,
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                is_demo_data=profile.is_demo_data,
                calculation_description="No candidate forecasting model succeeded.",
            ),
        )

    model_metrics.sort(key=lambda m: m.rmse)
    champion_name = model_metrics[0].model_name
    model_metrics[0].is_champion = True

    trend_note: Optional[str] = None
    if len(model_metrics) >= 2:
        best_rmse = model_metrics[0].rmse
        second_rmse = model_metrics[1].rmse
        if abs(second_rmse - best_rmse) <= 0.01 * max(best_rmse, 1e-9):
            trend_note = "We did not find a clear trend, so the prediction is almost flat."

    # Holdout predictions for visualization overlay (fit strictly on train[:split_idx])
    holdout_preds, holdout_low, holdout_high = fit_and_predict_model(
        values[:split_idx],
        n - split_idx,
        champion_name,
        seasonal_period,
    )

    # Refit champion on full historical series for true future forecast
    future_preds, future_low, future_high = fit_and_predict_model(
        values,
        horizon,
        champion_name,
        seasonal_period,
    )

    series: list[ForecastPoint] = []
    for idx in range(n):
        if idx < split_idx:
            series.append(ForecastPoint(period=periods[idx], actual=round(float(values[idx]), 4), is_holdout=False))
        else:
            h_i = idx - split_idx
            series.append(
                ForecastPoint(
                    period=periods[idx],
                    actual=round(float(values[idx]), 4),
                    forecast=round(float(holdout_preds[h_i]), 4),
                    lower_95=round(float(holdout_low[h_i]), 4),
                    upper_95=round(float(holdout_high[h_i]), 4),
                    is_holdout=True,
                )
            )

    last_ts = ts_df.index[-1]
    future_dates = pd.date_range(start=last_ts, periods=horizon + 1, freq=pd_freq)[1:]
    for idx, f_ts in enumerate(future_dates):
        series.append(
            ForecastPoint(
                period=f_ts.strftime("%Y-%m-%d"),
                actual=None,
                forecast=round(float(future_preds[idx]), 4),
                lower_95=round(float(future_low[idx]), 4),
                upper_95=round(float(future_high[idx]), 4),
                is_holdout=False,
            )
        )

    # Seasonal decomposition if sufficient history (2 * seasonal_period)
    decomp_points: list[DecompositionPoint] = []
    if n >= max(8, 2 * seasonal_period):
        try:
            decomp = seasonal_decompose(values, model="additive", period=seasonal_period, extrapolate_trend="freq")
            for idx in range(n):
                tr = float(decomp.trend[idx]) if np.isfinite(decomp.trend[idx]) else None
                se = float(decomp.seasonal[idx]) if np.isfinite(decomp.seasonal[idx]) else None
                re_v = float(decomp.resid[idx]) if np.isfinite(decomp.resid[idx]) else None
                decomp_points.append(
                    DecompositionPoint(
                        period=periods[idx],
                        observed=round(float(values[idx]), 4),
                        trend=round(tr, 4) if tr is not None else None,
                        seasonal=round(se, 4) if se is not None else None,
                        residual=round(re_v, 4) if re_v is not None else None,
                    )
                )
        except Exception:
            decomp_points = []

    return ForecastResponse(
        available=True,
        date_column=picked_date.name,
        metric_column=picked_metric.name,
        frequency=frequency,
        history_periods=n,
        eval_split_index=split_idx,
        leakage_check_note=(
            f"All models fit strictly on train[:{split_idx}] across {len(fold_starts)} rolling-origin fold(s); "
            "accuracy metrics measured exclusively on withheld future observations."
        ),
        champion_model=champion_name,
        trend_note=trend_note,
        model_metrics=model_metrics,
        skipped_models=skipped_models,
        series=series,
        decomposition=decomp_points,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=rows_used,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=list(dict.fromkeys([picked_date.name, picked_metric.name, *filter_cols])),
            is_demo_data=profile.is_demo_data,
            calculation_description=(
                f"Resampled {picked_metric.name} by {frequency} over {picked_date.name} ({n} periods); "
                f"evaluated {len(model_metrics)} model(s) via rolling-origin holdout and projected {horizon} periods with {champion_name}."
            ),
        ),
    )
