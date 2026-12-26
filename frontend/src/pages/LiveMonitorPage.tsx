import { useState } from 'react'
import { Pause, Play, Square, Trash2, Zap } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { useLiveStream } from '@/context/LiveStreamContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/form-controls'
import {
  EmptyState,
  ErrorBanner,
  KpiCard,
  NoticeBanner,
  PageHeader,
  RiskBadge,
  SourceBadge,
} from '@/components/shared/StatusUI'
import { TransactionDrawer } from '@/components/shared/TransactionDrawer'
import { formatCurrency, formatDateTime, formatPct, humanizeLabel } from '@/lib/utils'
import type { Transaction } from '@/types'

export function LiveMonitorPage() {
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const {
    connectionStatus,
    streamStatus,
    liveTransactions,
    liveAlerts,
    startStream,
    pauseStream,
    stopStream,
    simulateBatch,
    clearFeed,
  } = useLiveStream()
  const [intervalSec, setIntervalSec] = useState(streamStatus.interval_seconds || 2.0)
  const [fraudRatePct, setFraudRatePct] = useState(Math.round((streamStatus.fraud_rate || 0.14) * 100))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [selectedTxn, setSelectedTxn] = useState<Transaction | null>(null)

  const displayedTxns = isGuest ? demoBundle.transactions.slice(0, 6) : liveTransactions
  const displayedAlerts = isGuest
    ? demoBundle.transactions
        .filter((t) => t.is_flagged)
        .slice(0, 3)
        .map((t) => ({
          id: t.txn_ref,
          message: `Preview alert ${t.txn_ref} (${t.risk_level.toUpperCase()}, ${t.combined_score.toFixed(1)})`,
          transaction: t,
          receivedAt: t.created_at,
        }))
    : liveAlerts

  const runAction = async (fn: () => Promise<unknown>) => {
    if (!requireAuth('Sign in to start or simulate the live transaction stream.', () => void runAction(fn))) {
      return
    }
    setBusy(true)
    setError(null)
    try {
      await fn()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Stream control failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Live monitor"
        subtitle="WebSocket stream delivering scored simulated transactions and alerts"
        actions={
          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            {/* Grouped transport control deck */}
            <div
              role="group"
              aria-label="Live stream controls"
              className="rl-shadow-control inline-flex items-center gap-1 rounded-xl border border-border bg-secondary/75 p-1"
            >
              <button
                type="button"
                aria-busy={busy}
                disabled={streamStatus.state === 'running'}
                onClick={() =>
                  !busy &&
                  runAction(() =>
                    startStream({ interval_seconds: intervalSec, fraud_rate: fraudRatePct / 100 }),
                  )
                }
                className={
                  streamStatus.state === 'running'
                    ? 'inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/12 px-3 text-xs font-medium text-emerald-700 dark:text-emerald-400 cursor-default select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring'
                    : 'inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3 text-xs font-medium rl-btn-surface rl-btn-primary transition-[transform,box-shadow,background-color] duration-150 ease-ui hover:-translate-y-[0.5px] active:scale-[0.97] cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none'
                }
              >
                {streamStatus.state === 'running' ? (
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                ) : (
                  <Play className="h-3.5 w-3.5" strokeWidth={1.5} />
                )}
                {streamStatus.state === 'running' ? 'Running' : streamStatus.state === 'paused' ? 'Resume' : 'Start'}
              </button>

              <button
                type="button"
                aria-busy={busy}
                disabled={streamStatus.state !== 'running'}
                onClick={() => !busy && runAction(pauseStream)}
                className="inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3 text-xs font-medium text-foreground transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer select-none hover:bg-card hover:text-foreground active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:text-muted-foreground/45 disabled:cursor-not-allowed"
              >
                <Pause className="h-3.5 w-3.5" strokeWidth={1.5} />
                Pause
              </button>

              <button
                type="button"
                aria-busy={busy}
                disabled={streamStatus.state === 'stopped'}
                onClick={() => !busy && runAction(stopStream)}
                className="inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3 text-xs font-medium text-red-600 dark:text-red-400 transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer select-none hover:bg-red-500/12 hover:text-red-700 dark:hover:text-red-300 active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:text-muted-foreground/45 disabled:cursor-not-allowed"
              >
                <Square className="h-3.5 w-3.5" strokeWidth={1.5} />
                Stop
              </button>
            </div>

            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => runAction(() => simulateBatch(5, fraudRatePct / 100))}
            >
              <Zap className="h-3.5 w-3.5" strokeWidth={1.5} /> Burst 5
            </Button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} />}

      <NoticeBanner
        title="Simulated transaction stream"
        description="Events are generated by the synthetic engine, scored by the active model and rules, persisted to the database, and marked is_simulated=true."
      />

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
        <KpiCard
          label="Stream state"
          value={humanizeLabel(streamStatus.state)}
          hint={`${humanizeLabel(connectionStatus)} · ${streamStatus.connected_clients} clients`}
          tone={streamStatus.state === 'running' ? 'low' : streamStatus.state === 'paused' ? 'medium' : 'default'}
        />
        <KpiCard label="Events emitted" value={isGuest ? displayedTxns.length : streamStatus.emitted_count} hint={`Buffer: ${displayedTxns.length} rows`} />
        <KpiCard label="Alerts fired" value={streamStatus.flagged_count} tone="high" hint="Routed to fraud alerts" />
        <Card className="p-4 sm:p-5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-muted-foreground">Simulator parameters</span>
            {streamStatus.state === 'running' && (
              <span className="text-[11px] text-muted-foreground">Applies on next start</span>
            )}
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1">
              <Label htmlFor="ws-interval">Interval (s)</Label>
              <Input
                id="ws-interval"
                type="number"
                min={0.5}
                max={15}
                step={0.5}
                value={intervalSec}
                onChange={(e) => setIntervalSec(Number(e.target.value))}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ws-fraud-rate">Fraud %</Label>
              <Input
                id="ws-fraud-rate"
                type="number"
                min={0}
                max={80}
                value={fraudRatePct}
                onChange={(e) => setFraudRatePct(Number(e.target.value))}
              />
            </div>
          </div>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
        <Card className="xl:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Transaction feed</CardTitle>
              <CardDescription>Auto-reconnecting WebSocket connection</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={clearFeed}>
              <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} /> Clear
            </Button>
          </CardHeader>
          <CardContent>
            {displayedTxns.length === 0 ? (
              <EmptyState
                title="Waiting for transactions"
                description="Press Start to begin streaming or Burst 5 to score an immediate batch."
              />
            ) : (
              <>
                {/* Mobile feed list (<768px) */}
                <div className="md:hidden divide-y divide-border max-h-[460px] overflow-y-auto">
                  {displayedTxns.map((txn) => (
                    <button
                      key={txn.txn_ref}
                      type="button"
                      onClick={() => setSelectedTxn(txn)}
                      className="rl-row-in w-full py-3 flex items-center justify-between gap-3 text-left active:bg-secondary/60 transition-colors cursor-pointer"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-medium whitespace-nowrap">{txn.txn_ref}</span>
                          <span className="font-mono text-[11px] text-muted-foreground">{txn.tx_type}</span>
                        </div>
                        <div className="text-xs text-muted-foreground truncate">
                          {txn.location ?? '—'} · {txn.device_type ?? '—'} · ML {formatPct(txn.ml_probability, 0)}
                        </div>
                      </div>
                      <div className="text-right shrink-0 space-y-1">
                        <div className="font-mono text-xs font-medium tabular-nums">
                          {formatCurrency(txn.amount, txn.currency)}
                        </div>
                        <RiskBadge level={txn.risk_level} score={txn.combined_score} />
                      </div>
                    </button>
                  ))}
                </div>

                {/* Desktop feed table (>=768px) */}
                <div className="hidden md:block overflow-hidden rounded-lg border border-border">
                  <div className="overflow-x-auto max-h-[480px] overflow-y-auto">
                    <table className="w-full text-xs">
                      <thead className="sticky top-0 z-10 bg-card/95 backdrop-blur-sm border-b border-border text-left text-muted-foreground">
                      <tr>
                        <th className="py-2.5 pl-4 pr-3 font-medium whitespace-nowrap">Reference</th>
                        <th className="py-2.5 px-3 font-medium whitespace-nowrap">Type</th>
                        <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">Amount</th>
                        <th className="py-2.5 pl-5 pr-3 font-medium whitespace-nowrap">City / device</th>
                        <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">ML prob</th>
                        <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">Score</th>
                        <th className="py-2.5 pl-3 pr-4 font-medium text-right whitespace-nowrap">Risk</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {displayedTxns.map((txn) => (
                        <tr
                          key={txn.txn_ref}
                          tabIndex={0}
                          onClick={() => setSelectedTxn(txn)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              setSelectedTxn(txn)
                            }
                          }}
                          className="rl-row-in cursor-pointer hover:bg-secondary/60 focus-visible:outline-none focus-visible:bg-secondary/60 transition-colors duration-150 ease-ui"
                        >
                          <td className="py-2.5 pl-4 pr-3">
                            <div className="font-mono font-medium whitespace-nowrap">{txn.txn_ref}</div>
                            <SourceBadge source={txn.source} isSimulated={txn.is_simulated} />
                          </td>
                          <td className="py-2.5 px-3 font-mono text-muted-foreground whitespace-nowrap">{txn.tx_type}</td>
                          <td className="py-2.5 px-3 font-mono tabular-nums text-right whitespace-nowrap">
                            {formatCurrency(txn.amount, txn.currency)}
                          </td>
                          <td className="py-2.5 pl-5 pr-3 text-muted-foreground whitespace-nowrap">
                            {txn.location ?? '—'} · {txn.device_type ?? '—'}
                          </td>
                          <td className="py-2.5 px-3 font-mono tabular-nums text-right whitespace-nowrap">
                            {formatPct(txn.ml_probability, 1)}
                          </td>
                          <td className="py-2.5 px-3 font-mono tabular-nums font-medium text-right whitespace-nowrap">
                            {txn.combined_score.toFixed(1)}
                          </td>
                          <td className="py-2.5 pl-3 pr-4 text-right whitespace-nowrap"><RiskBadge level={txn.risk_level} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Session alerts</CardTitle>
            <CardDescription>Flagged events received in this session</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 max-h-[480px] overflow-y-auto">
            {displayedAlerts.length === 0 ? (
              <p className="text-xs text-muted-foreground rounded-lg border border-dashed border-border p-4 text-center">
                No alerts received yet
              </p>
            ) : (
              displayedAlerts.map((alert) => (
                <button
                  key={alert.id}
                  type="button"
                  onClick={() => setSelectedTxn(alert.transaction)}
                  className="rl-row-in rl-shadow-control rl-shadow-card-hover w-full text-left rounded-lg border border-border bg-background p-3 hover:bg-secondary/60 hover:border-foreground/20 active:scale-[0.99] transition-[background-color,border-color,box-shadow,transform] duration-150 ease-ui cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium">{alert.transaction.txn_ref}</span>
                    <RiskBadge level={alert.transaction.risk_level} score={alert.transaction.combined_score} />
                  </div>
                  <div className="text-xs text-foreground mt-1 font-mono">
                    {formatCurrency(alert.transaction.amount)} · {alert.transaction.tx_type} · {alert.transaction.location}
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">
                    {formatDateTime(alert.receivedAt)} · {alert.transaction.triggered_rules.length} rules
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <TransactionDrawer transaction={selectedTxn} onClose={() => setSelectedTxn(null)} />
    </div>
  )
}
