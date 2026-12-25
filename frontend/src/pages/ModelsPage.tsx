import { useCallback, useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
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
import { formatPct } from '@/lib/utils'
import type { MLModelRecord, ModelTelemetryResponse } from '@/types'

export function ModelsPage() {
  const { isAdmin, isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const [models, setModels] = useState<MLModelRecord[]>([])
  const [telemetry, setTelemetry] = useState<ModelTelemetryResponse | null>(null)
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
      const [list, tel] = await Promise.all([
        apiFetch<MLModelRecord[]>('/models'),
        apiFetch<ModelTelemetryResponse>('/models/telemetry').catch(() => null),
      ])
      setModels(list)
      setTelemetry(tel)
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
