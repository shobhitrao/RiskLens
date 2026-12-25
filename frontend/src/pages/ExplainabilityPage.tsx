import { useCallback, useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Select, Skeleton } from '@/components/ui/form-controls'
import { ErrorBanner, NoticeBanner, PageHeader, RiskBadge } from '@/components/shared/StatusUI'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { formatCurrency } from '@/lib/utils'
import type { ExplainabilitySummary, Transaction } from '@/types'

export function ExplainabilityPage() {
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const [summary, setSummary] = useState<ExplainabilitySummary | null>(null)
  const [selectedId, setSelectedId] = useState<string>('')
  const [detail, setDetail] = useState<Transaction | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (isGuest) {
      const res = demoBundle.explainability
      setSummary(res)
      if (res.flagged_samples.length > 0) {
        setDetail(res.flagged_samples[0])
        setSelectedId(String(res.flagged_samples[0].id))
      } else if (res.selectable_transactions.length > 0) {
        setSelectedId(String(res.selectable_transactions[0].id))
      }
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const res = await apiFetch<ExplainabilitySummary>('/dashboard/explainability')
      setSummary(res)
      if (res.flagged_samples.length > 0) {
        setDetail(res.flagged_samples[0])
        setSelectedId(String(res.flagged_samples[0].id))
      } else if (res.selectable_transactions.length > 0) {
        setSelectedId(String(res.selectable_transactions[0].id))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load explainability data')
    } finally {
      setLoading(false)
    }
  }, [isGuest, demoBundle.explainability])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!selectedId) return
    if (detail && String(detail.id) === selectedId) return
    if (isGuest) {
      const found = demoBundle.transactions.find((t) => String(t.id) === selectedId)
      if (found) setDetail(found)
      return
    }
    void apiFetch<Transaction>(`/transactions/${selectedId}`)
      .then((t) => setDetail(t))
      .catch(() => {})
  }, [selectedId, detail, isGuest, demoBundle.transactions])

  if (loading) return <Skeleton className="h-96 w-full" />
  if (error) return <ErrorBanner message={error} onRetry={load} />
  if (!summary) return null

  const topGlobal = summary.global_feature_importance.slice(0, 12).map((item) => ({
    ...item,
    shortLabel: item.label.length > 32 ? `${item.label.slice(0, 31)}…` : item.label,
  }))
  const maxGlobalPct = Math.max(1, ...topGlobal.map((i) => i.importance_pct))
  const maxRuleHits = Math.max(1, ...summary.rule_frequency.map((r) => r.hits))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Explainability"
        subtitle="Global SHAP feature importance, rule trigger counts, and per-transaction breakdowns"
      />

      {summary.active_model && (
        <NoticeBanner
          title={`Explainer source: ${summary.active_model.name}`}
          description={`Dataset: ${summary.active_model.dataset_label}. Computed directly via SHAP TreeExplainer / LinearExplainer.`}
        />
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Global SHAP importance</CardTitle>
            <CardDescription>Share of mean(|SHAP|) across held-out test sample</CardDescription>
          </CardHeader>
          <CardContent>
            {/* Mobile-first stacked rows (<640px) */}
            <div className="sm:hidden space-y-2.5">
              {topGlobal.map((item) => (
                <div key={item.feature} className="space-y-1">
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <span className="text-foreground leading-snug">{item.label}</span>
                    <span className="font-mono tabular-nums text-muted-foreground shrink-0">
                      {item.importance_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="h-1.5 w-full rounded-sm bg-secondary overflow-hidden">
                    <div
                      className="rl-bar-grow h-full bg-[hsl(var(--accent))] rounded-sm"
                      style={{ width: `${(item.importance_pct / maxGlobalPct) * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>

            {/* Desktop Recharts horizontal bar chart (>=640px) */}
            <div className="hidden sm:block h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={[...topGlobal].reverse()} layout="vertical" margin={{ top: 4, right: 20, left: 8, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" horizontal={false} />
                  <XAxis type="number" unit="%" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                  <YAxis type="category" dataKey="shortLabel" width={212} tick={{ fill: 'hsl(var(--foreground))', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: 'hsl(var(--secondary))' }}
                    contentStyle={{
                      backgroundColor: 'hsl(var(--card))',
                      border: '1px solid hsl(var(--border))',
                      borderRadius: '8px',
                      fontSize: '12px',
                      color: 'hsl(var(--foreground))',
                      boxShadow: 'var(--shadow-card-hover)',
                    }}
                    labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
                    itemStyle={{ color: 'hsl(var(--foreground))' }}
                    formatter={(val: number) => [`${val.toFixed(2)}%`, 'SHAP share']}
                  />
                  <Bar dataKey="importance_pct" fill="hsl(var(--accent))" radius={[0, 3, 3, 0]} isAnimationActive animationDuration={340} animationEasing="ease-out" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Rule hit frequency</CardTitle>
            <CardDescription>Most triggered rules across recent transactions</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {summary.rule_frequency.slice(0, 10).map((r) => (
              <div key={r.code} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-foreground truncate">{r.name}</span>
                  <span className="font-mono tabular-nums text-muted-foreground shrink-0">{r.hits}</span>
                </div>
                <div className="h-1.5 w-full rounded-sm bg-secondary overflow-hidden">
                  <div
                    className="rl-bar-grow h-full bg-muted-foreground/60 rounded-sm transition-[width] duration-300 ease-ui"
                    style={{ width: `${(r.hits / maxRuleHits) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 space-y-0">
          <div>
            <CardTitle>Local transaction SHAP explorer</CardTitle>
            <CardDescription>Inspect individual feature contributions for a recent transaction</CardDescription>
          </div>
          <Select id="xai-txn-select" aria-label="Select transaction" className="w-full sm:w-80" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
            {summary.selectable_transactions.map((t) => (
              <option key={t.id} value={t.id}>
                {t.txn_ref} · {t.tx_type} · {formatCurrency(t.amount)} ({t.combined_score.toFixed(0)} {t.risk_level})
              </option>
            ))}
          </Select>
        </CardHeader>
        <CardContent>
          {detail && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-medium text-sm">{detail.txn_ref}</span>
                  <RiskBadge level={detail.risk_level} />
                </div>
                <ScoreGauge
                  score={detail.combined_score}
                  level={detail.risk_level}
                  mlScore={detail.ml_score}
                  ruleScore={detail.rule_score}
                />
                <div className="text-xs text-muted-foreground space-y-1">
                  <div>Model: <span className="font-mono text-foreground">{detail.ml_model_key}</span></div>
                  <div>Base SHAP value: <span className="font-mono text-foreground">{detail.shap_base_value ?? '—'}</span></div>
                  <div>Rules triggered: <span className="font-mono text-foreground">{detail.triggered_rules.length}</span></div>
                </div>
              </div>
              <div className="lg:col-span-2 rounded-lg border border-border p-3">
                <ShapBarChart items={detail.shap_explanation} height={260} />
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
