export type RoleType = 'admin' | 'analyst' | 'demo'
export type RiskLevel = 'low' | 'medium' | 'high'
export type TxType = 'PAYMENT' | 'TRANSFER' | 'CASH_OUT' | 'DEBIT' | 'CASH_IN'
export type CaseStatus = 'open' | 'investigating' | 'escalated' | 'confirmed_fraud' | 'false_alarm'
export type CasePriority = 'low' | 'medium' | 'high' | 'critical'

export interface User {
  id: number
  email: string
  full_name: string
  role: RoleType
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

export interface TokenPairResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface TriggeredRule {
  code: string
  name: string
  points: number
  reason: string
  category: string
}

export interface ShapContribution {
  feature: string
  label: string
  value: number
  impact: number
  direction: 'increases_risk' | 'decreases_risk'
}

export interface CaseSummaryMini {
  id: number
  case_ref: string
  status: CaseStatus
  priority: CasePriority
  assigned_to_id: number | null
}

export interface Transaction {
  id: number
  txn_ref: string
  source: string
  is_simulated: boolean
  batch_job_id: number | null
  step: number
  tx_type: TxType | string
  amount: number
  name_orig: string
  old_balance_org: number
  new_balance_org: number
  name_dest: string
  old_balance_dest: number
  new_balance_dest: number
  currency: string
  usual_amount: number | null
  location: string | null
  usual_location: string | null
  device_type: string | null
  txns_last_10m: number | null
  merchant_familiarity: string | null
  merchant_name: string | null
  actual_label: number | null
  ml_model_key: string
  ml_probability: number
  ml_score: number
  rule_score: number
  combined_score: number
  risk_level: RiskLevel
  is_flagged: boolean
  ml_weight_used: number
  threshold_used: number
  triggered_rules: TriggeredRule[]
  shap_explanation: ShapContribution[]
  shap_base_value: number | null
  created_at: string
  fraud_case: CaseSummaryMini | null
}

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface CaseNote {
  id: number
  case_id: number
  author_id: number | null
  author_name: string
  author_role: string
  body: string
  created_at: string
}

export interface FraudCase {
  id: number
  case_ref: string
  transaction_id: number
  status: CaseStatus
  priority: CasePriority
  assigned_to_id: number | null
  assigned_to_name: string | null
  resolution_summary: string | null
  resolved_at: string | null
  created_at: string
  updated_at: string
  transaction: Transaction
  notes: CaseNote[]
}

export interface CaseAssignee {
  id: number
  full_name: string
  email: string
  role: RoleType
}

export interface FraudRule {
  id: number
  code: string
  name: string
  description: string
  category: string
  points: number
  is_enabled: boolean
  params: Record<string, unknown>
  updated_at: string
}

export interface RiskSettings {
  medium_risk_threshold: number
  high_risk_threshold: number
  ml_weight: number
  ml_threshold_override: number | null
  auto_create_case_for_high: boolean
  auto_flag_on_ml_threshold: boolean
  live_interval_seconds: number
  live_fraud_rate: number
  updated_at: string
}

export interface CurvePoint {
  x: number
  y: number
}

export interface ThresholdSweepPoint {
  threshold: number
  precision: number
  recall: number
  f1: number
}

export interface ConfusionMatrixData {
  tn: number
  fp: number
  fn: number
  tp: number
}

export interface SplitMetrics {
  threshold: number
  precision: number
  recall: number
  f1_score: number
  pr_auc: number
  roc_auc: number
  confusion_matrix: ConfusionMatrixData
  roc_curve: CurvePoint[]
  pr_curve: CurvePoint[]
  support_positive: number
  support_negative: number
}

export interface GlobalFeatureImportance {
  feature: string
  label: string
  mean_abs_shap: number
  importance_pct: number
}

export interface MLModelRecord {
  id: number
  model_key: string
  name: string
  family: string
  version: string
  dataset_source: string
  dataset_label: string
  class_weight_strategy: string
  optimal_threshold: number
  precision: number
  recall: number
  f1_score: number
  pr_auc: number
  roc_auc: number
  is_champion: boolean
  is_active: boolean
  metadata_json: {
    dataset_total_rows?: number
    dataset_total_fraud?: number
    dataset_fraud_rate?: number
    leakage_safeguards?: string[]
    split_summary?: {
      strategy: string
      train_rows: number
      train_fraud: number
      train_steps: [number, number]
      val_rows: number
      val_fraud: number
      val_steps: [number, number]
      test_rows: number
      test_fraud: number
      test_steps: [number, number]
    }
    val_metrics?: SplitMetrics
    test_metrics?: SplitMetrics
    threshold_sweep?: ThresholdSweepPoint[]
    global_feature_importance?: GlobalFeatureImportance[]
  }
  trained_at: string
  synced_at: string
}

export interface BatchJob {
  id: number
  job_ref: string
  filename: string
  status: string
  total_rows: number
  flagged_count: number
  high_risk_count: number
  medium_risk_count: number
  low_risk_count: number
  avg_score: number
  error_message: string | null
  created_at: string
}

export interface AuditLogEntry {
  id: number
  actor_id: number | null
  actor_email: string
  actor_role: string
  action: string
  resource_type: string
  resource_id: string | null
  ip_address: string | null
  details: Record<string, unknown>
  created_at: string
}

export interface StreamStatus {
  state: 'stopped' | 'running' | 'paused'
  interval_seconds: number
  fraud_rate: number
  emitted_count: number
  flagged_count: number
  connected_clients: number
  started_at: string | null
  last_event_at: string | null
  is_simulated: boolean
}

export interface DashboardOverview {
  kpis: {
    total_transactions: number
    low_risk: number
    medium_risk: number
    high_risk: number
    flagged_count: number
    flagged_rate: number
    total_volume: number
    avg_risk_score: number
    open_cases: number
    confirmed_fraud: number
    false_alarms: number
    simulated_count: number
  }
  risk_distribution: Array<{ name: string; level: RiskLevel; count: number }>
  volume_by_type: Array<{ type: string; count: number; flagged: number; volume: number }>
  hourly_trend: Array<{ hour: number; label: string; total: number; flagged: number; avg_score: number }>
  source_breakdown: Array<{ source: string; count: number }>
  top_rules: Array<{ code: string; name: string; hits: number }>
  active_model: {
    model_key: string
    name: string
    dataset_source: string
    dataset_label: string
    optimal_threshold: number
    pr_auc: number
    f1_score: number
  } | null
  thresholds: {
    medium: number
    high: number
    ml_weight: number
  }
  recent_transactions: Transaction[]
}

export interface ExplainabilitySummary {
  active_model: {
    model_key: string
    name: string
    dataset_source: string
    dataset_label: string
  } | null
  global_feature_importance: GlobalFeatureImportance[]
  rule_frequency: Array<{ code: string; name: string; hits: number; avg_points: number }>
  flagged_samples: Transaction[]
  selectable_transactions: Array<{
    id: number
    txn_ref: string
    combined_score: number
    risk_level: RiskLevel
    tx_type: string
    amount: number
  }>
}

export interface ReportSummary {
  total_transactions: number
  flagged_transactions: number
  flagged_rate: number
  total_volume: number
  flagged_volume: number
  by_source: Array<{ source: string; count: number }>
  by_risk: Array<{ risk_level: string; count: number; volume: number }>
  by_type: Array<{ type: string; count: number }>
  case_status: Array<{ status: string; count: number }>
}

export type WatchlistEntityType = 'account' | 'merchant' | 'location'
export type WatchlistListType = 'block' | 'trust'

export interface WatchlistEntry {
  id: number
  entity_type: WatchlistEntityType
  match_value: string
  display_value: string
  list_type: WatchlistListType
  reason: string | null
  is_active: boolean
  created_at: string
}

export interface ThresholdImpactResult {
  total_evaluated: number
  current_flagged: number
  projected_flagged: number
  delta_flagged: number
  current_distribution: Record<RiskLevel, number>
  projected_distribution: Record<RiskLevel, number>
  labeled_count: number
  current_precision_pct: number | null
  projected_precision_pct: number | null
  current_recall_pct: number | null
  projected_recall_pct: number | null
}

export interface EntityAccountProfile {
  identifier: string
  count: number
  flagged_count: number
  confirmed_fraud_count: number
  total_amount: number
  avg_score: number
  locations: string[]
  devices: string[]
  watchlist_status: WatchlistListType | null
  recent: Array<{
    id: number
    txn_ref: string
    tx_type: string
    amount: number
    combined_score: number
    risk_level: RiskLevel
    is_flagged: boolean
    created_at: string | null
  }>
}

export interface EntityProfileResponse {
  origin: EntityAccountProfile | null
  destination: EntityAccountProfile | null
  merchant_watchlist_status: WatchlistListType | null
  location_watchlist_status: WatchlistListType | null
}

export interface ModelTelemetryResponse {
  total_scored: number
  adjudicated_total: number
  confirmed_fraud: number
  false_alarm: number
  analyst_precision_pct: number | null
  false_alarm_rate_pct: number | null
  score_histogram: Array<{ range: string; total: number; flagged: number }>
  by_model: Array<{
    model_key: string
    scored_count: number
    flagged_count: number
    avg_score: number
  }>
}
