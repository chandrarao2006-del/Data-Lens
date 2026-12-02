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
            label="Explore Data, Quality & Questions",
            enabled=tier_1,
            requires=["At least 1 row and 1 column"],
            missing_roles=[] if tier_1 else ["non_empty_table"],
            reason="Ready for any table with rows and columns." if tier_1 else "This file has no usable rows or columns.",
        ),
        CapabilityItem(
            module_id="tier1_correlations",
            tier="tier_1",
            label="See What Moves Together",
            enabled=len(numeric_cols) >= 2,
            requires=["At least 2 numeric columns"],
            missing_roles=[] if len(numeric_cols) >= 2 else ["2+ numeric measures"],
            reason=f"Found {len(numeric_cols)} number column(s)." if len(numeric_cols) >= 2 else "Needs at least 2 number columns to compare.",
        ),
        CapabilityItem(
            module_id="tier2_trends",
            tier="tier_2",
            label="Track Changes Over Time",
            enabled=tier_2,
            requires=["date", "numeric measure"],
            missing_roles=[
                r
                for r, ok in [("date", len(date_cols) >= 1), ("measure", len(numeric_cols) >= 1)]
                if not ok
            ],
            reason=(
                f"Using date '{date_cols[0].name}' and '{numeric_cols[0].name}'."
                if tier_2
                else "Mark one Date column and one number column to track changes over time."
            ),
        ),
        CapabilityItem(
            module_id="tier2_forecasting",
            tier="tier_2",
            label="Predict Future Numbers",
            enabled=tier_2 and row_count >= 12,
            requires=["date", "numeric measure", ">= 12 rows/periods"],
            missing_roles=[
                *(["date"] if len(date_cols) == 0 else []),
                *(["measure"] if len(numeric_cols) == 0 else []),
                *(["history >= 12 rows"] if row_count < 12 else []),
            ],
            reason=(
                "Enough date history to estimate future periods."
                if (tier_2 and row_count >= 12)
                else f"Needs a Date column, a number column, and at least 12 rows (has {row_count})."
            ),
        ),
        CapabilityItem(
            module_id="tier3_entity",
            tier="tier_3",
            label="Customer Return & Group Patterns",
            enabled=tier_3,
            requires=["entity_id", "date"],
            missing_roles=[
                r
                for r, ok in [("entity_id", len(entity_cols) >= 1), ("date", len(date_cols) >= 1)]
                if not ok
            ],
            reason=(
                f"Following '{entity_cols[0].name}' over '{date_cols[0].name}'."
                if tier_3
                else "Needs an ID column (like customer or employee ID) and a Date column."
            ),
        ),
        CapabilityItem(
            module_id="ml_clustering",
            tier="ml",
            label="Find Similar Groups Automatically",
            enabled=len(numeric_cols) >= 2 and row_count >= 10,
            requires=["2+ numeric columns", ">= 10 rows"],
            missing_roles=[
                *(["2+ numeric columns"] if len(numeric_cols) < 2 else []),
                *(["10+ rows"] if row_count < 10 else []),
            ],
            reason=(
                "Ready to spot similar groups in your number columns."
                if (len(numeric_cols) >= 2 and row_count >= 10)
                else "Needs at least 2 number columns and 10 rows."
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
                label="Sales & Order Totals",
                enabled=has_ecom,
                requires=["transaction_id", "revenue or price"],
                missing_roles=[] if has_ecom else ["revenue/price"],
                reason="Works great with your sales columns." if has_ecom else "Mark a price or sales column to see sales summaries.",
            )
        )
    elif domain_info.domain == "hr_workforce":
        has_hr = "entity_id" in roles or len(cat_cols) >= 1
        modules.append(
            CapabilityItem(
                module_id="domain_hr",
                tier="domain",
                label="Team Size, Pay & Departures",
                enabled=has_hr,
                requires=["department/category or target (attrition)"],
                missing_roles=[] if has_hr else ["category/target"],
                reason="Found team, pay, or staff columns.",
            )
        )
    elif domain_info.domain == "finance_accounting":
        has_fin = "revenue" in roles or "cost" in roles or "profit" in roles or len(numeric_cols) >= 1
        modules.append(
            CapabilityItem(
                module_id="domain_finance",
                tier="domain",
                label="Money In, Costs & Differences",
                enabled=has_fin,
                requires=["amount/revenue/cost"],
                missing_roles=[] if has_fin else ["numeric measure"],
                reason="Found money and amount columns.",
            )
        )
    elif domain_info.domain == "survey_feedback" or "rating" in roles:
        modules.append(
            CapabilityItem(
                module_id="domain_survey",
                tier="domain",
                label="Ratings & Feedback Summary",
                enabled="rating" in roles or len(numeric_cols) >= 1,
                requires=["rating"],
                missing_roles=[] if "rating" in roles else ["rating"],
                reason="Ready to summarize ratings and feedback.",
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
