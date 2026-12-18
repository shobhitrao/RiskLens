import { AlertTriangle } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { cn, humanizeLabel, sourceDisplayLabel } from '@/lib/utils'
import type { CaseStatus, RiskLevel } from '@/types'

export function RiskBadge({ level, score }: { level: RiskLevel | string; score?: number }) {
  const variant = level === 'high' ? 'high' : level === 'medium' ? 'medium' : 'low'
  return (
    <Badge variant={variant} className="font-mono">
      <span
        className={cn(
          'h-1.5 w-1.5 rounded-full shrink-0',
          level === 'high' ? 'bg-red-500' : level === 'medium' ? 'bg-amber-500' : 'bg-emerald-500',
        )}
      />
      <span className="capitalize">{level}</span>
      {score !== undefined && <span className="tabular-nums">{score.toFixed(0)}</span>}
    </Badge>
  )
}

export function SourceBadge({ source, isSimulated }: { source: string; isSimulated: boolean }) {
  return (
    <span
      className={cn(
        'text-[11px] font-mono whitespace-nowrap',
        isSimulated ? 'text-muted-foreground' : 'text-foreground',
      )}
    >
      {sourceDisplayLabel(source)}
    </span>
  )
}

export function CaseStatusBadge({ status }: { status: CaseStatus | string }) {
  const variant =
    status === 'confirmed_fraud'
      ? 'high'
      : status === 'escalated' || status === 'investigating'
        ? 'medium'
        : status === 'false_alarm'
          ? 'low'
          : 'secondary'
  return <Badge variant={variant}>{humanizeLabel(status)}</Badge>
}

export function KpiCard({
  label,
  value,
  hint,
  tone = 'default',
}: {
  label: string
  value: string | number
  hint?: string
  icon?: React.ComponentType<{ className?: string }>
  tone?: 'default' | 'low' | 'medium' | 'high' | 'primary'
}) {
  const toneClass =
    tone === 'high'
      ? 'text-red-600 dark:text-red-400'
      : tone === 'medium'
        ? 'text-amber-700 dark:text-amber-400'
        : tone === 'low'
          ? 'text-emerald-700 dark:text-emerald-400'
          : 'text-foreground'

  return (
    <Card className={cn('rl-shadow-card-hover p-3.5 sm:p-5 flex flex-col justify-between gap-1.5 sm:gap-2 hover:border-foreground/20 hover:-translate-y-[1px]')}>
      <span className="text-[11px] sm:text-xs font-medium text-muted-foreground">{label}</span>
      <div className={cn('text-xl sm:text-[28px] leading-7 sm:leading-8 font-medium font-mono tabular-nums', toneClass)}>
        {value}
      </div>
      {hint && <span className="text-[11px] sm:text-xs text-muted-foreground leading-snug">{hint}</span>}
    </Card>
  )
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="rl-fade-in rl-shadow-card flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-500/30 bg-card px-4 py-3 text-[13px] text-red-700 dark:text-red-400"
    >
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.5} />
        <span>{message}</span>
      </div>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  )
}

export function NoticeBanner({
  title,
  description,
  variant = 'info',
}: {
  title: string
  description: string
  variant?: 'info' | 'warning' | 'success'
}) {
  const dotColor =
    variant === 'warning'
      ? 'bg-amber-500'
      : variant === 'success'
        ? 'bg-emerald-500'
        : 'bg-muted-foreground'

  return (
    <div className="rl-fade-in rl-shadow-card flex items-start gap-3 rounded-lg border border-border bg-card px-4 py-3 text-xs">
      <span className={cn('h-1.5 w-1.5 rounded-full shrink-0 mt-1.5', dotColor)} />
      <div className="space-y-0.5 min-w-0">
        <div className="font-medium text-foreground">{title}</div>
        <div className="text-muted-foreground leading-relaxed">{description}</div>
      </div>
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <div className="rl-fade-in flex flex-col items-center justify-center rounded-xl border border-dashed border-border py-12 px-6 text-center">
      <div className="text-sm font-medium text-foreground">{title}</div>
      <p className="mt-1 max-w-md text-xs text-muted-foreground">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string
  subtitle: string
  actions?: React.ReactNode
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between pb-4 border-b border-border">
      <div className="min-w-0">
        <h1 className="text-xl sm:text-2xl font-medium tracking-tight text-foreground leading-tight">{title}</h1>
        <p className="text-xs sm:text-[13px] text-muted-foreground mt-1">{subtitle}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto no-print">{actions}</div>}
    </div>
  )
}
