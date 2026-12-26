import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Download, FileSpreadsheet, Upload } from 'lucide-react'
import { apiFetch, downloadAuthenticatedCsv } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/form-controls'
import { EmptyState, ErrorBanner, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatDateTime } from '@/lib/utils'
import type { BatchJob } from '@/types'

interface BatchValidationReport {
  filename: string
  file_hash: string
  is_duplicate_submission: boolean
  duplicate_job_ref: string | null
  detected_columns: string[]
  missing_required_columns: string[]
  total_rows: number
  valid_rows: number
  error_rows: number
  duplicate_refs: string[]
  pre_payment_eligible_rows: number
  post_payment_eligible_rows: number
  assumed_values_summary: {
    missing_step_defaulted_to_14: number
    missing_oldbalanceOrg_count: number
    missing_newbalanceOrig_count: number
    missing_newbalanceDest_count: number
  }
  field_errors: Array<{ row: number; field: string; error: string }>
  error_report_csv: string
}

export function BatchPage() {
  const { isGuest } = useAuth()
  const { requireAuth } = useRequireAuth()
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [jobs, setJobs] = useState<BatchJob[]>([])
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [validation, setValidation] = useState<BatchValidationReport | null>(null)
  const [validating, setValidating] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  const loadJobs = useCallback(async () => {
    if (isGuest) {
      setJobs([])
      setError(null)
      setLoading(false)
      return
    }
    try {
      setError(null)
      const data = await apiFetch<BatchJob[]>('/batch/jobs')
      setJobs(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load batch jobs')
    } finally {
      setLoading(false)
    }
  }, [isGuest])

  useEffect(() => {
    void loadJobs()
  }, [loadJobs])

  const handleValidate = async (fileToCheck: File) => {
    setValidating(true)
    setError(null)
    setSuccessMsg(null)
    setValidation(null)
    try {
      const form = new FormData()
      form.append('file', fileToCheck)
      const report = await apiFetch<BatchValidationReport>('/batch/validate', {
        method: 'POST',
        body: form,
      })
      setValidation(report)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'CSV validation failed')
    } finally {
      setValidating(false)
    }
  }

  const handleUpload = async () => {
    if (!requireAuth('Sign in to upload CSV files for batch scoring.', () => void handleUpload())) {
      return
    }
    if (!selectedFile) return
    if (!validation) {
      await handleValidate(selectedFile)
      return
    }
    setUploading(true)
    setError(null)
    setSuccessMsg(null)
    try {
      const form = new FormData()
      form.append('file', selectedFile)
      const job = await apiFetch<BatchJob>('/batch/upload', {
        method: 'POST',
        body: form,
      })
      setSuccessMsg(
        `Processed ${job.job_ref}: ${job.total_rows} rows scored, ${job.flagged_count} flagged (avg score ${job.avg_score.toFixed(1)}).`,
      )
      setSelectedFile(null)
      setValidation(null)
      if (inputRef.current) inputRef.current.value = ''
      await loadJobs()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Batch upload failed')
    } finally {
      setUploading(false)
    }
  }

  const downloadErrorReport = () => {
    if (!validation?.error_report_csv) return
    const blob = new Blob([validation.error_report_csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${validation.filename.replace(/\.csv$/i, '')}_errors.csv`
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const handleDownloadCsv = async (path: string, filename: string) => {
    if (!requireAuth('Sign in to download batch CSV files.', () => void handleDownloadCsv(path, filename))) {
      return
    }
    setError(null)
    try {
      await downloadAuthenticatedCsv(path, filename)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to download CSV')
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Batch CSV"
        subtitle="Upload PaySim-schema or enriched CSV files for batch scoring"
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleDownloadCsv('/batch/template', 'risklens_batch_template.csv')}
          >
            <Download className="h-4 w-4" strokeWidth={1.5} /> Sample template
          </Button>
        }
      />

      {error && <ErrorBanner message={error} />}
      {successMsg && (
        <div className="space-y-2">
          <NoticeBanner variant="success" title="Batch scoring completed" description={successMsg} />
          <div className="flex justify-end">
            <Link
              to="/transactions"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground hover:text-accent transition-colors"
            >
              View scored transactions <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} />
            </Link>
          </div>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Upload CSV</CardTitle>
          <CardDescription>
            Required: <code className="font-mono text-foreground">type, amount</code>. Optional:{' '}
            <code className="font-mono">step, oldbalanceOrg, newbalanceOrig, oldbalanceDest, newbalanceDest, nameOrig, nameDest, usual_amount, location, usual_location, device_type, txns_last_10m, merchant_familiarity</code>.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragging(false)
              if (!requireAuth('Sign in to upload CSV files for batch scoring.', () => {})) {
                return
              }
              const dropped = e.dataTransfer.files?.[0]
              if (!dropped) return
              if (!dropped.name.toLowerCase().endsWith('.csv') && dropped.type !== 'text/csv') {
                setError('Please drop a valid .csv file.')
                return
              }
              setSelectedFile(dropped)
              setError(null)
              setSuccessMsg(null)
            }}
            className={`flex flex-col sm:flex-row sm:items-center gap-4 rounded-lg border border-dashed p-4 sm:p-5 transition-colors ${
              dragging ? 'border-accent bg-accent/5' : 'border-border bg-background'
            }`}
          >
            <div className="flex items-center gap-3 flex-1 min-w-0">
              <FileSpreadsheet className="h-5 w-5 text-muted-foreground shrink-0" strokeWidth={1.5} />
              <div className="flex-1 min-w-0">
                <input
                  ref={inputRef}
                  id="batch-csv-file"
                  aria-label="Choose CSV file"
                  type="file"
                  accept=".csv,text/csv"
                  onClick={(e) => {
                    if (isGuest) {
                      e.preventDefault()
                      requireAuth('Sign in to upload CSV files for batch scoring.', () => {
                        inputRef.current?.click()
                      })
                    }
                  }}
                  onChange={(e) => {
                    const f = e.target.files?.[0] || null
                    setSelectedFile(f)
                    setValidation(null)
                    setError(null)
                    setSuccessMsg(null)
                    if (f && !isGuest) void handleValidate(f)
                  }}
                  className="block w-full text-xs text-muted-foreground file:mr-3 file:rounded-md file:border file:border-border file:bg-card file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-foreground hover:file:bg-secondary cursor-pointer"
                />
                {selectedFile ? (
                  <p className="text-xs text-foreground mt-1.5 font-mono truncate">
                    Ready: {selectedFile.name} ({Math.max(1, Math.round(selectedFile.size / 1024)).toLocaleString()} KB)
                  </p>
                ) : (
                  <p className="text-xs text-muted-foreground mt-1.5">
                    Drag & drop a CSV here or browse. Max 5,000 rows or 10 MB per batch. Saved with source <code className="font-mono">batch_csv</code>.
                  </p>
                )}
              </div>
            </div>
            <Button
              className="w-full sm:w-auto"
              disabled={
                !selectedFile ||
                uploading ||
                validating ||
                (validation !== null && (validation.error_rows > 0 || validation.missing_required_columns.length > 0))
              }
              onClick={handleUpload}
            >
              <Upload className="h-4 w-4" strokeWidth={1.5} />
              {validating ? 'Validating…' : uploading ? 'Scoring…' : validation ? 'Confirm & score' : 'Validate & preview'}
            </Button>
          </div>

          {validation && (
            <div className="mt-4 rounded-lg border border-border bg-background p-4 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-medium text-foreground">
                  Pre-scoring validation preview — <span className="font-mono">{validation.filename}</span>
                </div>
                {validation.error_report_csv && (
                  <Button type="button" size="sm" variant="outline" onClick={downloadErrorReport}>
                    <Download className="h-3.5 w-3.5" /> Error report CSV
                  </Button>
                )}
              </div>

              {validation.is_duplicate_submission && (
                <NoticeBanner
                  variant="info"
                  title="Duplicate CSV detected"
                  description={`Identical file content was previously scored in ${validation.duplicate_job_ref}. Confirm below only if you intend to re-score.`}
                />
              )}

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 font-mono">
                <div className="rounded border border-border p-2">
                  <div className="text-[11px] text-muted-foreground">Total rows</div>
                  <div className="text-sm font-medium text-foreground">{validation.total_rows}</div>
                </div>
                <div className="rounded border border-border p-2">
                  <div className="text-[11px] text-muted-foreground">Valid</div>
                  <div className="text-sm font-medium text-emerald-600 dark:text-emerald-400">{validation.valid_rows}</div>
                </div>
                <div className="rounded border border-border p-2">
                  <div className="text-[11px] text-muted-foreground">Errors</div>
                  <div className="text-sm font-medium text-red-600 dark:text-red-400">{validation.error_rows}</div>
                </div>
                <div className="rounded border border-border p-2">
                  <div className="text-[11px] text-muted-foreground">Pre-payment</div>
                  <div className="text-sm font-medium text-foreground">{validation.pre_payment_eligible_rows}</div>
                </div>
                <div className="rounded border border-border p-2">
                  <div className="text-[11px] text-muted-foreground">Post-payment</div>
                  <div className="text-sm font-medium text-foreground">{validation.post_payment_eligible_rows}</div>
                </div>
              </div>

              <div className="text-muted-foreground">
                Detected columns: <span className="font-mono text-foreground">{validation.detected_columns.join(', ')}</span>
              </div>

              {validation.field_errors.length > 0 && (
                <div className="max-h-36 overflow-y-auto rounded border border-red-500/30 bg-red-500/5 p-2 space-y-1 font-mono text-[11px] text-red-600 dark:text-red-400">
                  {validation.field_errors.slice(0, 12).map((fe, idx) => (
                    <div key={idx}>
                      Row {fe.row} ({fe.field}): {fe.error}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Job history ({jobs.length})</CardTitle>
          <CardDescription>Download scored outputs with ML probability, rule score, and top SHAP factor</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <Skeleton className="h-40 w-full" />
          ) : jobs.length === 0 ? (
            <EmptyState
              title="No batch jobs yet"
              description="Download the sample template or upload data/sample_batch.csv to test batch scoring."
            />
          ) : (
            <>
              {/* Mobile job cards (<768px) */}
              <div className="md:hidden divide-y divide-border">
                {jobs.map((job) => (
                  <div key={job.id} className="py-3.5 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-medium whitespace-nowrap">{job.job_ref}</span>
                      <Badge variant={job.status === 'completed' ? 'low' : 'high'}>{job.status}</Badge>
                    </div>
                    <div className="text-muted-foreground truncate">{job.filename}</div>
                    <div className="flex items-center justify-between gap-2 text-muted-foreground font-mono">
                      <span>{job.total_rows} rows · {job.flagged_count} flagged · avg {job.avg_score.toFixed(1)}</span>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => void handleDownloadCsv(`/batch/jobs/${job.id}/export`, `${job.job_ref}_scored.csv`)}
                      >
                        <Download className="h-3.5 w-3.5" strokeWidth={1.5} /> CSV
                      </Button>
                    </div>
                  </div>
                ))}
              </div>

              {/* Desktop job table (>=768px) */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="border-b border-border text-left text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-3 font-medium">Job ref</th>
                      <th className="py-2 pr-3 font-medium">File</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 pr-3 font-medium text-right">Rows</th>
                      <th className="py-2 pr-3 font-medium text-right">Low / med / high</th>
                      <th className="py-2 pr-3 font-medium text-right">Flagged</th>
                      <th className="py-2 pr-3 font-medium text-right">Avg score</th>
                      <th className="py-2 pr-3 font-medium">Created</th>
                      <th className="py-2 text-right font-medium">Export</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {jobs.map((job) => (
                      <tr key={job.id}>
                        <td className="py-2.5 pr-3 font-mono font-medium whitespace-nowrap">{job.job_ref}</td>
                        <td className="py-2.5 pr-3 max-w-[180px] truncate">{job.filename}</td>
                        <td className="py-2.5 pr-3"><Badge variant={job.status === 'completed' ? 'low' : 'high'}>{job.status}</Badge></td>
                        <td className="py-2.5 pr-3 font-mono tabular-nums text-right">{job.total_rows}</td>
                        <td className="py-2.5 pr-3 font-mono tabular-nums text-right">
                          <span className="text-emerald-700 dark:text-emerald-400">{job.low_risk_count}</span> /{' '}
                          <span className="text-amber-700 dark:text-amber-400">{job.medium_risk_count}</span> /{' '}
                          <span className="text-red-600 dark:text-red-400">{job.high_risk_count}</span>
                        </td>
                        <td className="py-2.5 pr-3 font-mono tabular-nums font-medium text-right">{job.flagged_count}</td>
                        <td className="py-2.5 pr-3 font-mono tabular-nums text-right">{job.avg_score.toFixed(1)}</td>
                        <td className="py-2.5 pr-3 text-muted-foreground whitespace-nowrap font-mono">{formatDateTime(job.created_at)}</td>
                        <td className="py-2.5 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleDownloadCsv(`/batch/jobs/${job.id}/export`, `${job.job_ref}_scored.csv`)}
                          >
                            <Download className="h-3.5 w-3.5" strokeWidth={1.5} /> CSV
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
