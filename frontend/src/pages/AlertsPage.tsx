import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, ExternalLink, Search, ShieldAlert, XCircle } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input, Select, Skeleton } from '@/components/ui/form-controls'
import {
  CaseStatusBadge,
  EmptyState,
  ErrorBanner,
  NoticeBanner,
  PageHeader,
  RiskBadge,
  SourceBadge,
} from '@/components/shared/StatusUI'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { Badge } from '@/components/ui/badge'
import { formatCurrency, formatDateTime } from '@/lib/utils'
import type { FraudCase, Paginated } from '@/types'

export function AlertsPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<Paginated<FraudCase> | null>(null)
  const [statusFilter, setStatusFilter] = useState('all')
  const [riskFilter, setRiskFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<FraudCase | null>(null)
  const [loading, setLoading] = useState(true)
  const [acting, setActing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setError(null)
      const params = new URLSearchParams({ page: '1', page_size: '50' })
      if (statusFilter !== 'all') params.set('status', statusFilter)
      if (riskFilter !== 'all') params.set('risk_level', riskFilter)
      if (search.trim()) params.set('search', search.trim())
      const res = await apiFetch<Paginated<FraudCase>>(`/alerts?${params.toString()}`)
      setData(res)
      if (selected) {
        const refreshed = res.items.find((i) => i.id === selected.id)
        if (refreshed) setSelected(refreshed)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load fraud alerts')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, riskFilter, search, selected?.id])

  useEffect(() => {
    const t = window.setTimeout(() => void load(), 150)
    return () => window.clearTimeout(t)
  }, [load])

  const decide = async (caseId: number, status: 'confirmed_fraud' | 'false_alarm' | 'investigating') => {
    setActing(true)
    setError(null)
    setFeedback(null)
    try {
      const updated = await apiFetch<FraudCase>(`/cases/${caseId}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          resolution_summary:
            status === 'confirmed_fraud'
              ? 'Confirmed fraud via Fraud Alerts review queue.'
              : status === 'false_alarm'
                ? 'Dismissed as false alarm via Fraud Alerts review queue.'
                : 'Marked under investigation.',
        }),
      })
      setSelected(updated)
      const label = status === 'confirmed_fraud' ? 'Confirmed fraud' : status === 'false_alarm' ? 'False alarm' : 'Investigating'
      setFeedback(`Updated ${updated.case_ref} (${updated.transaction.txn_ref}) to ${label}.`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update alert status')
    } finally {
      setActing(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Fraud alerts"
        subtitle="Review queue for flagged transactions and analyst dispositions"
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {feedback && <NoticeBanner variant="success" title="Disposition saved" description={feedback} />}

      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="relative md:col-span-2">
            <Search className="h-4 w-4 absolute left-3 top-2.5 text-muted-foreground" strokeWidth={1.5} />
            <Input
              id="alerts-search"
              className="pl-9"
              placeholder="Search alerts"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <Select id="alerts-status" aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All statuses</option>
            <option value="open">Pending review</option>
            <option value="investigating">Investigating</option>
            <option value="escalated">Escalated</option>
            <option value="confirmed_fraud">Confirmed fraud</option>
            <option value="false_alarm">False alarm</option>
          </Select>
          <Select id="alerts-risk" aria-label="Filter by risk level" value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)}>
            <option value="all">All risk levels</option>
            <option value="high">High risk</option>
            <option value="medium">Medium risk</option>
          </Select>
        </div>
      </Card>

      {loading ? (
        <Skeleton className="h-64 w-full" />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No matching fraud alerts"
          description="Widen filters or run manual analysis to generate alerts."
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-5 gap-4 items-start">
          <div className={`${selected ? 'hidden xl:block' : 'block'} xl:col-span-2 space-y-2 xl:max-h-[680px] xl:overflow-y-auto xl:pr-1`}>
            {data.items.map((alert) => (
              <button
                key={alert.id}
                type="button"
                onClick={() => {
                  setSelected(alert)
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
                className={`rl-shadow-card rl-shadow-card-hover w-full text-left rounded-xl border p-4 transition-[background-color,border-color,box-shadow,transform] duration-150 ease-ui active:scale-[0.99] cursor-pointer ${
                  selected?.id === alert.id
                    ? 'border-foreground/30 bg-secondary'
                    : 'border-border bg-card hover:bg-secondary/50 hover:border-foreground/20'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-medium text-foreground">
                    {alert.transaction.txn_ref} · {formatCurrency(alert.transaction.amount)}
                  </span>
                  <RiskBadge level={alert.transaction.risk_level} score={alert.transaction.combined_score} />
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <CaseStatusBadge status={alert.status} />
                  <SourceBadge source={alert.transaction.source} isSimulated={alert.transaction.is_simulated} />
                  <span className="text-[11px] font-mono text-muted-foreground">{alert.transaction.tx_type}</span>
                </div>
                <div className="mt-2 text-xs text-muted-foreground flex items-center justify-between">
                  <span>{alert.transaction.location ?? '—'}</span>
                  <span className="font-mono">{formatDateTime(alert.created_at)}</span>
                </div>
              </button>
            ))}
          </div>

          <div className={`${selected ? 'block' : 'hidden xl:block'} xl:col-span-3 space-y-3`}>
            {selected && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="xl:hidden"
                onClick={() => setSelected(null)}
              >
                <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.5} /> Back to alerts
              </Button>
            )}
            {!selected ? (
              <Card className="p-10 text-center space-y-2">
                <ShieldAlert className="h-5 w-5 mx-auto text-muted-foreground" strokeWidth={1.5} />
                <div className="text-sm font-medium text-foreground">Select an alert</div>
                <p className="text-xs text-muted-foreground">
                  Inspect triggered rules, SHAP attribution, and record a decision.
                </p>
              </Card>
            ) : (
              <Card key={selected.id} className="rl-fade-in">
                <CardContent className="p-4 sm:p-6 space-y-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-base font-medium font-mono">{selected.transaction.txn_ref}</h2>
                        <CaseStatusBadge status={selected.status} />
                        <span className="text-xs font-mono text-muted-foreground">{selected.case_ref}</span>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">
                        {formatCurrency(selected.transaction.amount)} · {selected.transaction.location ?? '—'} ·{' '}
                        {selected.transaction.device_type ?? '—'}
                      </p>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => navigate(`/cases?caseId=${selected.id}`)}>
                      Full case <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} />
                    </Button>
                  </div>

                  <ScoreGauge
                    score={selected.transaction.combined_score}
                    level={selected.transaction.risk_level}
                    mlScore={selected.transaction.ml_score}
                    ruleScore={selected.transaction.rule_score}
                  />

                  <div className="space-y-2">
                    <div className="text-xs font-medium text-muted-foreground">
                      Triggered rules ({selected.transaction.triggered_rules.length})
                    </div>
                    <ul className="divide-y divide-border rounded-lg border border-border">
                      {selected.transaction.triggered_rules.map((r, i) => (
                        <li key={`${r.code}-${i}`} className="flex items-start justify-between gap-3 px-4 py-2.5 text-xs">
                          <div>
                            <div className="font-medium text-foreground">{r.name}</div>
                            <div className="text-muted-foreground mt-0.5">{r.reason}</div>
                          </div>
                          <Badge variant={r.points >= 20 ? 'high' : 'medium'} className="font-mono shrink-0">
                            +{r.points}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="space-y-2">
                    <div className="text-xs font-medium text-muted-foreground">
                      SHAP feature attribution
                    </div>
                    <div className="rounded-lg border border-border p-3">
                      <ShapBarChart items={selected.transaction.shap_explanation} height={200} />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-border">
                    <Button
                      size="sm"
                      variant="destructive"
                      disabled={acting}
                      onClick={() => decide(selected.id, 'confirmed_fraud')}
                    >
                      <XCircle className="h-3.5 w-3.5" strokeWidth={1.5} /> Confirm fraud
                    </Button>
                    <Button
                      size="sm"
                      variant="success"
                      disabled={acting}
                      onClick={() => decide(selected.id, 'false_alarm')}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} /> Mark false alarm
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={acting}
                      onClick={() => decide(selected.id, 'investigating')}
                    >
                      Investigating
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
