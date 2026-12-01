import re
from typing import Optional

import numpy as np
import pandas as pd

from app.models.schema import (
    DatasetDomain,
    DomainDetection,
    PhysicalType,
    SemanticRole,
)


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
URL_RE = re.compile(r"^https?://", re.IGNORECASE)

DOMAIN_LABELS: dict[DatasetDomain, str] = {
    "ecommerce_retail": "Sales & E-commerce",
    "finance_accounting": "Finance & Accounting",
    "hr_workforce": "HR & Workforce",
    "healthcare": "Healthcare & Clinical",
    "education": "Education & Academic",
    "marketing_web": "Marketing & Web Analytics",
    "operations_logistics": "Operations & Logistics",
    "iot_sensor": "IoT & Telemetry",
    "survey_feedback": "Survey & Feedback",
    "generic": "Generic Tabular",
}

GEO_TOKENS = {
    "country",
    "state",
    "city",
    "region",
    "province",
    "territory",
    "zip",
    "postal",
    "latitude",
    "longitude",
    "lat",
    "lon",
    "lng",
    "location",
    "branch",
}


def infer_physical_type(
    col_name: str,
    series: pd.Series,
    hint: Optional[str] = None,
) -> PhysicalType:
    """Layer 1: Infer physical column data type from dtype, values, and ingestion hints."""
    non_null = series.dropna()
    if len(non_null) == 0:
        return "empty"

    if hint in {"currency", "percentage", "boolean", "datetime"}:
        return hint  # type: ignore[return-value]

    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_integer_dtype(series):
        name_l = col_name.lower()
        if ("id" in name_l.split("_") or name_l.endswith("id") or name_l.endswith("_key")) and non_null.nunique() / max(len(non_null), 1) > 0.7:
            return "identifier"
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"

    # String / object inspection
    sample_strs = [str(v).strip() for v in non_null.head(100)]
    name_l = col_name.lower()

    if any(EMAIL_RE.match(s) or URL_RE.match(s) for s in sample_strs[:25]):
        contact_ratio = sum(1 for s in sample_strs if EMAIL_RE.match(s) or URL_RE.match(s)) / len(sample_strs)
        if contact_ratio >= 0.6:
            return "contact"

    if any(tok in name_l for tok in GEO_TOKENS):
        return "geography"

    nunique = int(non_null.nunique())
    uniq_ratio = nunique / max(len(non_null), 1)
    avg_len = float(np.mean([len(s) for s in sample_strs])) if sample_strs else 0.0

    if ("id" in name_l or "code" in name_l or "uuid" in name_l or "sku" in name_l) and uniq_ratio > 0.5 and avg_len <= 64:
        return "identifier"

    if nunique <= max(30, int(len(non_null) * 0.25)) and avg_len <= 48:
        return "category"

    if uniq_ratio > 0.85 and avg_len <= 40 and " " not in "".join(sample_strs[:10]):
        return "identifier"

    return "text"


def infer_semantic_role(
    col_name: str,
    physical_type: PhysicalType,
    series: pd.Series,
) -> tuple[SemanticRole, float]:
    """Layer 2: Infer semantic role and confidence score using column name, type, and stats."""
    name_l = re.sub(r"[^a-z0-9]+", " ", col_name.lower()).strip()
    tokens = set(name_l.split())
    non_null = series.dropna()
    nunique = int(non_null.nunique()) if len(non_null) > 0 else 0
    uniq_ratio = nunique / max(len(non_null), 1) if len(non_null) > 0 else 0.0

    if physical_type == "empty":
        return "text_note", 0.3

    if physical_type == "datetime" or (tokens & {"date", "timestamp", "time", "month", "year", "dt"} and physical_type in {"datetime", "text", "category"}):
        if physical_type == "datetime":
            return "date", 0.96
        return "date", 0.72

    if physical_type == "geography":
        return "geography", 0.90

    # Target / outcome indicators (churn, attrition, default, readmitted, etc.)
    if tokens & {"attrition", "churn", "churned", "default", "fraud", "target", "label", "outcome", "converted", "readmitted"}:
        return "target", 0.92

    # Entity vs transaction identifiers
    if physical_type == "identifier" or (tokens & {"id", "uuid", "code", "number", "no"}):
        if tokens & {"customer", "client", "user", "patient", "employee", "emp", "student", "member", "account", "sensor", "device", "seller", "vendor"}:
            return "entity_id", 0.92
        if tokens & {"order", "invoice", "tx", "transaction", "ticket", "session", "visit", "shipment"}:
            return "transaction_id", 0.92
        if uniq_ratio > 0.9:
            return "transaction_id", 0.74
        return "entity_id", 0.72

    # Numeric role inference
    if physical_type in {"integer", "float", "currency", "percentage"}:
        if tokens & {"cost", "expense", "expenses", "spend", "cogs", "freight", "fee"}:
            return "cost", 0.90
        if tokens & {"profit", "margin", "net", "ebitda"}:
            return "profit", 0.90
        if tokens & {"revenue", "sales", "turnover", "gmv", "income", "earning", "earnings", "amount", "payment"}:
            return "revenue", 0.92
        if tokens & {"price", "rate", "unit_price"} or "unit price" in name_l:
            return "price", 0.88
        if tokens & {"qty", "quantity", "units", "count", "volume", "items", "headcount"}:
            return "quantity", 0.88
        if tokens & {"discount", "pct", "percent", "ratio", "share"} or physical_type == "percentage":
            return "discount" if "discount" in tokens else "measure", 0.85
        if tokens & {"rating", "score", "stars", "nps", "satisfaction"}:
            return "rating", 0.88
        if tokens & {"duration", "tenure", "age", "days", "hours", "minutes", "latency", "delay"}:
            return "duration", 0.85
        if physical_type == "currency":
            return "revenue", 0.76
        return "measure", 0.78

    if physical_type == "boolean":
        if tokens & {"attrition", "churn", "active", "status", "late", "delayed", "canceled"}:
            return "status", 0.82
        return "dimension", 0.75

    if physical_type == "category":
        if tokens & {"status", "state", "stage", "outcome"}:
            return "status", 0.88
        if tokens & {"category", "segment", "department", "dept", "group", "type", "channel", "method", "product", "brand"}:
            return "category", 0.86
        return "dimension", 0.78

    return "text_note", 0.65


def infer_domain(columns: list[tuple[str, PhysicalType, SemanticRole]]) -> DomainDetection:
    """Layer 3: Detect dataset domain from column vocabulary and roles without e-commerce bias."""
    all_tokens: set[str] = set()
    roles: set[SemanticRole] = set()
    for name, _ptype, role in columns:
        norm = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
        all_tokens.update(norm.split())
        roles.add(role)

    signatures: dict[DatasetDomain, tuple[set[str], set[SemanticRole]]] = {
        "hr_workforce": (
            {"employee", "emp", "attrition", "salary", "department", "dept", "hire", "tenure", "job", "payroll", "overtime", "workforce"},
            {"entity_id", "duration"},
        ),
        "ecommerce_retail": (
            {"order", "orders", "sku", "cart", "product", "customer", "freight", "payment", "checkout", "discount", "store", "retail", "ecommerce"},
            {"transaction_id", "revenue", "price"},
        ),
        "finance_accounting": (
            {"account", "ledger", "invoice", "expense", "expenses", "balance", "debit", "credit", "budget", "cashflow", "tax", "asset", "liability"},
            {"revenue", "cost", "profit"},
        ),
        "healthcare": (
            {"patient", "diagnosis", "hospital", "clinic", "treatment", "medication", "admission", "readmitted", "bp", "bmi", "doctor", "ward"},
            {"entity_id", "duration"},
        ),
        "education": (
            {"student", "course", "grade", "gpa", "exam", "school", "university", "attendance", "enrollment", "subject", "marks"},
            {"entity_id", "rating"},
        ),
        "marketing_web": (
            {"campaign", "impressions", "clicks", "ctr", "cpc", "conversion", "funnel", "channel", "utm", "bounce", "sessions", "traffic"},
            {"date", "measure"},
        ),
        "operations_logistics": (
            {"shipment", "warehouse", "delivery", "carrier", "inventory", "stock", "transit", "dispatch", "route", "sla", "supplier"},
            {"date", "duration"},
        ),
        "iot_sensor": (
            {"sensor", "device", "telemetry", "temperature", "humidity", "voltage", "pressure", "rpm", "signal", "reading", "firmware"},
            {"measure"},
        ),
        "survey_feedback": (
            {"survey", "respondent", "nps", "satisfaction", "feedback", "likert", "question", "response", "rating"},
            {"rating"},
        ),
    }

    best_domain: DatasetDomain = "generic"
    best_score = 0.0
    best_signals: list[str] = []

    for domain, (kw_set, role_set) in signatures.items():
        matched_kw = sorted(all_tokens & kw_set)
        matched_roles = sorted(roles & role_set)
        if not matched_kw:
            continue
        kw_score = min(0.75, len(matched_kw) * 0.22)
        role_score = min(0.25, len(matched_roles) * 0.12)
        total = kw_score + role_score
        if total > best_score:
            best_score = total
            best_domain = domain
            best_signals = matched_kw + [f"role:{r}" for r in matched_roles]

    if best_score < 0.42:
        return DomainDetection(
            domain="generic",
            label=DOMAIN_LABELS["generic"],
            confidence=0.65,
            user_overridden=False,
            matched_signals=[],
        )

    return DomainDetection(
        domain=best_domain,
        label=DOMAIN_LABELS[best_domain],
        confidence=round(min(0.98, best_score), 2),
        user_overridden=False,
        matched_signals=best_signals[:8],
    )
