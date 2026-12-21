"""Live stream controls (Start / Pause / Stop / Simulate Batch) and authenticated WebSocket endpoint."""

from __future__ import annotations

import asyncio
import json
import logging

import jwt
from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.deps import (
    DEMO_USER_EMAIL,
    get_client_ip,
    get_current_user,
    get_demo_sid,
    require_roles,
)
from app.core.rate_limit import enforce_rate_limit
from app.core.security import decode_token
from app.models.user import User
from app.schemas.platform import SimulateBatchRequest, StreamControlRequest
from app.services.audit_service import record_audit
from app.services.scoring import score_and_persist_transaction, score_transaction_ephemeral
from app.services.serializers import serialize_transaction
from app.services.simulator import generate_synthetic_transaction, live_controller
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["Live Streaming"])
logger = logging.getLogger(__name__)


@router.get("/stream/status", summary="Get live transaction simulator state")
def stream_status(_: User = Depends(get_current_user)) -> dict:
    return live_controller.status_dict()


@router.post("/stream/start", summary="Start real-time simulated transaction stream")
async def start_stream(
    payload: StreamControlRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> dict:
    status_info = await live_controller.start(
        interval_seconds=payload.interval_seconds,
        fraud_rate=payload.fraud_rate,
    )
    record_audit(
        db,
        action="stream.started",
        resource_type="live_stream",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"interval_seconds": status_info["interval_seconds"], "fraud_rate": status_info["fraud_rate"]},
        commit=True,
    )
    return status_info


@router.post("/stream/pause", summary="Pause live transaction stream")
async def pause_stream(
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> dict:
    status_info = await live_controller.pause()
    record_audit(
        db,
        action="stream.paused",
        resource_type="live_stream",
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=True,
    )
    return status_info


@router.post("/stream/stop", summary="Stop live transaction stream")
async def stop_stream(
    request: Request,
    current_user: User = Depends(require_roles("admin", "analyst")),
    db: Session = Depends(get_db),
) -> dict:
    status_info = await live_controller.stop()
    record_audit(
        db,
        action="stream.stopped",
        resource_type="live_stream",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"emitted_count": status_info["emitted_count"], "flagged_count": status_info["flagged_count"]},
        commit=True,
    )
    return status_info


@router.post("/stream/simulate", summary="Generate and score a batch of simulated transactions immediately")
async def simulate_batch(
    payload: SimulateBatchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if current_user.role == "demo":
        enforce_rate_limit(
            request,
            scope="demo_simulate",
            max_requests=10,
            subject=get_demo_sid(current_user),
        )
        demo_count = min(payload.count, 10)
        demo_items = []
        demo_flagged = 0
        for _ in range(demo_count):
            raw = generate_synthetic_transaction(fraud_rate=payload.fraud_rate)
            s = score_transaction_ephemeral(
                db,
                raw,
                source="simulated",
                is_simulated=True,
                actual_label=raw.get("actual_label"),
            )
            demo_items.append(s)
            if s["is_flagged"]:
                demo_flagged += 1
        return {"generated": len(demo_items), "flagged": demo_flagged, "items": demo_items}

    items = []
    flagged = 0
    for _ in range(payload.count):
        raw = generate_synthetic_transaction(fraud_rate=payload.fraud_rate)
        txn = score_and_persist_transaction(
            db,
            raw,
            source="simulated",
            is_simulated=True,
            created_by_id=current_user.id,
            actual_label=raw.get("actual_label"),
            commit=False,
        )
        items.append(txn)
        if txn.is_flagged:
            flagged += 1

    record_audit(
        db,
        action="stream.simulate_batch",
        resource_type="transaction",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"count": payload.count, "flagged": flagged, "is_simulated": True},
        commit=False,
    )
    db.commit()

    serialized_items = []
    for txn in items:
        db.refresh(txn)
        s = serialize_transaction(txn)
        serialized_items.append(s)
        await ws_manager.broadcast({"event": "transaction", "payload": s})
        if s["is_flagged"]:
            await ws_manager.broadcast(
                {
                    "event": "fraud_alert",
                    "payload": {
                        "transaction": s,
                        "case": s["fraud_case"],
                        "message": f"Simulated alert {s['txn_ref']} ({s['risk_level'].upper()}, {s['combined_score']:.1f})",
                    },
                }
            )

    return {"generated": len(serialized_items), "flagged": flagged, "items": serialized_items}


@router.websocket("/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    """Authenticated WebSocket stream using first-message JWT auth (avoids token leakage in URLs)."""
    await websocket.accept()

    token: str | None = None
    try:
        raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
        auth_msg = json.loads(raw_auth)
        if isinstance(auth_msg, dict) and auth_msg.get("type") == "auth":
            raw_tok = auth_msg.get("token")
            if isinstance(raw_tok, str) and raw_tok.strip():
                token = raw_tok.strip()
    except (TimeoutError, json.JSONDecodeError, WebSocketDisconnect):
        token = None

    if not token:
        await websocket.close(code=4401, reason="Missing access token")
        return

    try:
        decoded = decode_token(token, expected_type="access")
        user_id = int(decoded["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        await websocket.close(code=4401, reason="Invalid or expired access token")
        return

    if decoded.get("role") == "demo" and user_id == 0:
        if not get_settings().demo_mode_enabled:
            await websocket.close(code=4403, reason="Demo mode is disabled")
            return
        user_email = DEMO_USER_EMAIL
        user_role = "demo"
    else:
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            if user is None or not user.is_active:
                await websocket.close(code=4403, reason="User inactive or unauthorized")
                return
            if user.role not in ("admin", "analyst"):
                await websocket.close(code=4403, reason="Insufficient role for live stream")
                return
            user_email = user.email
            user_role = user.role
        finally:
            db.close()

    await ws_manager.connect(
        websocket,
        user_id=user_id,
        email=user_email,
        role=user_role,
        already_accepted=True,
    )
    try:
        await websocket.send_json({"event": "connected", "payload": {"user": user_email, "role": user_role}})
        await websocket.send_json({"event": "stream_status", "payload": live_controller.status_dict()})
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        logger.debug("WebSocket closed by client: %s", user_email)
    except Exception as exc:
        logger.warning("WebSocket loop error for %s: %s", user_email, exc)
    finally:
        ws_manager.disconnect(websocket)
