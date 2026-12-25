import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ArrowLeft, Briefcase, Download, MessageSquarePlus, Save } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Label, Select, Skeleton, Textarea } from '@/components/ui/form-controls'
import {
  CaseStatusBadge,
  EmptyState,
  ErrorBanner,
  NoticeBanner,
  PageHeader,
  RiskBadge,
  SourceBadge,
} from '@/components/shared/StatusUI'
import { ScoreGauge, ShapBarChart } from '@/components/shared/RiskVisuals'
import { formatCurrency, formatDateTime, humanizeLabel } from '@/lib/utils'
import type { CaseAssignee, CasePriority, CaseStatus, FraudCase, Paginated } from '@/types'

export function CasesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { isGuest } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { requireAuth } = useRequireAuth()
  const [cases, setCases] = useState<Paginated<FraudCase> | null>(null)
  const [assignees, setAssignees] = useState<CaseAssignee[]>([])
  const [selectedCase, setSelectedCase] = useState<FraudCase | null>(null)
  const [statusFilter, setStatusFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [editStatus, setEditStatus] = useState<CaseStatus>('open')
  const [editPriority, setEditPriority] = useState<CasePriority>('high')
  const [editAssignee, setEditAssignee] = useState<string>('')
  const [editSummary, setEditSummary] = useState('')
  const [noteBody, setNoteBody] = useState('')
  const [saving, setSaving] = useState(false)
  const [addingNote, setAddingNote] = useState(false)
  const [feedback, setFeedback] = useState<string | null>(null)

  const syncForm = (c: FraudCase) => {
    setEditStatus(c.status)
    setEditPriority(c.priority)
    setEditAssignee(c.assigned_to_id ? String(c.assigned_to_id) : '')
    setEditSummary(c.resolution_summary || '')
  }

  const load = useCallback(async () => {
    if (isGuest) {
      const filtered = statusFilter === 'all' ? demoBundle.cases : demoBundle.cases.filter((c) => c.status === statusFilter)
      setCases({ items: filtered, total: filtered.length, page: 1, page_size: 50, total_pages: 1 })
      setAssignees([{ id: 0, full_name: 'Demo Analyst', email: 'demo@risklens.local', role: 'analyst' }])
      if (!selectedCase && filtered.length > 0 && window.innerWidth >= 1280) {
        setSelectedCase(filtered[0])
        syncForm(filtered[0])
      }
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const params = new URLSearchParams({ page: '1', page_size: '50' })
      if (statusFilter !== 'all') params.set('status', statusFilter)
      const [caseRes, assigneeRes] = await Promise.all([
        apiFetch<Paginated<FraudCase>>(`/cases?${params.toString()}`),
        apiFetch<CaseAssignee[]>('/cases/assignees'),
      ])
      setCases(caseRes)
      setAssignees(assigneeRes)

      const requestedId = Number(searchParams.get('caseId'))
      if (requestedId) {
        const hit = caseRes.items.find((c) => c.id === requestedId)
        if (hit) {
          setSelectedCase(hit)
          syncForm(hit)
          return
        }
        const single = await apiFetch<FraudCase>(`/cases/${requestedId}`)
        setSelectedCase(single)
        syncForm(single)
      } else if (!selectedCase && caseRes.items.length > 0 && window.innerWidth >= 1280) {
        setSelectedCase(caseRes.items[0])
        syncForm(caseRes.items[0])
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load investigation cases')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, searchParams, isGuest, demoBundle.cases])

  useEffect(() => {
    void load()
  }, [load])

  const selectCase = (c: FraudCase) => {
    setSelectedCase(c)
    syncForm(c)
    setSearchParams({ caseId: String(c.id) })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const clearSelection = () => {
    setSelectedCase(null)
    setSearchParams({})
  }

  const handleSave = async () => {
    if (!selectedCase) return
    if (!requireAuth('Sign in to update investigation case status and resolution.', () => void handleSave())) {
      return
    }
    setSaving(true)
    setError(null)
    setFeedback(null)
    try {
      const updated = await apiFetch<FraudCase>(`/cases/${selectedCase.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: editStatus,
          priority: editPriority,
          assigned_to_id: editAssignee ? Number(editAssignee) : null,
          resolution_summary: editSummary,
        }),
      })
      setSelectedCase(updated)
      syncForm(updated)
      setCases((prev) =>
        prev ? { ...prev, items: prev.items.map((item) => (item.id === updated.id ? updated : item)) } : prev,
      )
      setFeedback(`Saved changes for ${updated.case_ref}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save case updates')
    } finally {
      setSaving(false)
    }
  }

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedCase || !noteBody.trim()) return
    if (!requireAuth('Sign in to add investigation notes to a case.', () => {})) {
      return
    }
    setAddingNote(true)
    setError(null)
    setFeedback(null)
    try {
      await apiFetch(`/cases/${selectedCase.id}/notes`, {
        method: 'POST',
        body: JSON.stringify({ body: noteBody.trim() }),
      })
      setNoteBody('')
      const refreshed = await apiFetch<FraudCase>(`/cases/${selectedCase.id}`)
      setSelectedCase(refreshed)
      setFeedback(`Added investigation note to ${refreshed.case_ref}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add note')
    } finally {
      setAddingNote(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cases"
        subtitle="Assign investigators, update status, and record notes"
        actions={
          <Select id="cases-status-filter" aria-label="Filter cases by status" className="h-9 sm:h-8 w-full sm:w-44 text-xs" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All statuses</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="escalated">Escalated</option>
            <option value="confirmed_fraud">Confirmed fraud</option>
            <option value="false_alarm">False alarm</option>
          </Select>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {feedback && <NoticeBanner variant="success" title="Updated" description={feedback} />}

      {loading ? (
        <Skeleton className="h-96 w-full" />
      ) : !cases || cases.items.length === 0 ? (
        <EmptyState
          title="No investigation cases"
          description="Flagged transactions automatically open a case for review."
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          <div className={`${selectedCase ? 'hidden xl:block' : 'block'} xl:col-span-4 space-y-2 xl:max-h-[760px] xl:overflow-y-auto xl:pr-1`}>
            {cases.items.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => selectCase(c)}
                className={`rl-shadow-card rl-shadow-card-hover w-full text-left rounded-xl border p-4 transition-[background-color,border-color,box-shadow,transform] duration-150 ease-ui active:scale-[0.99] cursor-pointer ${
                  selectedCase?.id === c.id
                    ? 'border-foreground/30 bg-secondary'
                    : 'border-border bg-card hover:bg-secondary/50 hover:border-foreground/20'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-medium">{c.case_ref}</span>
                  <RiskBadge level={c.transaction.risk_level} score={c.transaction.combined_score} />
                </div>
                <div className="text-xs text-foreground mt-1.5 font-mono">
                  {c.transaction.txn_ref} · {formatCurrency(c.transaction.amount)}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <CaseStatusBadge status={c.status} />
                  <span className="text-xs text-muted-foreground capitalize">{c.priority}</span>
                  {c.assigned_to_name && (
                    <span className="text-xs text-muted-foreground">{c.assigned_to_name}</span>
                  )}
                </div>
              </button>
            ))}
          </div>

          <div className={`${selectedCase ? 'block' : 'hidden xl:block'} xl:col-span-8 space-y-4`}>
            {selectedCase && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="xl:hidden"
                onClick={clearSelection}
              >
                <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.5} /> Back to cases
              </Button>
            )}
            {!selectedCase ? (
              <Card className="p-10 text-center space-y-2">
                <Briefcase className="h-5 w-5 mx-auto text-muted-foreground" strokeWidth={1.5} />
                <div className="text-sm font-medium text-foreground">Select a case</div>
                <p className="text-xs text-muted-foreground">
                  Update disposition status, assign an investigator, and log investigation notes.
                </p>
              </Card>
            ) : (
              <div key={selectedCase.id} className="rl-fade-in space-y-4">
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <CardTitle className="font-mono text-base">{selectedCase.case_ref}</CardTitle>
                        <CaseStatusBadge status={selectedCase.status} />
                        <SourceBadge
                          source={selectedCase.transaction.source}
                          isSimulated={selectedCase.transaction.is_simulated}
                        />
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs text-muted-foreground font-mono">
                          Updated {formatDateTime(selectedCase.updated_at)}
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            const payload = {
                              exported_at: new Date().toISOString(),
                              case: selectedCase,
                            }
                            const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
                            const url = URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = `risklens_${selectedCase.case_ref}.json`
                            document.body.appendChild(a)
                            a.click()
                            a.remove()
                            window.setTimeout(() => URL.revokeObjectURL(url), 1000)
                          }}
                        >
                          <Download className="h-3.5 w-3.5" strokeWidth={1.5} /> Dossier JSON
                        </Button>
                      </div>
                    </div>
                    <CardDescription>
                      {selectedCase.transaction.txn_ref} · {formatCurrency(selectedCase.transaction.amount)} · {selectedCase.transaction.tx_type}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <ScoreGauge
                      score={selectedCase.transaction.combined_score}
                      level={selectedCase.transaction.risk_level}
                      mlScore={selectedCase.transaction.ml_score}
                      ruleScore={selectedCase.transaction.rule_score}
                    />

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                      <div className="space-y-1.5">
                        <Label htmlFor="case-status">Status</Label>
                        <Select id="case-status" value={editStatus} onChange={(e) => setEditStatus(e.target.value as CaseStatus)}>
                          <option value="open">Open</option>
                          <option value="investigating">Investigating</option>
                          <option value="escalated">Escalated</option>
                          <option value="confirmed_fraud">Confirmed fraud</option>
                          <option value="false_alarm">False alarm</option>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="case-priority">Priority</Label>
                        <Select id="case-priority" value={editPriority} onChange={(e) => setEditPriority(e.target.value as CasePriority)}>
                          <option value="low">Low</option>
                          <option value="medium">Medium</option>
                          <option value="high">High</option>
                          <option value="critical">Critical</option>
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label htmlFor="case-assignee">Assignee</Label>
                        <Select id="case-assignee" value={editAssignee} onChange={(e) => setEditAssignee(e.target.value)}>
                          <option value="">Unassigned</option>
                          {assignees.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.full_name} ({humanizeLabel(u.role)})
                            </option>
                          ))}
                        </Select>
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="case-resolution">Resolution summary</Label>
                      <Textarea
                        id="case-resolution"
                        placeholder="Summarize evidence and final decision"
                        value={editSummary}
                        onChange={(e) => setEditSummary(e.target.value)}
                      />
                    </div>

                    <Button size="sm" onClick={handleSave} disabled={saving}>
                      <Save className="h-3.5 w-3.5" strokeWidth={1.5} /> {saving ? 'Saving' : 'Save decision'}
                    </Button>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>SHAP feature attribution</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ShapBarChart items={selectedCase.transaction.shap_explanation} height={210} />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Notes ({selectedCase.notes.length})</CardTitle>
                    <CardDescription>Persisted investigation timeline</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {selectedCase.notes.length === 0 ? (
                      <p className="text-xs text-muted-foreground rounded-lg border border-dashed border-border p-3">
                        No notes recorded yet
                      </p>
                    ) : (
                      <ul className="space-y-2">
                        {selectedCase.notes.map((n) => (
                          <li key={n.id} className="rounded-lg border border-border bg-background p-3 text-xs">
                            <div className="flex items-center justify-between text-muted-foreground">
                              <span className="font-medium text-foreground">
                                {n.author_name} · {n.author_role}
                              </span>
                              <span className="font-mono">{formatDateTime(n.created_at)}</span>
                            </div>
                            <p className="mt-1.5 text-foreground whitespace-pre-wrap">{n.body}</p>
                          </li>
                        ))}
                      </ul>
                    )}

                    <form onSubmit={handleAddNote} className="space-y-2 pt-3 border-t border-border">
                      <Textarea
                        id="case-note-input"
                        placeholder="Add an investigation note"
                        value={noteBody}
                        onChange={(e) => setNoteBody(e.target.value)}
                      />
                      <Button type="submit" size="sm" variant="outline" disabled={addingNote || !noteBody.trim()}>
                        <MessageSquarePlus className="h-3.5 w-3.5" strokeWidth={1.5} />
                        {addingNote ? 'Posting' : 'Add note'}
                      </Button>
                    </form>
                  </CardContent>
                </Card>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
