import re
from typing import Optional

import numpy as np
import pandas as pd

from app.models.ingestion import LoadedTableSummary
from app.models.schema import ColumnProfile, TopValueItem
from app.services.profiling.semantic import infer_physical_type, infer_semantic_role


def profile_dataframe(
    df: pd.DataFrame,
    table_summary: LoadedTableSummary,
    column_overrides: Optional[dict[str, dict]] = None,
) -> list[ColumnProfile]:
    """Compute column-level statistics, outliers (IQR & z-score), and semantic inference."""
    overrides = column_overrides or {}
    hint_map = {c.name: c.physical_type_hint for c in table_summary.columns}
    norm_map = {c.name: c.normalized_name for c in table_summary.columns}
    total_rows = max(len(df), 1)

    profiles: list[ColumnProfile] = []
    for col in df.columns:
        col_str = str(col)
        series = df[col]
        missing_count = int(series.isna().sum())
        missing_pct = round((missing_count / total_rows) * 100.0, 2)
        non_null = series.dropna()
        unique_count = int(non_null.nunique())
        is_empty = len(non_null) == 0

        inferred_ptype = infer_physical_type(col_str, series, hint=hint_map.get(col_str))
        override = overrides.get(col_str, {})
        ptype = override.get("physical_type") or inferred_ptype
        inferred_role, role_conf = infer_semantic_role(col_str, ptype, series)
        srole = override.get("semantic_role") or inferred_role
        user_overridden = bool(override.get("physical_type") or override.get("semantic_role"))
        if user_overridden:
            role_conf = 1.0

        is_high_card = (
            ptype in {"category", "text", "identifier"}
            and unique_count > 50
            and (unique_count / max(len(non_null), 1)) > 0.5
        )

        min_val = max_val = mean_val = median_val = std_val = q1_val = q3_val = None
        iqr_outliers = 0
        z_outliers = 0
        date_min = date_max = None
        top_values: list[TopValueItem] = []

        if ptype in {"integer", "float", "currency", "percentage"} and pd.api.types.is_numeric_dtype(series) and len(non_null) > 0:
            nums = non_null.astype("float64")
            min_val = round(float(nums.min()), 6)
            max_val = round(float(nums.max()), 6)
            mean_val = round(float(nums.mean()), 6)
            median_val = round(float(nums.median()), 6)
            std_val = round(float(nums.std(ddof=0)), 6)
            q1_val = round(float(nums.quantile(0.25)), 6)
            q3_val = round(float(nums.quantile(0.75)), 6)

            iqr = q3_val - q1_val
            is_id_column = (
                ptype == "identifier"
                or srole in {"identifier", "entity_id", "transaction_id"}
                or bool(re.search(r"(?:^|_)(?:id|uuid|key|code)$", col_str.lower()))
            )
            if not is_id_column:
                if iqr > 0:
                    lower = q1_val - 1.5 * iqr
                    upper = q3_val + 1.5 * iqr
                    iqr_outliers = int(((nums < lower) | (nums > upper)).sum())
                if std_val > 0:
                    z_scores = np.abs((nums - mean_val) / std_val)
                    z_outliers = int((z_scores > 3.0).sum())

        elif ptype == "datetime" and len(non_null) > 0:
            dt_series = pd.to_datetime(non_null, errors="coerce").dropna()
            if len(dt_series) > 0:
                date_min = dt_series.min().isoformat()
                date_max = dt_series.max().isoformat()

        if ptype in {"category", "boolean", "geography", "status", "text"} or (ptype == "integer" and unique_count <= 20):
            if len(non_null) > 0:
                vc = non_null.astype(str).value_counts().head(8)
                top_values = [
                    TopValueItem(
                        value=str(val),
                        count=int(cnt),
                        share=round(int(cnt) / len(non_null), 4),
                    )
                    for val, cnt in vc.items()
                ]

        profiles.append(
            ColumnProfile(
                name=col_str,
                normalized_name=norm_map.get(col_str, col_str.lower()),
                physical_type=ptype,
                semantic_role=srole,
                role_confidence=round(role_conf, 2),
                user_overridden=user_overridden,
                missing_count=missing_count,
                missing_pct=missing_pct,
                unique_count=unique_count,
                is_empty=is_empty,
                is_high_cardinality=is_high_card,
                min_value=min_val,
                max_value=max_val,
                mean=mean_val,
                median=median_val,
                std=std_val,
                q1=q1_val,
                q3=q3_val,
                iqr_outlier_count=iqr_outliers,
                zscore_outlier_count=z_outliers,
                date_min=date_min,
                date_max=date_max,
                top_values=top_values,
            )
        )

    return profiles
