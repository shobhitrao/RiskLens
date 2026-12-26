import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { Ban, Download, ExternalLink, Network, ShieldCheck, X } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { CaseStatusBadge, RiskBadge, SourceBadge } from '@/components/shared/StatusUI'
import { NetworkModal } from '@/components/shared/NetworkModal'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { formatCurrency, formatDateTime, formatPct } from '@/lib/utils'
import type { EntityAccountProfile, EntityProfileResponse, Transaction, WatchlistEntityType, WatchlistListType } from '@/types'

export function TransactionDrawer({
  transaction,
  onClose,
}: {
  transaction: Transaction | null
  onClose: () => void
}) {
  const navigate = useNavigate()
  const { isGuest } = useAuth()
  const [entityProfile, setEntityProfile] = useState<EntityProfileResponse | null>(null)
  const [txnContext, setTxnContext] = useState<{
    behavior?: { history_size: number; confidence: string; velocity_10m: number; typical_amount_30d: number | null }
    geo?: { distance_km: number | null; implied_speed_kmh: number | null; implausible_travel: boolean; note: string }
    device?: { device_id: string | null; account_count: number; is_shared_device: boolean }
  } | null>(null)
  const [networkAccount, setNetworkAccount] = useState<string | null>(null)
  const [watchNotice, setWatchNotice] = useState<string | null>(null)
  const [watchBusy, setWatchBusy] = useState(false)

  const loadEntityProfile = useCallback(async (txn: Transaction) => {
    if (isGuest) {
      setEntityProfile(null)
      setTxnContext(null)
      return
    }
    try {
      const params = new URLSearchParams({
        origin: txn.name_orig,
        destination: txn.name_dest,
      })
      if (txn.merchant_name) params.set('merchant', txn.merchant_name)
      if (txn.location) params.set('location', txn.location)
      const [data, ctx] = await Promise.all([
        apiFetch<EntityProfileResponse>(`/transactions/entity-profile?${params.toString()}`),
        apiFetch<NonNullable<typeof txnContext>>(`/intelligence/transaction/${txn.id}/context`).catch(() => null),
      ])
      setEntityProfile(data)
      setTxnContext(ctx)
    } catch {
      setEntityProfile(null)
      setTxnContext(null)
    }
  }, [isGuest])

  useEffect(() => {
    if (!transaction) {
      setEntityProfile(null)
      setWatchNotice(null)
      return
    }
    setWatchNotice(null)
    void loadEntityProfile(transaction)
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [transaction, onClose, loadEntityProfile])

  if (!transaction) return null

  const quickWatchlist = async (entityType: WatchlistEntityType, value: string, listType: WatchlistListType) => {
    setWatchBusy(true)
    setWatchNotice(null)
    try {
      await apiFetch('/watchlist', {
        method: 'POST',
        body: JSON.stringify({
          entity_type: entityType,
          value,
          list_type: listType,
          reason: `Added from ${transaction.txn_ref} inspection`,
        }),
      })
      setWatchNotice(`${listType === 'block' ? 'Blocklisted' : 'Allowlisted'} ${entityType} ${value} for subsequent scoring.`)
      await loadEntityProfile(transaction)
    } catch (err) {
      setWatchNotice(err instanceof Error ? err.message : 'Watchlist update failed')
    } finally {
      setWatchBusy(false)
    }
  }

  const exportDossierJson = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      transaction,
      entity_intelligence: entityProfile,
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `risklens_${transaction.txn_ref}.json`
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 rl-backdrop-in">
      <div className="absolute inset-0" onClick={onClose} />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Transaction ${transaction.txn_ref} details`}
        className="rl-drawer-in rl-shadow-drawer relative z-10 flex h-full w-full max-w-xl flex-col border-l border-border bg-card"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-6 sm:py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-medium font-mono whitespace-nowrap">{transaction.txn_ref}</h2>
              <RiskBadge level={transaction.risk_level} />
              <SourceBadge source={transaction.source} isSimulated={transaction.is_simulated} />
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {formatCurrency(transaction.amount, transaction.currency)} · {transaction.tx_type} ·{' '}
              {formatDateTime(transaction.created_at)}
            </p>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <Button variant="outline" size="sm" onClick={() => setNetworkAccount(transaction.name_dest || transaction.name_orig)}>
              <Network className="h-3.5 w-3.5" strokeWidth={1.5} /> View Network
            </Button>
            <Button variant="outline" size="sm" onClick={exportDossierJson}>
              <Download className="h-3.5 w-3.5" strokeWidth={1.5} /> JSON
            </Button>
            <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close transaction drawer">
              <X className="h-4 w-4" strokeWidth={1.5} />
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5 sm:space-y-6">
          <ScoreGauge
            score={transaction.combined_score}
            level={transaction.risk_level}
            mlScore={transaction.ml_score}
            ruleScore={transaction.rule_score}
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">ML probability</div>
              <div className="font-mono font-medium tabular-nums mt-0.5 text-foreground">
                {formatPct(transaction.ml_probability, 2)}
              </div>
              <div className="text-muted-foreground mt-1 font-mono">
                {transaction.ml_model_key}
              </div>
            </div>
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">Weighting & threshold</div>
              <div className="font-mono font-medium tabular-nums mt-0.5 text-foreground whitespace-nowrap">
                {Math.round(transaction.ml_weight_used * 100)}% ML /{' '}
                {Math.round((1 - transaction.ml_weight_used) * 100)}% rules
              </div>
              <div className="text-muted-foreground mt-1 font-mono">
                Threshold {transaction.threshold_used.toFixed(2)}
              </div>
            </div>
          </div>

          {txnContext && (
            <div className="rounded-lg border border-border bg-background p-3 space-y-2 text-xs">
              <div className="font-medium text-foreground">Behavior, Geo &amp; Device Intelligence</div>
              {txnContext.behavior && (
                <div className="text-muted-foreground">
                  Customer history: <span className="font-mono text-foreground">{txnContext.behavior.history_size}</span> txns
                  (confidence <span className="font-mono text-foreground">{txnContext.behavior.confidence}</span>) · 10m velocity:{' '}
                  <span className="font-mono text-foreground">{txnContext.behavior.velocity_10m}</span>
                  {txnContext.behavior.typical_amount_30d !== null &&
                    ` · 30d typical: ${formatCurrency(txnContext.behavior.typical_amount_30d)}`}
                </div>
              )}
              {txnContext.geo && (
                <div className={txnContext.geo.implausible_travel ? 'text-amber-500' : 'text-muted-foreground'}>
                  Geo: {txnContext.geo.note}
                </div>
              )}
              {txnContext.device?.device_id && (
                <div className="text-muted-foreground">
                  Device <span className="font-mono text-foreground">{txnContext.device.device_id}</span> ·{' '}
                  {txnContext.device.account_count} linked account(s)
                  {txnContext.device.is_shared_device ? ' (shared device)' : ''}
                </div>
              )}
            </div>
          )}

          {transaction.fraud_case && (
            <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background px-4 py-3 text-xs">
              <div>
                <div className="font-medium font-mono">{transaction.fraud_case.case_ref}</div>
                <div className="mt-1.5 flex items-center gap-2">
                  <CaseStatusBadge status={transaction.fraud_case.status} />
                  <span className="text-muted-foreground capitalize">
                    Priority: {transaction.fraud_case.priority}
                  </span>
                </div>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  onClose()
                  navigate(`/cases?caseId=${transaction.fraud_case?.id}`)
                }}
              >
                Open case <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} />
              </Button>
            </div>
          )}

          <section className="space-y-2">
            <h3 className="text-xs font-medium text-muted-foreground">
              Triggered rules ({transaction.triggered_rules.length})
            </h3>
            {transaction.triggered_rules.length === 0 ? (
              <p className="text-xs text-muted-foreground rounded-lg border border-dashed border-border p-3">
                No fraud rules fired for this transaction
              </p>
            ) : (
              <ul className="divide-y divide-border rounded-lg border border-border">
                {transaction.triggered_rules.map((r, i) => (
                  <li key={`${r.code}-${i}`} className="flex items-start justify-between gap-3 px-4 py-3 text-xs">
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
            )}
          </section>

          <section className="space-y-2">
            <h3 className="text-xs font-medium text-muted-foreground">
              SHAP feature attribution (red increases risk, green decreases)
            </h3>
            <div className="rounded-lg border border-border p-3">
              <ShapBarChart items={transaction.shap_explanation} height={220} />
            </div>
          </section>

          <section className="space-y-2">
            <h3 className="text-xs font-medium text-muted-foreground">
              Transaction & account context
            </h3>
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3 rounded-lg border border-border p-4 text-xs">
              <DetailRow label="Origin account" value={transaction.name_orig} mono />
              <DetailRow label="Destination" value={transaction.name_dest} mono />
              <DetailRow label="Origin balance" value={`${formatCurrency(transaction.old_balance_org)} → ${formatCurrency(transaction.new_balance_org)}`} mono />
              <DetailRow label="Destination balance" value={`${formatCurrency(transaction.old_balance_dest)} → ${formatCurrency(transaction.new_balance_dest)}`} mono />
              <DetailRow label="Location" value={transaction.location ? `${transaction.location}${transaction.usual_location ? ` (usual: ${transaction.usual_location})` : ''}` : 'Not provided'} />
              <DetailRow label="Device" value={transaction.device_type ?? 'Not provided'} />
              <DetailRow label="Hour (step % 24)" value={`${String(transaction.step % 24).padStart(2, '0')}:00`} mono />
              <DetailRow label="Txns in last 10m" value={transaction.txns_last_10m !== null ? String(transaction.txns_last_10m) : 'Not provided'} mono />
              <DetailRow label="Merchant" value={transaction.merchant_name ?? '—'} />
              <DetailRow label="Familiarity" value={transaction.merchant_familiarity ?? 'Not provided'} />
            </dl>
          </section>

          {entityProfile && (
            <section className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-medium text-muted-foreground">
                  Entity intelligence & watchlist actions
                </h3>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={watchBusy}
                    onClick={() => void quickWatchlist('account', transaction.name_dest, 'block')}
                  >
                    <Ban className="h-3.5 w-3.5" strokeWidth={1.5} /> Block destination
                  </Button>
                  {transaction.merchant_name && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={watchBusy}
                      onClick={() => void quickWatchlist('merchant', transaction.merchant_name as string, 'trust')}
                    >
                      <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.5} /> Trust merchant
                    </Button>
                  )}
                </div>
              </div>

              {watchNotice && (
                <div className="rounded-lg border border-border bg-secondary/40 px-3 py-2 text-xs text-foreground">
                  {watchNotice}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                {entityProfile.origin && <EntityMiniCard role="Origin account" profile={entityProfile.origin} />}
                {entityProfile.destination && <EntityMiniCard role="Destination account" profile={entityProfile.destination} />}
              </div>
            </section>
          )}
        </div>
      </aside>
      <NetworkModal accountId={networkAccount} onClose={() => setNetworkAccount(null)} />
    </div>,
    document.body,
  )
}

function EntityMiniCard({ role, profile }: { role: string; profile: EntityAccountProfile }) {
  return (
    <div className="rounded-lg border border-border bg-background p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-muted-foreground">{role}</span>
        {profile.watchlist_status && (
          <Badge variant={profile.watchlist_status === 'block' ? 'high' : 'low'}>
            {profile.watchlist_status === 'block' ? 'Blocklisted' : 'Trusted'}
          </Badge>
        )}
      </div>
      <div className="font-mono font-medium text-foreground truncate">{profile.identifier}</div>
      <div className="grid grid-cols-2 gap-2 font-mono tabular-nums text-[11px]">
        <div>
          <span className="text-muted-foreground">Txns:</span> {profile.count} ({profile.flagged_count} flagged)
        </div>
        <div>
          <span className="text-muted-foreground">Avg score:</span> {profile.avg_score.toFixed(1)}
        </div>
        <div className="col-span-2">
          <span className="text-muted-foreground">Exposure:</span> {formatCurrency(profile.total_amount)}
          {profile.confirmed_fraud_count > 0 && (
            <span className="ml-2 text-red-600 dark:text-red-400">· {profile.confirmed_fraud_count} confirmed fraud</span>
          )}
        </div>
      </div>
    </div>
  )
}

function DetailRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={mono ? 'font-mono text-foreground mt-0.5 break-all' : 'text-foreground mt-0.5'}>
        {value}
      </dd>
    </div>
  )
}
