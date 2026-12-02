from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    assistant,
    cleaning,
    entity,
    forecasting,
    health,
    insights,
    presets,
    relationships,
    reports,
    schema,
    sessions,
    upload,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(sessions.router)
api_router.include_router(upload.router)
api_router.include_router(schema.router)
api_router.include_router(cleaning.router)
api_router.include_router(relationships.router)
api_router.include_router(analytics.router)
api_router.include_router(insights.router)
api_router.include_router(assistant.status_router)
api_router.include_router(assistant.router)
api_router.include_router(forecasting.router)
api_router.include_router(entity.router)
api_router.include_router(reports.router)
api_router.include_router(presets.router)
