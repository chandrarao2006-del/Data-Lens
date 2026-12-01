from datetime import datetime, timezone
import json
from typing import Optional
import uuid

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.core.exceptions import DataLensError
from app.models.cleaning import (
    CleaningActionRequest,
    CleaningPreviewResponse,
)
from app.models.ingestion import ChangeLogEntry, ColumnBasicInfo, LoadedTableSummary
from app.services.ingestion.normalizer import sanitize_sql_identifier
from app.services.ingestion.session_store import (
    build_preview_rows,
    get_session_paths,
    get_table_summary,
)


def _load_df(session_id: str, table_id: str) -> pd.DataFrame:
    paths = get_session_paths(session_id)
    pq_path = paths["processed"] / f"{table_id}.parquet"
    if not pq_path.exists():
        raise DataLensError(f"Table '{table_id}' was not found.", status_code=404, code="table_not_found")
    return pd.read_parquet(pq_path)


def _validate_columns_exist(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise DataLensError(
            f"Column(s) not found in table: {', '.join(missing)}.",
            status_code=400,
            code="column_not_found",
        )


def _compute_cleaned_df(
    df: pd.DataFrame,
    req: CleaningActionRequest,
) -> tuple[pd.DataFrame, int, str, list[str]]:
    """Return (cleaned_df, rows_affected, description, warnings) without mutating input df."""
    out = df.copy()
    warnings: list[str] = []
    rows_before = len(out)

    if req.action == "remove_duplicates":
        subset = req.columns if req.columns else None
        if subset:
            _validate_columns_exist(out, subset)
        dup_mask = out.duplicated(subset=subset, keep="first")
        affected = int(dup_mask.sum())
        out = out.loc[~dup_mask].reset_index(drop=True)
        scope = f"on ({', '.join(subset)})" if subset else "across all columns"
        desc = f"Removed {affected} duplicate row(s) {scope}."
        return out, affected, desc, warnings

    if req.action == "handle_missing":
        target_cols = req.columns or list(out.columns)
        _validate_columns_exist(out, target_cols)
        if req.missing_strategy == "drop_rows":
            na_mask = out[target_cols].isna().any(axis=1)
            affected = int(na_mask.sum())
            out = out.loc[~na_mask].reset_index(drop=True)
            desc = f"Dropped {affected} row(s) containing missing values in {', '.join(target_cols)}."
            return out, affected, desc, warnings

        affected = 0
        for col in target_cols:
            na_mask = out[col].isna()
            missing_cnt = int(na_mask.sum())
            if missing_cnt == 0:
                continue
            if req.missing_strategy in {"fill_mean", "fill_median"}:
                if not pd.api.types.is_numeric_dtype(out[col]):
                    raise DataLensError(
                        f"Cannot compute {req.missing_strategy} on non-numeric column '{col}'.",
                        status_code=400,
                        code="invalid_cleaning_type",
                    )
                fill_val = float(out[col].mean()) if req.missing_strategy == "fill_mean" else float(out[col].median())
                if np.isnan(fill_val):
                    raise DataLensError(
                        f"Column '{col}' has no non-null values to compute {req.missing_strategy}.",
                        status_code=400,
                        code="empty_column_stats",
                    )
                out[col] = out[col].fillna(fill_val)
                affected += missing_cnt
            elif req.missing_strategy == "fill_mode":
                modes = out[col].dropna().mode()
                if len(modes) == 0:
                    raise DataLensError(f"Column '{col}' has no non-null mode.", status_code=400, code="empty_column_stats")
                out[col] = out[col].fillna(modes.iloc[0])
                affected += missing_cnt
            elif req.missing_strategy == "fill_value":
                if req.fill_value is None:
                    raise DataLensError("Provide a fill_value when using 'fill_value' strategy.", status_code=400, code="missing_fill_value")
                out[col] = out[col].fillna(req.fill_value)
                affected += missing_cnt

        desc = f"Imputed {affected} missing cell(s) in {', '.join(target_cols)} using {req.missing_strategy}."
        return out, affected, desc, warnings

    if req.action == "convert_type":
        if len(req.columns) != 1 or not req.target_type:
            raise DataLensError(
                "Select exactly 1 column and a target_type to convert.",
                status_code=400,
                code="invalid_convert_request",
            )
        col = req.columns[0]
        _validate_columns_exist(out, [col])
        before_na = int(out[col].isna().sum())

        if req.target_type == "integer":
            num = pd.to_numeric(out[col], errors="coerce")
            out[col] = num.round().astype("Int64")
        elif req.target_type == "float":
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
        elif req.target_type == "datetime":
            out[col] = pd.to_datetime(out[col], errors="coerce", format="mixed")
        elif req.target_type == "boolean":
            out[col] = out[col].map(
                lambda v: None if pd.isna(v) else str(v).strip().lower() in {"1", "true", "yes", "y"}
            )
        elif req.target_type in {"text", "category"}:
            out[col] = out[col].map(lambda v: None if pd.isna(v) else str(v))

        after_na = int(out[col].isna().sum())
        coerced_nulls = max(0, after_na - before_na)
        if coerced_nulls > 0:
            warnings.append(f"{coerced_nulls} value(s) could not be parsed as {req.target_type} and became null.")
        desc = f"Converted '{col}' to {req.target_type}."
        return out, rows_before, desc, warnings

    if req.action == "rename_column":
        if len(req.columns) != 1 or not req.new_name or not req.new_name.strip():
            raise DataLensError("Provide 1 column and a non-empty new_name.", status_code=400, code="invalid_rename_request")
        old_col = req.columns[0]
        new_col = req.new_name.strip()
        _validate_columns_exist(out, [old_col])
        if new_col in out.columns and new_col != old_col:
            raise DataLensError(f"A column named '{new_col}' already exists.", status_code=400, code="duplicate_column_name")
        out = out.rename(columns={old_col: new_col})
        desc = f"Renamed column '{old_col}' to '{new_col}'."
        return out, len(out), desc, warnings

    if req.action == "drop_columns":
        if not req.columns:
            raise DataLensError("Select at least 1 column to drop.", status_code=400, code="no_columns_selected")
        _validate_columns_exist(out, req.columns)
        if len(req.columns) >= len(out.columns):
            raise DataLensError("Cannot drop every column from a table.", status_code=400, code="cannot_drop_all_columns")
        out = out.drop(columns=req.columns)
        desc = f"Dropped column(s): {', '.join(req.columns)}."
        return out, len(out), desc, warnings

    if req.action == "treat_outliers":
        if not req.columns:
            raise DataLensError("Select at least 1 numeric column for outlier treatment.", status_code=400, code="no_columns_selected")
        _validate_columns_exist(out, req.columns)
        affected = 0
        for col in req.columns:
            if not pd.api.types.is_numeric_dtype(out[col]):
                raise DataLensError(f"Column '{col}' must be numeric to treat outliers.", status_code=400, code="invalid_cleaning_type")
            series = out[col].astype("float64")
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            mask = (series < lower) | (series > upper)
            cnt = int(mask.sum())
            if cnt == 0:
                continue
            affected += cnt
            if req.outlier_strategy == "cap_iqr":
                out[col] = series.clip(lower=lower, upper=upper)
            else:
                out = out.loc[~mask.fillna(False)].reset_index(drop=True)
        desc = f"Treated {affected} IQR outlier value(s) in {', '.join(req.columns)} via {req.outlier_strategy}."
        return out, affected, desc, warnings

    raise DataLensError(f"Unsupported cleaning action '{req.action}'.", status_code=400, code="unsupported_action")


def preview_cleaning(session_id: str, table_id: str, req: CleaningActionRequest) -> CleaningPreviewResponse:
    df = _load_df(session_id, table_id)
    cleaned_df, affected, desc, warnings = _compute_cleaned_df(df, req)
    return CleaningPreviewResponse(
        table_id=table_id,
        action=req.action,
        rows_before=len(df),
        rows_after=len(cleaned_df),
        columns_before=len(df.columns),
        columns_after=len(cleaned_df.columns),
        rows_affected=affected,
        description=desc,
        warnings=warnings,
        preview_rows=build_preview_rows(cleaned_df, limit=15),
    )


def _rebuild_summary(
    summary: LoadedTableSummary,
    df: pd.DataFrame,
    hint_overrides: dict[str, Optional[str]],
    changelog: list[ChangeLogEntry],
) -> LoadedTableSummary:
    used_ids: set[str] = set()
    cols: list[ColumnBasicInfo] = []
    for col in df.columns:
        col_str = str(col)
        series = df[col]
        cols.append(
            ColumnBasicInfo(
                name=col_str,
                normalized_name=sanitize_sql_identifier(col_str, used_ids),
                dtype=str(series.dtype),
                physical_type_hint=hint_overrides.get(col_str),
                missing_count=int(series.isna().sum()),
                unique_count=int(series.nunique(dropna=True)),
            )
        )
    return LoadedTableSummary(
        table_id=summary.table_id,
        display_name=summary.display_name,
        source_filename=summary.source_filename,
        source_format=summary.source_format,
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        columns=cols,
        preview_rows=build_preview_rows(df, limit=50),
        changelog=changelog,
        warnings=summary.warnings,
        is_demo_data=summary.is_demo_data,
        created_at=summary.created_at,
    )


def apply_cleaning(session_id: str, table_id: str, req: CleaningActionRequest) -> tuple[LoadedTableSummary, int]:
    """Snapshot current Parquet before applying cleaning, write new Parquet, and append changelog."""
    paths = get_session_paths(session_id)
    summary = get_table_summary(session_id, table_id)
    df = _load_df(session_id, table_id)

    cleaned_df, _affected, desc, _warnings = _compute_cleaned_df(df, req)

    # Save pre-change snapshot for reversible undo
    next_snap_version = max([e.snapshot_version for e in summary.changelog], default=0) + 1
    snap_parquet = paths["snapshots"] / f"{table_id}_v{next_snap_version}.parquet"
    snap_meta = paths["snapshots"] / f"{table_id}_v{next_snap_version}.json"
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), snap_parquet, compression="snappy")
    snap_meta.write_text(summary.model_dump_json(indent=2), encoding="utf-8")

    # Write cleaned Parquet
    processed_path = paths["processed"] / f"{table_id}.parquet"
    pq.write_table(pa.Table.from_pandas(cleaned_df, preserve_index=False), processed_path, compression="snappy")

    hint_map: dict[str, Optional[str]] = {c.name: c.physical_type_hint for c in summary.columns}
    if req.action == "convert_type" and req.target_type:
        hint_map[req.columns[0]] = req.target_type
    elif req.action == "rename_column" and req.new_name:
        old_col = req.columns[0]
        new_col = req.new_name.strip()
        hint_map[new_col] = hint_map.pop(old_col, None)
        # Update mapping overrides file if column was overridden
        map_path = paths["metadata"] / f"{table_id}_mapping.json"
        if map_path.exists():
            mdata = json.loads(map_path.read_text(encoding="utf-8"))
            if old_col in mdata.get("columns", {}):
                mdata["columns"][new_col] = mdata["columns"].pop(old_col)
                map_path.write_text(json.dumps(mdata, indent=2), encoding="utf-8")

    new_entry = ChangeLogEntry(
        entry_id=uuid.uuid4().hex[:10],
        timestamp=datetime.now(timezone.utc).isoformat(),
        action=req.action,
        description=desc,
        column=", ".join(req.columns) if req.columns else None,
        reversible=True,
        snapshot_version=next_snap_version,
    )
    updated_summary = _rebuild_summary(
        summary=summary,
        df=cleaned_df,
        hint_overrides=hint_map,
        changelog=[*summary.changelog, new_entry],
    )
    (paths["metadata"] / f"{table_id}.json").write_text(
        updated_summary.model_dump_json(indent=2), encoding="utf-8"
    )
    return updated_summary, next_snap_version


def undo_last_cleaning(session_id: str, table_id: str) -> tuple[LoadedTableSummary, str]:
    """Restore the most recent cleaning snapshot and remove its changelog entry."""
    paths = get_session_paths(session_id)
    summary = get_table_summary(session_id, table_id)

    reversible_cleaning = [
        e for e in summary.changelog if e.reversible and e.snapshot_version > 0
    ]
    if not reversible_cleaning:
        raise DataLensError(
            "No reversible cleaning steps are available to undo for this table.",
            status_code=400,
            code="nothing_to_undo",
        )

    last_entry = reversible_cleaning[-1]
    snap_ver = last_entry.snapshot_version
    snap_parquet = paths["snapshots"] / f"{table_id}_v{snap_ver}.parquet"
    snap_meta = paths["snapshots"] / f"{table_id}_v{snap_ver}.json"

    if not snap_parquet.exists() or not snap_meta.exists():
        raise DataLensError(
            f"Snapshot v{snap_ver} could not be found on disk.",
            status_code=404,
            code="snapshot_missing",
        )

    restored_df = pd.read_parquet(snap_parquet)
    pq.write_table(
        pa.Table.from_pandas(restored_df, preserve_index=False),
        paths["processed"] / f"{table_id}.parquet",
        compression="snappy",
    )
    restored_summary = LoadedTableSummary.model_validate_json(snap_meta.read_text(encoding="utf-8"))
    (paths["metadata"] / f"{table_id}.json").write_text(
        restored_summary.model_dump_json(indent=2), encoding="utf-8"
    )

    snap_parquet.unlink(missing_ok=True)
    snap_meta.unlink(missing_ok=True)
    return restored_summary, last_entry.description
