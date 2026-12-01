from typing import Optional

import pandas as pd

from app.core.exceptions import DataLensError
from app.models.analytics import GlobalFilterSpec
from app.models.common import AuditMetadata
from app.models.entity import (
    CohortCell,
    EntityOverviewResponse,
    EntitySampleRow,
    RfmSegmentSummary,
)
from app.services.analytics.domain_kpis import _pick_numeric_measures, _pick_primary_date
from app.services.analytics.query_engine import get_parquet_path
from app.services.forecasting.forecaster import _apply_global_filters_df
from app.services.profiling.service import build_table_profile


def _assign_rfm_segment(r_score: int, f_score: int, m_score: int) -> str:
    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        return "Champions"
    if r_score >= 3 and f_score >= 3:
        return "Loyal"
    if r_score >= 4 and f_score <= 2:
        return "Promising"
    if r_score <= 2 and f_score >= 3:
        return "At Risk"
    return "Hibernating"


def _score_quintiles(series: pd.Series, higher_is_better: bool) -> pd.Series:
    ranks = series.rank(method="average", pct=True)
    if not higher_is_better:
        ranks = 1.0 - ranks
    scores = (ranks * 4.999).astype(int) + 1
    return scores.clip(lower=1, upper=5)


def compute_entity_overview(
    session_id: str,
    table_id: str,
    entity_column: Optional[str],
    date_column: Optional[str],
    metric_column: Optional[str],
    filters: GlobalFilterSpec,
) -> EntityOverviewResponse:
    """Compute new vs repeat rate, monthly cohort retention, and dataset-max-date RFM segmentation."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)

    cols_by_name = {c.name: c for c in profile.columns}
    entity_col = (
        cols_by_name.get(entity_column)
        if entity_column
        else next((c for c in profile.columns if c.semantic_role == "entity_id"), None)
    )
    if entity_column and entity_col is None:
        raise DataLensError(f"Entity column '{entity_column}' not found.", status_code=400, code="invalid_entity_column")

    if entity_col is None:
        return EntityOverviewResponse(
            available=False,
            unavailable_reason="Requires: entity_id column (e.g., customer_id, user_id, employee_id).",
            required_roles=["entity_id"],
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                is_demo_data=profile.is_demo_data,
                calculation_description="Entity intelligence unavailable: no entity_id role detected.",
            ),
        )

    picked_date = _pick_primary_date(profile.columns, date_column)
    measures = _pick_numeric_measures(profile.columns)
    picked_metric = cols_by_name.get(metric_column) if metric_column else (measures[0] if measures else None)

    filtered_df, applied_desc, filter_cols = _apply_global_filters_df(
        df, filters, picked_date.name if picked_date else None
    )
    valid_df = filtered_df.dropna(subset=[entity_col.name]).copy()
    rows_used = len(valid_df)

    if valid_df.empty:
        return EntityOverviewResponse(
            available=False,
            unavailable_reason="No non-null entity rows remain after filtering.",
            entity_column=entity_col.name,
            meta=AuditMetadata(
                session_id=session_id,
                table_id=table_id,
                rows_used=0,
                total_rows=profile.row_count,
                filters_applied=applied_desc,
                is_demo_data=profile.is_demo_data,
                calculation_description="Zero entity rows matched active filters.",
            ),
        )

    valid_df["_entity"] = valid_df[entity_col.name].astype(str)
    counts = valid_df.groupby("_entity").size()
    total_entities = int(len(counts))
    repeat_entities = int((counts >= 2).sum())
    one_time_entities = int((counts == 1).sum())
    repeat_rate = round(repeat_entities / total_entities, 4) if total_entities > 0 else 0.0

    cols_used = [entity_col.name, *filter_cols]
    cohort_available = False
    cohort_reason: Optional[str] = "Requires: date column for monthly cohort retention."
    cohort_cells: list[CohortCell] = []

    rfm_available = False
    rfm_reason: Optional[str] = "Requires: date and numeric measure columns for RFM segmentation."
    rfm_segments: list[RfmSegmentSummary] = []
    top_entities: list[EntitySampleRow] = []
    ref_max_date_str: Optional[str] = None

    if picked_date is not None:
        cols_used.append(picked_date.name)
        valid_df["_dt"] = pd.to_datetime(valid_df[picked_date.name], errors="coerce")
        dt_df = valid_df.dropna(subset=["_dt"]).copy()
        if not dt_df.empty:
            ref_max = dt_df["_dt"].max()
            ref_max_date_str = ref_max.strftime("%Y-%m-%d")

            # Cohort retention matrix (monthly periods)
            dt_df["_period"] = dt_df["_dt"].dt.to_period("M")
            first_period = dt_df.groupby("_entity")["_period"].transform("min")
            dt_df["_cohort"] = first_period
            dt_df["_offset"] = (dt_df["_period"] - dt_df["_cohort"]).apply(lambda p: int(p.n))
            cohort_sizes = dt_df.groupby("_cohort")["_entity"].nunique()
            cohort_agg = dt_df.groupby(["_cohort", "_offset"])["_entity"].nunique().reset_index(name="active")
            cohort_agg = cohort_agg.sort_values(["_cohort", "_offset"])

            for _, row in cohort_agg.iterrows():
                offset_val = int(row["_offset"])
                if offset_val > 5:
                    continue
                coh_key = row["_cohort"]
                coh_size = int(cohort_sizes.loc[coh_key])
                active_val = int(row["active"])
                cohort_cells.append(
                    CohortCell(
                        cohort=str(coh_key),
                        period_offset=offset_val,
                        active_entities=active_val,
                        cohort_size=coh_size,
                        retention_rate=round(active_val / coh_size, 4) if coh_size > 0 else 0.0,
                    )
                )
            cohort_available = len(cohort_cells) > 0
            cohort_reason = None if cohort_available else "Not enough multi-period dates for cohorts."

            # RFM anchored strictly on dataset's own max date (ref_max)
            if picked_metric is not None:
                cols_used.append(picked_metric.name)
                dt_df["_val"] = pd.to_numeric(dt_df[picked_metric.name], errors="coerce").fillna(0.0)
                rfm_df = (
                    dt_df.groupby("_entity")
                    .agg(
                        last_dt=("_dt", "max"),
                        frequency=("_entity", "size"),
                        monetary=("_val", "sum"),
                    )
                    .reset_index()
                )
                rfm_df["recency_days"] = (ref_max - rfm_df["last_dt"]).dt.days.astype(float)
                rfm_df["r_score"] = _score_quintiles(rfm_df["recency_days"], higher_is_better=False)
                rfm_df["f_score"] = _score_quintiles(rfm_df["frequency"].astype(float), higher_is_better=True)
                rfm_df["m_score"] = _score_quintiles(rfm_df["monetary"].astype(float), higher_is_better=True)
                rfm_df["segment"] = [
                    _assign_rfm_segment(int(r), int(f), int(m))
                    for r, f, m in zip(rfm_df["r_score"], rfm_df["f_score"], rfm_df["m_score"], strict=False)
                ]

                seg_summary = (
                    rfm_df.groupby("segment")
                    .agg(
                        entity_count=("_entity", "size"),
                        avg_recency_days=("recency_days", "mean"),
                        avg_frequency=("frequency", "mean"),
                        avg_monetary=("monetary", "mean"),
                    )
                    .reset_index()
                    .sort_values("entity_count", ascending=False)
                )
                for _, srow in seg_summary.iterrows():
                    ec = int(srow["entity_count"])
                    rfm_segments.append(
                        RfmSegmentSummary(
                            segment=str(srow["segment"]),
                            entity_count=ec,
                            share_pct=round((ec / len(rfm_df)) * 100.0, 2) if len(rfm_df) > 0 else 0.0,
                            avg_recency_days=round(float(srow["avg_recency_days"]), 1),
                            avg_frequency=round(float(srow["avg_frequency"]), 2),
                            avg_monetary=round(float(srow["avg_monetary"]), 2),
                        )
                    )

                for _, erow in rfm_df.sort_values("monetary", ascending=False).head(15).iterrows():
                    top_entities.append(
                        EntitySampleRow(
                            entity_id=str(erow["_entity"]),
                            recency_days=round(float(erow["recency_days"]), 1),
                            frequency=int(erow["frequency"]),
                            monetary=round(float(erow["monetary"]), 2),
                            rfm_segment=str(erow["segment"]),
                        )
                    )
                rfm_available = True
                rfm_reason = None

    if not top_entities:
        for ent_id, freq in counts.sort_values(ascending=False).head(15).items():
            top_entities.append(
                EntitySampleRow(entity_id=str(ent_id), frequency=int(freq))
            )

    return EntityOverviewResponse(
        available=True,
        entity_column=entity_col.name,
        date_column=picked_date.name if picked_date else None,
        metric_column=picked_metric.name if picked_metric else None,
        reference_max_date=ref_max_date_str,
        total_entities=total_entities,
        repeat_entities=repeat_entities,
        one_time_entities=one_time_entities,
        repeat_rate=repeat_rate,
        cohort_available=cohort_available,
        cohort_unavailable_reason=cohort_reason,
        cohort_cells=cohort_cells,
        rfm_available=rfm_available,
        rfm_unavailable_reason=rfm_reason,
        rfm_segments=rfm_segments,
        top_entities=top_entities,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=rows_used,
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=list(dict.fromkeys(cols_used)),
            is_demo_data=profile.is_demo_data,
            calculation_description=(
                f"Computed entity repeat rate, cohort retention, and dataset-max-date ({ref_max_date_str or 'N/A'}) "
                f"RFM segments grouped by {entity_col.name}."
            ),
        ),
    )
