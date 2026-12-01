from app.models.schema import (
    CapabilityItem,
    CapabilityMatrix,
    ColumnProfile,
    DomainDetection,
)


NUMERIC_ROLES = {"measure", "revenue", "cost", "profit", "price", "quantity", "discount", "rating", "duration"}
NUMERIC_TYPES = {"integer", "float", "currency", "percentage"}


def compute_capabilities(
    row_count: int,
    columns: list[ColumnProfile],
    domain_info: DomainDetection,
) -> CapabilityMatrix:
    """Determine which analytical tiers and domain modules are unlocked for the active schema."""
    roles = {c.semantic_role for c in columns if not c.is_empty}
    date_cols = [c for c in columns if c.semantic_role == "date" or c.physical_type == "datetime"]
    numeric_cols = [c for c in columns if c.physical_type in NUMERIC_TYPES or c.semantic_role in NUMERIC_ROLES]
    entity_cols = [c for c in columns if c.semantic_role == "entity_id"]
    cat_cols = [c for c in columns if c.physical_type in {"category", "geography", "boolean"} or c.semantic_role in {"category", "dimension", "geography", "status"}]

    tier_1 = row_count >= 1 and len(columns) >= 1
    tier_2 = len(date_cols) >= 1 and len(numeric_cols) >= 1
    tier_3 = len(entity_cols) >= 1 and len(date_cols) >= 1

    modules: list[CapabilityItem] = [
        CapabilityItem(
            module_id="tier1_explorer",
            tier="tier_1",
            label="Data Explorer, Quality Score, Distributions & AI Q&A",
            enabled=tier_1,
            requires=["At least 1 row and 1 column"],
            missing_roles=[] if tier_1 else ["non_empty_table"],
            reason="Unlocked for any non-empty tabular dataset." if tier_1 else "Table has no usable rows or columns.",
        ),
        CapabilityItem(
            module_id="tier1_correlations",
            tier="tier_1",
            label="Numeric Correlations & Scatter Matrix",
            enabled=len(numeric_cols) >= 2,
            requires=["At least 2 numeric columns"],
            missing_roles=[] if len(numeric_cols) >= 2 else ["2+ numeric measures"],
            reason=f"Found {len(numeric_cols)} numeric column(s)." if len(numeric_cols) >= 2 else "Requires at least 2 numeric columns to compute correlations.",
        ),
        CapabilityItem(
            module_id="tier2_trends",
            tier="tier_2",
            label="Time Trends, Period Comparisons & Anomaly Detection",
            enabled=tier_2,
            requires=["date", "numeric measure"],
            missing_roles=[
                r
                for r, ok in [("date", len(date_cols) >= 1), ("measure", len(numeric_cols) >= 1)]
                if not ok
            ],
            reason=(
                f"Using date '{date_cols[0].name}' and measure '{numeric_cols[0].name}'."
                if tier_2
                else "Map at least one Date column and one numeric Measure column to unlock time-series analysis."
            ),
        ),
        CapabilityItem(
            module_id="tier2_forecasting",
            tier="tier_2",
            label="Time-Series Forecasting",
            enabled=tier_2 and row_count >= 12,
            requires=["date", "numeric measure", ">= 12 rows/periods"],
            missing_roles=[
                *(["date"] if len(date_cols) == 0 else []),
                *(["measure"] if len(numeric_cols) == 0 else []),
                *(["history >= 12 rows"] if row_count < 12 else []),
            ],
            reason=(
                "Sufficient time-series points for rolling-origin evaluation."
                if (tier_2 and row_count >= 12)
                else f"Requires Date + Numeric Measure + sufficient history (currently {row_count} row(s))."
            ),
        ),
        CapabilityItem(
            module_id="tier3_entity",
            tier="tier_3",
            label="Entity Retention, Cohorts & RFM Segmentation",
            enabled=tier_3,
            requires=["entity_id", "date"],
            missing_roles=[
                r
                for r, ok in [("entity_id", len(entity_cols) >= 1), ("date", len(date_cols) >= 1)]
                if not ok
            ],
            reason=(
                f"Tracking entity '{entity_cols[0].name}' over '{date_cols[0].name}'."
                if tier_3
                else "Requires an Entity ID (e.g., customer/user/employee/patient ID) and a Date column."
            ),
        ),
        CapabilityItem(
            module_id="ml_clustering",
            tier="ml",
            label="Unsupervised K-Means Segmentation & PCA Preview",
            enabled=len(numeric_cols) >= 2 and row_count >= 10,
            requires=["2+ numeric columns", ">= 10 rows"],
            missing_roles=[
                *(["2+ numeric columns"] if len(numeric_cols) < 2 else []),
                *(["10+ rows"] if row_count < 10 else []),
            ],
            reason=(
                "Ready for unsupervised clustering."
                if (len(numeric_cols) >= 2 and row_count >= 10)
                else "Requires at least 2 numeric columns and 10 rows."
            ),
        ),
    ]

    # Domain-specific adaptive modules (only relevant when domain or roles match)
    if domain_info.domain == "ecommerce_retail" or ("transaction_id" in roles and ("revenue" in roles or "price" in roles)):
        has_ecom = ("revenue" in roles or "price" in roles) and ("transaction_id" in roles or len(numeric_cols) >= 1)
        modules.append(
            CapabilityItem(
                module_id="domain_ecommerce",
                tier="domain",
                label="Sales & E-commerce KPIs (Order Volume, AOV, Pareto)",
                enabled=has_ecom,
                requires=["transaction_id", "revenue or price"],
                missing_roles=[] if has_ecom else ["revenue/price"],
                reason="E-commerce roles detected." if has_ecom else "Map a revenue/price column to enable Sales KPIs.",
            )
        )
    elif domain_info.domain == "hr_workforce":
        has_hr = "entity_id" in roles or len(cat_cols) >= 1
        modules.append(
            CapabilityItem(
                module_id="domain_hr",
                tier="domain",
                label="Workforce & Attrition Analytics",
                enabled=has_hr,
                requires=["department/category or target (attrition)"],
                missing_roles=[] if has_hr else ["category/target"],
                reason="HR workforce vocabulary detected (headcount, tenure, attrition drivers).",
            )
        )
    elif domain_info.domain == "finance_accounting":
        has_fin = "revenue" in roles or "cost" in roles or "profit" in roles or len(numeric_cols) >= 1
        modules.append(
            CapabilityItem(
                module_id="domain_finance",
                tier="domain",
                label="Financial Flow & Variance Overview",
                enabled=has_fin,
                requires=["amount/revenue/cost"],
                missing_roles=[] if has_fin else ["numeric measure"],
                reason="Finance roles detected for cashflow and variance summaries.",
            )
        )
    elif domain_info.domain == "survey_feedback" or "rating" in roles:
        modules.append(
            CapabilityItem(
                module_id="domain_survey",
                tier="domain",
                label="Rating & Sentiment Score Breakdown",
                enabled="rating" in roles or len(numeric_cols) >= 1,
                requires=["rating"],
                missing_roles=[] if "rating" in roles else ["rating"],
                reason="Rating/feedback distribution unlocked.",
            )
        )

    highlights: list[str] = [
        f"Domain detected: {domain_info.label} ({int(domain_info.confidence * 100)}% confidence)",
        f"Tier 1 Universal Analytics: {'Unlocked' if tier_1 else 'Unavailable'} ({len(columns)} columns, {row_count:,} rows)",
        f"Tier 2 Time-Series & Forecasting: {'Unlocked' if tier_2 else 'Locked (needs Date + Numeric Measure)'}",
        f"Tier 3 Entity Cohorts & RFM: {'Unlocked' if tier_3 else 'Locked (needs Entity ID + Date)'}",
    ]
    if cat_cols:
        highlights.append(f"Sliceable dimensions: {', '.join(c.name for c in cat_cols[:4])}")

    return CapabilityMatrix(
        tier_1_ready=tier_1,
        tier_2_ready=tier_2,
        tier_3_ready=tier_3,
        summary_highlights=highlights,
        modules=modules,
    )
