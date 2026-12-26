import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/form-controls'
import { ErrorBanner, KpiCard, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatCurrency, formatPct } from '@/lib/utils'
import type { MLModelRecord, ModelTelemetryResponse } from '@/types'

interface ConfusionMatrix {
  tp: number
  fp: number
  fn: number
  tn: number
}

interface MissedFraudPayload {
  total_records: number
  labelled_count: number
  missing_label_count: number
  label_coverage_pct: number
  hybrid_confusion: ConfusionMatrix
  ml_only_confusion: ConfusionMatrix
  rules_only_confusion: ConfusionMatrix
  false_negatives: Array<{ id: number; txn_ref: string; name_orig: string; tx_type: string; amount: number; combined_score: number; ml_probability: number }>
  false_positives: Array<{ id: number; txn_ref: string; name_orig: string; tx_type: string; amount: number; combined_score: number; ml_probability: number }>
}

interface DriftPayload {
  status: string
  sample_count: number
  psi_score: number | null
  psi_threshold?: number
  drift_alert: boolean
  reference_alert_rate_pct?: number
  current_alert_rate_pct?: number
  labelled_count?: number
  brier_score: number | null
  reliability_curve: Array<{ bin: string; mean_predicted_prob: number; observed_fraud_rate: number; count: number }>
  note: string
}

interface ShadowSummaryPayload {
  evaluated: number
  candidate_model_key: string | null
  disagreements?: number
  disagreement_rate_pct: number
  avg_latency_ms: number
}

export function ModelsPage() {
  const { isAdmin, isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const [activeTab, setActiveTab] = useState<'overview' | 'missed' | 'drift' | 'shadow'>('overview')
  const [models, setModels] = useState<MLModelRecord[]>([])
  const [telemetry, setTelemetry] = useState<ModelTelemetryResponse | null>(null)
  const [missedFraud, setMissedFraud] = useState<MissedFraudPayload | null>(null)
  const [drift, setDrift] = useState<DriftPayload | null>(null)
  const [shadowSummary, setShadowSummary] = useState<ShadowSummaryPayload | null>(null)
  const [feedbackExport, setFeedbackExport] = useState<{ count: number; selection_bias_disclosure: string } | null>(null)
  const [retrainResult, setRetrainResult] = useState<{ status: string; feedback_rows: number; min_required_feedback: number; note: string } | null>(null)
  const [selectedKey, setSelectedKey] = useState<string>('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (isGuest) {
      setModels(demoBundle.models)
      setTelemetry(demoBundle.telemetry)
      if (!selectedKey && demoBundle.models.length > 0) {
        const active = demoBundle.models.find((m) => m.is_active) || demoBundle.models[0]
        setSelectedKey(active.model_key)
      }
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const [list, tel, mf, dr, sh, fb] = await Promise.all([
        apiFetch<MLModelRecord[]>('/models'),
        apiFetch<ModelTelemetryResponse>('/models/telemetry').catch(() => null),
        apiFetch<MissedFraudPayload>('/intelligence/missed-fraud').catch(() => null),
        apiFetch<DriftPayload>('/intelligence/drift').catch(() => null),
        apiFetch<ShadowSummaryPayload>('/intelligence/shadow/summary').catch(() => null),
        apiFetch<{ count: number; selection_bias_disclosure: string }>('/intelligence/feedback/export').catch(() => null),
      ])
      setModels(list)
      setTelemetry(tel)
      setMissedFraud(mf)
      setDrift(dr)
      setShadowSummary(sh)
      setFeedbackExport(fb)
      if (!selectedKey && list.length > 0) {
        const active = list.find((m) => m.is_active) || list[0]
        setSelectedKey(active.model_key)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load ML model registry')
    } finally {
      setLoading(false)
    }
  }, [selectedKey, isGuest, demoBundle.models, demoBundle.telemetry])

  useEffect(() => {
    void load()
  }, [load])

  const activateModel = async (key: string) => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await apiFetch(`/models/${key}/activate`, { method: 'POST' })
      await load()
      setNotice(`Switched active inference model to ${key}. Subsequent live, manual, and batch scoring uses this model.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch active model')
    } finally {
      setBusy(false)
    }
  }

  const syncRegistry = async () => {
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await apiFetch('/models/sync', { method: 'POST' })
      await load()
      setNotice('Synced ML model registry from ml/artifacts/model_registry.json.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to sync registry')
    } finally {
      setBusy(false)
    }
  }

  const runShadowEval = async () => {
    if (!selectedKey) return
    setBusy(true)
    setError(null)
    try {
      const res = await apiFetch<{ evaluated: number; disagreement_rate_pct: number; avg_latency_ms: number }>(
        '/intelligence/shadow/evaluate',
        { method: 'POST', body: JSON.stringify({ candidate_model_key: selectedKey, limit: 50 }) }
      )
      setNotice(`Shadow eval on ${selectedKey}: ${res.evaluated} txns, ${res.disagreement_rate_pct}% disagreement, ${res.avg_latency_ms} ms avg.`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Shadow evaluation failed')
    } finally {
      setBusy(false)
    }
  }

  const runControlledRetrain = async () => {
    setBusy(true)
    setError(null)
    try {
      const res = await apiFetch<{ status: string; feedback_rows: number; min_required_feedback: number; note: string }>(
        '/intelligence/retrain',
        { method: 'POST' }
      )
      setRetrainResult(res)
      setNotice(`Retrain candidate check: ${res.status} (${res.feedback_rows}/${res.min_required_feedback} feedback rows).`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Retrain check failed')
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <Skeleton className="h-96 w-full" />
  if (error && models.length === 0) return <ErrorBanner message={error} onRetry={load} />

  const selected = models.find((m) => m.model_key === selectedKey) || models[0]
  const testMetrics = selected?.metadata_json?.test_metrics
  const cm = testMetrics?.confusion_matrix
  const split = selected?.metadata_json?.split_summary

  return (
    <div className="space-y-6">
      <PageHeader
        title="Model performance"
        subtitle="Held-out time-split comparison across Logistic Regression, Random Forest, and XGBoost"
        actions={
          isAdmin && (
            <Button variant="outline" size="sm" onClick={syncRegistry} disabled={busy}>
              <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.5} /> Sync registry
            </Button>
          )
        }
      />

      {error && <ErrorBanner message={error} />}
      {notice && <NoticeBanner variant="success" title="Registry updated" description={notice} />}

      <ModelsIntelligenceTabs
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        missedFraud={missedFraud}
        drift={drift}
        shadowSummary={shadowSummary}
        feedbackExport={feedbackExport}
        retrainResult={retrainResult}
        isAdmin={isAdmin}
        isGuest={isGuest}
        selectedKey={selectedKey}
        onRunShadow={runShadowEval}
        onRetrain={runControlledRetrain}
        busy={busy}
      />

      {activeTab === 'overview' && (
        <>
          {selected && (
        <NoticeBanner
          variant={selected.dataset_source === 'paysim_csv' ? 'success' : 'warning'}
          title={
            selected.dataset_source === 'paysim_csv'
              ? `Dataset: official PaySim CSV (${selected.dataset_label})`
              : `Dataset disclosure: ${selected.dataset_label}`
          }
          description={`Rows: ${selected.metadata_json.dataset_total_rows?.toLocaleString() ?? '—'} · fraud rate ${((selected.metadata_json.dataset_fraud_rate ?? 0) * 100).toFixed(2)}% · version ${selected.version}. Metrics are read directly from ml/artifacts/model_registry.json.`}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {models.map((m) => {
          const isSelected = selected?.model_key === m.model_key
          return (
            <Card
              key={m.model_key}
              className={`rl-shadow-card-hover p-5 space-y-4 cursor-pointer transition-[background-color,border-color,box-shadow,transform] duration-150 ease-ui hover:-translate-y-[1px] active:scale-[0.99] ${
                isSelected ? 'border-foreground/35 bg-secondary/40' : 'hover:bg-secondary/25 hover:border-foreground/20'
              }`}
              onClick={() => setSelectedKey(m.model_key)}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-medium text-foreground">{m.name}</h3>
                  <p className="text-xs text-muted-foreground font-mono mt-0.5">{m.class_weight_strategy}</p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {m.is_champion && <Badge variant="medium">Champion</Badge>}
                  {m.is_active && <Badge variant="low">Active</Badge>}
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                <MetricBox label="PR-AUC" value={formatPct(m.pr_auc, 2)} />
                <MetricBox label="ROC-AUC" value={formatPct(m.roc_auc, 2)} />
                <MetricBox label="F1 score" value={formatPct(m.f1_score, 2)} />
                <MetricBox label="Precision" value={formatPct(m.precision, 1)} />
                <MetricBox label="Recall" value={formatPct(m.recall, 1)} />
                <MetricBox label="Threshold" value={m.optimal_threshold.toFixed(3)} />
              </div>

              {isAdmin && !m.is_active && (
                <Button
                  size="sm"
                  variant="outline"
                  className="w-full"
                  disabled={busy}
                  onClick={(e) => {
                    e.stopPropagation()
                    void activateModel(m.model_key)
                  }}
                >
                  Activate {m.name}
                </Button>
              )}
            </Card>
          )
        })}
      </div>

      {selected && testMetrics && (
        <>
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-stretch">
            <Card>
              <CardHeader>
                <CardTitle>Confusion matrix</CardTitle>
                <CardDescription>{selected.name} · threshold {selected.optimal_threshold.toFixed(3)}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {cm && (
                  <div className="grid grid-cols-2 gap-2.5">
                    <div className="rounded-lg border border-border bg-background p-4">
                      <div className="text-xs text-muted-foreground">True negative</div>
                      <div className="text-2xl font-mono font-medium tabular-nums text-emerald-700 dark:text-emerald-400 mt-1">
                        {cm.tn.toLocaleString()}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border bg-background p-4">
                      <div className="text-xs text-muted-foreground">False positive</div>
                      <div className="text-2xl font-mono font-medium tabular-nums text-amber-700 dark:text-amber-400 mt-1">
                        {cm.fp.toLocaleString()}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border bg-background p-4">
                      <div className="text-xs text-muted-foreground">False negative</div>
                      <div className="text-2xl font-mono font-medium tabular-nums text-red-600 dark:text-red-400 mt-1">
                        {cm.fn.toLocaleString()}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border bg-background p-4">
                      <div className="text-xs text-muted-foreground">True positive</div>
                      <div className="text-2xl font-mono font-medium tabular-nums text-foreground mt-1">
                        {cm.tp.toLocaleString()}
                      </div>
                    </div>
                  </div>
                )}

                {split && (
                  <div className="rounded-lg border border-border bg-background p-3 text-xs space-y-1">
                    <div className="font-medium text-foreground">Time-based split (by step)</div>
                    <div className="font-mono text-muted-foreground">
                      Train: {split.train_rows.toLocaleString()} ({split.train_fraud} fraud) · {split.train_steps[0]}–{split.train_steps[1]}
                    </div>
                    <div className="font-mono text-muted-foreground">
                      Val: {split.val_rows.toLocaleString()} ({split.val_fraud} fraud) · {split.val_steps[0]}–{split.val_steps[1]}
                    </div>
                    <div className="font-mono text-muted-foreground">
                      Test: {split.test_rows.toLocaleString()} ({split.test_fraud} fraud) · {split.test_steps[0]}–{split.test_steps[1]}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Precision–recall curve</CardTitle>
                <CardDescription>PR-AUC {formatPct(selected.pr_auc, 2)}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={testMetrics.pr_curve} margin={{ top: 6, right: 12, left: -12, bottom: 10 }}>
                      <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" />
                      <XAxis dataKey="x" type="number" domain={[0, 1]} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} label={{ value: 'Recall', position: 'insideBottom', offset: -6, fontSize: 11, fill: 'hsl(var(--muted-foreground))' }} />
                      <YAxis domain={[0, 1]} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }} labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }} itemStyle={{ color: 'hsl(var(--foreground))' }} />
                      <Line type="monotone" dataKey="y" name="Precision" stroke="hsl(var(--accent))" dot={false} strokeWidth={2} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>ROC curve</CardTitle>
                <CardDescription>ROC-AUC {formatPct(selected.roc_auc, 2)}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={testMetrics.roc_curve} margin={{ top: 6, right: 12, left: -12, bottom: 10 }}>
                      <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" />
                      <XAxis dataKey="x" type="number" domain={[0, 1]} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} label={{ value: 'FPR', position: 'insideBottom', offset: -6, fontSize: 11, fill: 'hsl(var(--muted-foreground))' }} />
                      <YAxis domain={[0, 1]} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }} labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }} itemStyle={{ color: 'hsl(var(--foreground))' }} />
                      <Line type="monotone" dataKey="y" name="TPR" stroke="hsl(var(--foreground))" dot={false} strokeWidth={1.75} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
            <Card className="xl:col-span-2">
              <CardHeader>
                <CardTitle>Validation threshold sweep</CardTitle>
                <CardDescription>Precision, recall, and F1 across classification thresholds</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={selected.metadata_json.threshold_sweep || []} margin={{ top: 6, right: 12, left: -12, bottom: 6 }}>
                      <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" />
                      <XAxis dataKey="threshold" minTickGap={28} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                      <YAxis domain={[0, 1]} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }} labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }} itemStyle={{ color: 'hsl(var(--foreground))' }} />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <Line type="monotone" dataKey="precision" name="Precision" stroke="hsl(var(--muted-foreground))" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                      <Line type="monotone" dataKey="recall" name="Recall" stroke="#e5a43a" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                      <Line type="monotone" dataKey="f1" name="F1 score" stroke="#4cc38a" dot={false} strokeWidth={2} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Leakage safeguards</CardTitle>
                <CardDescription>Enforced in ml/features.py and ml/train.py</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="divide-y divide-border text-xs">
                  {(selected.metadata_json.leakage_safeguards || []).map((item, idx) => (
                    <li key={idx} className="py-2.5 text-foreground leading-relaxed">
                      {item}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {telemetry && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
            <KpiCard label="Live scored txns" value={telemetry.total_scored.toLocaleString()} hint="Across all active models" />
            <KpiCard
              label="Adjudicated cases"
              value={telemetry.adjudicated_total.toLocaleString()}
              hint={`${telemetry.confirmed_fraud} fraud · ${telemetry.false_alarm} false alarm`}
            />
            <KpiCard
              label="Analyst precision"
              value={telemetry.analyst_precision_pct !== null ? `${telemetry.analyst_precision_pct.toFixed(1)}%` : '—'}
              hint="Confirmed fraud / adjudicated"
              tone="low"
            />
            <KpiCard
              label="False alarm rate"
              value={telemetry.false_alarm_rate_pct !== null ? `${telemetry.false_alarm_rate_pct.toFixed(1)}%` : '—'}
              hint="Dismissed / adjudicated"
              tone={telemetry.false_alarm_rate_pct !== null && telemetry.false_alarm_rate_pct > 35 ? 'high' : 'default'}
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
            <Card className="xl:col-span-2">
              <CardHeader>
                <CardTitle>Score calibration histogram</CardTitle>
                <CardDescription>Distribution of persisted risk scores (0–100) vs flagged volume</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={telemetry.score_histogram} margin={{ top: 6, right: 12, left: -12, bottom: 4 }}>
                      <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                      <XAxis dataKey="range" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                      <Tooltip cursor={{ fill: 'hsl(var(--secondary))' }} contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }} labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }} itemStyle={{ color: 'hsl(var(--foreground))' }} />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      <Bar dataKey="total" name="Total" fill="hsl(var(--muted-foreground))" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                      <Bar dataKey="flagged" name="Flagged" fill="#e5484d" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Live scoring by model</CardTitle>
                <CardDescription>Observed score average and alert share</CardDescription>
              </CardHeader>
              <CardContent>
                {telemetry.by_model.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No transactions scored yet.</p>
                ) : (
                  <ul className="divide-y divide-border text-xs">
                    {telemetry.by_model.map((m) => (
                      <li key={m.model_key} className="py-2.5 flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <div className="font-mono font-medium text-foreground truncate">{m.model_key}</div>
                          <div className="text-muted-foreground font-mono tabular-nums">
                            {m.scored_count.toLocaleString()} scored · {m.flagged_count.toLocaleString()} flagged
                          </div>
                        </div>
                        <span className="font-mono tabular-nums text-foreground shrink-0">
                          avg {m.avg_score.toFixed(1)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  )
}

function MetricBox({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-background py-2 px-2.5">
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className="font-mono font-medium tabular-nums mt-0.5 text-foreground">{value}</div>
    </div>
  )
}

function ModelsIntelligenceTabs({
  activeTab,
  setActiveTab,
  missedFraud,
  drift,
  shadowSummary,
  feedbackExport,
  retrainResult,
  isAdmin,
  isGuest,
  selectedKey,
  onRunShadow,
  onRetrain,
  busy,
}: {
  activeTab: 'overview' | 'missed' | 'drift' | 'shadow'
  setActiveTab: (t: 'overview' | 'missed' | 'drift' | 'shadow') => void
  missedFraud: MissedFraudPayload | null
  drift: DriftPayload | null
  shadowSummary: ShadowSummaryPayload | null
  feedbackExport: { count: number; selection_bias_disclosure: string } | null
  retrainResult: { status: string; feedback_rows: number; min_required_feedback: number; note: string } | null
  isAdmin: boolean
  isGuest: boolean
  selectedKey: string
  onRunShadow: () => void
  onRetrain: () => void
  busy: boolean
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1.5 border-b border-border pb-2">
        {[
          { id: 'overview', label: 'Overview & Metrics' },
          { id: 'missed', label: 'Missed Fraud Explorer' },
          { id: 'drift', label: 'Drift & Calibration' },
          { id: 'shadow', label: 'Shadow & Retrain' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setActiveTab(t.id as 'overview' | 'missed' | 'drift' | 'shadow')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
              activeTab === t.id
                ? 'bg-primary text-primary-foreground'
                : 'bg-muted/50 text-muted-foreground hover:text-foreground'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === 'missed' && (
        <Card>
          <CardHeader>
            <CardTitle>Missed Fraud Explorer (FN / FP)</CardTitle>
            <CardDescription>
              {missedFraud
                ? `${missedFraud.labelled_count} of ${missedFraud.total_records} records labelled (${missedFraud.label_coverage_pct}% coverage)`
                : 'Labelled ground-truth comparison across ML, Rules, and Hybrid policy'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!missedFraud ? (
              <p className="text-xs text-muted-foreground">Sign in to inspect workspace missed-fraud records.</p>
            ) : (
              <>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                  {[
                    { name: 'Hybrid Policy', cm: missedFraud.hybrid_confusion },
                    { name: 'ML Only', cm: missedFraud.ml_only_confusion },
                    { name: 'Rules Only', cm: missedFraud.rules_only_confusion },
                  ].map((item) => (
                    <div key={item.name} className="rounded-lg border border-border p-3 space-y-1.5">
                      <div className="font-medium text-foreground">{item.name}</div>
                      <div className="grid grid-cols-2 gap-1 font-mono text-[11px]">
                        <span>TP: {item.cm.tp}</span>
                        <span>FP: {item.cm.fp}</span>
                        <span className="text-danger">FN: {item.cm.fn}</span>
                        <span>TN: {item.cm.tn}</span>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs font-medium text-danger mb-2">
                      False Negatives ({missedFraud.false_negatives.length})
                    </div>
                    {missedFraud.false_negatives.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No missed fraud in labelled rows.</p>
                    ) : (
                      <ul className="space-y-1 text-xs">
                        {missedFraud.false_negatives.slice(0, 6).map((r) => (
                          <li key={r.id} className="flex justify-between font-mono">
                            <span>{r.txn_ref} · {r.tx_type}</span>
                            <span>{formatCurrency(r.amount)} ({Math.round(r.combined_score)}%)</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <div className="text-xs font-medium text-warning mb-2">
                      False Positives ({missedFraud.false_positives.length})
                    </div>
                    {missedFraud.false_positives.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No false alarms in labelled rows.</p>
                    ) : (
                      <ul className="space-y-1 text-xs">
                        {missedFraud.false_positives.slice(0, 6).map((r) => (
                          <li key={r.id} className="flex justify-between font-mono">
                            <span>{r.txn_ref} · {r.tx_type}</span>
                            <span>{formatCurrency(r.amount)} ({Math.round(r.combined_score)}%)</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'drift' && (
        <Card>
          <CardHeader>
            <CardTitle>Model Drift (PSI) & Probability Calibration</CardTitle>
            <CardDescription>{drift?.note || 'Compares early vs recent scored score distributions and Brier calibration.'}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!drift ? (
              <p className="text-xs text-muted-foreground">Drift telemetry unavailable in guest mode.</p>
            ) : (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <MetricBox label="Samples" value={String(drift.sample_count)} />
                  <MetricBox label="PSI Score" value={drift.psi_score !== null ? drift.psi_score.toFixed(4) : 'N/A'} />
                  <MetricBox label="Brier Score" value={drift.brier_score !== null ? drift.brier_score.toFixed(4) : 'N/A'} />
                  <div className="rounded-lg border border-border bg-background py-2 px-2.5 flex items-center gap-2">
                    {drift.drift_alert ? (
                      <AlertTriangle className="h-4 w-4 text-warning" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-primary" />
                    )}
                    <div>
                      <div className="text-[11px] text-muted-foreground">Drift Status</div>
                      <div className="text-xs font-medium">{drift.drift_alert ? 'Drift Alert' : drift.status === 'ok' ? 'Stable' : 'Pending'}</div>
                    </div>
                  </div>
                </div>
                {drift.reliability_curve.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-medium text-foreground">Reliability Curve (ML Probability vs Observed Fraud)</div>
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                      {drift.reliability_curve.map((pt) => (
                        <div key={pt.bin} className="rounded-lg border border-border p-2 font-mono">
                          <div className="text-muted-foreground">{pt.bin}</div>
                          <div>Pred: {(pt.mean_predicted_prob * 100).toFixed(1)}%</div>
                          <div>Obs: {(pt.observed_fraud_rate * 100).toFixed(1)}%</div>
                          <div className="text-[10px] text-muted-foreground">n={pt.count}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}

      {activeTab === 'shadow' && (
        <Card>
          <CardHeader>
            <CardTitle>Shadow Model Testing & Controlled Retrain</CardTitle>
            <CardDescription>
              Run candidate models silently without creating alerts or changing active decisions.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <MetricBox label="Shadow Evaluated" value={String(shadowSummary?.evaluated ?? 0)} />
              <MetricBox label="Disagreement Rate" value={`${shadowSummary?.disagreement_rate_pct ?? 0}%`} />
              <MetricBox label="Avg Shadow Latency" value={`${shadowSummary?.avg_latency_ms ?? 0} ms`} />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" disabled={busy || isGuest || !selectedKey} onClick={onRunShadow}>
                Run Shadow Eval ({selectedKey || 'candidate'})
              </Button>
              {isAdmin && (
                <Button size="sm" variant="outline" disabled={busy || isGuest} onClick={onRetrain}>
                  Evaluate Retrain Candidate
                </Button>
              )}
            </div>
            {feedbackExport && (
              <div className="rounded-lg border border-border bg-muted/20 p-3 text-xs space-y-1">
                <div className="font-medium text-foreground">Analyst Feedback Pool: {feedbackExport.count} labels</div>
                <p className="text-muted-foreground">{feedbackExport.selection_bias_disclosure}</p>
              </div>
            )}
            {retrainResult && (
              <div className="rounded-lg border border-border p-3 text-xs space-y-1">
                <div className="font-medium text-foreground">
                  Retrain Gate: {retrainResult.status} ({retrainResult.feedback_rows}/{retrainResult.min_required_feedback} feedback rows)
                </div>
                <p className="text-muted-foreground">{retrainResult.note}</p>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
