import { useCallback, useEffect, useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/form-controls'
import { ErrorBanner, KpiCard, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatCurrency, humanizeLabel } from '@/lib/utils'
import type { ReportSummary } from '@/types'

const RISK_COLORS: Record<string, string> = {
  low: '#4cc38a',
  medium: '#e5a43a',
  high: '#e5484d',
}

const CASE_STATUS_META: { key: string; label: string; color: string }[] = [
  { key: 'open', label: 'Open', color: '#3b82f6' },
  { key: 'investigating', label: 'Investigating', color: '#8b5cf6' },
  { key: 'escalated', label: 'Escalated', color: '#e5a43a' },
  { key: 'confirmed_fraud', label: 'Confirmed', color: '#e5484d' },
  { key: 'false_alarm', label: 'False alarm', color: '#4cc38a' },
]

function formatCompactInr(value: number): string {
  if (value === 0) return '₹0'
  if (value >= 10_000_000) return `₹${(value / 10_000_000).toFixed(1).replace(/\.0$/, '')}Cr`
  if (value >= 100_000) return `₹${(value / 100_000).toFixed(1).replace(/\.0$/, '')}L`
  if (value >= 1_000) return `₹${(value / 1_000).toFixed(1).replace(/\.0$/, '')}K`
  return `₹${Math.round(value)}`
}

export function ReportsPage() {
  const { isAdmin, isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const [summary, setSummary] = useState<ReportSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exportNotice, setExportNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (isGuest) {
      setSummary(demoBundle.reports)
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const data = await apiFetch<ReportSummary>('/reports/summary')
      setSummary(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load report summary')
    } finally {
      setLoading(false)
    }
  }, [isGuest, demoBundle.reports])

  useEffect(() => {
    void load()
  }, [load])

  const exportFile = async (path: string, filename: string) => {
    if (!requireAuth('Sign in to export fraud reports and audit CSVs.', () => void exportFile(path, filename))) {
      return
    }
    setError(null)
    setExportNotice(null)
    try {
      await downloadAuthenticatedCsv(path, filename)
      setExportNotice(`Exported ${filename} and logged the download in audit history.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed')
    }
  }

  if (loading) return <Skeleton className="h-96 w-full" />
  if (error && !summary) return <ErrorBanner message={error} onRetry={load} />
  if (!summary) return null

  const riskChartData = summary.by_risk.map((r) => ({
    ...r,
    label: humanizeLabel(r.risk_level),
    color: RISK_COLORS[r.risk_level] || 'hsl(var(--accent))',
  }))

  const caseCountMap = new Map(summary.case_status.map((c) => [c.status, c.count]))
  const caseChartData = CASE_STATUS_META.map((meta) => ({
    status: meta.key,
    label: meta.label,
    color: meta.color,
    count: caseCountMap.get(meta.key) ?? 0,
  }))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & export"
        subtitle="Exposure breakdown, provenance counts, CSV exports, and printable summary"
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => window.print()}>
              <Printer className="h-4 w-4" strokeWidth={1.5} /> Print / PDF
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => exportFile('/reports/export/transactions.csv', 'risklens_transactions.csv')}
            >
              <Download className="h-4 w-4" strokeWidth={1.5} /> Transactions CSV
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => exportFile('/reports/export/cases.csv', 'risklens_cases.csv')}
            >
              <Download className="h-4 w-4" strokeWidth={1.5} /> Cases CSV
            </Button>
            {isAdmin && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => exportFile('/reports/export/audit.csv', 'risklens_audit_logs.csv')}
              >
                <Download className="h-4 w-4" strokeWidth={1.5} /> Audit CSV
              </Button>
            )}
          </>
        }
      />

      <div className="hidden print:block text-xs text-muted-foreground font-mono">
        RiskLens Executive Risk Summary · Printed {new Date().toLocaleString()}
      </div>

      {error && <ErrorBanner message={error} />}
      {exportNotice && <NoticeBanner variant="success" title="Export ready" description={exportNotice} />}

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
        <KpiCard label="Transactions" value={summary.total_transactions.toLocaleString()} />
        <KpiCard label="Flagged" value={summary.flagged_transactions.toLocaleString()} tone="high" hint={`${summary.flagged_rate.toFixed(2)}% of total`} />
        <KpiCard label="Monitored volume" value={formatCurrency(summary.total_volume)} />
        <KpiCard label="Flagged exposure" value={formatCurrency(summary.flagged_volume)} tone="medium" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Exposure by risk level</CardTitle>
            <CardDescription>Total monetary amount per risk bucket</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={riskChartData} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                  <YAxis width={56} tickFormatter={formatCompactInr} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: 'hsl(var(--secondary))' }}
                    contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }}
                    labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
                    itemStyle={{ color: 'hsl(var(--foreground))' }}
                    formatter={(val: number, _name, props) => {
                      const row = props.payload as { count: number }
                      return [`${formatCurrency(val)} (${row.count.toLocaleString()} txns)`, 'Exposure']
                    }}
                  />
                  <Bar dataKey="volume" maxBarSize={56} minPointSize={4} radius={[4, 4, 0, 0]} isAnimationActive animationDuration={340} animationEasing="ease-out">
                    {riskChartData.map((entry) => (
                      <Cell key={entry.risk_level} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Cases by status</CardTitle>
            <CardDescription>Disposition counts across all open and resolved cases</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={caseChartData}
                  margin={{ top: 8, right: 16, left: -12, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="label" interval={0} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: 'hsl(var(--secondary))' }}
                    contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }}
                    labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
                    itemStyle={{ color: 'hsl(var(--foreground))' }}
                  />
                  <Bar dataKey="count" name="Cases" maxBarSize={48} radius={[4, 4, 0, 0]} isAnimationActive animationDuration={340} animationEasing="ease-out">
                    {caseChartData.map((entry) => (
                      <Cell key={entry.status} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Transaction provenance</CardTitle>
          <CardDescription>Counts split by simulator stream, manual check, and uploaded batch CSV</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            {summary.by_source.map((s) => (
              <div key={s.source} className="rounded-lg border border-border bg-background px-4 py-3 flex items-center justify-between">
                <span className="text-foreground">{humanizeLabel(s.source)}</span>
                <span className="font-mono font-medium tabular-nums text-foreground">{s.count.toLocaleString()}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
