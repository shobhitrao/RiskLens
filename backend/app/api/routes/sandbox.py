"""F11: Sandbox event ingestion API (with idempotency), API key management, and signed webhook deliveries."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_client_ip, require_roles
from app.core.rate_limit import enforce_rate_limit
from app.models.extensions import SandboxApiKey, WebhookDelivery, WebhookEndpoint
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.transactions import TransactionAnalyzeRequest, TransactionResponse
from app.services.audit_service import record_audit
from app.services.scoring import score_and_persist_transaction
from app.services.serializers import serialize_transaction

router = APIRouter(prefix="/sandbox", tags=["Sandbox API & Webhooks"])


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class WebhookCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=4, max_length=500)
    events: list[str] = Field(default_factory=lambda: ["fraud_alert", "case_opened"])


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def sign_webhook_payload(secret: str, timestamp: str, body_bytes: bytes) -> str:
    msg = f"{timestamp}.".encode() + body_bytes
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_webhook_signature(secret: str, timestamp: str, body_bytes: bytes, signature: str, max_skew_sec: int = 300) -> bool:
    try:
        ts_val = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts_val) > max_skew_sec:
        return False
    expected = sign_webhook_payload(secret, timestamp, body_bytes)
    return hmac.compare_digest(expected, signature)


@router.get("/api-keys", summary="List workspace sandbox API keys (Admin/Analyst)")
def list_api_keys(
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(SandboxApiKey)
        .where(SandboxApiKey.workspace_id == current_user.workspace_id)
        .order_by(desc(SandboxApiKey.created_at))
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "key_prefix": r.key_prefix,
            "is_active": r.is_active,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/api-keys", status_code=status.HTTP_201_CREATED, summary="Create a workspace-scoped sandbox API key")
def create_api_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_key = f"rl_sbx_{secrets.token_urlsafe(24)}"
    rec = SandboxApiKey(
        workspace_id=current_user.workspace_id,
        name=payload.name.strip(),
        key_prefix=raw_key[:14],
        key_hash=_hash_key(raw_key),
        is_active=True,
        created_by_id=current_user.id,
    )
    db.add(rec)
    record_audit(
        db,
        action="sandbox.api_key_created",
        resource_type="sandbox_api_key",
        resource_id=rec.key_prefix,
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(rec)
    return {
        "id": rec.id,
        "name": rec.name,
        "key_prefix": rec.key_prefix,
        "api_key": raw_key,  # Returned once at creation
        "created_at": rec.created_at.isoformat(),
    }


@router.get("/webhooks", summary="List configured test webhook endpoints")
def list_webhooks(
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WebhookEndpoint).where(WebhookEndpoint.workspace_id == current_user.workspace_id)
    ).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "url": r.url,
            "events": r.events,
            "is_active": r.is_active,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/webhooks", status_code=status.HTTP_201_CREATED, summary="Register a test webhook receiver")
def create_webhook(
    payload: WebhookCreateRequest,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    secret = f"whsec_{secrets.token_hex(16)}"
    ep = WebhookEndpoint(
        workspace_id=current_user.workspace_id,
        name=payload.name.strip(),
        url=payload.url.strip(),
        signing_secret=secret,
        events=payload.events,
        is_active=True,
    )
    db.add(ep)
    db.commit()
    db.refresh(ep)
    return {
        "id": ep.id,
        "name": ep.name,
        "url": ep.url,
        "signing_secret": secret,
        "events": ep.events,
    }


@router.get("/webhooks/deliveries", summary="List signed webhook delivery logs")
def list_webhook_deliveries(
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(WebhookDelivery)
        .where(WebhookDelivery.workspace_id == current_user.workspace_id)
        .order_by(desc(WebhookDelivery.created_at))
        .limit(50)
    ).all()
    return [
        {
            "id": d.id,
            "endpoint_id": d.endpoint_id,
            "event_type": d.event_type,
            "status": d.status,
            "attempts": d.attempts,
            "response_code": d.response_code,
            "last_error": d.last_error,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/events", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED, summary="Ingest an external sandbox event with idempotency")
def ingest_sandbox_event(
    payload: TransactionAnalyzeRequest,
    request: Request,
    x_risklens_key: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> TransactionResponse:
    if not x_risklens_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-RiskLens-Key header")

    key_rec = db.scalar(
        select(SandboxApiKey).where(
            SandboxApiKey.key_hash == _hash_key(x_risklens_key.strip()),
            SandboxApiKey.is_active.is_(True),
        )
    )
    if key_rec is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or inactive sandbox API key")

    enforce_rate_limit(request, scope="sandbox_ingest", max_requests=60, subject=key_rec.workspace_id)

    if idempotency_key:
        existing = db.scalar(
            select(Transaction).where(
                Transaction.workspace_id == key_rec.workspace_id,
                Transaction.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if round(float(existing.amount), 2) != round(float(payload.amount), 2) or existing.tx_type != payload.type:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key reused with conflicting transaction payload",
                )
            return TransactionResponse.model_validate(serialize_transaction(existing))

    data = payload.model_dump()
    data["idempotency_key"] = idempotency_key
    txn = score_and_persist_transaction(
        db,
        data,
        source="external_api",
        is_simulated=True,
        workspace_id=key_rec.workspace_id,
        visibility="private",
        commit=False,
    )

    if txn.is_flagged:
        endpoints = db.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.workspace_id == key_rec.workspace_id,
                WebhookEndpoint.is_active.is_(True),
            )
        ).all()
        for ep in endpoints:
            if "fraud_alert" in (ep.events or []):
                event_payload = {
                    "event_id": uuid.uuid4().hex,
                    "event_type": "fraud_alert",
                    "txn_ref": txn.txn_ref,
                    "combined_score": txn.combined_score,
                    "risk_level": txn.risk_level,
                }
                body_bytes = json.dumps(event_payload, sort_keys=True).encode("utf-8")
                ts = str(int(time.time()))
                sig = sign_webhook_payload(ep.signing_secret, ts, body_bytes)
                # Local sandbox delivery simulation (no external network call during dev)
                db.add(
                    WebhookDelivery(
                        endpoint_id=ep.id,
                        workspace_id=key_rec.workspace_id,
                        event_type="fraud_alert",
                        payload={**event_payload, "signature_preview": sig[:16]},
                        status="delivered",
                        attempts=1,
                        response_code=200,
                    )
                )

    db.commit()
    db.refresh(txn)
    return TransactionResponse.model_validate(serialize_transaction(txn))
