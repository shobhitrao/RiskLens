import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronRight, Download, Play, Plus } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { useLiveStream } from '@/context/LiveStreamContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/form-controls'
import {
  ErrorBanner,
  KpiCard,
  PageHeader,
  RiskBadge,
  SourceBadge,
} from '@/components/shared/StatusUI'
import { TransactionDrawer } from '@/components/shared/TransactionDrawer'
import { formatCurrency } from '@/lib/utils'
import type { DashboardOverview, Transaction } from '@/types'

const RISK_BAR_COLORS: Record<string, string> = {
  low: '#4cc38a',
  medium: '#e5a43a',
  high: '#e5484d',
}

export function OverviewPage() {
  const navigate = useNavigate()
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const { simulateBatch, liveTransactions } = useLiveStream()
  const [data, setData] = useState<DashboardOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [simulating, setSimulating] = useState(false)
  const [selectedTxn, setSelectedTxn] = useState<Transaction | null>(null)

  const load = useCallback(async () => {
    if (isGuest) {
      setData(demoBundle.overview)
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const res = await apiFetch<DashboardOverview>('/dashboard/overview')
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard overview')
    } finally {
      setLoading(false)
    }
  }, [isGuest, demoBundle.overview])

  useEffect(() => {
    void load()
  }, [load])

  const latestLiveRef = liveTransactions[0]?.txn_ref
  useEffect(() => {
    if (!latestLiveRef || isGuest) return
    const timer = window.setTimeout(() => void load(), 1200)
    return () => window.clearTimeout(timer)
  }, [latestLiveRef, load, isGuest])

  const handleSimulate10 = async () => {
    if (!requireAuth('Sign in to generate and persist simulated transactions.', () => void handleSimulate10())) {
      return
    }
    setSimulating(true)
    try {
      await simulateBatch(10, 0.25)
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to simulate transactions')
    } finally {
      setSimulating(false)
    }
  }

  const handleExport = async () => {
    try {
      await downloadAuthenticatedCsv('/reports/export/transactions.csv', 'risklens_transactions.csv')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-16 w-full" />
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
          {[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-28 w-full" />)}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Skeleton className="h-80 lg:col-span-2" />
          <Skeleton className="h-80" />
        </div>
      </div>
    )
  }

  if (error && !data) return <ErrorBanner message={error} onRetry={load} />
  if (!data) return null

  const totalDist = Math.max(
    1,
    data.risk_distribution.reduce((sum, item) => sum + item.count, 0),
  )
  const maxRailCount = Math.max(1, ...data.volume_by_type.map((r) => r.count))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Risk overview"
        subtitle="Transaction volume, risk distribution, and flagged activity"
        actions={
          <div className="grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-2 w-full sm:w-auto">
            <Button variant="outline" size="sm" onClick={handleExport}>
              <Download className="h-4 w-4" strokeWidth={1.5} /> Export CSV
            </Button>
            <Button variant="outline" size="sm" onClick={handleSimulate10} disabled={simulating}>
              <Plus className="h-4 w-4" strokeWidth={1.5} /> {simulating ? 'Generating' : 'Simulate 10'}
            </Button>
            <Button size="sm" className="col-span-2 sm:col-span-1" onClick={() => navigate('/live')}>
              <Play className="h-3.5 w-3.5" strokeWidth={1.5} /> Live monitor
            </Button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      {data.active_model?.dataset_source === 'synthetic_paysim_schema' && (
        <div className="rl-fade-in rl-shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-xs">
          <div className="flex items-start gap-3 min-w-0">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-500 shrink-0 mt-1.5" />
            <div className="space-y-0.5 min-w-0">
              <div className="font-medium text-foreground">
                {data.active_model.name} running on synthetic PaySim benchmark
              </div>
              <div className="text-muted-foreground">
                PR-AUC {(data.active_model.pr_auc * 100).toFixed(1)}% · F1 {(data.active_model.f1_score * 100).toFixed(1)}% · threshold {data.active_model.optimal_threshold.toFixed(2)}. Drop <code className="font-mono text-foreground">data/paysim.csv</code> to train on official PaySim.
              </div>
            </div>
          </div>
          <Button variant="ghost" size="sm" className="self-start sm:self-center shrink-0" onClick={() => navigate('/models')}>
            Model metrics <ChevronRight className="h-3.5 w-3.5 group-hover:translate-x-0.5" strokeWidth={1.5} />
          </Button>
        </div>
      )}

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
        <div className="rl-fade-in rl-stagger-1">
          <KpiCard
            label="Total transactions"
            value={data.kpis.total_transactions.toLocaleString()}
            hint={`${data.kpis.simulated_count.toLocaleString()} simulated · ${formatCurrency(data.kpis.total_volume)} volume`}
          />
        </div>
        <div className="rl-fade-in rl-stagger-2">
          <KpiCard
            label="Low risk"
            value={data.kpis.low_risk.toLocaleString()}
            hint={`Score below ${data.thresholds.medium}`}
            tone="low"
          />
        </div>
        <div className="rl-fade-in rl-stagger-3">
          <KpiCard
            label="High risk"
            value={data.kpis.high_risk.toLocaleString()}
            hint={`${data.kpis.open_cases} open cases`}
            tone="high"
          />
        </div>
        <div className="rl-fade-in rl-stagger-4">
          <KpiCard
            label="Flagged rate"
            value={`${data.kpis.flagged_rate.toFixed(1)}%`}
            hint={`Avg score ${data.kpis.avg_risk_score.toFixed(1)} of 100`}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Hourly activity and flagged trend</CardTitle>
            <CardDescription>Total vs flagged transactions by hour of day (step % 24)</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.hourly_trend} margin={{ top: 12, right: 16, left: -8, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis
                    dataKey="label"
                    minTickGap={28}
                    tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }}
                    axisLine={{ stroke: 'hsl(var(--border))' }}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                  />
                  <Tooltip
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
                  />
                  <Line
                    type="monotone"
                    dataKey="total"
                    name="Total"
                    stroke="hsl(var(--muted-foreground))"
                    strokeWidth={1.75}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="flagged"
                    name="Flagged"
                    stroke="#e5484d"
                    strokeWidth={2}
                    dot={{ r: 2.5, strokeWidth: 0, fill: '#e5484d' }}
                    activeDot={{ r: 4 }}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-3 flex items-center gap-5 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-2">
                <span className="h-[2px] w-3.5 bg-muted-foreground inline-block" /> Total transactions
              </span>
              <span className="inline-flex items-center gap-2">
                <span className="h-[2px] w-3.5 bg-[#e5484d] inline-block" /> Flagged
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Risk distribution</CardTitle>
            <CardDescription>Share across all scored transactions</CardDescription>
          </CardHeader>
          <CardContent className="space-y-5 pt-2">
            <div className="flex h-3 w-full overflow-hidden rounded-sm bg-secondary">
              {data.risk_distribution.map((entry) => {
                const widthPct = (entry.count / totalDist) * 100
                if (widthPct <= 0) return null
                return (
                  <div
                    key={entry.level}
                    className="rl-bar-grow h-full"
                    style={{ width: `${widthPct}%`, backgroundColor: RISK_BAR_COLORS[entry.level] }}
                    title={`${entry.name}: ${entry.count}`}
                  />
                )
              })}
            </div>

            <div className="divide-y divide-border">
              {data.risk_distribution.map((entry) => {
                const pct = ((entry.count / totalDist) * 100).toFixed(1)
                return (
                  <div key={entry.level} className="flex items-center justify-between py-3 text-[13px]">
                    <span className="inline-flex items-center gap-2.5 text-foreground">
                      <span
                        className="h-2 w-2 rounded-full shrink-0"
                        style={{ backgroundColor: RISK_BAR_COLORS[entry.level] }}
                      />
                      {entry.name}
                    </span>
                    <span className="font-mono tabular-nums text-foreground">
                      {entry.count.toLocaleString()}
                      <span className="ml-2 text-xs text-muted-foreground">{pct}%</span>
                    </span>
                  </div>
                )
              })}
            </div>

            <div className="pt-3 border-t border-border space-y-2">
              <div className="text-xs text-muted-foreground flex items-center justify-between">
                <span>Confirmed fraud</span>
                <span className="font-mono tabular-nums text-foreground">{data.kpis.confirmed_fraud}</span>
              </div>
              <div className="text-xs text-muted-foreground flex items-center justify-between">
                <span>Dismissed as false alarm</span>
                <span className="font-mono tabular-nums text-foreground">{data.kpis.false_alarms}</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        <Card>
          <CardHeader>
            <CardTitle>Transactions by rail type</CardTitle>
            <CardDescription>Total volume and flagged count per rail</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.volume_by_type.map((row) => (
              <div key={row.type} className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-foreground">{row.type}</span>
                  <span className="font-mono tabular-nums text-muted-foreground">
                    {row.count}
                    {row.flagged > 0 && (
                      <span className="ml-2 text-red-600 dark:text-red-400">{row.flagged} flagged</span>
                    )}
                  </span>
                </div>
                <div className="h-1.5 w-full rounded-sm bg-secondary overflow-hidden relative">
                  <div
                    className="rl-bar-grow h-full bg-muted-foreground/55 rounded-sm"
                    style={{ width: `${(row.count / maxRailCount) * 100}%` }}
                  />
                  {row.flagged > 0 && (
                    <div
                      className="rl-bar-grow h-full bg-[#e5484d] rounded-sm absolute top-0 left-0"
                      style={{ width: `${(row.flagged / maxRailCount) * 100}%` }}
                    />
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between gap-3 space-y-0">
            <div>
              <CardTitle>Recent transactions</CardTitle>
              <CardDescription>Select a row to inspect rule hits and SHAP values</CardDescription>
            </div>
            <Button variant="ghost" size="sm" className="shrink-0" onClick={() => navigate('/transactions')}>
              View all <ChevronRight className="h-3.5 w-3.5 group-hover:translate-x-0.5" strokeWidth={1.5} />
            </Button>
          </CardHeader>
          <CardContent>
            {/* Mobile card list (<768px) */}
            <div className="md:hidden divide-y divide-border">
              {data.recent_transactions.map((txn) => (
                <button
                  key={txn.id}
                  type="button"
                  onClick={() => setSelectedTxn(txn)}
                  className="w-full py-3 flex items-center justify-between gap-3 text-left active:bg-secondary/60 transition-colors cursor-pointer"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-medium text-foreground whitespace-nowrap">{txn.txn_ref}</span>
                      <span className="font-mono text-[11px] text-muted-foreground">{txn.tx_type}</span>
                    </div>
                    <div className="text-xs text-muted-foreground truncate">
                      {txn.location ?? '—'} · <SourceBadge source={txn.source} isSimulated={txn.is_simulated} />
                    </div>
                  </div>
                  <div className="text-right shrink-0 space-y-1">
                    <div className="font-mono text-xs font-medium tabular-nums text-foreground">
                      {formatCurrency(txn.amount, txn.currency)}
                    </div>
                    <RiskBadge level={txn.risk_level} score={txn.combined_score} />
                  </div>
                </button>
              ))}
            </div>

            {/* Desktop table (>=768px) */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2 pr-3 font-medium">Reference</th>
                    <th className="py-2 pr-3 font-medium">Type</th>
                    <th className="py-2 pr-3 font-medium text-right">Amount</th>
                    <th className="py-2 pr-3 font-medium">Location</th>
                    <th className="py-2 pr-3 font-medium">Source</th>
                    <th className="py-2 pr-3 font-medium text-right">Score</th>
                    <th className="py-2 font-medium text-right">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.recent_transactions.map((txn) => (
                    <tr
                      key={txn.id}
                      onClick={() => setSelectedTxn(txn)}
                      className="cursor-pointer hover:bg-secondary/60 transition-colors duration-150 ease-ui"
                    >
                      <td className="py-2.5 pr-3 font-mono text-xs font-medium whitespace-nowrap">{txn.txn_ref}</td>
                      <td className="py-2.5 pr-3 font-mono text-xs text-muted-foreground whitespace-nowrap">{txn.tx_type}</td>
                      <td className="py-2.5 pr-3 font-mono text-xs tabular-nums text-right whitespace-nowrap">
                        {formatCurrency(txn.amount, txn.currency)}
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-muted-foreground">{txn.location ?? '—'}</td>
                      <td className="py-2.5 pr-3">
                        <SourceBadge source={txn.source} isSimulated={txn.is_simulated} />
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-xs tabular-nums text-right">
                        {txn.combined_score.toFixed(1)}
                      </td>
                      <td className="py-2.5 text-right">
                        <RiskBadge level={txn.risk_level} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      <TransactionDrawer transaction={selectedTxn} onClose={() => setSelectedTxn(null)} />
    </div>
  )
}
