import { Fragment, useCallback, useEffect, useState } from 'react'
import { ChevronDown, ChevronLeft, ChevronRight, Download, RotateCcw, Search } from 'lucide-react'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Select, Skeleton } from '@/components/ui/form-controls'
import { EmptyState, ErrorBanner, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatDateTime } from '@/lib/utils'
import type { AuditLogEntry, Paginated } from '@/types'

export function AuditLogsPage() {
  const { isAdmin } = useAuth()
  const [data, setData] = useState<Paginated<AuditLogEntry> | null>(null)
  const [search, setSearch] = useState('')
  const [resourceType, setResourceType] = useState('all')
  const [page, setPage] = useState(1)
  const [expandedId, setExpandedId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const hasFilters = Boolean(search.trim() || resourceType !== 'all')
  const resetFilters = () => {
    setSearch('')
    setResourceType('all')
    setPage(1)
  }

  const load = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false)
      return
    }
    try {
      setLoading(true)
      setError(null)
      const params = new URLSearchParams({ page: String(page), page_size: '25' })
      if (search.trim()) params.set('search', search.trim())
      if (resourceType !== 'all') params.set('resource_type', resourceType)
      const res = await apiFetch<Paginated<AuditLogEntry>>(`/audit-logs?${params.toString()}`)
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audit logs')
    } finally {
      setLoading(false)
    }
  }, [isAdmin, page, search, resourceType])

  useEffect(() => {
    const t = window.setTimeout(() => void load(), 150)
    return () => window.clearTimeout(t)
  }, [load])

  if (!isAdmin) {
    return (
      <NoticeBanner
        variant="warning"
        title="Administrator access required"
        description="Audit logs are restricted to admin accounts by backend RBAC."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Audit logs"
        subtitle="Chronological record of authentication, case, rule, model, and export events"
        actions={
          <>
            {hasFilters && (
              <Button variant="outline" size="sm" onClick={resetFilters}>
                <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} /> Reset
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setError(null)
                void downloadAuthenticatedCsv('/reports/export/audit.csv', 'risklens_audit_logs.csv').catch((err) => {
                  setError(err instanceof Error ? err.message : 'Failed to export audit logs')
                })
              }}
            >
              <Download className="h-4 w-4" strokeWidth={1.5} /> Export CSV
            </Button>
          </>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      <Card className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div className="relative md:col-span-2">
            <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none text-muted-foreground" strokeWidth={1.5} />
            <Input
              id="audit-search"
              className="pl-9"
              placeholder="Search actor, action, or resource ID"
              value={search}
              onChange={(e) => { setPage(1); setSearch(e.target.value) }}
            />
          </div>
          <Select id="audit-resource" aria-label="Filter by resource type" value={resourceType} onChange={(e) => { setPage(1); setResourceType(e.target.value) }}>
            <option value="all">All resources</option>
            <option value="user">User / auth</option>
            <option value="fraud_case">Fraud case</option>
            <option value="transaction">Transaction</option>
            <option value="ml_model">ML model</option>
            <option value="fraud_rule">Fraud rule</option>
            <option value="risk_settings">Risk settings</option>
            <option value="batch_job">Batch job</option>
            <option value="live_stream">Live stream</option>
            <option value="report">Report export</option>
          </Select>
        </div>
      </Card>

      {loading ? (
        <Skeleton className="h-80 w-full" />
      ) : !data || data.items.length === 0 ? (
        <EmptyState title="No audit events found" description="Adjust filters to view logged actions." />
      ) : (
        <Card className="overflow-hidden">
          <div className="md:hidden divide-y divide-border">
            {data.items.map((a) => {
              const isExpanded = expandedId === a.id
              const hasDetails = Boolean(a.details && Object.keys(a.details).length > 0)
              return (
                <div
                  key={a.id}
                  onClick={() => hasDetails && setExpandedId(isExpanded ? null : a.id)}
                  className={`p-4 space-y-1.5 text-xs ${hasDetails ? 'cursor-pointer hover:bg-secondary/30' : ''}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium">{a.action}</span>
                    <span className="font-mono text-[11px] text-muted-foreground">{formatDateTime(a.created_at)}</span>
                  </div>
                  <div className="font-mono text-muted-foreground truncate">
                    {a.actor_email} · {a.actor_role}
                  </div>
                  <div className="flex items-center justify-between gap-2 text-muted-foreground font-mono">
                    <span className="truncate">{a.resource_type}{a.resource_id ? ` · ${a.resource_id}` : ''}</span>
                    {hasDetails && (
                      <ChevronDown className={`h-3.5 w-3.5 shrink-0 transition-transform ${isExpanded ? 'rotate-180' : ''}`} strokeWidth={1.5} />
                    )}
                  </div>
                  {isExpanded && hasDetails && (
                    <pre className="mt-2 whitespace-pre-wrap break-all rounded-md border border-border bg-secondary/40 p-2.5 font-mono text-[11px] text-foreground">
                      {JSON.stringify(a.details, null, 2)}
                    </pre>
                  )}
                </div>
              )
            })}
          </div>
          <div className="hidden md:block overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b border-border bg-secondary/40 text-left text-muted-foreground">
                <tr>
                  <th className="px-4 py-3 font-medium">Timestamp</th>
                  <th className="px-3 py-3 font-medium">Actor</th>
                  <th className="px-3 py-3 font-medium">Action</th>
                  <th className="px-3 py-3 font-medium">Resource</th>
                  <th className="px-3 py-3 font-medium">IP</th>
                  <th className="px-4 py-3 font-medium">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.items.map((a) => {
                  const isExpanded = expandedId === a.id
                  const hasDetails = Boolean(a.details && Object.keys(a.details).length > 0)
                  return (
                    <Fragment key={a.id}>
                      <tr
                        onClick={() => hasDetails && setExpandedId(isExpanded ? null : a.id)}
                        className={hasDetails ? 'cursor-pointer hover:bg-secondary/35 transition-colors' : ''}
                      >
                        <td className="px-4 py-2.5 whitespace-nowrap text-muted-foreground font-mono">{formatDateTime(a.created_at)}</td>
                        <td className="px-3 py-2.5">
                          <div className="font-mono text-foreground">{a.actor_email}</div>
                          <div className="text-[11px] text-muted-foreground capitalize">{a.actor_role}</div>
                        </td>
                        <td className="px-3 py-2.5 font-mono font-medium">{a.action}</td>
                        <td className="px-3 py-2.5">
                          <span className="text-muted-foreground">{a.resource_type}</span>
                          {a.resource_id && <div className="font-mono text-[11px]">{a.resource_id}</div>}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-muted-foreground">{a.ip_address ?? '—'}</td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground max-w-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate">{JSON.stringify(a.details)}</span>
                            {hasDetails && (
                              <ChevronDown
                                className={`h-3.5 w-3.5 shrink-0 transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                                strokeWidth={1.5}
                              />
                            )}
                          </div>
                        </td>
                      </tr>
                      {isExpanded && hasDetails && (
                        <tr className="bg-secondary/20">
                          <td colSpan={6} className="px-4 py-3">
                            <pre className="whitespace-pre-wrap break-all rounded-md border border-border bg-card p-3 font-mono text-[11px] text-foreground">
                              {JSON.stringify(a.details, null, 2)}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span className="font-mono tabular-nums">Page {data.page} of {data.total_pages} · {data.total.toLocaleString()} events</span>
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
    </div>
  )
}
