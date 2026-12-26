"""Transaction, risk scoring, SHAP, and case management schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TxType = Literal["PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT", "CASH_IN"]
DeviceType = Literal["recognized", "unknown"]
MerchantFamiliarity = Literal["regular", "unfamiliar"]
RiskLevel = Literal["low", "medium", "high"]
CaseStatus = Literal["open", "investigating", "escalated", "confirmed_fraud", "false_alarm"]
CasePriority = Literal["low", "medium", "high", "critical"]


class TransactionAnalyzeRequest(BaseModel):
    step: int = Field(default=14, ge=0, le=100_000)
    hour_of_day: int | None = Field(default=None, ge=0, le=23)
    type: TxType = "TRANSFER"
    amount: float = Field(gt=0, le=100_000_000)
    oldbalanceOrg: float = Field(default=120_000.0, ge=0, le=1_000_000_000)
    newbalanceOrig: float | None = Field(default=None, ge=0, le=1_000_000_000)
    oldbalanceDest: float = Field(default=0.0, ge=0, le=1_000_000_000)
    newbalanceDest: float | None = Field(default=None, ge=0, le=1_000_000_000)
    nameOrig: str = Field(default="C100482910", min_length=2, max_length=64)
    nameDest: str = Field(default="C884120312", min_length=2, max_length=64)
    currency: str = Field(default="INR", min_length=3, max_length=8)

    # Contextual RiskLens signals
    usual_amount: float | None = Field(default=None, gt=0, le=100_000_000)
    location: str | None = Field(default="Delhi", max_length=120)
    usual_location: str | None = Field(default="Delhi", max_length=120)
    device_type: DeviceType | None = "recognized"
    txns_last_10m: int | None = Field(default=1, ge=1, le=10_000)
    merchant_familiarity: MerchantFamiliarity | None = "regular"
    merchant_name: str | None = Field(default=None, max_length=120)


class CaseSummaryMini(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    case_ref: str
    status: CaseStatus
    priority: CasePriority
    assigned_to_id: int | None = None


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    txn_ref: str
    source: str
    is_simulated: bool
    workspace_id: str = "default"
    visibility: str = "private"
    event_time: datetime | None = None
    batch_job_id: int | None = None
    step: int
    tx_type: str
    amount: float
    name_orig: str
    old_balance_org: float
    new_balance_org: float
    name_dest: str
    old_balance_dest: float
    new_balance_dest: float
    currency: str
    usual_amount: float | None = None
    location: str | None = None
    usual_location: str | None = None
    device_type: str | None = None
    txns_last_10m: int | None = None
    merchant_familiarity: str | None = None
    merchant_name: str | None = None
    actual_label: int | None = None
    ml_model_key: str
    ml_model_version: str | None = None
    scoring_mode: str = "post_payment"
    ml_probability: float
    ml_score: float
    rule_score: float
    combined_score: float
    risk_level: str
    is_flagged: bool
    ml_weight_used: float
    threshold_used: float
    triggered_rules: list[dict[str, Any]]
    shap_explanation: list[dict[str, Any]]
    shap_base_value: float | None = None
    created_at: datetime
    fraud_case: CaseSummaryMini | None = None


class PaginatedTransactionsResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class CaseNoteResponse(BaseModel):
    id: int
    case_id: int
    author_id: int | None = None
    author_name: str
    author_role: str
    body: str
    created_at: datetime


class CaseResponse(BaseModel):
    id: int
    case_ref: str
    transaction_id: int
    status: CaseStatus
    priority: CasePriority
    assigned_to_id: int | None = None
    assigned_to_name: str | None = None
    resolution_summary: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    transaction: TransactionResponse
    notes: list[CaseNoteResponse] = []


class PaginatedCasesResponse(BaseModel):
    items: list[CaseResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class CaseUpdateRequest(BaseModel):
    status: CaseStatus | None = None
    priority: CasePriority | None = None
    assigned_to_id: int | None = None
    resolution_summary: str | None = Field(default=None, max_length=2000)


class CaseNoteCreateRequest(BaseModel):
    body: str = Field(min_length=2, max_length=2000)


class BulkCaseUpdateRequest(BaseModel):
    case_ids: list[int] = Field(min_length=1, max_length=100)
    status: CaseStatus
    resolution_summary: str | None = Field(default=None, max_length=2000)
