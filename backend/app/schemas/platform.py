"""Schemas for settings, fraud rules, ML models, batch jobs, stream, and audit logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class FraudRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str
    category: str
    points: int
    is_enabled: bool
    params: dict[str, Any]
    updated_at: datetime


class FraudRuleUpdateRequest(BaseModel):
    points: int | None = Field(default=None, ge=0, le=100)
    is_enabled: bool | None = None
    params: dict[str, Any] | None = None


class RiskSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    medium_risk_threshold: float
    high_risk_threshold: float
    ml_weight: float
    ml_threshold_override: float | None = None
    auto_create_case_for_high: bool
    auto_flag_on_ml_threshold: bool
    live_interval_seconds: float
    live_fraud_rate: float
    updated_at: datetime


class RiskSettingsUpdateRequest(BaseModel):
    medium_risk_threshold: float | None = Field(default=None, ge=5, le=90)
    high_risk_threshold: float | None = Field(default=None, ge=15, le=99)
    ml_weight: float | None = Field(default=None, ge=0.0, le=1.0)
    ml_threshold_override: float | None = Field(default=None, ge=0.05, le=0.95)
    clear_ml_threshold_override: bool = False
    auto_create_case_for_high: bool | None = None
    auto_flag_on_ml_threshold: bool | None = None
    live_interval_seconds: float | None = Field(default=None, ge=0.5, le=15.0)
    live_fraud_rate: float | None = Field(default=None, ge=0.0, le=0.8)


class MLModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    model_key: str
    name: str
    family: str
    version: str
    dataset_source: str
    dataset_label: str
    class_weight_strategy: str
    optimal_threshold: float
    precision: float
    recall: float
    f1_score: float
    pr_auc: float
    roc_auc: float
    is_champion: bool
    is_active: bool
    metadata_json: dict[str, Any]
    trained_at: str
    synced_at: datetime


class BatchJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_ref: str
    filename: str
    status: str
    total_rows: int
    flagged_count: int
    high_risk_count: int
    medium_risk_count: int
    low_risk_count: int
    avg_score: float
    error_message: str | None = None
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: int | None = None
    actor_email: str
    actor_role: str
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    details: dict[str, Any]
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class StreamControlRequest(BaseModel):
    interval_seconds: float | None = Field(default=None, ge=0.5, le=15.0)
    fraud_rate: float | None = Field(default=None, ge=0.0, le=0.8)


class SimulateBatchRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=50)
    fraud_rate: float = Field(default=0.22, ge=0.0, le=0.9)


WatchlistEntityType = Literal["account", "merchant", "location"]
WatchlistListType = Literal["block", "trust"]


class WatchlistCreateRequest(BaseModel):
    entity_type: WatchlistEntityType
    value: str = Field(min_length=2, max_length=160)
    list_type: WatchlistListType = "block"
    reason: str | None = Field(default=None, max_length=500)


class WatchlistUpdateRequest(BaseModel):
    list_type: WatchlistListType | None = None
    is_active: bool | None = None
    reason: str | None = Field(default=None, max_length=500)


class WatchlistEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entity_type: WatchlistEntityType
    match_value: str
    display_value: str
    list_type: WatchlistListType
    reason: str | None = None
    is_active: bool
    created_at: datetime


class ThresholdImpactRequest(BaseModel):
    medium_risk_threshold: float = Field(ge=5, le=90)
    high_risk_threshold: float = Field(ge=15, le=99)
    ml_weight: float = Field(ge=0.0, le=1.0)
    ml_threshold_override: float | None = Field(default=None, ge=0.05, le=0.95)
    auto_flag_on_ml_threshold: bool = True
