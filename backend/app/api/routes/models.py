"""ML model registry, evaluation metrics comparison, and activation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles
from app.models.ml_model import MLModelRecord
from app.models.user import User
from app.schemas.platform import MLModelResponse
from app.services.audit_service import record_audit
from app.services.ml_service import ml_manager

router = APIRouter(prefix="/models", tags=["ML Models"])


@router.get("", response_model=list[MLModelResponse], summary="Compare all trained ML models and evaluation metrics")
def list_models(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MLModelResponse]:
    models = db.scalars(
        select(MLModelRecord).order_by(desc(MLModelRecord.is_active), desc(MLModelRecord.pr_auc))
    ).all()
    return [MLModelResponse.model_validate(m) for m in models]


@router.post("/{model_key}/activate", response_model=MLModelResponse, summary="Switch active scoring ML model (Admin only)")
def activate_model(
    model_key: str,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> MLModelResponse:
    target = db.scalar(select(MLModelRecord).where(MLModelRecord.model_key == model_key))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")

    all_models = db.scalars(select(MLModelRecord)).all()
    for m in all_models:
        m.is_active = m.model_key == model_key

    record_audit(
        db,
        action="model.activated",
        resource_type="ml_model",
        resource_id=target.model_key,
        actor=admin,
        ip_address=get_client_ip(request),
        details={"name": target.name, "version": target.version, "pr_auc": target.pr_auc},
        commit=False,
    )
    db.commit()
    db.refresh(target)
    return MLModelResponse.model_validate(target)


@router.post("/sync", response_model=list[MLModelResponse], summary="Reload model registry from trained artifacts (Admin only)")
def sync_models(
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[MLModelResponse]:
    synced = ml_manager.sync_registry_to_db(db, force_reload=True)
    if not synced:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No model_registry.json found in ml/artifacts. Run python -m ml.train first.",
        )
    record_audit(
        db,
        action="model.registry_synced",
        resource_type="ml_model",
        resource_id="registry",
        actor=admin,
        ip_address=get_client_ip(request),
        details={"models_count": len(synced)},
        commit=True,
    )
    return [MLModelResponse.model_validate(m) for m in synced]
