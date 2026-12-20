import { useCallback, useEffect, useState } from 'react'
import { Download, Printer } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/form-controls'
import { ErrorBanner, KpiCard, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatCurrency, humanizeLabel } from '@/lib/utils'
import type { ReportSummary } from '@/types'

export function ReportsPage() {
  const { isAdmin } = useAuth()
  const [summary, setSummary] = useState<ReportSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exportNotice, setExportNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setError(null)
      const data = await apiFetch<ReportSummary>('/reports/summary')
      setSummary(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load report summary')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const exportFile = async (path: string, filename: string) => {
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
                <BarChart data={summary.by_risk} margin={{ top: 6, right: 12, left: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="risk_level" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                  <YAxis tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: 'hsl(var(--secondary))' }}
                    contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }}
                    labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
                    itemStyle={{ color: 'hsl(var(--foreground))' }}
                    formatter={(val: number) => [formatCurrency(val), 'Volume']}
                  />
                  <Bar dataKey="volume" fill="hsl(var(--accent))" radius={[3, 3, 0, 0]} isAnimationActive animationDuration={340} animationEasing="ease-out" />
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
                  data={summary.case_status.map((c) => ({ ...c, label: humanizeLabel(c.status) }))}
                  margin={{ top: 6, right: 12, left: -10, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="2 4" stroke="hsl(var(--border))" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11 }} axisLine={{ stroke: 'hsl(var(--border))' }} tickLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: 'hsl(var(--secondary))' }}
                    contentStyle={{ backgroundColor: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: '8px', fontSize: '12px', color: 'hsl(var(--foreground))', boxShadow: 'var(--shadow-card-hover)' }}
                    labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
                    itemStyle={{ color: 'hsl(var(--foreground))' }}
                  />
                  <Bar dataKey="count" name="Cases" fill="hsl(var(--muted-foreground))" radius={[3, 3, 0, 0]} isAnimationActive animationDuration={340} animationEasing="ease-out" />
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
