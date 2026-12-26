"""Root API router assembling all RiskLens v1 routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    alerts,
    audit,
    auth,
    batch,
    dashboard,
    health,
    intelligence,
    models,
    preview,
    reports,
    sandbox,
    settings,
    stream,
    transactions,
    users,
    watchlist,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(preview.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(transactions.router)
api_router.include_router(alerts.router)
api_router.include_router(models.router)
api_router.include_router(batch.router)
api_router.include_router(reports.router)
api_router.include_router(settings.router)
api_router.include_router(users.router)
api_router.include_router(audit.router)
api_router.include_router(stream.router)
api_router.include_router(watchlist.router)
api_router.include_router(intelligence.router)
api_router.include_router(sandbox.router)
