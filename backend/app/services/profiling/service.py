import json
from pathlib import Path

import pandas as pd

from app.core.exceptions import DataLensError
from app.models.common import AuditMetadata
from app.models.schema import (
    DomainDetection,
    MappingUpdateRequest,
    TableProfileResponse,
)
from app.services.ingestion.session_store import get_session_paths, get_table_summary
from app.services.profiling.capabilities import compute_capabilities
from app.services.profiling.profiler import profile_dataframe
from app.services.profiling.quality import compute_quality_score
from app.services.profiling.semantic import DOMAIN_LABELS, infer_domain


def _mapping_path(session_id: str, table_id: str) -> Path:
    paths = get_session_paths(session_id)
    return paths["metadata"] / f"{table_id}_mapping.json"


def load_mapping_overrides(session_id: str, table_id: str) -> dict:
    path = _mapping_path(session_id, table_id)
    if not path.exists():
        return {"domain_override": None, "columns": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_mapping_overrides(session_id: str, table_id: str, payload: MappingUpdateRequest) -> dict:
    current = load_mapping_overrides(session_id, table_id)
    if payload.domain_override is not None:
        current["domain_override"] = payload.domain_override
    col_map = current.setdefault("columns", {})
    for ov in payload.column_overrides:
        entry = col_map.get(ov.column_name, {})
        if ov.physical_type is not None:
            entry["physical_type"] = ov.physical_type
        if ov.semantic_role is not None:
            entry["semantic_role"] = ov.semantic_role
        col_map[ov.column_name] = entry

    _mapping_path(session_id, table_id).write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def build_table_profile(session_id: str, table_id: str) -> TableProfileResponse:
    """Load processed Parquet + mapping overrides and return full profile, quality, and capabilities."""
    summary = get_table_summary(session_id, table_id)
    paths = get_session_paths(session_id)
    parquet_path = paths["processed"] / f"{table_id}.parquet"
    if not parquet_path.exists():
        raise DataLensError(f"Processed data for '{table_id}' was not found.", status_code=404, code="table_not_found")

    df = pd.read_parquet(parquet_path)
    overrides = load_mapping_overrides(session_id, table_id)

    columns = profile_dataframe(df, summary, column_overrides=overrides.get("columns", {}))

    if overrides.get("domain_override"):
        dom_key = overrides["domain_override"]
        domain_info = DomainDetection(
            domain=dom_key,
            label=DOMAIN_LABELS.get(dom_key, dom_key),
            confidence=1.0,
            user_overridden=True,
            matched_signals=["user_override"],
        )
    else:
        domain_info = infer_domain([(c.name, c.physical_type, c.semantic_role) for c in columns])

    quality = compute_quality_score(df, columns, summary)
    capabilities = compute_capabilities(len(df), columns, domain_info)

    return TableProfileResponse(
        table_id=summary.table_id,
        display_name=summary.display_name,
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        is_demo_data=summary.is_demo_data,
        domain=domain_info,
        quality=quality,
        capabilities=capabilities,
        columns=columns,
        meta=AuditMetadata(
            session_id=session_id,
            table_id=table_id,
            rows_used=int(len(df)),
            total_rows=int(len(df)),
            columns_used=[c.name for c in columns],
            calculation_description=(
                "Computed column statistics, weighted Data Quality Score (0.35*Completeness + "
                "0.25*Uniqueness + 0.25*Validity + 0.15*Consistency), semantic inference, and capability matrix."
            ),
            is_demo_data=summary.is_demo_data,
        ),
    )
