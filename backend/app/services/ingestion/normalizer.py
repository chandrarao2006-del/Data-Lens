from datetime import datetime, timezone
import re
from typing import Any, Literal, Optional
import uuid

import numpy as np
import pandas as pd

from app.models.ingestion import ChangeLogEntry, DateAmbiguityInfo


MISSING_MARKERS = {"", "na", "n/a", "null", "none", "nan", "-", "--", "?"}
CURRENCY_RE = re.compile(r"^\s*([+-]?)\s*(?:R\$|US\$|[$€£₹¥])\s*([+-]?[\d.,]+)\s*$", re.IGNORECASE)
PERCENT_RE = re.compile(r"^\s*([+-]?[\d.,]+)\s*%\s*$")
EU_NUMBER_RE = re.compile(r"^[+-]?\d{1,3}(?:\.\d{3})+,\d+$|^[+-]?\d+,\d{1,2}$")
US_NUMBER_RE = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
SLASH_DATE_RE = re.compile(r"^\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})(?:\s+.*)?$")
ISO_DATE_RE = re.compile(r"^\s*\d{4}-\d{1,2}-\d{1,2}(?:[T\s].*)?$")
TOTAL_LABELS = {"total", "grand total", "subtotal", "sub total", "sum", "overall total"}


def _make_entry(action: str, description: str, column: Optional[str] = None) -> ChangeLogEntry:
    return ChangeLogEntry(
        entry_id=uuid.uuid4().hex[:10],
        timestamp=datetime.now(timezone.utc).isoformat(),
        action=action,
        description=description,
        column=column,
        reversible=True,
        snapshot_version=0,
    )


def sanitize_sql_identifier(name: str, existing: set[str]) -> str:
    """Create a deterministic safe identifier without altering the display column name."""
    base = re.sub(r"[^A-Za-z0-9_]+", "_", name.strip()).strip("_").lower() or "col"
    if base[0].isdigit():
        base = f"col_{base}"
    candidate = base
    idx = 2
    while candidate in existing:
        candidate = f"{base}_{idx}"
        idx += 1
    existing.add(candidate)
    return candidate


def normalize_headers(df: pd.DataFrame) -> tuple[pd.DataFrame, list[ChangeLogEntry]]:
    """Replace blank headers and disambiguate duplicate column names."""
    changelog: list[ChangeLogEntry] = []
    new_cols: list[str] = []
    seen_counts: dict[str, int] = {}
    renamed_blank = 0
    renamed_dup = 0

    for idx, raw_col in enumerate(df.columns):
        label = "" if raw_col is None else str(raw_col).strip()
        if not label or label.lower() == "nan":
            label = f"column_{idx + 1}"
            renamed_blank += 1

        if label in seen_counts:
            seen_counts[label] += 1
            unique_label = f"{label}_{seen_counts[label]}"
            renamed_dup += 1
        else:
            seen_counts[label] = 1
            unique_label = label
        new_cols.append(unique_label)

    out = df.copy()
    out.columns = new_cols

    if renamed_blank:
        changelog.append(
            _make_entry(
                "rename_blank_headers",
                f"Named {renamed_blank} blank header column(s) automatically.",
            )
        )
    if renamed_dup:
        changelog.append(
            _make_entry(
                "disambiguate_headers",
                f"Disambiguated {renamed_dup} duplicate column name(s).",
            )
        )
    return out, changelog


def standardize_missing_markers(df: pd.DataFrame) -> tuple[pd.DataFrame, list[ChangeLogEntry]]:
    """Convert common missing-value markers (N/A, -, null, blank) into null values."""
    out = df.copy()
    replaced_cols: list[str] = []

    for col in out.columns:
        series = out[col]
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            cleaned = series.map(
                lambda v: None
                if (v is None or (isinstance(v, float) and np.isnan(v)) or str(v).strip().lower() in MISSING_MARKERS)
                else str(v).strip()
            )
            if not cleaned.equals(series):
                replaced_cols.append(col)
            out[col] = cleaned

    # Drop completely empty rows created by blank lines
    before_rows = len(out)
    out = out.dropna(how="all").reset_index(drop=True)
    dropped_empty = before_rows - len(out)

    changelog: list[ChangeLogEntry] = []
    if replaced_cols:
        changelog.append(
            _make_entry(
                "standardize_missing",
                f"Standardized missing markers (N/A, -, null) across {len(replaced_cols)} column(s).",
            )
        )
    if dropped_empty:
        changelog.append(
            _make_entry(
                "drop_blank_rows",
                f"Removed {dropped_empty} completely empty row(s).",
            )
        )
    return out, changelog


def detect_and_remove_trailing_totals(df: pd.DataFrame) -> tuple[pd.DataFrame, list[ChangeLogEntry]]:
    """Remove trailing Total / Grand Total summary rows so aggregations never double-count."""
    if len(df) < 3 or len(df.columns) == 0:
        return df, []

    last_row = df.iloc[-1]
    text_values = [
        str(val).strip().lower()
        for val in last_row.values
        if val is not None and not (isinstance(val, float) and np.isnan(val)) and str(val).strip() != ""
    ]
    if not text_values:
        return df, []

    first_token = text_values[0]
    if first_token in TOTAL_LABELS or any(first_token.startswith(lbl + " ") for lbl in TOTAL_LABELS):
        out = df.iloc[:-1].reset_index(drop=True)
        return out, [
            _make_entry(
                "remove_trailing_totals",
                f"Removed trailing summary row ('{text_values[0]}') to prevent double-counting.",
            )
        ]
    return df, []


def detect_date_ambiguities(df: pd.DataFrame) -> list[DateAmbiguityInfo]:
    """Identify date-like columns where DD/MM vs MM/DD cannot be determined from values alone."""
    ambiguities: list[DateAmbiguityInfo] = []
    for col in df.columns:
        series = df[col].dropna()
        if len(series) == 0 or not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
            continue
        sample = [str(v).strip() for v in series.head(200)]
        matches = [SLASH_DATE_RE.match(val) for val in sample]
        matched = [m for m in matches if m is not None]
        if len(matched) < max(2, int(len(sample) * 0.5)):
            continue

        first_parts = [int(m.group(1)) for m in matched]
        second_parts = [int(m.group(2)) for m in matched]

        # If any value > 12 in either position, order is unambiguous
        if any(p > 12 for p in first_parts) or any(p > 12 for p in second_parts):
            continue
        # Only ambiguous if at least one sample has p1 != p2
        if any(p1 != p2 for p1, p2 in zip(first_parts, second_parts)):
            ambiguities.append(
                DateAmbiguityInfo(
                    column_name=str(col),
                    sample_values=[m.group(0) for m in matched[:5]],
                    suggested_order="DMY",
                )
            )
    return ambiguities


def _parse_numeric_token(raw: Any) -> tuple[Optional[float], Optional[str]]:
    """Parse US/EU formatted numbers, currency strings, and percentage strings (0-1 fraction)."""
    if raw is None or (isinstance(raw, float) and np.isnan(raw)):
        return None, None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw), None

    text = str(raw).strip()
    if not text or text.lower() in MISSING_MARKERS:
        return None, None

    kind: Optional[str] = None
    pct_match = PERCENT_RE.match(text)
    if pct_match:
        kind = "percentage"
        num_str = pct_match.group(1)
    else:
        curr_match = CURRENCY_RE.match(text)
        if curr_match:
            kind = "currency"
            sign = curr_match.group(1) or ""
            num_str = sign + curr_match.group(2)
        else:
            num_str = text

    # Normalize thousands/decimal separators
    num_str = num_str.replace(" ", "")
    if EU_NUMBER_RE.match(num_str):
        num_str = num_str.replace(".", "").replace(",", ".")
    elif US_NUMBER_RE.match(num_str):
        num_str = num_str.replace(",", "")
    elif "," in num_str and "." not in num_str:
        # e.g. 123,45
        parts = num_str.split(",")
        if len(parts) == 2 and len(parts[1]) in {1, 2}:
            num_str = num_str.replace(",", ".")
        else:
            num_str = num_str.replace(",", "")

    try:
        val = float(num_str)
        if kind == "percentage":
            val = val / 100.0
        return val, kind
    except ValueError:
        return None, None


def _try_parse_dates(series: pd.Series, date_order: Literal["auto", "DMY", "MDY"]) -> Optional[pd.Series]:
    """Attempt parsing a string series into timestamps, handling mixed date formats."""
    non_null = series.dropna()
    if len(non_null) == 0:
        return None

    samples = [str(v).strip() for v in non_null.head(100)]
    date_like_count = sum(
        1 for s in samples if SLASH_DATE_RE.match(s) or ISO_DATE_RE.match(s) or re.match(r"^\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}$", s)
    )
    if date_like_count < max(2, int(len(samples) * 0.6)):
        return None

    dayfirst = False
    if date_order == "DMY":
        dayfirst = True
    elif date_order == "auto":
        # Infer from unambiguous tokens (>12)
        for s in samples:
            m = SLASH_DATE_RE.match(s)
            if m:
                p1, p2 = int(m.group(1)), int(m.group(2))
                if p1 > 12:
                    dayfirst = True
                    break
                if p2 > 12:
                    dayfirst = False
                    break

    parsed = pd.to_datetime(series, errors="coerce", dayfirst=dayfirst, format="mixed")
    success_ratio = parsed.notna().sum() / max(len(non_null), 1)
    if success_ratio >= 0.75:
        return parsed
    return None


def normalize_dataframe(
    df: pd.DataFrame,
    date_order: Literal["auto", "DMY", "MDY"] = "auto",
) -> tuple[pd.DataFrame, dict[str, str], list[ChangeLogEntry]]:
    """Normalize headers, missing markers, totals rows, numbers/currencies/percentages (0-1), and dates."""
    changelog: list[ChangeLogEntry] = []
    physical_hints: dict[str, str] = {}

    out, h_logs = normalize_headers(df)
    changelog.extend(h_logs)

    out, m_logs = standardize_missing_markers(out)
    changelog.extend(m_logs)

    out, t_logs = detect_and_remove_trailing_totals(out)
    changelog.extend(t_logs)

    for col in out.columns:
        series = out[col]
        non_null = series.dropna()
        if len(non_null) == 0:
            continue

        # Already numeric: check for Excel serial dates if column name suggests date
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            col_lower = str(col).lower()
            if ("date" in col_lower or "timestamp" in col_lower) and non_null.between(20000, 65000).mean() > 0.85:
                converted = pd.to_datetime(series, unit="D", origin="1899-12-30", errors="coerce")
                out[col] = converted
                physical_hints[col] = "datetime"
                changelog.append(
                    _make_entry(
                        "excel_serial_date",
                        f"Converted Excel serial dates in '{col}' to timestamps.",
                        column=col,
                    )
                )
            continue

        if pd.api.types.is_datetime64_any_dtype(series):
            physical_hints[col] = "datetime"
            continue

        # Boolean detection for string columns
        str_vals = [str(v).strip().lower() for v in non_null.head(200)]
        if set(str_vals).issubset({"true", "false", "yes", "no", "1", "0"}) and len(set(str_vals)) <= 2:
            if not set(str_vals).issubset({"1", "0"}):
                out[col] = series.map(
                    lambda v: None if v is None else str(v).strip().lower() in {"true", "yes", "1"}
                )
                physical_hints[col] = "boolean"
                continue

        # Try numeric/currency/percentage parsing
        parsed_pairs = [_parse_numeric_token(v) for v in non_null]
        numeric_success = sum(1 for val, _ in parsed_pairs if val is not None)
        if numeric_success / len(non_null) >= 0.85:
            kinds = [k for _, k in parsed_pairs if k is not None]
            has_pct = kinds.count("percentage") > len(kinds) * 0.5
            has_curr = kinds.count("currency") > len(kinds) * 0.5

            parsed_series = series.map(lambda v: _parse_numeric_token(v)[0])
            # Preserve clean integer dtype when all non-null numbers are whole integers and not percentage/currency
            non_na_nums = parsed_series.dropna()
            col_lower = str(col).lower()
            if (
                not has_pct
                and not has_curr
                and ("date" in col_lower or "timestamp" in col_lower)
                and len(non_na_nums) > 0
                and non_na_nums.between(20000, 65000).mean() > 0.85
            ):
                out[col] = pd.to_datetime(parsed_series, unit="D", origin="1899-12-30", errors="coerce")
                physical_hints[col] = "datetime"
                changelog.append(
                    _make_entry(
                        "excel_serial_date",
                        f"Converted Excel serial dates in '{col}' to timestamps.",
                        column=col,
                    )
                )
            elif not has_pct and not has_curr and len(non_na_nums) > 0 and (non_na_nums % 1 == 0).all():
                out[col] = parsed_series.astype("Int64")
                physical_hints[col] = "integer"
            else:
                out[col] = parsed_series.astype("float64")
                if has_pct:
                    physical_hints[col] = "percentage"
                    changelog.append(
                        _make_entry(
                            "normalize_percentage",
                            f"Converted percentage strings in '{col}' to 0-1 decimal fractions.",
                            column=col,
                        )
                    )
                elif has_curr:
                    physical_hints[col] = "currency"
                    changelog.append(
                        _make_entry(
                            "normalize_currency",
                            f"Parsed formatted currency/locale numbers in '{col}'.",
                            column=col,
                        )
                    )
                elif any(isinstance(v, str) and ("," in v or " " in v) for v in non_null.head(50)):
                    changelog.append(
                        _make_entry(
                            "normalize_locale_number",
                            f"Normalized locale number separators in '{col}'.",
                            column=col,
                        )
                    )
            continue

        # Try datetime parsing
        parsed_dates = _try_parse_dates(series, date_order=date_order)
        if parsed_dates is not None:
            out[col] = parsed_dates
            physical_hints[col] = "datetime"
            changelog.append(
                _make_entry(
                    "normalize_dates",
                    f"Parsed mixed date formats in '{col}' ({date_order} order).",
                    column=col,
                )
            )

    return out, physical_hints, changelog
