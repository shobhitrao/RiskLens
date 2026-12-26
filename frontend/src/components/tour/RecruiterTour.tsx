import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Play, RotateCcw, X } from 'lucide-react'
import { Button } from '@/components/ui/button'

interface TourStep {
  title: string
  route: string
  description: string
  highlight: string
}

const TOUR_STEPS: TourStep[] = [
  {
    title: '1. Overview & Live Risk KPIs',
    route: '/',
    description: 'Start with real-time portfolio risk distribution, hourly flagged trends, and active model metadata.',
    highlight: 'Normal payments (e.g. BigBasket ₹2,500) score low risk (~3/100) while account-drain transfers score ≥70.',
  },
  {
    title: '2. Suspicious Transfer & Ledger Analysis',
    route: '/transactions',
    description: 'Inspect individual transactions across manual, batch CSV, and simulated streams.',
    highlight: 'Click any row to open the Transaction Drawer with Rule hits, Customer Behavior, Geo Travel & Device context.',
  },
  {
    title: '3. SHAP & Rule Explainability',
    route: '/explainability',
    description: 'Every flagged decision separates ML SHAP feature attributions from deterministic rule points.',
    highlight: 'Pre-payment scoring excludes future settlement balances; post-payment analysis evaluates full ledger outcomes.',
  },
  {
    title: '4. Fraud Ring & Entity Network',
    route: '/transactions?search=B204',
    description: 'Explore linked accounts and shared devices with 2-hop graph detection.',
    highlight: 'Deterministic ring: A101, A102, A103 send ₹30,000 to B204, which cashes out ₹28,000 (93.3%) within 8 minutes.',
  },
  {
    title: '5. Analyst Review & AI Assistant',
    route: '/cases',
    description: 'Review fraud cases, inspect evidence-linked AI summaries, and record structured feedback.',
    highlight: 'Analysts can triage alerts, add notes, and submit feedback without mutating live rules automatically.',
  },
  {
    title: '6. Missed Fraud & Model Comparison',
    route: '/models',
    description: 'Compare Logistic Regression, Random Forest, and XGBoost on strict step-grouped chronological splits.',
    highlight: 'Drill into False Negatives / False Positives, PSI drift, calibration Brier score, and shadow evaluations.',
  },
  {
    title: '7. Financial Impact & CSV Validation',
    route: '/batch',
    description: 'Validate CSVs before scoring with pre/post-payment eligibility checks and downloadable error reports.',
    highlight: 'Sign in or create a free analyst account whenever you are ready to run live scoring or save work.',
  },
]

export function RecruiterTour({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  const navigate = useNavigate()
  const [stepIdx, setStepIdx] = useState(0)

  const current = TOUR_STEPS[stepIdx]

  useEffect(() => {
    if (!open) return
    navigate(current.route)
  }, [open, stepIdx, current.route, navigate])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
      if (e.key === 'ArrowRight' && stepIdx < TOUR_STEPS.length - 1) setStepIdx((i) => i + 1)
      if (e.key === 'ArrowLeft' && stepIdx > 0) setStepIdx((i) => i - 1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, stepIdx, onClose])

  if (!open) return null

  return (
    <div
      role="region"
      aria-label="60-second interactive recruiter tour"
      className="fixed bottom-4 right-4 z-40 w-[calc(100vw-2rem)] max-w-md rounded-xl border border-accent/40 bg-card p-4 shadow-2xl space-y-3"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-medium text-accent">
          <Play className="h-3.5 w-3.5" />
          <span>60-Second Guided Tour ({stepIdx + 1}/{TOUR_STEPS.length})</span>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Skip tour"
          className="text-muted-foreground hover:text-foreground cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="space-y-1">
        <h3 className="text-sm font-semibold text-foreground">{current.title}</h3>
        <p className="text-xs text-muted-foreground">{current.description}</p>
        <div className="rounded-md border border-border bg-secondary/50 p-2 text-[11px] text-foreground">
          {current.highlight}
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 pt-1">
        <div className="flex items-center gap-1.5">
          <Button type="button" size="sm" variant="ghost" onClick={() => setStepIdx(0)} title="Restart tour">
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
          <Button type="button" size="sm" variant="outline" onClick={onClose}>
            Skip
          </Button>
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={stepIdx === 0}
            onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Button>
          {stepIdx < TOUR_STEPS.length - 1 ? (
            <Button type="button" size="sm" onClick={() => setStepIdx((i) => i + 1)}>
              Next <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          ) : (
            <Button type="button" size="sm" onClick={onClose}>
              Finish
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
