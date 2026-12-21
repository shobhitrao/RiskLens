import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { BrandLogo } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ErrorBanner } from '@/components/shared/StatusUI'

export function DemoPage() {
  const { demoLogin, isAuthenticated, isDemo } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(true)

  const startDemo = useCallback(async () => {
    setStarting(true)
    setError(null)
    try {
      await demoLogin()
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start demo session')
      setStarting(false)
    }
  }, [demoLogin, navigate])

  useEffect(() => {
    if (isAuthenticated && isDemo) {
      navigate('/', { replace: true })
      return
    }
    void startDemo()
  }, [isAuthenticated, isDemo, navigate, startDemo])

  return (
    <div className="min-h-screen flex items-center justify-center bg-background px-4 py-12">
      <div className="w-full max-w-sm space-y-6">
        <div className="flex flex-col items-start gap-2.5">
          <BrandLogo className="h-12 w-auto" />
          <p className="text-[13px] text-muted-foreground">
            Interactive fraud detection sandbox for portfolio & recruiter review
          </p>
        </div>

        <Card className="p-6 space-y-4">
          {error ? (
            <>
              <ErrorBanner message={error} onRetry={startDemo} />
              <div className="flex items-center justify-between gap-2 pt-1">
                <Button type="button" size="sm" onClick={startDemo}>
                  Retry demo
                </Button>
                <Link
                  to="/login"
                  className="text-xs text-muted-foreground hover:text-foreground transition-colors"
                >
                  Go to sign in
                </Link>
              </div>
            </>
          ) : (
            <div className="flex items-center gap-3 py-2">
              <span className="h-2.5 w-2.5 rounded-full bg-accent animate-pulse shrink-0" />
              <div className="space-y-0.5">
                <p className="text-sm font-medium text-foreground">
                  {starting ? 'Starting live demo session…' : 'Redirecting to dashboard…'}
                </p>
                <p className="text-xs text-muted-foreground">
                  Loading synthetic transactions, ML models, and SHAP explainability
                </p>
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
