import io

from fastapi import APIRouter, Depends, Response
import pandas as pd

from app.core.security import require_session, sanitize_dataframe_for_csv
from app.models.analytics import (
    CorrelationMatrixResponse,
    CsvExportRequest,
    ExplorerQueryRequest,
    ExplorerQueryResponse,
    GlobalFilterSpec,
    OverviewAnalyticsResponse,
)
from app.services.analytics.domain_kpis import compute_overview_analytics
from app.services.analytics.explorer_engine import (
    compute_correlations_and_distributions,
    run_explorer_query,
)

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}", tags=["analytics"])


@router.post("/overview", response_model=OverviewAnalyticsResponse)
def get_overview_analytics(
    session_id: str,
    table_id: str,
    filters: GlobalFilterSpec,
    _session: dict = Depends(require_session),
) -> OverviewAnalyticsResponse:
    """Compute domain-adaptive KPIs, filter facets, and overview charts using DuckDB."""
    return compute_overview_analytics(session_id, table_id, filters)


@router.post("/query", response_model=ExplorerQueryResponse)
def query_table_explorer(
    session_id: str,
    table_id: str,
    payload: ExplorerQueryRequest,
    _session: dict = Depends(require_session),
) -> ExplorerQueryResponse:
    """Execute paginated grid, group-by, or pivot queries over session Parquet."""
    return run_explorer_query(session_id, table_id, payload)


@router.post("/correlations", response_model=CorrelationMatrixResponse)
def get_correlations(
    session_id: str,
    table_id: str,
    filters: GlobalFilterSpec,
    _session: dict = Depends(require_session),
) -> CorrelationMatrixResponse:
    """Compute numeric Pearson correlation matrix and distribution histograms."""
    return compute_correlations_and_distributions(session_id, table_id, filters.model_dump())


@router.post("/export/csv")
def export_query_csv(
    session_id: str,
    table_id: str,
    payload: CsvExportRequest,
    _session: dict = Depends(require_session),
) -> Response:
    """Export filtered raw or aggregated/pivoted results as formula-injection-safe CSV."""
    res = run_explorer_query(
        session_id,
        table_id,
        payload.query,
        export_unlimited=payload.export_all_filtered and payload.query.mode == "raw",
    )
    df = pd.DataFrame(res.rows, columns=res.columns)
    safe_df = sanitize_dataframe_for_csv(df)

    csv_buf = io.StringIO()
    safe_df.to_csv(csv_buf, index=False)

    filename = f"datalens_{table_id}_{res.mode}.csv"
    return Response(
        content=csv_buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
