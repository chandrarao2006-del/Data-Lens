from fastapi import APIRouter, Depends

from app.core.security import require_session
from app.models.entity import (
    ClusterRequest,
    ClusterResponse,
    EntityOverviewRequest,
    EntityOverviewResponse,
    SupervisedRequest,
    SupervisedResponse,
)
from app.services.entity.ml_studio import run_clustering, run_supervised_baseline
from app.services.entity.rfm_cohort import compute_entity_overview

router = APIRouter(prefix="/sessions/{session_id}/tables/{table_id}", tags=["entities_ml"])


@router.post("/entities/overview", response_model=EntityOverviewResponse)
def entity_overview(
    session_id: str,
    table_id: str,
    payload: EntityOverviewRequest,
    _session_id: str = Depends(require_session),
) -> EntityOverviewResponse:
    return compute_entity_overview(
        session_id=session_id,
        table_id=table_id,
        entity_column=payload.entity_column,
        date_column=payload.date_column,
        metric_column=payload.metric_column,
        filters=payload.filters,
    )


@router.post("/ml/cluster", response_model=ClusterResponse)
def ml_cluster(
    session_id: str,
    table_id: str,
    payload: ClusterRequest,
    _session_id: str = Depends(require_session),
) -> ClusterResponse:
    return run_clustering(
        session_id=session_id,
        table_id=table_id,
        feature_columns=payload.feature_columns,
        n_clusters=payload.n_clusters,
        filters=payload.filters,
    )


@router.post("/ml/supervised", response_model=SupervisedResponse)
def ml_supervised(
    session_id: str,
    table_id: str,
    payload: SupervisedRequest,
    _session_id: str = Depends(require_session),
) -> SupervisedResponse:
    return run_supervised_baseline(
        session_id=session_id,
        table_id=table_id,
        target_column=payload.target_column,
        feature_columns=payload.feature_columns,
        test_size=payload.test_size,
        filters=payload.filters,
    )
