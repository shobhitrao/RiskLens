import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, ChevronLeft, ChevronRight, ExternalLink, RotateCcw, Search, ShieldAlert, XCircle } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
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
  const [searchParams, setSearchParams] = useSearchParams()
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const [data, setData] = useState<Paginated<FraudCase> | null>(null)
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') || 'all')
  const [riskFilter, setRiskFilter] = useState(searchParams.get('risk') || 'all')
  const [search, setSearch] = useState(searchParams.get('search') || '')
  const [page, setPage] = useState(Math.max(1, Number(searchParams.get('page') || 1)))
  const [selected, setSelected] = useState<FraudCase | null>(null)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [loading, setLoading] = useState(true)
  const [acting, setActing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)
  const reqSeqRef = useRef(0)

  const syncUrlParams = useCallback(
    (nextPage: number, nextStatus: string, nextRisk: string, nextSearch: string) => {
      const p = new URLSearchParams()
      if (nextPage > 1) p.set('page', String(nextPage))
      if (nextStatus !== 'all') p.set('status', nextStatus)
      if (nextRisk !== 'all') p.set('risk', nextRisk)
      if (nextSearch.trim()) p.set('search', nextSearch.trim())
      setSearchParams(p, { replace: true })
    },
    [setSearchParams],
  )

  const load = useCallback(async () => {
    const seq = ++reqSeqRef.current
    const pageSize = 50
    if (isGuest) {
      const q = search.trim().toLowerCase()
      const filtered = demoBundle.cases.filter((c) => {
        if (statusFilter !== 'all' && c.status !== statusFilter) return false
        if (riskFilter !== 'all' && c.transaction.risk_level !== riskFilter) return false
        if (q) {
          const hay = `${c.case_ref} ${c.transaction.txn_ref} ${c.transaction.location || ''} ${c.transaction.merchant_name || ''}`.toLowerCase()
          if (!hay.includes(q)) return false
        }
        return true
      })
      const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize))
      const safePage = Math.min(page, totalPages)
      const items = filtered.slice((safePage - 1) * pageSize, safePage * pageSize)
      if (seq !== reqSeqRef.current) return
      setData({ items, total: filtered.length, page: safePage, page_size: pageSize, total_pages: totalPages })
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (statusFilter !== 'all') params.set('status', statusFilter)
      if (riskFilter !== 'all') params.set('risk_level', riskFilter)
      if (search.trim()) params.set('search', search.trim())
      const res = await apiFetch<Paginated<FraudCase>>(`/alerts?${params.toString()}`)
      if (seq !== reqSeqRef.current) return
      setData(res)
      if (selected) {
        const refreshed = res.items.find((i) => i.id === selected.id && i.transaction_id === selected.transaction_id)
        if (refreshed) setSelected(refreshed)
      }
    } catch (err) {
      if (seq !== reqSeqRef.current) return
      setError(err instanceof Error ? err.message : 'Failed to load fraud alerts')
    } finally {
      if (seq === reqSeqRef.current) setLoading(false)
    }
  }, [page, statusFilter, riskFilter, search, selected?.id, selected?.transaction_id, isGuest, demoBundle.cases])

  useEffect(() => {
    const t = window.setTimeout(() => void load(), 150)
    return () => window.clearTimeout(t)
  }, [load])

  const openCaseManually = async (txnId: number) => {
    if (!requireAuth('Sign in to open an investigation case from this alert.', () => void openCaseManually(txnId))) {
      return
    }
    setActing(true)
    setError(null)
    try {
      const opened = await apiFetch<FraudCase>(`/alerts/${txnId}/open-case`, { method: 'POST' })
      setSelected(opened)
      setFeedback(`Opened case ${opened.case_ref} for ${opened.transaction.txn_ref}.`)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to open case')
    } finally {
      setActing(false)
    }
  }

  const decide = async (caseId: number, status: 'confirmed_fraud' | 'false_alarm' | 'investigating') => {
    if (!requireAuth('Sign in to triage fraud alerts and update case dispositions.', () => void decide(caseId, status))) {
      return
    }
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

  const toggleSelectId = (caseId: number) => {
    setSelectedIds((prev) => (prev.includes(caseId) ? prev.filter((id) => id !== caseId) : [...prev, caseId]))
  }

  const bulkDecide = async (status: 'confirmed_fraud' | 'false_alarm' | 'investigating') => {
    if (selectedIds.length === 0) return
    if (!requireAuth('Sign in to bulk-update fraud alert dispositions.', () => void bulkDecide(status))) {
      return
    }
    setActing(true)
    setError(null)
    setFeedback(null)
    try {
      const res = await apiFetch<{ updated_count: number; status: string }>('/cases/bulk-update', {
        method: 'POST',
        body: JSON.stringify({
          case_ids: selectedIds,
          status,
          resolution_summary:
            status === 'confirmed_fraud'
              ? 'Bulk confirmed fraud via Fraud Alerts review queue.'
              : status === 'false_alarm'
                ? 'Bulk dismissed as false alarm via Fraud Alerts review queue.'
                : 'Bulk marked under investigation.',
        }),
      })
      const label = status === 'confirmed_fraud' ? 'Confirmed fraud' : status === 'false_alarm' ? 'False alarm' : 'Investigating'
      setFeedback(`Updated ${res.updated_count} selected alert${res.updated_count === 1 ? '' : 's'} to ${label}.`)
      setSelectedIds([])
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bulk update failed')
    } finally {
      setActing(false)
    }
  }

  const hasFilters = Boolean(search.trim() || statusFilter !== 'all' || riskFilter !== 'all')
  const resetFilters = () => {
    setSearch('')
    setStatusFilter('all')
    setRiskFilter('all')
    setPage(1)
    setSelectedIds([])
    syncUrlParams(1, 'all', 'all', '')
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Fraud alerts"
        subtitle="Review queue for flagged transactions and analyst dispositions"
        actions={
          hasFilters ? (
            <Button variant="outline" size="sm" onClick={resetFilters}>
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} /> Reset
            </Button>
          ) : undefined
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {feedback && <NoticeBanner variant="success" title="Disposition saved" description={feedback} />}

      {selectedIds.length > 0 && (
        <div className="rl-fade-in rl-shadow-card flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-xs">
          <div className="flex items-center gap-3">
            <span className="font-mono font-medium text-foreground">{selectedIds.length} selected on this page</span>
            <button
              type="button"
              onClick={() => setSelectedIds([])}
              className="text-muted-foreground hover:text-foreground underline underline-offset-4 cursor-pointer"
            >
              Clear
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="destructive" disabled={acting} onClick={() => void bulkDecide('confirmed_fraud')}>
              <XCircle className="h-3.5 w-3.5" strokeWidth={1.5} /> Confirm fraud
            </Button>
            <Button size="sm" variant="success" disabled={acting} onClick={() => void bulkDecide('false_alarm')}>
              <CheckCircle2 className="h-3.5 w-3.5" strokeWidth={1.5} /> Mark false alarm
            </Button>
            <Button size="sm" variant="outline" disabled={acting} onClick={() => void bulkDecide('investigating')}>
              Investigating
            </Button>
          </div>
        </div>
      )}

      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="relative md:col-span-2">
            <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none text-muted-foreground" strokeWidth={1.5} />
            <Input
              id="alerts-search"
              className="pl-9"
              placeholder="Search alerts"
              value={search}
              onChange={(e) => {
                const v = e.target.value
                setSearch(v)
                setPage(1)
                setSelectedIds([])
                syncUrlParams(1, statusFilter, riskFilter, v)
              }}
            />
          </div>
          <Select
            id="alerts-status"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              const v = e.target.value
              setStatusFilter(v)
              setPage(1)
              setSelectedIds([])
              syncUrlParams(1, v, riskFilter, search)
            }}
          >
            <option value="all">All statuses</option>
            <option value="open">Pending review</option>
            <option value="investigating">Investigating</option>
            <option value="escalated">Escalated</option>
            <option value="confirmed_fraud">Confirmed fraud</option>
            <option value="false_alarm">False alarm</option>
          </Select>
          <Select
            id="alerts-risk"
            aria-label="Filter by risk level"
            value={riskFilter}
            onChange={(e) => {
              const v = e.target.value
              setRiskFilter(v)
              setPage(1)
              setSelectedIds([])
              syncUrlParams(1, statusFilter, v, search)
            }}
          >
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
            <div className="flex items-center justify-between px-1 pb-1 text-xs text-muted-foreground">
              <span className="font-mono tabular-nums">
                Showing {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} of {data.total}
              </span>
              <button
                type="button"
                onClick={() =>
                  setSelectedIds(
                    selectedIds.length === data.items.length ? [] : data.items.map((item) => item.id),
                  )
                }
                className="hover:text-foreground underline underline-offset-4 cursor-pointer"
              >
                {selectedIds.length === data.items.length ? 'Unselect all' : 'Select all'}
              </button>
            </div>
            {data.items.map((alert) => {
              const isChecked = alert.id > 0 && selectedIds.includes(alert.id)
              return (
                <div
                  key={alert.transaction_id}
                  className={`rl-shadow-card rl-shadow-card-hover w-full rounded-xl border p-4 transition-[background-color,border-color,box-shadow] duration-150 ease-ui ${
                    selected?.transaction_id === alert.transaction_id
                      ? 'border-foreground/30 bg-secondary'
                      : 'border-border bg-card hover:bg-secondary/50 hover:border-foreground/20'
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <label
                      className="p-2 -m-2 shrink-0 flex items-center justify-center cursor-pointer"
                      aria-label={`Select alert ${alert.transaction.txn_ref}`}
                    >
                      <input
                        type="checkbox"
                        disabled={alert.id === 0}
                        checked={isChecked}
                        onChange={() => alert.id > 0 && toggleSelectId(alert.id)}
                        className="h-4 w-4 rounded border-border accent-[hsl(var(--accent))] cursor-pointer"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(alert)
                        window.scrollTo({ top: 0, behavior: 'smooth' })
                      }}
                      className="flex-1 min-w-0 text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-medium text-foreground truncate">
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
                  </div>
                </div>
              )
            })}
            {data.total_pages > 1 && (
              <div className="flex items-center justify-between pt-2 px-1 text-xs text-muted-foreground">
                <span className="font-mono">
                  Page {data.page} / {data.total_pages}
                </span>
                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={data.page <= 1}
                    onClick={() => {
                      const next = Math.max(1, page - 1)
                      setPage(next)
                      setSelectedIds([])
                      syncUrlParams(next, statusFilter, riskFilter, search)
                    }}
                  >
                    <ChevronLeft className="h-3.5 w-3.5" /> Prev
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={data.page >= data.total_pages}
                    onClick={() => {
                      const next = Math.min(data.total_pages, page + 1)
                      setPage(next)
                      setSelectedIds([])
                      syncUrlParams(next, statusFilter, riskFilter, search)
                    }}
                  >
                    Next <ChevronRight className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            )}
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
                    {selected.id > 0 ? (
                      <Button size="sm" variant="outline" onClick={() => navigate(`/cases?caseId=${selected.id}`)}>
                        Full case <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} />
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={acting}
                        onClick={() => void openCaseManually(selected.transaction_id)}
                      >
                        Open case
                      </Button>
                    )}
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
