from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Optional
import uuid

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.core.config import get_settings
from app.core.database import get_db_connection
from app.core.exceptions import DataLensError
from app.models.ingestion import ChangeLogEntry, ColumnBasicInfo, LoadedTableSummary
from app.services.ingestion.normalizer import sanitize_sql_identifier


def get_session_paths(session_id: str) -> dict[str, Path]:
    """Return isolated directory paths for a session."""
    base = get_settings().resolved_session_dir / session_id
    paths = {
        "base": base,
        "raw": base / "raw",
        "staged": base / "staged",
        "processed": base / "processed",
        "snapshots": base / "snapshots",
        "metadata": base / "metadata",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def cleanup_expired_sessions() -> int:
    """Remove expired, non-saved session directories and SQLite rows."""
    settings = get_settings()
    now_iso = datetime.now(timezone.utc).isoformat()
    removed = 0
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT session_id FROM sessions WHERE is_saved = 0 AND expires_at < ?",
            (now_iso,),
        ).fetchall()
        for row in rows:
            sid = row["session_id"]
            session_dir = settings.resolved_session_dir / sid
            if session_dir.exists():
                shutil.rmtree(session_dir, ignore_errors=True)
            conn.execute("DELETE FROM sessions WHERE session_id = ?", (sid,))
            removed += 1
        conn.commit()
    return removed


def _serialize_preview_value(val: Any) -> Any:
    if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
        return None
    if isinstance(val, (pd.Timestamp, datetime)):
        return val.isoformat()
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return float(val)
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    return val


def build_preview_rows(df: pd.DataFrame, limit: int = 50) -> list[dict[str, Any]]:
    subset = df.head(limit)
    records: list[dict[str, Any]] = []
    for row in subset.to_dict(orient="records"):
        records.append({str(k): _serialize_preview_value(v) for k, v in row.items()})
    return records


def save_table_to_session(
    session_id: str,
    df: pd.DataFrame,
    raw_df: Optional[pd.DataFrame],
    display_name: str,
    source_filename: str,
    source_format: str,
    physical_hints: dict[str, str],
    changelog: list[ChangeLogEntry],
    warnings: list[str] | None = None,
    is_demo_data: bool = False,
) -> LoadedTableSummary:
    """Persist processed Parquet, raw snapshot v0, and metadata JSON in session storage."""
    paths = get_session_paths(session_id)
    table_id = f"tbl_{uuid.uuid4().hex[:10]}"

    # Write processed parquet
    processed_path = paths["processed"] / f"{table_id}.parquet"
    table_arrow = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table_arrow, processed_path, compression="snappy")

    # Write snapshot v0 (pre-normalization copy) for reversible undo
    if raw_df is not None:
        snap_path = paths["snapshots"] / f"{table_id}_v0.parquet"
        try:
            pq.write_table(pa.Table.from_pandas(raw_df.astype(str), preserve_index=False), snap_path)
        except Exception:
            pq.write_table(table_arrow, snap_path)

    used_ids: set[str] = set()
    columns_info: list[ColumnBasicInfo] = []
    for col in df.columns:
        col_str = str(col)
        series = df[col]
        columns_info.append(
            ColumnBasicInfo(
                name=col_str,
                normalized_name=sanitize_sql_identifier(col_str, used_ids),
                dtype=str(series.dtype),
                physical_type_hint=physical_hints.get(col_str),
                missing_count=int(series.isna().sum()),
                unique_count=int(series.nunique(dropna=True)),
            )
        )

    summary = LoadedTableSummary(
        table_id=table_id,
        display_name=display_name,
        source_filename=source_filename,
        source_format=source_format,
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        columns=columns_info,
        preview_rows=build_preview_rows(df, limit=50),
        changelog=changelog,
        warnings=warnings or [],
        is_demo_data=is_demo_data,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    meta_path = paths["metadata"] / f"{table_id}.json"
    meta_path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    return summary


def list_session_tables(session_id: str) -> list[LoadedTableSummary]:
    """Load all table summaries in the session metadata folder."""
    paths = get_session_paths(session_id)
    tables: list[LoadedTableSummary] = []
    for meta_file in sorted(paths["metadata"].glob("*.json"), key=lambda p: p.stat().st_mtime):
        raw_json = meta_file.read_text(encoding="utf-8")
        tables.append(LoadedTableSummary.model_validate_json(raw_json))
    return tables


def get_table_summary(session_id: str, table_id: str) -> LoadedTableSummary:
    paths = get_session_paths(session_id)
    meta_path = paths["metadata"] / f"{table_id}.json"
    if not meta_path.exists():
        raise DataLensError(
            f"Table '{table_id}' was not found in the active session.",
            status_code=404,
            code="table_not_found",
        )
    return LoadedTableSummary.model_validate_json(meta_path.read_text(encoding="utf-8"))


def delete_session_table(session_id: str, table_id: str) -> None:
    paths = get_session_paths(session_id)
    meta_path = paths["metadata"] / f"{table_id}.json"
    parquet_path = paths["processed"] / f"{table_id}.parquet"
    if not meta_path.exists():
        raise DataLensError(f"Table '{table_id}' not found.", status_code=404, code="table_not_found")
    meta_path.unlink(missing_ok=True)
    parquet_path.unlink(missing_ok=True)
    for snap in paths["snapshots"].glob(f"{table_id}_v*.parquet"):
        snap.unlink(missing_ok=True)
