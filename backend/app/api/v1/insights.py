from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.insights import (
    InsightsRequest,
    InsightsResponse,
    PeriodCompareRequest,
    PeriodCompareResponse,
)
from app.services.analytics.comparisons import compute_period_comparison_and_pareto
from app.services.insights.engine import generate_smart_insights

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}", tags=["insights"])


@router.post("/compare", response_model=PeriodCompareResponse)
def compare_periods(
    session_id: str,
    table_id: str,
    payload: PeriodCompareRequest,
    _session: dict = Depends(require_session),
) -> PeriodCompareResponse:
    """Compute period-over-period deltas, Pareto 80/20 concentration, and driver associations."""
    return compute_period_comparison_and_pareto(session_id, table_id, payload)


@router.post("/insights", response_model=InsightsResponse)
def get_insights(
    session_id: str,
    table_id: str,
    payload: InsightsRequest,
    _session: dict = Depends(require_session),
) -> InsightsResponse:
    """Generate role-gated Smart Insights with supporting numbers and evidence notes."""
    return generate_smart_insights(session_id, table_id, payload)
