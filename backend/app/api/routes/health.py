"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.scoring import get_active_model

router = APIRouter(tags=["Health"])


@router.get("/health", summary="API and database health check")
def health_check(db: Session = Depends(get_db)) -> dict:
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    cfg = get_settings()
    if cfg.app_env.lower() == "production":
        return {
            "status": "ok" if db_ok else "degraded",
            "service": cfg.app_name,
        }

    active = get_active_model(db) if db_ok else None
    return {
        "status": "ok" if db_ok else "degraded",
        "service": cfg.app_name,
        "environment": cfg.app_env,
        "database_dialect": "sqlite" if cfg.is_sqlite else "postgresql",
        "database_connected": db_ok,
        "active_model": active.model_key if active else None,
        "dataset_source": active.dataset_source if active else None,
    }
