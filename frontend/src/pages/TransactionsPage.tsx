import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Download, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Select, Skeleton } from '@/components/ui/form-controls'
import {
  EmptyState,
  ErrorBanner,
  PageHeader,
  RiskBadge,
  SourceBadge,
} from '@/components/shared/StatusUI'
import { TransactionDrawer } from '@/components/shared/TransactionDrawer'
import { formatCurrency, formatDateTime, formatPct } from '@/lib/utils'
import type { Paginated, Transaction } from '@/types'

export function TransactionsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const urlSearch = searchParams.get('search') ?? ''
  const [data, setData] = useState<Paginated<Transaction> | null>(null)
  const [search, setSearch] = useState(urlSearch)
  const [riskLevel, setRiskLevel] = useState('all')
  const [txType, setTxType] = useState('all')
  const [source, setSource] = useState('all')
  const [sortBy, setSortBy] = useState('created_at')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<Transaction | null>(null)
  const [filtersOpen, setFiltersOpen] = useState(false)

  const activeFilterCount = [riskLevel !== 'all', txType !== 'all', source !== 'all', sortBy !== 'created_at'].filter(Boolean).length
  const hasAnyFilter = activeFilterCount > 0 || search.trim().length > 0

  useEffect(() => {
    if (urlSearch && urlSearch !== search) {
      setSearch(urlSearch)
      setPage(1)
    }
  }, [urlSearch])

  const resetFilters = () => {
    setSearch('')
    setRiskLevel('all')
    setTxType('all')
    setSource('all')
    setSortBy('created_at')
    setPage(1)
    if (urlSearch) setSearchParams({})
  }

  const load = useCallback(async () => {
    if (isGuest) {
      const q = search.trim().toLowerCase()
      const filtered = demoBundle.transactions.filter((t) => {
        if (q) {
          const hay = `${t.txn_ref} ${t.location || ''} ${t.merchant_name || ''} ${t.name_orig} ${t.name_dest}`.toLowerCase()
          if (!hay.includes(q)) return false
        }
        if (riskLevel !== 'all' && t.risk_level !== riskLevel) return false
        if (txType !== 'all' && t.tx_type !== txType) return false
        if (source !== 'all' && t.source !== source) return false
        return true
      })
      filtered.sort((a, b) => {
        if (sortBy === 'amount') return b.amount - a.amount
        if (sortBy === 'combined_score') return b.combined_score - a.combined_score
        if (sortBy === 'ml_probability') return b.ml_probability - a.ml_probability
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      })
      const pageSize = 15
      const total = filtered.length
      const totalPages = Math.max(1, Math.ceil(total / pageSize))
      const slice = filtered.slice((page - 1) * pageSize, page * pageSize)
      setData({ items: slice, total, page, page_size: pageSize, total_pages: totalPages })
      setError(null)
      setLoading(false)
      return
    }
    try {
      setLoading(true)
      setError(null)
      const params = new URLSearchParams({
        page: String(page),
        page_size: '15',
        sort_by: sortBy,
        sort_dir: 'desc',
      })
      if (search.trim()) params.set('search', search.trim())
      if (riskLevel !== 'all') params.set('risk_level', riskLevel)
      if (txType !== 'all') params.set('tx_type', txType)
      if (source !== 'all') params.set('source', source)

      const res = await apiFetch<Paginated<Transaction>>(`/transactions?${params.toString()}`)
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load transactions')
    } finally {
      setLoading(false)
    }
  }, [page, search, riskLevel, txType, source, sortBy, isGuest, demoBundle.transactions])

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 150)
    return () => window.clearTimeout(timer)
  }, [load])

  const exportCsv = async () => {
    if (!requireAuth('Sign in to export transaction data as CSV.', () => void exportCsv())) {
      return
    }
    const params = new URLSearchParams()
    if (riskLevel !== 'all') params.set('risk_level', riskLevel)
    if (source !== 'all') params.set('source', source)
    const qs = params.toString() ? `?${params.toString()}` : ''
    try {
      await downloadAuthenticatedCsv(`/reports/export/transactions.csv${qs}`, 'risklens_transactions.csv')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transactions"
        subtitle="Search, filter, and inspect every scored transaction"
        actions={
          <div className="flex items-center gap-2">
            {hasAnyFilter && (
              <Button variant="outline" size="sm" onClick={resetFilters}>
                <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} /> Reset
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={exportCsv}>
              <Download className="h-4 w-4" strokeWidth={1.5} /> Export CSV
            </Button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      <Card className="p-3.5 sm:p-4">
        <div className="flex flex-col md:grid md:grid-cols-6 gap-2.5 sm:gap-3">
          <div className="flex items-center gap-2 md:col-span-2">
            <div className="relative flex-1">
              <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none text-muted-foreground" strokeWidth={1.5} />
              <Input
                id="tx-search"
                className="pl-9"
                placeholder="Search transactions"
                value={search}
                onChange={(e) => {
                  setPage(1)
                  setSearch(e.target.value)
                }}
              />
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="md:hidden h-10 shrink-0"
              onClick={() => setFiltersOpen((v) => !v)}
            >
              <SlidersHorizontal className="h-4 w-4" strokeWidth={1.5} />
              Filters{activeFilterCount > 0 ? ` (${activeFilterCount})` : ''}
            </Button>
          </div>
          <div className={`${filtersOpen ? 'grid' : 'hidden'} md:contents grid-cols-2 gap-2.5`}>
            <Select id="tx-risk-filter" aria-label="Filter by risk" value={riskLevel} onChange={(e) => { setPage(1); setRiskLevel(e.target.value) }}>
              <option value="all">All risks</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </Select>
            <Select id="tx-type-filter" aria-label="Filter by type" value={txType} onChange={(e) => { setPage(1); setTxType(e.target.value) }}>
              <option value="all">All types</option>
              <option value="PAYMENT">PAYMENT</option>
              <option value="TRANSFER">TRANSFER</option>
              <option value="CASH_OUT">CASH_OUT</option>
              <option value="DEBIT">DEBIT</option>
              <option value="CASH_IN">CASH_IN</option>
            </Select>
            <Select id="tx-source-filter" aria-label="Filter by source" value={source} onChange={(e) => { setPage(1); setSource(e.target.value) }}>
              <option value="all">All sources</option>
              <option value="simulated">Simulated stream</option>
              <option value="manual">Manual check</option>
              <option value="batch_csv">Batch CSV</option>
            </Select>
            <Select id="tx-sort" aria-label="Sort transactions" value={sortBy} onChange={(e) => { setPage(1); setSortBy(e.target.value) }}>
              <option value="created_at">Sort: newest</option>
              <option value="combined_score">Sort: score</option>
              <option value="ml_probability">Sort: ML probability</option>
              <option value="amount">Sort: amount</option>
            </Select>
          </div>
        </div>
      </Card>

      {loading ? (
        <Skeleton className="h-80 w-full" />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No transactions matched"
          description="Adjust search or filters to view results."
        />
      ) : (
        <Card className="overflow-hidden">
          {/* Mobile card list (<768px) */}
          <div className="md:hidden divide-y divide-border">
            {data.items.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setSelected(t)}
                className="w-full p-4 flex items-center justify-between gap-3 text-left active:bg-secondary/60 transition-colors cursor-pointer"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-medium whitespace-nowrap">{t.txn_ref}</span>
                    <span className="font-mono text-[11px] text-muted-foreground">{t.tx_type}</span>
                  </div>
                  <div className="text-xs text-muted-foreground truncate">
                    {t.location ?? '—'} · <SourceBadge source={t.source} isSimulated={t.is_simulated} /> · ML {formatPct(t.ml_probability, 0)}
                  </div>
                  <div className="text-[11px] font-mono text-muted-foreground">{formatDateTime(t.created_at)}</div>
                </div>
                <div className="text-right shrink-0 space-y-1">
                  <div className="font-mono text-xs font-medium tabular-nums">
                    {formatCurrency(t.amount, t.currency)}
                  </div>
                  <RiskBadge level={t.risk_level} score={t.combined_score} />
                </div>
              </button>
            ))}
          </div>

          {/* Desktop table (>=768px) */}
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b border-border bg-secondary/40 text-left text-muted-foreground">
                <tr>
                  <th className="px-4 py-3 font-medium">Reference</th>
                  <th className="px-3 py-3 font-medium">Timestamp</th>
                  <th className="px-3 py-3 font-medium">Type</th>
                  <th className="px-3 py-3 font-medium text-right">Amount</th>
                  <th className="px-3 py-3 font-medium">Location</th>
                  <th className="px-3 py-3 font-medium">Source</th>
                  <th className="px-3 py-3 font-medium text-right">ML prob</th>
                  <th className="px-3 py-3 font-medium text-right">Rule</th>
                  <th className="px-3 py-3 font-medium text-right">Score</th>
                  <th className="px-4 py-3 font-medium text-right">Risk</th>
                  <th className="w-8 pr-3" aria-label="Inspect" />
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.items.map((t) => (
                  <tr
                    key={t.id}
                    onClick={() => setSelected(t)}
                    className="group cursor-pointer hover:bg-secondary/50 transition-colors duration-150 ease-ui"
                  >
                    <td className="px-4 py-2.5 font-mono font-medium whitespace-nowrap">{t.txn_ref}</td>
                    <td className="px-3 py-2.5 text-muted-foreground whitespace-nowrap font-mono">{formatDateTime(t.created_at)}</td>
                    <td className="px-3 py-2.5 font-mono text-muted-foreground whitespace-nowrap">{t.tx_type}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums whitespace-nowrap text-right">{formatCurrency(t.amount, t.currency)}</td>
                    <td className="px-3 py-2.5 text-muted-foreground">{t.location ?? '—'}</td>
                    <td className="px-3 py-2.5"><SourceBadge source={t.source} isSimulated={t.is_simulated} /></td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-right">{formatPct(t.ml_probability, 1)}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-right">{t.rule_score.toFixed(0)}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums font-medium text-right">{t.combined_score.toFixed(1)}</td>
                    <td className="px-4 py-2.5 text-right"><RiskBadge level={t.risk_level} /></td>
                    <td className="pr-3 text-right text-muted-foreground">
                      <ChevronRight className="h-3.5 w-3.5 inline-block opacity-45 group-hover:opacity-100 group-hover:translate-x-0.5 transition-[opacity,transform] duration-150 ease-ui" strokeWidth={1.5} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span className="font-mono tabular-nums">
              Page {data.page} of {data.total_pages} · {data.total.toLocaleString()} total
            </span>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                <ChevronLeft className="h-3.5 w-3.5" strokeWidth={1.5} /> Prev
              </Button>
              <Button variant="outline" size="sm" disabled={page >= data.total_pages} onClick={() => setPage((p) => p + 1)}>
                Next <ChevronRight className="h-3.5 w-3.5" strokeWidth={1.5} />
              </Button>
            </div>
          </div>
        </Card>
      )}

      <TransactionDrawer transaction={selected} onClose={() => setSelected(null)} />
    </div>
  )
}
