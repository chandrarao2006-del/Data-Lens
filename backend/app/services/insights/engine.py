import numpy as np
import pandas as pd

from app.models.common import AuditMetadata
from app.models.insights import (
    InsightCard,
    InsightsRequest,
    InsightsResponse,
    PeriodCompareRequest,
    SkippedInsightRule,
)
from app.services.analytics.comparisons import compute_period_comparison_and_pareto
from app.services.analytics.domain_kpis import (
    _pick_numeric_measures,
    _pick_primary_date,
    _pick_primary_dimension,
)
from app.services.analytics.explorer_engine import compute_correlations_and_distributions
from app.services.analytics.query_engine import get_parquet_path
from app.services.profiling.service import build_table_profile


def generate_smart_insights(
    session_id: str,
    table_id: str,
    req: InsightsRequest,
) -> InsightsResponse:
    """Run role-gated statistical and domain insight rules without claiming unproven causation."""
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)

    # Apply global filters cleanly in Pandas for statistical checks
    applied_desc: dict = {}
    date_col = _pick_primary_date(profile.columns, req.filters.date_column)
    if date_col is not None and (req.filters.date_start or req.filters.date_end):
        dt = pd.to_datetime(df[date_col.name], errors="coerce")
        if req.filters.date_start:
            df = df[dt >= pd.to_datetime(req.filters.date_start)]
        if req.filters.date_end:
            df = df[dt <= pd.to_datetime(req.filters.date_end)]
        applied_desc["date_range"] = {
            "column": date_col.name,
            "start": req.filters.date_start,
            "end": req.filters.date_end,
        }
    if req.filters.categorical_filters:
        for col_n, vals in req.filters.categorical_filters.items():
            if vals and col_n in df.columns:
                df = df[df[col_n].astype(str).isin(vals)]
        applied_desc["categorical"] = req.filters.categorical_filters

    insights: list[InsightCard] = []
    skipped: list[SkippedInsightRule] = []
    measures = _pick_numeric_measures(profile.columns)
    primary_dim = _pick_primary_dimension(profile.columns)

    # 1. Generic Quality Rule: Missingness & Duplicates
    high_missing = [c for c in profile.columns if c.missing_pct >= 15.0]
    if high_missing:
        worst = max(high_missing, key=lambda c: c.missing_pct)
        insights.append(
            InsightCard(
                insight_id="quality_missingness",
                category="quality",
                title=f"High missingness detected in '{worst.name}' ({worst.missing_pct:.1f}%)",
                supporting_numbers={
                    "column": worst.name,
                    "missing_pct": worst.missing_pct,
                    "missing_count": worst.missing_count,
                },
                explanation=f"{worst.missing_count:,} of {profile.row_count:,} rows in '{worst.name}' are null.",
                business_implication="Missing values can bias group averages or shrink valid modeling samples.",
                suggested_action=f"Review '{worst.name}' in Data Explorer → Data Cleaning & Undo to impute or filter nulls explicitly.",
                evidence_note=f"Measured across full table ({profile.row_count:,} rows).",
                confidence="high",
                required_roles=["Any table"],
            )
        )

    # 2. Generic Distribution Rule: Outliers & Skewness
    outlier_cols = [c for c in measures if c.iqr_outlier_count > 0]
    if outlier_cols:
        top_out = max(outlier_cols, key=lambda c: c.iqr_outlier_count)
        unit = "value" if top_out.iqr_outlier_count == 1 else "values"
        insights.append(
            InsightCard(
                insight_id="distribution_outliers",
                category="distribution",
                title=f"{top_out.iqr_outlier_count} unusual {unit} found in {top_out.name}",
                supporting_numbers={
                    "column": top_out.name,
                    "iqr_outliers": top_out.iqr_outlier_count,
                    "median": top_out.median,
                    "mean": top_out.mean,
                    "max": top_out.max_value,
                },
                explanation=(
                    f"{top_out.iqr_outlier_count} unusual {unit} found in {top_out.name} "
                    f"(middle value {top_out.median}, average {top_out.mean}, highest {top_out.max_value})."
                ),
                business_implication="A few very large or small numbers can pull the average away from typical rows.",
                suggested_action="Check the middle value alongside the average, or review those rows under Clean & Undo.",
                evidence_note="Spread check preserved all values without removing any rows.",
                confidence="high",
                required_roles=["numeric measure"],
            )
        )

    # 3. Generic Correlation Rule (>= 2 numeric columns)
    if len(measures) >= 2 and len(df) >= 3:
        corr_resp = compute_correlations_and_distributions(
            session_id, table_id, req.filters.model_dump()
        )
        best_pair: tuple[str, str, float] | None = None
        cols = corr_resp.numeric_columns
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                r_val = corr_resp.matrix.get(cols[i], {}).get(cols[j])
                if r_val is not None and abs(r_val) >= 0.7:
                    if best_pair is None or abs(r_val) > abs(best_pair[2]):
                        best_pair = (cols[i], cols[j], r_val)
        if best_pair:
            c1, c2, r_val = best_pair
            direction = "positive" if r_val > 0 else "negative"
            insights.append(
                InsightCard(
                    insight_id="correlation_association",
                    category="correlation",
                    title=f"'{c1}' is strongly associated with '{c2}' (r = {r_val:.2f})",
                    supporting_numbers={"column_a": c1, "column_b": c2, "pearson_r": r_val},
                    explanation=f"A strong {direction} linear association (r = {r_val:.2f}) exists between '{c1}' and '{c2}'.",
                    business_implication="Changes in one metric tend to co-occur with proportional shifts in the other.",
                    suggested_action="Inspect scatter plot in Custom Chart Builder and check for shared drivers or collinearity.",
                    evidence_note=f"Pearson correlation across {len(df):,} rows; correlation indicates association, not proven causation.",
                    confidence="medium",
                    required_roles=["2+ numeric measures"],
                )
            )
    else:
        skipped.append(
            SkippedInsightRule(
                rule_id="correlation_association",
                label="Strong Metric Association Check",
                required_roles=["2+ numeric measures"],
                reason="Requires at least 2 numeric measure columns and 3 rows.",
            )
        )

    # 4. Concentration / Pareto & Period Comparison (Tier 2 + Dimension)
    cmp_res = compute_period_comparison_and_pareto(
        session_id,
        table_id,
        PeriodCompareRequest(filters=req.filters),
    )

    if cmp_res.pareto_items and cmp_res.pareto_dimension:
        total_cats = len(cmp_res.pareto_items)
        if total_cats >= 3 and cmp_res.pareto_top_count <= max(1, int(total_cats * 0.4)):
            top_lbls = [it.label for it in cmp_res.pareto_items[: cmp_res.pareto_top_count]]
            insights.append(
                InsightCard(
                    insight_id="concentration_pareto",
                    category="concentration",
                    title=(
                        f"{cmp_res.pareto_top_count} of {total_cats} '{cmp_res.pareto_dimension}' "
                        f"segments account for {cmp_res.pareto_top_share_pct:.1f}% of total"
                    ),
                    supporting_numbers={
                        "dimension": cmp_res.pareto_dimension,
                        "top_segments": top_lbls,
                        "top_share_pct": cmp_res.pareto_top_share_pct,
                    },
                    explanation=(
                        f"Concentration is skewed toward {', '.join(top_lbls[:3])} "
                        f"({cmp_res.pareto_top_share_pct:.1f}% combined share)."
                    ),
                    business_implication="High concentration creates dependency risk if top segments shift.",
                    suggested_action=f"Prioritize monitoring and retention efforts on top '{cmp_res.pareto_dimension}' segments.",
                    evidence_note=f"Pareto cumulative share over {cmp_res.meta.rows_used:,} matched rows.",
                    confidence="high",
                    required_roles=["category/dimension"],
                )
            )

    if cmp_res.available and cmp_res.absolute_diff is not None:
        direction = "grew" if cmp_res.absolute_diff >= 0 else "declined"
        pct_text = f" ({cmp_res.pct_change:+.1f}%)" if cmp_res.pct_change is not None else ""
        top_driver_txt = (
            f" Top contributing shift: {cmp_res.drivers[0].statement}"
            if cmp_res.drivers
            else ""
        )
        insights.append(
            InsightCard(
                insight_id="period_trend_shift",
                category="trend",
                title=(
                    f"{cmp_res.metric_column} {direction} by {abs(cmp_res.absolute_diff):,.2f}{pct_text} "
                    f"in latest period ({cmp_res.current_period})"
                ),
                supporting_numbers={
                    "previous_period": cmp_res.previous_period,
                    "previous_value": cmp_res.previous_value,
                    "current_period": cmp_res.current_period,
                    "current_value": cmp_res.current_value,
                    "absolute_diff": cmp_res.absolute_diff,
                    "pct_change": cmp_res.pct_change,
                },
                explanation=f"{cmp_res.pct_change_note}{top_driver_txt}",
                business_implication="Signals momentum change in the latest dataset period.",
                suggested_action="Review driver breakdown in Period Comparisons to isolate associated segments.",
                evidence_note=f"Uses dataset max period '{cmp_res.current_period}' vs '{cmp_res.previous_period}'.",
                confidence="high",
                required_roles=["date", "numeric measure"],
            )
        )
    else:
        skipped.append(
            SkippedInsightRule(
                rule_id="period_trend_shift",
                label="Period-over-Period Trend & Driver Insight",
                required_roles=["date", "numeric measure", ">= 2 periods"],
                reason=cmp_res.unavailable_reason or "Requires date + numeric measure across >= 2 periods.",
            )
        )

    # 5. Tier 2 Time-Series Anomaly Detection (Robust MAD z-score)
    if date_col is not None and measures and len(df) >= 6:
        m_col = measures[0]
        ts = df[[date_col.name, m_col.name]].dropna()
        ts_grouped = (
            ts.assign(_p=pd.to_datetime(ts[date_col.name], errors="coerce").dt.to_period("M").astype(str))
            .groupby("_p", as_index=False)[m_col.name]
            .sum()
        )
        if len(ts_grouped) >= 4:
            vals_arr = ts_grouped[m_col.name].to_numpy(dtype=float)
            med = float(np.median(vals_arr))
            mad = float(np.median(np.abs(vals_arr - med)))
            if mad > 0:
                robust_z = 0.6745 * (vals_arr - med) / mad
                max_idx = int(np.argmax(np.abs(robust_z)))
                if abs(float(robust_z[max_idx])) >= 2.5:
                    anom_period = str(ts_grouped.iloc[max_idx]["_p"])
                    anom_val = float(vals_arr[max_idx])
                    z_val = float(robust_z[max_idx])
                    insights.append(
                        InsightCard(
                            insight_id="ts_anomaly",
                            category="anomaly",
                            title=f"Anomalous spike/drop in '{m_col.name}' during {anom_period}",
                            supporting_numbers={
                                "period": anom_period,
                                "value": round(anom_val, 2),
                                "median": round(med, 2),
                                "robust_z": round(z_val, 2),
                            },
                            explanation=f"'{m_col.name}' reached {anom_val:,.2f} vs period median {med:,.2f} (robust z = {z_val:.2f}).",
                            business_implication="One-off events or data anomalies may skew averages and forecasts.",
                            suggested_action=f"Inspect records in {anom_period} before extrapolating trends.",
                            evidence_note="Detected via median absolute deviation (MAD) z-score >= 2.5.",
                            confidence="medium",
                            required_roles=["date", "numeric measure"],
                        )
                    )

    # 6. Domain Role Rule: Target Rate Disparity (e.g., HR attrition / churn across primary dimension)
    target_col = next((c for c in profile.columns if c.semantic_role == "target" and not c.is_empty), None)
    if target_col is not None and primary_dim is not None and target_col.name != primary_dim.name and len(df) >= 3:
        work = df[[primary_dim.name, target_col.name]].dropna()
        if len(work) >= 3:
            work["_pos"] = (
                work[target_col.name]
                .astype(str)
                .str.strip()
                .str.lower()
                .isin({"yes", "true", "1", "y", "churned"})
                .astype(float)
            )
            rates = work.groupby(primary_dim.name)["_pos"].agg(["mean", "count"]).reset_index()
            rates = rates[rates["count"] >= 1].sort_values("mean", ascending=False)
            if len(rates) >= 2:
                hi = rates.iloc[0]
                lo = rates.iloc[-1]
                insights.append(
                    InsightCard(
                        insight_id="domain_target_disparity",
                        category="domain",
                        title=(
                            f"'{hi[primary_dim.name]}' shows the highest {target_col.name} rate "
                            f"({hi['mean'] * 100:.1f}%)"
                        ),
                        supporting_numbers={
                            "dimension": primary_dim.name,
                            "highest_segment": str(hi[primary_dim.name]),
                            "highest_rate_pct": round(float(hi["mean"]) * 100.0, 2),
                            "lowest_segment": str(lo[primary_dim.name]),
                            "lowest_rate_pct": round(float(lo["mean"]) * 100.0, 2),
                        },
                        explanation=(
                            f"{primary_dim.name} = '{hi[primary_dim.name]}' is associated with a {hi['mean'] * 100:.1f}% "
                            f"{target_col.name} rate vs {lo['mean'] * 100:.1f}% in '{lo[primary_dim.name]}'."
                        ),
                        business_implication=f"Target outcomes vary meaningfully across '{primary_dim.name}' segments.",
                        suggested_action=f"Investigate operational differences between '{hi[primary_dim.name]}' and '{lo[primary_dim.name]}'.",
                        evidence_note="Segment comparison reports association only, not causal proof.",
                        confidence="medium",
                        required_roles=["target", "category/dimension"],
                    )
                )
    else:
        skipped.append(
            SkippedInsightRule(
                rule_id="domain_target_disparity",
                label="Target Outcome Segment Disparity",
                required_roles=["target", "category/dimension"],
                reason="Requires an outcome target column (e.g., attrition/churn) and a categorical dimension.",
            )
        )

    return InsightsResponse(
        insights=insights,
        skipped_rules=skipped,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=len(df),
            total_rows=profile.row_count,
            filters_applied=applied_desc,
            columns_used=[c.name for c in profile.columns],
            calculation_description=(
                f"Evaluated role-gated insight rules across {len(df):,} rows: "
                f"{len(insights)} generated, {len(skipped)} skipped due to missing roles."
            ),
            is_demo_data=profile.is_demo_data,
        ),
    )
