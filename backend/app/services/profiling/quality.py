import pandas as pd

from app.models.ingestion import LoadedTableSummary
from app.models.schema import ColumnProfile, QualityBreakdown, QualityIssue


FORMULA_DESCRIPTION = (
    "Data Quality Score = 0.35 * Completeness + 0.25 * Uniqueness + 0.25 * Validity + 0.15 * Consistency. "
    "Completeness measures non-null cell coverage; Uniqueness penalizes exact duplicate rows; "
    "Validity penalizes empty columns and extreme numeric outliers (IQR/z-score); "
    "Consistency checks duplicate/unnamed headers and mixed-case category variants."
)


def compute_quality_score(
    df: pd.DataFrame,
    columns: list[ColumnProfile],
    table_summary: LoadedTableSummary,
) -> QualityBreakdown:
    """Compute the explicit weighted Data Quality Score (0-100) and breakdown."""
    rows = len(df)
    cols = len(df.columns)
    total_cells = rows * cols
    issues: list[QualityIssue] = []

    if total_cells == 0:
        return QualityBreakdown(
            overall_score=0.0,
            grade="Needs Attention",
            completeness_score=0.0,
            uniqueness_score=0.0,
            validity_score=0.0,
            consistency_score=0.0,
            formula_description=FORMULA_DESCRIPTION,
            issues=[
                QualityIssue(
                    severity="critical",
                    category="completeness",
                    message="Table contains zero data cells.",
                )
            ],
        )

    # 1. Completeness (weight 0.35)
    total_missing = sum(c.missing_count for c in columns)
    completeness = max(0.0, min(100.0, 100.0 * (1.0 - total_missing / total_cells)))
    for c in columns:
        if c.missing_pct >= 20.0:
            issues.append(
                QualityIssue(
                    severity="warning" if c.missing_pct < 60 else "critical",
                    category="completeness",
                    column=c.name,
                    message=f"Column '{c.name}' has {c.missing_pct:.1f}% missing values ({c.missing_count} rows).",
                )
            )

    # 2. Uniqueness (weight 0.25)
    duplicate_rows = int(df.duplicated().sum())
    uniqueness = max(0.0, min(100.0, 100.0 * (1.0 - duplicate_rows / max(rows, 1))))
    if duplicate_rows > 0:
        issues.append(
            QualityIssue(
                severity="warning",
                category="uniqueness",
                message=f"Detected {duplicate_rows} exact duplicate row(s) ({duplicate_rows / rows * 100:.1f}% of rows).",
            )
        )

    # 3. Validity (weight 0.25)
    empty_cols = [c.name for c in columns if c.is_empty]
    outlier_cols = [c.name for c in columns if c.iqr_outlier_count > 0 or c.zscore_outlier_count > 0]
    extreme_outliers = sum(max(c.iqr_outlier_count, c.zscore_outlier_count) for c in columns)
    empty_col_ratio = len(empty_cols) / max(cols, 1)
    validity = max(0.0, min(100.0, 100.0 - 100.0 * (extreme_outliers / total_cells) - 25.0 * empty_col_ratio))

    for col_name in empty_cols:
        issues.append(
            QualityIssue(
                severity="warning",
                category="validity",
                column=col_name,
                message=f"Column '{col_name}' is completely empty (100% null).",
            )
        )
    for c in columns:
        if c.iqr_outlier_count > 0:
            unit = "value" if c.iqr_outlier_count == 1 else "values"
            issues.append(
                QualityIssue(
                    severity="info",
                    category="validity",
                    column=c.name,
                    message=f"{c.iqr_outlier_count} unusual {unit} found in {c.name}",
                )
            )

    # 4. Consistency (weight 0.15)
    consistency = 100.0
    header_fixes = [
        entry
        for entry in table_summary.changelog
        if entry.action in {"rename_blank_headers", "disambiguate_headers"}
    ]
    if header_fixes:
        consistency -= min(30.0, len(header_fixes) * 10.0)
        issues.append(
            QualityIssue(
                severity="info",
                category="consistency",
                message="Source file required automatic blank or duplicate header repair.",
            )
        )

    # Check mixed-case categorical duplicates (e.g., "North" vs "north")
    mixed_case_cols = 0
    for c in columns:
        if c.physical_type == "category" and c.name in df.columns:
            vals = df[c.name].dropna().astype(str).str.strip()
            raw_unique = vals.nunique()
            lower_unique = vals.str.lower().nunique()
            if raw_unique > lower_unique:
                mixed_case_cols += 1
                issues.append(
                    QualityIssue(
                        severity="warning",
                        category="consistency",
                        column=c.name,
                        message=f"'{c.name}' has {raw_unique - lower_unique} casing variant(s) (e.g., 'North' vs 'north').",
                    )
                )
    if mixed_case_cols > 0:
        consistency -= min(40.0, mixed_case_cols * 12.0)

    consistency = max(0.0, min(100.0, consistency))

    overall = round(
        0.35 * completeness + 0.25 * uniqueness + 0.25 * validity + 0.15 * consistency,
        2,
    )
    if overall >= 90.0:
        grade = "Excellent"
    elif overall >= 75.0:
        grade = "Good"
    elif overall >= 60.0:
        grade = "Fair"
    else:
        grade = "Needs Attention"

    return QualityBreakdown(
        overall_score=overall,
        grade=grade,  # type: ignore[arg-type]
        completeness_score=round(completeness, 2),
        uniqueness_score=round(uniqueness, 2),
        validity_score=round(validity, 2),
        consistency_score=round(consistency, 2),
        formula_description=FORMULA_DESCRIPTION,
        duplicate_rows=duplicate_rows,
        empty_columns=empty_cols,
        outlier_columns=outlier_cols,
        issues=issues,
    )
