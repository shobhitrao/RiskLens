import { useCallback, useEffect, useState } from 'react'
import { Moon, Save, Sun } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, Label, Skeleton, Switch } from '@/components/ui/form-controls'
import { ErrorBanner, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import type { FraudRule, RiskSettings } from '@/types'

export function SettingsPage() {
  const { isAdmin } = useAuth()
  const { theme, setTheme } = useTheme()
  const [settings, setSettings] = useState<RiskSettings | null>(null)
  const [rules, setRules] = useState<FraudRule[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedMsg, setSavedMsg] = useState<string | null>(null)

  const [medThr, setMedThr] = useState('35')
  const [highThr, setHighThr] = useState('70')
  const [mlWeightPct, setMlWeightPct] = useState('65')
  const [mlThrOverride, setMlThrOverride] = useState('')
  const [autoCase, setAutoCase] = useState(true)
  const [autoFlagMl, setAutoFlagMl] = useState(true)

  const load = useCallback(async () => {
    try {
      setError(null)
      const [s, r] = await Promise.all([
        apiFetch<RiskSettings>('/settings/risk'),
        apiFetch<FraudRule[]>('/settings/rules'),
      ])
      setSettings(s)
      setRules(r)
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
  }, [])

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
      setSavedMsg('Risk scoring thresholds updated.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update settings')
    } finally {
      setSaving(false)
    }
  }

  const updateRule = async (rule: FraudRule, patch: { is_enabled?: boolean; points?: number }) => {
    setError(null)
    setSavedMsg(null)
    try {
      const updated = await apiFetch<FraudRule>(`/settings/rules/${rule.id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      })
      setRules((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
      setSavedMsg(`Updated rule: ${updated.name}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update rule')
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
      {savedMsg && <NoticeBanner variant="success" title="Saved" description={savedMsg} />}

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose dark or light neutral surface theme</CardDescription>
        </CardHeader>
        <CardContent className="flex items-center">
          <div className="rl-shadow-control inline-flex items-center gap-1 rounded-xl border border-border bg-secondary/70 p-1">
            <button
              type="button"
              onClick={() => setTheme('dark')}
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-3.5 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer active:scale-[0.97] ${
                theme === 'dark'
                  ? 'rl-btn-surface rl-btn-outline'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Moon className="h-3.5 w-3.5" strokeWidth={1.75} /> Dark
            </button>
            <button
              type="button"
              onClick={() => setTheme('light')}
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-3.5 text-xs font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui cursor-pointer active:scale-[0.97] ${
                theme === 'light'
                  ? 'rl-btn-surface rl-btn-outline'
                  : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              <Sun className="h-3.5 w-3.5" strokeWidth={1.75} /> Light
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

              {isAdmin && (
                <Button type="submit" size="sm" disabled={saving}>
                  <Save className="h-3.5 w-3.5" strokeWidth={1.5} /> {saving ? 'Saving' : 'Save thresholds'}
                </Button>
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
                        if (isAdmin && val !== rule.points && val >= 0 && val <= 100) {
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
    </div>
  )
}
