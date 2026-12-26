"""Synthetic transaction generator and async live-streaming controller."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import random
from datetime import UTC, datetime
from typing import Any

from app.core.database import SessionLocal
from app.services.intelligence import CITY_COORDS
from app.services.scoring import get_risk_settings, score_and_persist_transaction
from app.services.serializers import serialize_transaction
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

RECURRING_CUSTOMERS = [f"C1000{i:02d}" for i in range(1, 26)]
RECURRING_DEVICES = [f"DEV-{100 + i}" for i in range(1, 16)]

USUAL_CITIES = ["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Pune", "Chennai"]
UNUSUAL_CITIES = ["London", "Dubai", "Singapore", "Frankfurt", "Lagos", "Toronto"]
REGULAR_MERCHANTS = [
    "BigBasket Retail",
    "IndiGo Airlines",
    "Apollo Pharmacy",
    "Swiggy Foods",
    "Tata Power Utility",
    "Croma Electronics",
]
UNFAMILIAR_MERCHANTS = [
    "GlobalCrypto Exchange",
    "Offshore Wire Desk",
    "Apex Digital Voucher",
    "FastRemit Holdings",
    "Unknown Merchant Terminal",
]


def generate_synthetic_transaction(fraud_rate: float = 0.14, step: int | None = None) -> dict[str, Any]:
    """Generate a single realistic PaySim + contextual transaction clearly flagged as simulated."""
    is_fraud = random.random() < fraud_rate
    usual_city = random.choice(USUAL_CITIES)
    usual_amount = round(random.uniform(1200, 6500), 2)
    current_step = step if step is not None else random.randint(1, 720)

    if is_fraud:
        tx_type = random.choice(["TRANSFER", "CASH_OUT"])
        bal_org = round(random.uniform(28_000, 260_000), 2)
        drain = random.random() < 0.78
        amount = round(bal_org * random.uniform(0.86, 1.0), 2) if drain else round(bal_org * random.uniform(0.45, 0.8), 2)
        new_org = 0.0 if drain else round(max(0.0, bal_org - amount), 2)
        bal_dest = 0.0 if random.random() < 0.6 else round(random.uniform(1_000, 20_000), 2)
        new_dest = 0.0 if (tx_type == "TRANSFER" and random.random() < 0.55) else round(bal_dest + amount, 2)
        hour = random.choice([0, 1, 2, 3, 4, 5, 22, 23])
        location = random.choice(UNUSUAL_CITIES) if random.random() < 0.85 else usual_city
        device = "unknown" if random.random() < 0.85 else "recognized"
        txns_10m = random.randint(5, 11) if random.random() < 0.8 else random.randint(2, 4)
        merchant_fam = "unfamiliar" if random.random() < 0.85 else "regular"
        merchant_name = random.choice(UNFAMILIAR_MERCHANTS)
        name_dest = f"C{random.randint(100000000, 999999999)}"
    else:
        tx_type = random.choices(
            ["PAYMENT", "CASH_IN", "TRANSFER", "CASH_OUT", "DEBIT"],
            weights=[0.38, 0.22, 0.14, 0.18, 0.08],
            k=1,
        )[0]
        hour = random.randint(8, 21)
        if tx_type == "PAYMENT":
            amount = round(max(250.0, usual_amount * random.uniform(0.35, 1.65)), 2)
            bal_org = round(amount * random.uniform(2.5, 15.0), 2)
            new_org = round(max(0.0, bal_org - amount), 2)
            bal_dest = 0.0
            new_dest = 0.0
            name_dest = f"M{random.randint(100000000, 999999999)}"
            merchant_name = random.choice(REGULAR_MERCHANTS)
        elif tx_type == "CASH_IN":
            amount = round(random.uniform(2_000, 35_000), 2)
            bal_org = round(random.uniform(5_000, 90_000), 2)
            new_org = round(bal_org + amount, 2)
            bal_dest = round(amount + random.uniform(10_000, 120_000), 2)
            new_dest = round(max(0.0, bal_dest - amount), 2)
            name_dest = f"C{random.randint(100000000, 999999999)}"
            merchant_name = "ATM / Cash Deposit Branch"
        else:
            amount = round(max(500.0, usual_amount * random.uniform(0.4, 2.2)), 2)
            bal_org = round(amount * random.uniform(1.8, 12.0), 2)
            new_org = round(max(0.0, bal_org - amount), 2)
            bal_dest = round(random.uniform(15_000, 150_000), 2)
            new_dest = round(bal_dest + amount, 2)
            name_dest = f"C{random.randint(100000000, 999999999)}"
            merchant_name = random.choice(REGULAR_MERCHANTS)
        location = usual_city if random.random() < 0.94 else random.choice(UNUSUAL_CITIES)
        device = "recognized" if random.random() < 0.95 else "unknown"
        txns_10m = random.randint(1, 3)
        merchant_fam = "regular" if random.random() < 0.92 else "unfamiliar"

    adjusted_step = (current_step // 24) * 24 + hour
    orig_cust = random.choice(RECURRING_CUSTOMERS)
    dev_id = f"DEV-UNK-{random.randint(100, 999)}" if device == "unknown" else RECURRING_DEVICES[hash(orig_cust) % len(RECURRING_DEVICES)]
    lat, lon = CITY_COORDS.get(location.lower(), (None, None))
    return {
        "step": max(1, adjusted_step),
        "hour_of_day": hour,
        "type": tx_type,
        "amount": amount,
        "nameOrig": orig_cust,
        "oldbalanceOrg": bal_org,
        "newbalanceOrig": new_org,
        "nameDest": name_dest,
        "oldbalanceDest": bal_dest,
        "newbalanceDest": new_dest,
        "currency": "INR",
        "usual_amount": usual_amount,
        "location": location,
        "usual_location": usual_city,
        "device_type": device,
        "device_id": dev_id,
        "latitude": lat,
        "longitude": lon,
        "location_quality": "city_centroid" if lat is not None else "unknown",
        "txns_last_10m": txns_10m,
        "merchant_familiarity": merchant_fam,
        "merchant_name": merchant_name,
        "actual_label": 1 if is_fraud else 0,
    }


class LiveStreamController:
    """Manages Start / Pause / Stop lifecycle for simulated transaction WebSocket streaming."""

    def __init__(self) -> None:
        self.state: str = "stopped"  # stopped | running | paused
        self.interval_seconds: float = 2.0
        self.fraud_rate: float = 0.14
        self.emitted_count: int = 0
        self.flagged_count: int = 0
        self.started_at: str | None = None
        self.last_event_at: str | None = None
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    def status_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "interval_seconds": self.interval_seconds,
            "fraud_rate": self.fraud_rate,
            "emitted_count": self.emitted_count,
            "flagged_count": self.flagged_count,
            "connected_clients": ws_manager.active_count,
            "started_at": self.started_at,
            "last_event_at": self.last_event_at,
            "is_simulated": True,
        }

    async def start(
        self,
        interval_seconds: float | None = None,
        fraud_rate: float | None = None,
    ) -> dict[str, Any]:
        async with self._lock:
            if interval_seconds is not None:
                self.interval_seconds = float(interval_seconds)
            if fraud_rate is not None:
                self.fraud_rate = float(fraud_rate)
            else:
                db = SessionLocal()
                try:
                    rs = get_risk_settings(db)
                    if interval_seconds is None:
                        self.interval_seconds = float(rs.live_interval_seconds)
                    self.fraud_rate = float(rs.live_fraud_rate)
                finally:
                    db.close()

            if self.state == "stopped":
                self.emitted_count = 0
                self.flagged_count = 0
                self.started_at = datetime.now(UTC).isoformat()

            self.state = "running"
            if self._task is None or self._task.done():
                self._task = asyncio.create_task(self._loop())

        await ws_manager.broadcast({"event": "stream_status", "payload": self.status_dict()})
        return self.status_dict()

    async def pause(self) -> dict[str, Any]:
        async with self._lock:
            if self.state == "running":
                self.state = "paused"
        await ws_manager.broadcast({"event": "stream_status", "payload": self.status_dict()})
        return self.status_dict()

    async def stop(self) -> dict[str, Any]:
        async with self._lock:
            self.state = "stopped"
            task = self._task
            self._task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await ws_manager.broadcast({"event": "stream_status", "payload": self.status_dict()})
        return self.status_dict()

    async def _emit_once(self) -> None:
        raw = generate_synthetic_transaction(fraud_rate=self.fraud_rate)
        db = SessionLocal()
        try:
            txn = score_and_persist_transaction(
                db,
                raw,
                source="simulated",
                is_simulated=True,
                actual_label=raw.get("actual_label"),
                commit=True,
            )
            payload = serialize_transaction(txn)
        finally:
            db.close()

        self.emitted_count += 1
        if payload["is_flagged"]:
            self.flagged_count += 1
        self.last_event_at = datetime.now(UTC).isoformat()

        await ws_manager.broadcast({"event": "transaction", "payload": payload})
        if payload["is_flagged"]:
            await ws_manager.broadcast(
                {
                    "event": "fraud_alert",
                    "payload": {
                        "transaction": payload,
                        "case": payload["fraud_case"],
                        "message": f"Flagged {payload['txn_ref']} ({payload['risk_level'].upper()} risk, score {payload['combined_score']:.1f})",
                    },
                }
            )

    async def _loop(self) -> None:
        try:
            while self.state in ("running", "paused"):
                if self.state == "running":
                    try:
                        await self._emit_once()
                    except Exception:
                        logger.exception("Error emitting simulated transaction")
                await asyncio.sleep(max(0.5, self.interval_seconds))
        except asyncio.CancelledError:
            logger.info("Live transaction stream loop cancelled")


live_controller = LiveStreamController()
