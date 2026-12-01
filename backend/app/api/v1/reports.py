from fastapi import APIRouter, Depends, Response
import pandas as pd

from app.core.security import require_session, sanitize_dataframe_for_csv
from app.models.analytics import GlobalFilterSpec
from app.services.analytics.query_engine import get_parquet_path
from app.services.forecasting.forecaster import _apply_global_filters_df
from app.services.profiling.service import build_table_profile
from app.services.reports.pdf_builder import ReportExportRequest, build_executive_pdf

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}/reports", tags=["reports"])


@router.post("/pdf")
def export_pdf_report(
    session_id: str,
    table_id: str,
    payload: ReportExportRequest,
    _session_id: str = Depends(require_session),
) -> Response:
    pdf_bytes, filename = build_executive_pdf(session_id, table_id, payload)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/csv")
def export_sanitized_csv(
    session_id: str,
    table_id: str,
    filters: GlobalFilterSpec,
    _session_id: str = Depends(require_session),
) -> Response:
    profile = build_table_profile(session_id, table_id)
    pq_path = get_parquet_path(session_id, table_id)
    df = pd.read_parquet(pq_path)
    filtered_df, _, _ = _apply_global_filters_df(df, filters, None)
    safe_df = sanitize_dataframe_for_csv(filtered_df)
    csv_text = safe_df.to_csv(index=False)
    safe_name = "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in profile.display_name)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_export.csv"'},
    )
