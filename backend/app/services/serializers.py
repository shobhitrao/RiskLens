"""Serializers converting ORM records to clean API/WebSocket payloads."""

from __future__ import annotations

from typing import Any

from app.models.case import FraudCase
from app.models.transaction import Transaction


def serialize_transaction(txn: Transaction) -> dict[str, Any]:
    case_mini = None
    if txn.fraud_case is not None:
        case_mini = {
            "id": txn.fraud_case.id,
            "case_ref": txn.fraud_case.case_ref,
            "status": txn.fraud_case.status,
            "priority": txn.fraud_case.priority,
            "assigned_to_id": txn.fraud_case.assigned_to_id,
        }
    return {
        "id": txn.id,
        "txn_ref": txn.txn_ref,
        "source": txn.source,
        "is_simulated": txn.is_simulated,
        "workspace_id": txn.workspace_id,
        "visibility": txn.visibility,
        "event_time": txn.event_time.isoformat() if txn.event_time else None,
        "batch_job_id": txn.batch_job_id,
        "step": txn.step,
        "tx_type": txn.tx_type,
        "amount": txn.amount,
        "name_orig": txn.name_orig,
        "old_balance_org": txn.old_balance_org,
        "new_balance_org": txn.new_balance_org,
        "name_dest": txn.name_dest,
        "old_balance_dest": txn.old_balance_dest,
        "new_balance_dest": txn.new_balance_dest,
        "currency": txn.currency,
        "usual_amount": txn.usual_amount,
        "location": txn.location,
        "usual_location": txn.usual_location,
        "device_type": txn.device_type,
        "txns_last_10m": txn.txns_last_10m,
        "merchant_familiarity": txn.merchant_familiarity,
        "merchant_name": txn.merchant_name,
        "actual_label": txn.actual_label,
        "ml_model_key": txn.ml_model_key,
        "ml_model_version": txn.ml_model_version,
        "scoring_mode": txn.scoring_mode,
        "ml_probability": txn.ml_probability,
        "ml_score": txn.ml_score,
        "rule_score": txn.rule_score,
        "combined_score": txn.combined_score,
        "risk_level": txn.risk_level,
        "is_flagged": txn.is_flagged,
        "ml_weight_used": txn.ml_weight_used,
        "threshold_used": txn.threshold_used,
        "triggered_rules": txn.triggered_rules or [],
        "shap_explanation": txn.shap_explanation or [],
        "shap_base_value": txn.shap_base_value,
        "created_at": txn.created_at.isoformat() if txn.created_at else None,
        "fraud_case": case_mini,
    }


def serialize_case(fraud_case: FraudCase) -> dict[str, Any]:
    return {
        "id": fraud_case.id,
        "case_ref": fraud_case.case_ref,
        "transaction_id": fraud_case.transaction_id,
        "status": fraud_case.status,
        "priority": fraud_case.priority,
        "assigned_to_id": fraud_case.assigned_to_id,
        "assigned_to_name": fraud_case.assigned_to.full_name if fraud_case.assigned_to else None,
        "resolution_summary": fraud_case.resolution_summary,
        "resolved_at": fraud_case.resolved_at.isoformat() if fraud_case.resolved_at else None,
        "created_at": fraud_case.created_at.isoformat() if fraud_case.created_at else None,
        "updated_at": fraud_case.updated_at.isoformat() if fraud_case.updated_at else None,
        "transaction": serialize_transaction(fraud_case.transaction),
        "notes": [
            {
                "id": note.id,
                "case_id": note.case_id,
                "author_id": note.author_id,
                "author_name": note.author.full_name if note.author else "System",
                "author_role": note.author.role if note.author else "system",
                "body": note.body,
                "created_at": note.created_at.isoformat() if note.created_at else None,
            }
            for note in fraud_case.notes
        ],
    }
