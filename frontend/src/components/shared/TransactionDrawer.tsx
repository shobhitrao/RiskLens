import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { ExternalLink, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { CaseStatusBadge, RiskBadge, SourceBadge } from '@/components/shared/StatusUI'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { formatCurrency, formatDateTime, formatPct } from '@/lib/utils'
import type { Transaction } from '@/types'

export function TransactionDrawer({
  transaction,
  onClose,
}: {
  transaction: Transaction | null
  onClose: () => void
}) {
  const navigate = useNavigate()

  useEffect(() => {
    if (!transaction) return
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
  }, [transaction, onClose])

  if (!transaction) return null

  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 rl-backdrop-in">
      <div className="absolute inset-0" onClick={onClose} />
      <aside
        role="dialog"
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
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close transaction drawer">
            <X className="h-4 w-4" strokeWidth={1.5} />
          </Button>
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
        </div>
      </aside>
    </div>,
    document.body,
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
