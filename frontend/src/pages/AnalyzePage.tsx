import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ExternalLink, RotateCcw, ScanSearch } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Input, Label, Select } from '@/components/ui/form-controls'
import { ErrorBanner, NoticeBanner, PageHeader, RiskBadge } from '@/components/shared/StatusUI'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { formatCurrency, formatPct } from '@/lib/utils'
import type { Transaction, TxType } from '@/types'

interface FormState {
  type: TxType
  amount: string
  usual_amount: string
  oldbalanceOrg: string
  oldbalanceDest: string
  nameDest: string
  location: string
  usual_location: string
  device_type: 'recognized' | 'unknown'
  hour_of_day: string
  txns_last_10m: string
  merchant_familiarity: 'regular' | 'unfamiliar'
  merchant_name: string
}

const NORMAL_PRESET: FormState = {
  type: 'PAYMENT',
  amount: '2500',
  usual_amount: '3000',
  oldbalanceOrg: '48000',
  oldbalanceDest: '0',
  nameDest: 'M104498211',
  location: 'Delhi',
  usual_location: 'Delhi',
  device_type: 'recognized',
  hour_of_day: '14',
  txns_last_10m: '1',
  merchant_familiarity: 'regular',
  merchant_name: 'BigBasket Retail',
}

const SUSPICIOUS_PRESET: FormState = {
  type: 'CASH_OUT',
  amount: '85000',
  usual_amount: '3000',
  oldbalanceOrg: '85000',
  oldbalanceDest: '0',
  nameDest: 'C904498777',
  location: 'London',
  usual_location: 'Delhi',
  device_type: 'unknown',
  hour_of_day: '3',
  txns_last_10m: '8',
  merchant_familiarity: 'unfamiliar',
  merchant_name: 'FastRemit Holdings',
}

export function AnalyzePage() {
  const navigate = useNavigate()
  const { requireAuth } = useRequireAuth()
  const resultRef = useRef<HTMLDivElement | null>(null)
  const [form, setForm] = useState<FormState>(NORMAL_PRESET)
  const [result, setResult] = useState<Transaction | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const matchesPreset = (preset: FormState) =>
    (Object.keys(preset) as Array<keyof FormState>).every((k) => form[k] === preset[k])
  const isNormal = matchesPreset(NORMAL_PRESET)
  const isSuspicious = matchesPreset(SUSPICIOUS_PRESET)

  const update = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  const submitAnalysis = async () => {
    setError(null)
    setLoading(true)
    try {
      const payload = {
        type: form.type,
        amount: Number(form.amount),
        usual_amount: form.usual_amount ? Number(form.usual_amount) : null,
        oldbalanceOrg: Number(form.oldbalanceOrg || 0),
        oldbalanceDest: Number(form.oldbalanceDest || 0),
        nameDest: form.nameDest.trim() || 'C884120312',
        location: form.location.trim(),
        usual_location: form.usual_location.trim(),
        device_type: form.device_type,
        hour_of_day: Number(form.hour_of_day),
        txns_last_10m: Number(form.txns_last_10m),
        merchant_familiarity: form.merchant_familiarity,
        merchant_name: form.merchant_name.trim() || null,
      }
      const scored = await apiFetch<Transaction>('/transactions/analyze', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setResult(scored)
      if (window.innerWidth < 1280) {
        window.setTimeout(() => {
          resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
        }, 60)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to score transaction')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Manual analysis"
        subtitle="Score a payment against the active ML model, rules engine, and SHAP explainer"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="rl-shadow-control inline-flex items-center gap-1 rounded-xl border border-border bg-secondary/75 p-1">
              <button
                type="button"
                onClick={() => setForm(NORMAL_PRESET)}
                className={`inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.97] ${
                  isNormal
                    ? 'rl-btn-surface rl-btn-outline'
                    : 'text-muted-foreground hover:text-foreground hover:bg-card/60'
                }`}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Normal scenario
              </button>
              <button
                type="button"
                onClick={() => setForm(SUSPICIOUS_PRESET)}
                className={`inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.97] ${
                  isSuspicious
                    ? 'rl-btn-surface rl-btn-outline'
                    : 'text-muted-foreground hover:text-foreground hover:bg-card/60'
                }`}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-red-500" />
                Suspicious scenario
              </button>
            </div>
            {!isNormal && !isSuspicious && (
              <Button type="button" variant="outline" size="sm" onClick={() => setForm(NORMAL_PRESET)}>
                <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} /> Reset
              </Button>
            )}
          </div>
        }
      />

      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 items-start">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Transaction inputs</CardTitle>
            <CardDescription>Saved as manual check (is_simulated=true)</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                requireAuth('Sign in to run a live ML fraud analysis.', () => {
                  void submitAnalysis()
                })
              }}
              className="space-y-4"
            >
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-type">Transaction type</Label>
                  <Select id="tx-type" value={form.type} onChange={(e) => update('type', e.target.value as TxType)}>
                    <option value="PAYMENT">PAYMENT</option>
                    <option value="TRANSFER">TRANSFER</option>
                    <option value="CASH_OUT">CASH_OUT</option>
                    <option value="DEBIT">DEBIT</option>
                    <option value="CASH_IN">CASH_IN</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-dest">Destination ID</Label>
                  <Input id="tx-dest" value={form.nameDest} onChange={(e) => update('nameDest', e.target.value)} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-amount">Amount (₹)</Label>
                  <Input id="tx-amount" type="number" min={1} max={100000000} required value={form.amount} onChange={(e) => update('amount', e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-usual">Usual amount (₹)</Label>
                  <Input id="tx-usual" type="number" min={1} max={100000000} value={form.usual_amount} onChange={(e) => update('usual_amount', e.target.value)} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-old-org">Origin balance (₹)</Label>
                  <Input id="tx-old-org" type="number" min={0} required value={form.oldbalanceOrg} onChange={(e) => update('oldbalanceOrg', e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-old-dest">Destination balance (₹)</Label>
                  <Input id="tx-old-dest" type="number" min={0} required value={form.oldbalanceDest} onChange={(e) => update('oldbalanceDest', e.target.value)} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-loc">Location</Label>
                  <Select id="tx-loc" value={form.location} onChange={(e) => update('location', e.target.value)}>
                    <option value="Delhi">Delhi — usual</option>
                    <option value="Mumbai">Mumbai</option>
                    <option value="Bengaluru">Bengaluru</option>
                    <option value="London">London — international</option>
                    <option value="Dubai">Dubai — international</option>
                    <option value="Singapore">Singapore — international</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-usual-loc">Usual city</Label>
                  <Input id="tx-usual-loc" value={form.usual_location} onChange={(e) => update('usual_location', e.target.value)} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-device">Device</Label>
                  <Select id="tx-device" value={form.device_type} onChange={(e) => update('device_type', e.target.value as 'recognized' | 'unknown')}>
                    <option value="recognized">Recognized device</option>
                    <option value="unknown">Unknown device</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-merchant">Merchant familiarity</Label>
                  <Select id="tx-merchant" value={form.merchant_familiarity} onChange={(e) => update('merchant_familiarity', e.target.value as 'regular' | 'unfamiliar')}>
                    <option value="regular">Regular merchant</option>
                    <option value="unfamiliar">Unfamiliar merchant</option>
                  </Select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="tx-hour">Hour (0–23)</Label>
                  <Input id="tx-hour" type="number" min={0} max={23} required value={form.hour_of_day} onChange={(e) => update('hour_of_day', e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tx-vel">Txns in last 10 min</Label>
                  <Input id="tx-vel" type="number" min={1} max={10000} required value={form.txns_last_10m} onChange={(e) => update('txns_last_10m', e.target.value)} />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="tx-mname">Merchant name</Label>
                <Input id="tx-mname" value={form.merchant_name} onChange={(e) => update('merchant_name', e.target.value)} />
              </div>

              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? 'Scoring' : 'Analyze transaction'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div ref={resultRef} className="xl:col-span-3 space-y-4">
          {!result ? (
            <Card className="p-10 text-center space-y-2">
              <ScanSearch className="h-5 w-5 mx-auto text-muted-foreground" strokeWidth={1.5} />
              <div className="text-sm font-medium text-foreground">No transaction analyzed yet</div>
              <p className="text-xs text-muted-foreground max-w-md mx-auto">
                Choose a preset or enter custom fields to inspect the hybrid risk score, rule hits, and SHAP values.
              </p>
            </Card>
          ) : (
            <div key={result.txn_ref} className="rl-fade-in space-y-4">
              <Card>
                <CardHeader className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 space-y-0">
                  <div className="min-w-0">
                    <CardTitle className="font-mono">{result.txn_ref}</CardTitle>
                    <CardDescription>
                      {formatCurrency(result.amount)} · {result.tx_type} · ML probability {formatPct(result.ml_probability, 2)} ({result.ml_model_key})
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <RiskBadge level={result.risk_level} />
                    {result.fraud_case && (
                      <Button size="sm" variant="outline" onClick={() => navigate(`/cases?caseId=${result.fraud_case?.id}`)}>
                        Open case <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.5} />
                      </Button>
                    )}
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ScoreGauge
                    score={result.combined_score}
                    level={result.risk_level}
                    mlScore={result.ml_score}
                    ruleScore={result.rule_score}
                  />
                  {result.is_flagged ? (
                    <NoticeBanner
                      variant="warning"
                      title="Flagged for review"
                      description={`Case ${result.fraud_case?.case_ref ?? ''} opened for manual verification.`}
                    />
                  ) : (
                    <NoticeBanner
                      variant="success"
                      title="Cleared under current thresholds"
                      description="Recorded in transaction history without opening an alert."
                    />
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>SHAP feature attribution</CardTitle>
                  <CardDescription>Computed from {result.ml_model_key} explainer</CardDescription>
                </CardHeader>
                <CardContent>
                  <ShapBarChart items={result.shap_explanation} height={240} />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Triggered rules ({result.triggered_rules.length})</CardTitle>
                  <CardDescription>Rule score capped at 100 · weight {Math.round((1 - result.ml_weight_used) * 100)}%</CardDescription>
                </CardHeader>
                <CardContent>
                  <ul className="divide-y divide-border">
                    {result.triggered_rules.map((r, i) => (
                      <li key={`${r.code}-${i}`} className="flex items-start justify-between gap-3 py-3 text-xs">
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
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
