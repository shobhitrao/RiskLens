"""Configurable risk thresholds and fraud rule engine settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, get_current_user, require_roles
from app.models.rule import FraudRule
from app.models.user import User
from app.schemas.platform import (
    FraudRuleResponse,
    FraudRuleUpdateRequest,
    RiskSettingsResponse,
    RiskSettingsUpdateRequest,
)
from app.services.audit_service import record_audit
from app.services.scoring import get_risk_settings

router = APIRouter(prefix="/settings", tags=["Settings & Rules"])


@router.get("/risk", response_model=RiskSettingsResponse, summary="Get risk thresholds and hybrid scoring configuration")
def read_risk_settings(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskSettingsResponse:
    return RiskSettingsResponse.model_validate(get_risk_settings(db))


@router.put("/risk", response_model=RiskSettingsResponse, summary="Update risk thresholds and scoring weights (Admin only)")
def update_risk_settings(
    payload: RiskSettingsUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> RiskSettingsResponse:
    settings = get_risk_settings(db)
    new_med = payload.medium_risk_threshold if payload.medium_risk_threshold is not None else settings.medium_risk_threshold
    new_high = payload.high_risk_threshold if payload.high_risk_threshold is not None else settings.high_risk_threshold
    if new_med >= new_high:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="medium_risk_threshold must be strictly less than high_risk_threshold",
        )

    changes: dict = {}
    for field_name in (
        "medium_risk_threshold",
        "high_risk_threshold",
        "ml_weight",
        "auto_create_case_for_high",
        "auto_flag_on_ml_threshold",
        "live_interval_seconds",
        "live_fraud_rate",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            changes[field_name] = {"from": getattr(settings, field_name), "to": val}
            setattr(settings, field_name, val)

    if payload.clear_ml_threshold_override:
        changes["ml_threshold_override"] = {"from": settings.ml_threshold_override, "to": None}
        settings.ml_threshold_override = None
    elif payload.ml_threshold_override is not None:
        changes["ml_threshold_override"] = {"from": settings.ml_threshold_override, "to": payload.ml_threshold_override}
        settings.ml_threshold_override = payload.ml_threshold_override

    record_audit(
        db,
        action="settings.risk_updated",
        resource_type="risk_settings",
        resource_id="1",
        actor=admin,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()
    db.refresh(settings)
    return RiskSettingsResponse.model_validate(settings)


@router.get("/rules", response_model=list[FraudRuleResponse], summary="List configurable fraud detection rules")
def list_rules(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FraudRuleResponse]:
    rules = db.scalars(select(FraudRule).order_by(FraudRule.id.asc())).all()
    return [FraudRuleResponse.model_validate(r) for r in rules]


@router.patch("/rules/{rule_id}", response_model=FraudRuleResponse, summary="Update fraud rule weight, params, or enabled state (Admin only)")
def update_rule(
    rule_id: int,
    payload: FraudRuleUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> FraudRuleResponse:
    rule = db.get(FraudRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")

    changes: dict = {}
    if payload.points is not None:
        changes["points"] = {"from": rule.points, "to": payload.points}
        rule.points = payload.points
    if payload.is_enabled is not None:
        changes["is_enabled"] = {"from": rule.is_enabled, "to": payload.is_enabled}
        rule.is_enabled = payload.is_enabled
    if payload.params is not None:
        changes["params"] = payload.params
        rule.params = payload.params

    record_audit(
        db,
        action="rule.updated",
        resource_type="fraud_rule",
        resource_id=rule.code,
        actor=admin,
        ip_address=get_client_ip(request),
        details=changes,
        commit=False,
    )
    db.commit()
    db.refresh(rule)
    return FraudRuleResponse.model_validate(rule)
