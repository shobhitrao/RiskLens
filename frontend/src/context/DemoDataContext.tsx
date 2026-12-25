import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { API_BASE_URL } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import type {
  DashboardOverview,
  ExplainabilitySummary,
  FraudCase,
  FraudRule,
  MLModelRecord,
  ModelTelemetryResponse,
  ReportSummary,
  Transaction,
} from '@/types'

export interface PreviewBundle {
  overview: DashboardOverview
  transactions: Transaction[]
  cases: FraudCase[]
  explainability: ExplainabilitySummary
  models: MLModelRecord[]
  telemetry: ModelTelemetryResponse
  reports: ReportSummary
  rules: FraudRule[]
}

const FALLBACK_TXNS: Transaction[] = [
  {
    id: 1003,
    txn_ref: 'TXN-1003',
    source: 'simulated',
    is_simulated: true,
    batch_job_id: null,
    step: 2,
    tx_type: 'TRANSFER',
    amount: 45000,
    name_orig: 'C100482910',
    old_balance_org: 45000,
    new_balance_org: 0,
    name_dest: 'C904400303',
    old_balance_dest: 0,
    new_balance_dest: 0,
    currency: 'INR',
    usual_amount: 3200,
    location: 'London',
    usual_location: 'Delhi',
    device_type: 'unknown',
    txns_last_10m: 6,
    merchant_familiarity: 'unfamiliar',
    merchant_name: 'Offshore Wire Desk',
    actual_label: 1,
    ml_model_key: 'xgboost',
    ml_probability: 0.942,
    ml_score: 94.2,
    rule_score: 95,
    combined_score: 94.5,
    risk_level: 'high',
    is_flagged: true,
    ml_weight_used: 0.65,
    threshold_used: 0.42,
    triggered_rules: [
      { code: 'amount_over_5x_usual', name: 'Amount Over 5× Usual Spending', points: 30, reason: 'Amount is 14.1× usual spending', category: 'amount' },
      { code: 'account_drain_ratio', name: 'Origin Account Drain Pattern', points: 25, reason: 'TRANSFER removes 100% of origin account balance', category: 'ledger' },
      { code: 'unusual_location', name: 'Unusual Location', points: 20, reason: "Transaction city 'London' differs from usual 'Delhi'", category: 'geo' },
      { code: 'unknown_device', name: 'Unrecognized Device', points: 20, reason: 'Payment originated from an unrecognized device', category: 'device' },
    ],
    shap_explanation: [
      { feature: 'origin_drained_to_zero', label: 'Origin Account Drained to Zero', value: 1, impact: 2.84, direction: 'increases_risk' },
      { feature: 'error_balance_dest', label: 'Destination Ledger Discrepancy', value: 45000, impact: 1.92, direction: 'increases_risk' },
      { feature: 'amount_to_old_org_ratio', label: 'Amount / Origin Balance Ratio', value: 1, impact: 1.31, direction: 'increases_risk' },
      { feature: 'is_transfer', label: 'TRANSFER Rail Indicator', value: 1, impact: 0.78, direction: 'increases_risk' },
    ],
    shap_base_value: -1.42,
    created_at: new Date(Date.now() - 3600_000 * 2).toISOString(),
    fraud_case: { id: 1, case_ref: 'CASE-DEMO01', status: 'open', priority: 'critical', assigned_to_id: null },
  },
  {
    id: 1007,
    txn_ref: 'TXN-1007',
    source: 'simulated',
    is_simulated: true,
    batch_job_id: null,
    step: 3,
    tx_type: 'CASH_OUT',
    amount: 85000,
    name_orig: 'C204881920',
    old_balance_org: 85000,
    new_balance_org: 0,
    name_dest: 'C904400707',
    old_balance_dest: 0,
    new_balance_dest: 0,
    currency: 'INR',
    usual_amount: 3000,
    location: 'London',
    usual_location: 'Delhi',
    device_type: 'unknown',
    txns_last_10m: 8,
    merchant_familiarity: 'unfamiliar',
    merchant_name: 'FastRemit Holdings',
    actual_label: 1,
    ml_model_key: 'xgboost',
    ml_probability: 0.915,
    ml_score: 91.5,
    rule_score: 100,
    combined_score: 94.5,
    risk_level: 'high',
    is_flagged: true,
    ml_weight_used: 0.65,
    threshold_used: 0.42,
    triggered_rules: [
      { code: 'amount_over_5x_usual', name: 'Amount Over 5× Usual Spending', points: 30, reason: 'Amount is 28.3× usual spending', category: 'amount' },
      { code: 'account_drain_ratio', name: 'Origin Account Drain Pattern', points: 25, reason: 'CASH_OUT removes 100% of origin account balance', category: 'ledger' },
      { code: 'high_velocity_10m', name: 'High Transaction Frequency', points: 20, reason: '8 transactions observed in last 10 minutes', category: 'velocity' },
    ],
    shap_explanation: [
      { feature: 'origin_drained_to_zero', label: 'Origin Account Drained to Zero', value: 1, impact: 2.51, direction: 'increases_risk' },
      { feature: 'error_balance_dest', label: 'Destination Ledger Discrepancy', value: 85000, impact: 2.12, direction: 'increases_risk' },
    ],
    shap_base_value: -1.42,
    created_at: new Date(Date.now() - 3600_000 * 4).toISOString(),
    fraud_case: { id: 2, case_ref: 'CASE-DEMO02', status: 'investigating', priority: 'critical', assigned_to_id: null },
  },
  {
    id: 1001,
    txn_ref: 'TXN-1001',
    source: 'simulated',
    is_simulated: true,
    batch_job_id: null,
    step: 14,
    tx_type: 'PAYMENT',
    amount: 2500,
    name_orig: 'C100482111',
    old_balance_org: 48000,
    new_balance_org: 45500,
    name_dest: 'M104400101',
    old_balance_dest: 0,
    new_balance_dest: 0,
    currency: 'INR',
    usual_amount: 3000,
    location: 'Delhi',
    usual_location: 'Delhi',
    device_type: 'recognized',
    txns_last_10m: 1,
    merchant_familiarity: 'regular',
    merchant_name: 'BigBasket Retail',
    actual_label: 0,
    ml_model_key: 'xgboost',
    ml_probability: 0.018,
    ml_score: 1.8,
    rule_score: 5,
    combined_score: 2.9,
    risk_level: 'low',
    is_flagged: false,
    ml_weight_used: 0.65,
    threshold_used: 0.42,
    triggered_rules: [
      { code: 'baseline_risk', name: 'Baseline Transaction Risk', points: 5, reason: 'Standard baseline fraud evaluation score', category: 'baseline' },
    ],
    shap_explanation: [
      { feature: 'is_payment', label: 'PAYMENT Rail Indicator', value: 1, impact: -1.45, direction: 'decreases_risk' },
      { feature: 'origin_drained_to_zero', label: 'Origin Account Drained to Zero', value: 0, impact: -0.64, direction: 'decreases_risk' },
    ],
    shap_base_value: -1.42,
    created_at: new Date(Date.now() - 3600_000 * 5).toISOString(),
    fraud_case: null,
  },
]

const FALLBACK_CASES: FraudCase[] = [
  {
    id: 1,
    case_ref: 'CASE-DEMO01',
    transaction_id: 1003,
    status: 'open',
    priority: 'critical',
    assigned_to_id: null,
    assigned_to_name: null,
    resolution_summary: null,
    resolved_at: null,
    created_at: FALLBACK_TXNS[0].created_at,
    updated_at: FALLBACK_TXNS[0].created_at,
    transaction: FALLBACK_TXNS[0],
    notes: [],
  },
  {
    id: 2,
    case_ref: 'CASE-DEMO02',
    transaction_id: 1007,
    status: 'investigating',
    priority: 'critical',
    assigned_to_id: null,
    assigned_to_name: 'Demo Analyst',
    resolution_summary: null,
    resolved_at: null,
    created_at: FALLBACK_TXNS[1].created_at,
    updated_at: FALLBACK_TXNS[1].created_at,
    transaction: FALLBACK_TXNS[1],
    notes: [],
  },
]

const FALLBACK_BUNDLE: PreviewBundle = {
  overview: {
    kpis: {
      total_transactions: 3,
      low_risk: 1,
      medium_risk: 0,
      high_risk: 2,
      flagged_count: 2,
      flagged_rate: 66.7,
      total_volume: 132500,
      avg_risk_score: 64.0,
      open_cases: 2,
      confirmed_fraud: 0,
      false_alarms: 0,
      simulated_count: 3,
    },
    risk_distribution: [
      { name: 'Low risk', level: 'low', count: 1 },
      { name: 'Medium risk', level: 'medium', count: 0 },
      { name: 'High risk', level: 'high', count: 2 },
    ],
    volume_by_type: [
      { type: 'TRANSFER', count: 1, flagged: 1, volume: 45000 },
      { type: 'CASH_OUT', count: 1, flagged: 1, volume: 85000 },
      { type: 'PAYMENT', count: 1, flagged: 0, volume: 2500 },
    ],
    hourly_trend: [
      { hour: 2, label: '02:00', total: 1, flagged: 1, avg_score: 94.5 },
      { hour: 3, label: '03:00', total: 1, flagged: 1, avg_score: 94.5 },
      { hour: 14, label: '14:00', total: 1, flagged: 0, avg_score: 2.9 },
    ],
    source_breakdown: [{ source: 'simulated', count: 3 }],
    top_rules: [
      { code: 'amount_over_5x_usual', name: 'Amount Over 5× Usual Spending', hits: 2 },
      { code: 'account_drain_ratio', name: 'Origin Account Drain Pattern', hits: 2 },
    ],
    active_model: {
      model_key: 'xgboost',
      name: 'XGBoost Champion',
      dataset_source: 'synthetic_paysim_schema',
      dataset_label: 'PaySim Synthetic',
      optimal_threshold: 0.42,
      pr_auc: 0.985,
      f1_score: 0.941,
    },
    thresholds: { medium: 35, high: 70, ml_weight: 0.65 },
    recent_transactions: FALLBACK_TXNS,
  },
  transactions: FALLBACK_TXNS,
  cases: FALLBACK_CASES,
  explainability: {
    active_model: {
      model_key: 'xgboost',
      name: 'XGBoost Champion',
      dataset_source: 'synthetic_paysim_schema',
      dataset_label: 'PaySim Synthetic',
    },
    global_feature_importance: [
      { feature: 'origin_drained_to_zero', label: 'Origin Account Drained to Zero', mean_abs_shap: 1.84, importance_pct: 31.2 },
      { feature: 'error_balance_dest', label: 'Destination Ledger Discrepancy', mean_abs_shap: 1.41, importance_pct: 24.0 },
      { feature: 'amount_to_old_org_ratio', label: 'Amount / Origin Balance Ratio', mean_abs_shap: 0.98, importance_pct: 16.6 },
    ],
    rule_frequency: [
      { code: 'amount_over_5x_usual', name: 'Amount Over 5× Usual Spending', hits: 2, avg_points: 30 },
      { code: 'account_drain_ratio', name: 'Origin Account Drain Pattern', hits: 2, avg_points: 25 },
    ],
    flagged_samples: [FALLBACK_TXNS[0], FALLBACK_TXNS[1]],
    selectable_transactions: FALLBACK_TXNS.map((t) => ({
      id: t.id,
      txn_ref: t.txn_ref,
      combined_score: t.combined_score,
      risk_level: t.risk_level,
      tx_type: t.tx_type,
      amount: t.amount,
    })),
  },
  models: [],
  telemetry: {
    total_scored: 3,
    adjudicated_total: 0,
    confirmed_fraud: 0,
    false_alarm: 0,
    analyst_precision_pct: null,
    false_alarm_rate_pct: null,
    score_histogram: [
      { range: '0–10', total: 1, flagged: 0 },
      { range: '90–100', total: 2, flagged: 2 },
    ],
    by_model: [{ model_key: 'xgboost', scored_count: 3, flagged_count: 2, avg_score: 64.0 }],
  },
  reports: {
    total_transactions: 3,
    flagged_transactions: 2,
    flagged_rate: 66.7,
    total_volume: 132500,
    flagged_volume: 130000,
    by_source: [{ source: 'simulated', count: 3 }],
    by_risk: [
      { risk_level: 'low', count: 1, volume: 2500 },
      { risk_level: 'medium', count: 0, volume: 0 },
      { risk_level: 'high', count: 2, volume: 130000 },
    ],
    by_type: [
      { type: 'TRANSFER', count: 1 },
      { type: 'CASH_OUT', count: 1 },
      { type: 'PAYMENT', count: 1 },
    ],
    case_status: [
      { status: 'open', count: 1 },
      { status: 'investigating', count: 1 },
    ],
  },
  rules: [],
}

interface DemoDataContextValue {
  bundle: PreviewBundle
  loading: boolean
  refreshPreview: () => Promise<void>
}

const DemoDataContext = createContext<DemoDataContextValue>({
  bundle: FALLBACK_BUNDLE,
  loading: false,
  refreshPreview: async () => {},
})

export function DemoDataProvider({ children }: { children: React.ReactNode }) {
  const { isGuest } = useAuth()
  const [bundle, setBundle] = useState<PreviewBundle>(FALLBACK_BUNDLE)
  const [loading, setLoading] = useState(false)

  const refreshPreview = useCallback(async () => {
    setLoading(true)
    try {
      const resp = await fetch(`${API_BASE_URL}/preview/bundle`)
      if (resp.ok) {
        const data = (await resp.json()) as PreviewBundle
        setBundle(data)
      }
    } catch {
      // keep fallback bundle when backend is offline
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (isGuest) {
      void refreshPreview()
    }
  }, [isGuest, refreshPreview])

  return (
    <DemoDataContext.Provider value={{ bundle, loading, refreshPreview }}>
      {children}
    </DemoDataContext.Provider>
  )
}

export function useDemoData() {
  return useContext(DemoDataContext)
}
