import { useCallback, useEffect, useRef, useState } from 'react'
import { DollarSign, FlaskConical, KeyRound, Moon, Plus, Save, Sun, Trash2, Webhook } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { useTheme } from '@/context/ThemeContext'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label, Select, Skeleton, Switch } from '@/components/ui/form-controls'
import { ErrorBanner, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import type {
  FraudRule,
  RiskSettings,
  ThresholdImpactResult,
  WatchlistEntityType,
  WatchlistEntry,
  WatchlistListType,
} from '@/types'

export function SettingsPage() {
  const { isAdmin, isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const { theme, setTheme } = useTheme()
  const [settings, setSettings] = useState<RiskSettings | null>(null)
  const [rules, setRules] = useState<FraudRule[]>([])
  const [watchlist, setWatchlist] = useState<WatchlistEntry[]>([])
  const [impact, setImpact] = useState<ThresholdImpactResult | null>(null)
  const [simulatingImpact, setSimulatingImpact] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedMsg, setSavedMsg] = useState<string | null>(null)
  const toastTimerRef = useRef<number | null>(null)

  const showSavedToast = useCallback((msg: string) => {
    setSavedMsg(msg)
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
    toastTimerRef.current = window.setTimeout(() => setSavedMsg(null), 2600)
  }, [])

  useEffect(() => () => {
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
  }, [])

  const [medThr, setMedThr] = useState('35')
  const [highThr, setHighThr] = useState('70')
  const [mlWeightPct, setMlWeightPct] = useState('65')
  const [costPerReview, setCostPerReview] = useState('150')
  const [falseAlertFriction, setFalseAlertFriction] = useState('75')
  const [lossFraction, setLossFraction] = useState('0.85')
  const [finImpact, setFinImpact] = useState<{
    evaluated_records: number
    baseline: { total_estimated_cost: number; review_volume: number }
    proposed: { total_estimated_cost: number; review_volume: number }
    estimated_savings: number
  } | null>(null)
  const [finBusy, setFinBusy] = useState(false)
  const [apiKeys, setApiKeys] = useState<Array<{ id: number; name: string; key_prefix: string; is_active: boolean }>>([])
  const [newKeyName, setNewKeyName] = useState('')
  const [createdRawKey, setCreatedRawKey] = useState<string | null>(null)
  const [webhooks, setWebhooks] = useState<Array<{ id: number; name: string; url: string; events: string[] }>>([])
  const [newWebhookName, setNewWebhookName] = useState('')
  const [newWebhookUrl, setNewWebhookUrl] = useState('https://example.com/risklens-webhook')
  const [mlThrOverride, setMlThrOverride] = useState('')
  const [autoCase, setAutoCase] = useState(true)
  const [autoFlagMl, setAutoFlagMl] = useState(true)

  const [wEntityType, setWEntityType] = useState<WatchlistEntityType>('account')
  const [wListType, setWListType] = useState<WatchlistListType>('block')
  const [wValue, setWValue] = useState('')
  const [wReason, setWReason] = useState('')
  const [addingWatch, setAddingWatch] = useState(false)

  const load = useCallback(async () => {
    if (isGuest) {
      setSettings({
        medium_risk_threshold: 35,
        high_risk_threshold: 70,
        ml_weight: 0.65,
        ml_threshold_override: null,
        auto_create_case_for_high: true,
        auto_flag_on_ml_threshold: true,
        live_interval_seconds: 2.0,
        live_fraud_rate: 0.14,
        updated_at: new Date().toISOString(),
      })
      setRules(demoBundle.rules)
      setWatchlist([])
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const [s, r, w] = await Promise.all([
        apiFetch<RiskSettings>('/settings/risk'),
        apiFetch<FraudRule[]>('/settings/rules'),
        apiFetch<WatchlistEntry[]>('/watchlist').catch(() => [] as WatchlistEntry[]),
      ])
      setSettings(s)
      setRules(r)
      setWatchlist(w)
      setMedThr(String(s.medium_risk_threshold))
      setHighThr(String(s.high_risk_threshold))
      setMlWeightPct(String(Math.round(s.ml_weight * 100)))
      setMlThrOverride(s.ml_threshold_override !== null ? String(s.ml_threshold_override) : '')
      setAutoCase(s.auto_create_case_for_high)
      setAutoFlagMl(s.auto_flag_on_ml_threshold)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load settings')
    } finally {
      setLoading(false)
    }
  }, [isGuest, demoBundle.rules])

  useEffect(() => {
    void load()
  }, [load])

  const saveRiskSettings = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setError(null)
    setSavedMsg(null)
    try {
      const payload = {
        medium_risk_threshold: Number(medThr),
        high_risk_threshold: Number(highThr),
        ml_weight: Number(mlWeightPct) / 100,
        ml_threshold_override: mlThrOverride.trim() ? Number(mlThrOverride) : null,
        clear_ml_threshold_override: !mlThrOverride.trim(),
        auto_create_case_for_high: autoCase,
        auto_flag_on_ml_threshold: autoFlagMl,
      }
      const updated = await apiFetch<RiskSettings>('/settings/risk', {
        method: 'PUT',
        body: JSON.stringify(payload),
      })
      setSettings(updated)
      showSavedToast('Risk scoring thresholds updated.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update settings')
    } finally {
      setSaving(false)
    }
  }

  const updateRule = async (rule: FraudRule, patch: { is_enabled?: boolean; points?: number }) => {
    setError(null)
    const prevRules = rules
    setRules((prev) => prev.map((item) => (item.id === rule.id ? { ...item, ...patch } : item)))
    try {
      const updated = await apiFetch<FraudRule>(`/settings/rules/${rule.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      })
      setRules((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
      showSavedToast(`Updated rule: ${updated.name}`)
    } catch (err) {
      setRules(prevRules)
      setError(err instanceof Error ? err.message : 'Failed to update rule')
    }
  }

  const runImpactSimulation = async () => {
    setSimulatingImpact(true)
    setError(null)
    try {
      const res = await apiFetch<ThresholdImpactResult>('/settings/simulate-impact', {
        method: 'POST',
        body: JSON.stringify({
          medium_risk_threshold: Number(medThr),
          high_risk_threshold: Number(highThr),
          ml_weight: Number(mlWeightPct) / 100,
          ml_threshold_override: mlThrOverride.trim() ? Number(mlThrOverride) : null,
          auto_flag_on_ml_threshold: autoFlagMl,
        }),
      })
      setImpact(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Impact simulation failed')
    } finally {
      setSimulatingImpact(false)
    }
  }

  const handleAddWatchlist = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!wValue.trim()) return
    if (!requireAuth('Sign in to add entries to the fraud watchlist.', () => {})) {
      return
    }
    setAddingWatch(true)
    setError(null)
    setSavedMsg(null)
    try {
      await apiFetch<WatchlistEntry>('/watchlist', {
        method: 'POST',
        body: JSON.stringify({
          entity_type: wEntityType,
          value: wValue.trim(),
          list_type: wListType,
          reason: wReason.trim() || null,
        }),
      })
      setWValue('')
      setWReason('')
      showSavedToast('Watchlist entry saved.')
      const w = await apiFetch<WatchlistEntry[]>('/watchlist')
      setWatchlist(w)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add watchlist entry')
    } finally {
      setAddingWatch(false)
    }
  }

  const toggleWatchlistEntry = async (entry: WatchlistEntry, active: boolean) => {
    setError(null)
    const prevWatchlist = watchlist
    setWatchlist((prev) => prev.map((w) => (w.id === entry.id ? { ...w, is_active: active } : w)))
    try {
      const updated = await apiFetch<WatchlistEntry>(`/watchlist/${entry.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_active: active }),
      })
      setWatchlist((prev) => prev.map((w) => (w.id === updated.id ? updated : w)))
      showSavedToast(`${active ? 'Enabled' : 'Paused'} watchlist entry ${updated.display_value}.`)
    } catch (err) {
      setWatchlist(prevWatchlist)
      setError(err instanceof Error ? err.message : 'Failed to update watchlist entry')
    }
  }

  const deleteWatchlistEntry = async (entry: WatchlistEntry) => {
    setError(null)
    const prevWatchlist = watchlist
    setWatchlist((prev) => prev.filter((w) => w.id !== entry.id))
    try {
      await apiFetch(`/watchlist/${entry.id}`, { method: 'DELETE' })
      showSavedToast(`Removed ${entry.display_value} from watchlist.`)
    } catch (err) {
      setWatchlist(prevWatchlist)
      setError(err instanceof Error ? err.message : 'Failed to delete watchlist entry')
    }
  }

  if (loading) return <Skeleton className="h-96 w-full" />

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings & rules"
        subtitle="Hybrid scoring weights, risk cutoffs, configurable rules, and theme"
      />

      {!isAdmin && (
        <NoticeBanner
          title="Read-only view"
          description="Only admin accounts can modify thresholds or rule weights. Theme switching stays available."
        />
      )}
      {error && <ErrorBanner message={error} onRetry={load} />}
      {savedMsg && (
        <div
          role="status"
          aria-live="polite"
          className="rl-toast-in rl-shadow-drawer fixed bottom-5 right-5 z-50 flex items-center gap-2.5 rounded-lg border border-border bg-card px-3.5 py-2.5 text-xs text-foreground"
        >
          <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
          <span>{savedMsg}</span>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose dark or light neutral surface theme</CardDescription>
        </CardHeader>
        <CardContent className="flex items-center">
          <div className="rl-shadow-control inline-flex items-center gap-1 rounded-xl border border-border bg-secondary/75 p-1">
            <button
              type="button"
              onClick={() => setTheme('dark')}
              className={`inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3.5 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.97] ${
                theme === 'dark'
                  ? 'rl-btn-surface rl-btn-outline'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Moon className="h-3.5 w-3.5" strokeWidth={1.5} /> Dark
            </button>
            <button
              type="button"
              onClick={() => setTheme('light')}
              className={`inline-flex h-8 sm:h-7 items-center gap-1.5 rounded-lg px-3.5 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.97] ${
                theme === 'light'
                  ? 'rl-btn-surface rl-btn-outline'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Sun className="h-3.5 w-3.5" strokeWidth={1.5} /> Light
            </button>
          </div>
        </CardContent>
      </Card>

      {settings && (
        <Card>
          <CardHeader>
            <CardTitle>Risk thresholds and model weighting</CardTitle>
            <CardDescription>
              Combined score = (ML weight × ML score) + ((1 − ML weight) × rule score)
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={saveRiskSettings} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="set-med">Medium risk cutoff</Label>
                  <Input id="set-med" type="number" min={5} max={90} disabled={!isAdmin} value={medThr} onChange={(e) => setMedThr(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-high">High risk cutoff</Label>
                  <Input id="set-high" type="number" min={15} max={99} disabled={!isAdmin} value={highThr} onChange={(e) => setHighThr(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-mlw">ML weight % ({100 - Number(mlWeightPct || 0)}% rules)</Label>
                  <Input id="set-mlw" type="number" min={0} max={100} disabled={!isAdmin} value={mlWeightPct} onChange={(e) => setMlWeightPct(e.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="set-mlthr">ML prob override</Label>
                  <Input id="set-mlthr" type="number" step="0.01" min={0.05} max={0.95} placeholder="Use tuned" disabled={!isAdmin} value={mlThrOverride} onChange={(e) => setMlThrOverride(e.target.value)} />
                </div>
              </div>

              <div className="flex flex-wrap gap-6 pt-1 text-xs">
                <label className="flex items-center gap-2.5 cursor-pointer">
                  <Switch checked={autoFlagMl} disabled={!isAdmin} onCheckedChange={setAutoFlagMl} aria-label="Auto flag on ML threshold" />
                  <span>Auto-flag when ML probability meets threshold</span>
                </label>
                <label className="flex items-center gap-2.5 cursor-pointer">
                  <Switch checked={autoCase} disabled={!isAdmin} onCheckedChange={setAutoCase} aria-label="Auto create case for flagged transactions" />
                  <span>Auto-open case for flagged transactions</span>
                </label>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {isAdmin && (
                  <Button type="submit" size="sm" disabled={saving}>
                    <Save className="h-3.5 w-3.5" strokeWidth={1.5} /> {saving ? 'Saving' : 'Save thresholds'}
                  </Button>
                )}
                <Button type="button" size="sm" variant="outline" disabled={simulatingImpact} onClick={() => void runImpactSimulation()}>
                  <FlaskConical className="h-3.5 w-3.5" strokeWidth={1.5} /> {simulatingImpact ? 'Backtesting' : 'Preview impact'}
                </Button>
              </div>

              {impact && (
                <div className="rl-fade-in rounded-lg border border-border bg-background p-4 space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-foreground">
                      What-If backtest ({impact.total_evaluated.toLocaleString()} historical transactions)
                    </span>
                    <span className="font-mono tabular-nums text-muted-foreground">
                      Flagged: {impact.current_flagged} → <strong className="text-foreground font-medium">{impact.projected_flagged}</strong> ({impact.delta_flagged >= 0 ? '+' : ''}{impact.delta_flagged})
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono tabular-nums">
                    <div className="rounded-md border border-border px-3 py-2">
                      <div className="text-muted-foreground">Low risk</div>
                      <div className="mt-0.5 text-emerald-700 dark:text-emerald-400">
                        {impact.current_distribution.low} → {impact.projected_distribution.low}
                      </div>
                    </div>
                    <div className="rounded-md border border-border px-3 py-2">
                      <div className="text-muted-foreground">Medium risk</div>
                      <div className="mt-0.5 text-amber-700 dark:text-amber-400">
                        {impact.current_distribution.medium} → {impact.projected_distribution.medium}
                      </div>
                    </div>
                    <div className="rounded-md border border-border px-3 py-2">
                      <div className="text-muted-foreground">High risk</div>
                      <div className="mt-0.5 text-red-600 dark:text-red-400">
                        {impact.current_distribution.high} → {impact.projected_distribution.high}
                      </div>
                    </div>
                  </div>
                  {impact.labeled_count > 0 && (
                    <div className="text-muted-foreground font-mono tabular-nums">
                      Labeled benchmark ({impact.labeled_count} rows): Precision {impact.current_precision_pct ?? '—'}% → {impact.projected_precision_pct ?? '—'}% · Recall {impact.current_recall_pct ?? '—'}% → {impact.projected_recall_pct ?? '—'}%
                    </div>
                  )}
                </div>
              )}
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Rule engine ({rules.length} rules)</CardTitle>
          <CardDescription>Changes apply immediately to subsequent transactions</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="divide-y divide-border">
            {rules.map((rule) => (
              <div key={rule.id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 py-3.5">
                <div className="space-y-1 min-w-0">
                  <div className="text-[13px] font-medium text-foreground">{rule.name}</div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                    <span className="capitalize">{rule.category}</span>
                    <span>·</span>
                    <code className="font-mono">{rule.code}</code>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">{rule.description}</p>
                </div>

                <div className="flex items-center justify-between sm:justify-end gap-3 w-full sm:w-auto shrink-0 pt-1 sm:pt-0">
                  <div className="flex items-center gap-1.5">
                    <Label htmlFor={`pts-${rule.id}`}>Pts</Label>
                    <Input
                      key={`${rule.id}-${rule.points}`}
                      id={`pts-${rule.id}`}
                      type="number"
                      min={0}
                      max={100}
                      className="h-8 w-20 font-mono text-xs"
                      disabled={!isAdmin}
                      defaultValue={rule.points}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.currentTarget.blur()
                        }
                      }}
                      onBlur={(e) => {
                        const val = Number(e.target.value)
                        if (Number.isNaN(val) || val < 0 || val > 100) {
                          e.currentTarget.value = String(rule.points)
                          return
                        }
                        if (isAdmin && val !== rule.points) {
                          void updateRule(rule, { points: val })
                        }
                      }}
                    />
                  </div>
                  <Switch
                    aria-label={`Enable rule ${rule.name}`}
                    checked={rule.is_enabled}
                    disabled={!isAdmin}
                    onCheckedChange={(checked) => void updateRule(rule, { is_enabled: checked })}
                  />
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Watchlist ({watchlist.length} entries)</CardTitle>
          <CardDescription>
            Blocklisted accounts, merchants, or locations trigger +45 pts and auto-flag; trusted entries reduce score by 25 pts
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleAddWatchlist} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
            <div className="space-y-1.5">
              <Label htmlFor="wl-type">Entity</Label>
              <Select id="wl-type" value={wEntityType} onChange={(e) => setWEntityType(e.target.value as WatchlistEntityType)}>
                <option value="account">Account</option>
                <option value="merchant">Merchant</option>
                <option value="location">Location</option>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="wl-list">Action</Label>
              <Select id="wl-list" value={wListType} onChange={(e) => setWListType(e.target.value as WatchlistListType)}>
                <option value="block">Blocklist</option>
                <option value="trust">Allowlist</option>
              </Select>
            </div>
            <div className="space-y-1.5 sm:col-span-2 lg:col-span-2">
              <Label htmlFor="wl-val">Identifier or name</Label>
              <Input id="wl-val" required placeholder="C904400303 or Offshore Wire Desk" value={wValue} onChange={(e) => setWValue(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="wl-reason">Reason</Label>
              <Input id="wl-reason" placeholder="Optional note" value={wReason} onChange={(e) => setWReason(e.target.value)} />
            </div>
            <Button type="submit" size="sm" className="h-10 sm:h-9" disabled={addingWatch}>
              <Plus className="h-3.5 w-3.5" strokeWidth={1.5} /> {addingWatch ? 'Adding' : 'Add entry'}
            </Button>
          </form>

          {watchlist.length === 0 ? (
            <p className="text-xs text-muted-foreground rounded-lg border border-dashed border-border p-4">
              No watchlist entries yet. Block an account directly from any transaction drawer or add one above.
            </p>
          ) : (
            <div className="divide-y divide-border rounded-lg border border-border">
              {watchlist.map((entry) => (
                <div key={entry.id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-3 text-xs">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={entry.list_type === 'block' ? 'high' : 'low'}>
                        {entry.list_type === 'block' ? 'Block' : 'Trust'}
                      </Badge>
                      <span className="capitalize text-muted-foreground">{entry.entity_type}</span>
                      <span className="font-mono font-medium text-foreground truncate">{entry.display_value}</span>
                    </div>
                    {entry.reason && <p className="text-muted-foreground">{entry.reason}</p>}
                  </div>
                  {isAdmin && (
                    <div className="flex items-center gap-3 shrink-0">
                      <Switch
                        aria-label={`Toggle watchlist entry ${entry.display_value}`}
                        checked={entry.is_active}
                        onCheckedChange={(checked) => void toggleWatchlistEntry(entry, checked)}
                      />
                      <Button
                        type="button"
                        size="icon"
                        variant="ghost"
                        aria-label={`Delete watchlist entry ${entry.display_value}`}
                        onClick={() => void deleteWatchlistEntry(entry)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-muted-foreground" strokeWidth={1.5} />
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* F08: Financial Impact Analysis */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <DollarSign className="h-4 w-4 text-primary" />
            Financial Impact Analysis
          </CardTitle>
          <CardDescription>
            Estimate baseline vs proposed review cost, false-alert friction, and missed fraud savings using current policy sliders.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="space-y-1">
              <Label htmlFor="fin-cost-review">Cost per review (INR)</Label>
              <Input id="fin-cost-review" type="number" value={costPerReview} onChange={(e) => setCostPerReview(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="fin-friction">False alert friction (INR)</Label>
              <Input id="fin-friction" type="number" value={falseAlertFriction} onChange={(e) => setFalseAlertFriction(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="fin-loss-frac">Loss fraction (0-1)</Label>
              <Input id="fin-loss-frac" type="number" step="0.05" min="0" max="1" value={lossFraction} onChange={(e) => setLossFraction(e.target.value)} />
            </div>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={finBusy || isGuest}
            onClick={async () => {
              setFinBusy(true)
              setError(null)
              try {
                const res = await apiFetch<{
                  evaluated_records: number
                  baseline: { total_estimated_cost: number; review_volume: number }
                  proposed: { total_estimated_cost: number; review_volume: number }
                  estimated_savings: number
                }>('/intelligence/financial-impact', {
                  method: 'POST',
                  body: JSON.stringify({
                    medium_risk_threshold: Number(medThr),
                    high_risk_threshold: Number(highThr),
                    ml_weight: Number(mlWeightPct) / 100,
                    cost_per_review: Number(costPerReview),
                    false_alert_friction: Number(falseAlertFriction),
                    loss_fraction: Number(lossFraction),
                  }),
                })
                setFinImpact(res)
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Failed to calculate financial impact')
              } finally {
                setFinBusy(false)
              }
            }}
          >
            {finBusy ? 'Calculating...' : 'Run Financial Impact'}
          </Button>
          {finImpact && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div className="rounded-lg border border-border p-3">
                <div className="text-muted-foreground">Baseline Total Cost ({finImpact.baseline.review_volume} reviews)</div>
                <div className="font-mono text-sm font-semibold mt-1">INR {finImpact.baseline.total_estimated_cost.toLocaleString()}</div>
              </div>
              <div className="rounded-lg border border-border p-3">
                <div className="text-muted-foreground">Proposed Total Cost ({finImpact.proposed.review_volume} reviews)</div>
                <div className="font-mono text-sm font-semibold mt-1">INR {finImpact.proposed.total_estimated_cost.toLocaleString()}</div>
              </div>
              <div className="rounded-lg border border-border p-3">
                <div className="text-muted-foreground">Estimated Net Savings ({finImpact.evaluated_records} txns)</div>
                <div className={`font-mono text-sm font-semibold mt-1 ${finImpact.estimated_savings >= 0 ? 'text-primary' : 'text-danger'}`}>
                  INR {finImpact.estimated_savings.toLocaleString()}
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* F11: Sandbox API Keys & Webhooks */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-primary" />
            Sandbox API Keys & Signed Webhooks
          </CardTitle>
          <CardDescription>
            Generate workspace-scoped sandbox API keys (`X-RiskLens-Key`) and register HMAC-SHA256 webhook receivers.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {!isGuest && (
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={async () => {
                  try {
                    const [k, w] = await Promise.all([
                      apiFetch<Array<{ id: number; name: string; key_prefix: string; is_active: boolean }>>('/sandbox/api-keys'),
                      apiFetch<Array<{ id: number; name: string; url: string; events: string[] }>>('/sandbox/webhooks'),
                    ])
                    setApiKeys(k)
                    setWebhooks(w)
                  } catch {
                    // ignore
                  }
                }}
              >
                Load Sandbox Config
              </Button>
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <div className="text-xs font-medium text-foreground">Create Sandbox API Key</div>
              <div className="flex gap-2">
                <Input placeholder="Key label (e.g. CI Runner)" value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)} />
                <Button
                  type="button"
                  size="sm"
                  disabled={isGuest || !newKeyName.trim()}
                  onClick={() => {
                    requireAuth('Create Sandbox API Key', async () => {
                      const res = await apiFetch<{ id: number; name: string; key_prefix: string; api_key: string }>('/sandbox/api-keys', {
                        method: 'POST',
                        body: JSON.stringify({ name: newKeyName.trim() }),
                      })
                      setCreatedRawKey(res.api_key)
                      setNewKeyName('')
                      setApiKeys((prev) => [{ id: res.id, name: res.name, key_prefix: res.key_prefix, is_active: true }, ...prev])
                    })
                  }}
                >
                  Generate
                </Button>
              </div>
              {createdRawKey && (
                <div className="rounded-lg border border-primary/40 bg-primary/5 p-2 text-[11px] font-mono break-all">
                  Copy key once: {createdRawKey}
                </div>
              )}
              {apiKeys.length > 0 && (
                <ul className="space-y-1 text-xs">
                  {apiKeys.map((k) => (
                    <li key={k.id} className="flex justify-between border border-border rounded px-2 py-1 font-mono">
                      <span>{k.name}</span>
                      <span className="text-muted-foreground">{k.key_prefix}...</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-xs font-medium text-foreground flex items-center gap-1.5">
                <Webhook className="h-3.5 w-3.5" /> Register Test Webhook
              </div>
              <div className="space-y-2">
                <Input placeholder="Webhook name" value={newWebhookName} onChange={(e) => setNewWebhookName(e.target.value)} />
                <div className="flex gap-2">
                  <Input placeholder="https://..." value={newWebhookUrl} onChange={(e) => setNewWebhookUrl(e.target.value)} />
                  <Button
                    type="button"
                    size="sm"
                    disabled={isGuest || !newWebhookName.trim() || !newWebhookUrl.trim()}
                    onClick={() => {
                      requireAuth('Register Webhook', async () => {
                        const res = await apiFetch<{ id: number; name: string; url: string; events: string[] }>('/sandbox/webhooks', {
                          method: 'POST',
                          body: JSON.stringify({ name: newWebhookName.trim(), url: newWebhookUrl.trim(), events: ['fraud_alert', 'case_opened'] }),
                        })
                        setNewWebhookName('')
                        setWebhooks((prev) => [res, ...prev])
                        showSavedToast('Webhook registered')
                      })
                    }}
                  >
                    Add
                  </Button>
                </div>
              </div>
              {webhooks.length > 0 && (
                <ul className="space-y-1 text-xs">
                  {webhooks.map((w) => (
                    <li key={w.id} className="border border-border rounded px-2 py-1">
                      <div className="font-medium">{w.name}</div>
                      <div className="font-mono text-[11px] text-muted-foreground truncate">{w.url}</div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
