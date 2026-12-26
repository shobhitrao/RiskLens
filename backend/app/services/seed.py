"""Idempotent database seeding for initial boot (users, rules, settings, ML registry, starter simulated txns)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.rule import FraudRule
from app.models.settings import RiskSettings
from app.models.transaction import Transaction
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.ml_service import ml_manager
from app.services.rule_engine import DEFAULT_RULES
from app.services.scoring import score_and_persist_transaction

logger = logging.getLogger(__name__)

# Matches the prototype scenarios cleanly (clearly labeled simulated!)
STARTER_TRANSACTIONS = [
    {"txn_ref": "TXN-1001", "type": "PAYMENT", "amount": 2500, "usual_amount": 3000, "oldbalanceOrg": 48000, "oldbalanceDest": 0, "nameDest": "M104400101", "hour_of_day": 14, "location": "Delhi", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "BigBasket Retail", "actual_label": 0},
    {"txn_ref": "TXN-1002", "type": "PAYMENT", "amount": 1200, "usual_amount": 2500, "oldbalanceOrg": 31000, "oldbalanceDest": 0, "nameDest": "M104400202", "hour_of_day": 11, "location": "Delhi", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "Apollo Pharmacy", "actual_label": 0},
    {"txn_ref": "TXN-1003", "type": "TRANSFER", "amount": 45000, "usual_amount": 3200, "oldbalanceOrg": 45000, "newbalanceOrig": 0, "oldbalanceDest": 0, "newbalanceDest": 0, "nameDest": "C904400303", "hour_of_day": 2, "location": "London", "usual_location": "Delhi", "device_type": "unknown", "txns_last_10m": 6, "merchant_familiarity": "unfamiliar", "merchant_name": "Offshore Wire Desk", "actual_label": 1},
    {"txn_ref": "TXN-1004", "type": "PAYMENT", "amount": 700, "usual_amount": 1800, "oldbalanceOrg": 22500, "oldbalanceDest": 0, "nameDest": "M104400404", "hour_of_day": 16, "location": "Delhi", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "Swiggy Foods", "actual_label": 0},
    {"txn_ref": "TXN-1005", "type": "TRANSFER", "amount": 9000, "usual_amount": 3000, "oldbalanceOrg": 62000, "oldbalanceDest": 15000, "nameDest": "C904400505", "hour_of_day": 19, "location": "London", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 2, "merchant_familiarity": "regular", "merchant_name": "IndiGo Airlines", "actual_label": 0},
    {"txn_ref": "TXN-1006", "type": "CASH_IN", "amount": 4200, "usual_amount": 3500, "oldbalanceOrg": 19000, "oldbalanceDest": 84000, "nameDest": "C904400606", "hour_of_day": 15, "location": "Delhi", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "Branch Cash Deposit", "actual_label": 0},
    {"txn_ref": "TXN-1007", "type": "CASH_OUT", "amount": 85000, "usual_amount": 3000, "oldbalanceOrg": 85000, "newbalanceOrig": 0, "oldbalanceDest": 0, "newbalanceDest": 0, "nameDest": "C904400707", "hour_of_day": 3, "location": "London", "usual_location": "Delhi", "device_type": "unknown", "txns_last_10m": 8, "merchant_familiarity": "unfamiliar", "merchant_name": "FastRemit Holdings", "actual_label": 1},
    {"txn_ref": "TXN-1008", "type": "PAYMENT", "amount": 1800, "usual_amount": 2800, "oldbalanceOrg": 38400, "oldbalanceDest": 0, "nameDest": "M104400808", "hour_of_day": 13, "location": "Delhi", "usual_location": "Delhi", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "Croma Electronics", "actual_label": 0},
    {"txn_ref": "TXN-1009", "type": "CASH_OUT", "amount": 112000, "usual_amount": 4500, "oldbalanceOrg": 118000, "newbalanceOrig": 0, "oldbalanceDest": 0, "newbalanceDest": 112000, "nameDest": "C904400909", "hour_of_day": 1, "location": "Dubai", "usual_location": "Mumbai", "device_type": "unknown", "txns_last_10m": 7, "merchant_familiarity": "unfamiliar", "merchant_name": "GlobalCrypto Exchange", "actual_label": 1},
    {"txn_ref": "TXN-1010", "type": "DEBIT", "amount": 3400, "usual_amount": 3000, "oldbalanceOrg": 51000, "oldbalanceDest": 29000, "nameDest": "C904401010", "hour_of_day": 10, "location": "Mumbai", "usual_location": "Mumbai", "device_type": "recognized", "txns_last_10m": 1, "merchant_familiarity": "regular", "merchant_name": "Tata Power Utility", "actual_label": 0},
    {"txn_ref": "TXN-1011", "type": "TRANSFER", "amount": 24000, "usual_amount": 5000, "oldbalanceOrg": 140000, "oldbalanceDest": 22000, "nameDest": "C904401111", "hour_of_day": 23, "location": "Bengaluru", "usual_location": "Bengaluru", "device_type": "unknown", "txns_last_10m": 3, "merchant_familiarity": "unfamiliar", "merchant_name": "Apex Digital Voucher", "actual_label": 0},
    {"txn_ref": "TXN-1012", "type": "PAYMENT", "amount": 5200, "usual_amount": 4000, "oldbalanceOrg": 77000, "oldbalanceDest": 0, "nameDest": "M104401212", "hour_of_day": 18, "location": "Hyderabad", "usual_location": "Hyderabad", "device_type": "recognized", "txns_last_10m": 2, "merchant_familiarity": "regular", "merchant_name": "BigBasket Retail", "actual_label": 0},
]


def seed_database(db: Session) -> None:
    app_settings = get_settings()

    # 1. Singleton risk settings
    if db.get(RiskSettings, 1) is None:
        db.add(
            RiskSettings(
                id=1,
                live_interval_seconds=app_settings.live_stream_interval_seconds,
                live_fraud_rate=app_settings.live_stream_default_fraud_rate,
            )
        )
        db.commit()

    # 2. Default configurable fraud rules
    existing_codes = set(db.scalars(select(FraudRule.code)).all())
    added_rules = False
    for rule_def in DEFAULT_RULES:
        if rule_def["code"] not in existing_codes:
            db.add(FraudRule(**rule_def))
            added_rules = True
    if added_rules:
        db.commit()

    # 3. Sync ML model registry from real trained artifacts
    ml_manager.sync_registry_to_db(db, force_reload=True)

    # 4. Seed initial Admin & Analyst users (idempotent)
    if app_settings.seed_demo_data:
        is_prod = app_settings.app_env.lower() == "production"
        has_default_pw = (
            app_settings.seed_admin_password == "ChangeMeAdmin!123"
            or app_settings.seed_analyst_password == "ChangeMeAnalyst!123"
        )
        if is_prod and has_default_pw:
            logger.warning(
                "Skipping default user seeding in production because default demo passwords are configured."
            )
        else:
            admin_email = app_settings.seed_admin_email.lower()
            if db.scalar(select(User).where(User.email == admin_email)) is None:
                db.add(
                    User(
                        email=admin_email,
                        full_name="RiskLens Admin",
                        password_hash=hash_password(app_settings.seed_admin_password),
                        role="admin",
                        is_active=True,
                    )
                )
            analyst_email = app_settings.seed_analyst_email.lower()
            if db.scalar(select(User).where(User.email == analyst_email)) is None:
                db.add(
                    User(
                        email=analyst_email,
                        full_name="Fraud Analyst",
                        password_hash=hash_password(app_settings.seed_analyst_password),
                        role="analyst",
                        is_active=True,
                    )
                )
            db.commit()

        # 5. Seed starter simulated transactions only when table is empty
        tx_count = db.scalar(select(func.count(Transaction.id))) or 0
        if tx_count == 0:
            base_time = datetime.now(UTC) - timedelta(hours=len(STARTER_TRANSACTIONS))
            for idx, item in enumerate(STARTER_TRANSACTIONS):
                txn_time = base_time + timedelta(minutes=idx * 45)
                txn = score_and_persist_transaction(
                    db,
                    item,
                    source="simulated",
                    is_simulated=True,
                    workspace_id="default",
                    visibility="public_preview",
                    event_time=txn_time,
                    actual_label=item.get("actual_label"),
                    commit=False,
                )
                txn.created_at = txn_time
                if txn.fraud_case:
                    txn.fraud_case.created_at = txn.created_at

            # Deterministic F01 Fraud Ring example: A101, A102, A103 -> B204 -> cash-out ₹28,000 in 8 minutes (93.3%)
            ring_base = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=1)
            ring_events = [
                ("TXN-RING-1", "TRANSFER", 12000.0, "A101", "B204", 15000.0, 3000.0, 0.0, 12000.0, 0, "DEV-RING-1"),
                ("TXN-RING-2", "TRANSFER", 10000.0, "A102", "B204", 14000.0, 4000.0, 12000.0, 22000.0, 2, "DEV-RING-2"),
                ("TXN-RING-3", "TRANSFER", 8000.0, "A103", "B204", 12000.0, 4000.0, 22000.0, 30000.0, 4, "DEV-RING-1"),
                ("TXN-RING-4", "CASH_OUT", 28000.0, "B204", "C-MULE-OUT", 30000.0, 2000.0, 0.0, 0.0, 8, "DEV-RING-MULE"),
                # Legitimate busy shop comparison (high fan-in without cash-out drain)
                ("TXN-SHOP-1", "PAYMENT", 1200.0, "C-SHOP-1", "M-SHOP-901", 25000.0, 23800.0, 0.0, 0.0, 10, "DEV-SHOP-1"),
                ("TXN-SHOP-2", "PAYMENT", 950.0, "C-SHOP-2", "M-SHOP-901", 18000.0, 17050.0, 0.0, 0.0, 12, "DEV-SHOP-2"),
                ("TXN-SHOP-3", "PAYMENT", 1450.0, "C-SHOP-3", "M-SHOP-901", 32000.0, 30550.0, 0.0, 0.0, 15, "DEV-SHOP-3"),
            ]
            for ref, ttype, amt, orig, dest, oo, no, od, nd, mins, dev in ring_events:
                ev_t = ring_base + timedelta(minutes=mins)
                txn = score_and_persist_transaction(
                    db,
                    {
                        "txn_ref": ref,
                        "step": 10,
                        "hour_of_day": 10,
                        "type": ttype,
                        "amount": amt,
                        "nameOrig": orig,
                        "oldbalanceOrg": oo,
                        "newbalanceOrig": no,
                        "nameDest": dest,
                        "oldbalanceDest": od,
                        "newbalanceDest": nd,
                        "location": "Delhi",
                        "usual_location": "Delhi",
                        "device_type": "unknown" if ref.startswith("TXN-RING-4") else "recognized",
                        "device_id": dev,
                        "merchant_familiarity": "unfamiliar" if ref.startswith("TXN-RING") else "regular",
                        "merchant_name": "Mule Cash-Out" if ref == "TXN-RING-4" else ("Busy Corner Mart" if ref.startswith("TXN-SHOP") else "P2P Transfer"),
                    },
                    source="simulated",
                    is_simulated=True,
                    workspace_id="default",
                    visibility="public_preview",
                    event_time=ev_t,
                    actual_label=1 if ref == "TXN-RING-4" else 0,
                    commit=False,
                )
                txn.created_at = ev_t
                if txn.fraud_case:
                    txn.fraud_case.created_at = ev_t
            record_audit(
                db,
                action="system.seed",
                resource_type="platform",
                details={"starter_transactions": len(STARTER_TRANSACTIONS), "is_simulated": True},
                commit=False,
            )
            db.commit()
            logger.info("Seeded %d starter simulated transactions", len(STARTER_TRANSACTIONS))
