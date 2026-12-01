from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.forecasting import ForecastRequest, ForecastResponse
from app.services.forecasting.forecaster import run_forecast

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}/forecast", tags=["forecasting"])


@router.post("", response_model=ForecastResponse)
def generate_forecast(
    session_id: str,
    table_id: str,
    payload: ForecastRequest,
    _session_id: str = Depends(require_session),
) -> ForecastResponse:
    return run_forecast(
        session_id=session_id,
        table_id=table_id,
        date_column=payload.date_column,
        metric_column=payload.metric_column,
        frequency=payload.frequency,
        horizon=payload.horizon,
        filters=payload.filters,
    )
