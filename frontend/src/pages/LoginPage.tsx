import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Eye, EyeOff, Moon, Play, Sun } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { BrandLogo } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/form-controls'
import { ErrorBanner } from '@/components/shared/StatusUI'

export function LoginPage() {
  const { login, register, demoLogin } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [demoLoading, setDemoLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      if (mode === 'login') {
        await login(email.trim(), password)
      } else {
        await register(fullName.trim(), email.trim(), password)
      }
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed')
    } finally {
      setLoading(false)
    }
  }

  const handleTryDemo = async () => {
    setError(null)
    setDemoLoading(true)
    try {
      await demoLogin()
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start demo session')
    } finally {
      setDemoLoading(false)
    }
  }

  const fillDemo = (role: 'admin' | 'analyst') => {
    if (!import.meta.env.DEV) return
    if (role === 'admin') {
      setEmail('admin@risklens.io')
      setPassword('ChangeMeAdmin!123')
    } else {
      setEmail('analyst@risklens.io')
      setPassword('ChangeMeAnalyst!123')
    }
    setError(null)
  }

  return (
    <div className="relative min-h-screen flex items-center justify-center bg-background px-4 sm:px-6 py-12">
      <div className="absolute top-4 right-4 sm:top-6 sm:right-6">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" strokeWidth={1.5} /> : <Moon className="h-4 w-4" strokeWidth={1.5} />}
        </Button>
      </div>

      <div className="rl-page-enter w-full max-w-sm space-y-6">
        <div className="flex flex-col items-start gap-2.5">
          <BrandLogo className="h-12 w-auto" />
          <p className="text-[13px] text-muted-foreground">
            Fraud monitoring desk for transaction review and case management
          </p>
        </div>

        <Card className="p-5 sm:p-6 space-y-5">
          <div className="grid grid-cols-2 gap-1 rounded-lg border border-border bg-secondary/60 p-1">
            <button
              type="button"
              onClick={() => {
                setMode('login')
                setError(null)
              }}
              className={`rounded-md py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                mode === 'login' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register')
                setError(null)
              }}
              className={`rounded-md py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                mode === 'register' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Create account
            </button>
          </div>

          {error && <ErrorBanner message={error} />}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div className="space-y-1.5">
                <Label htmlFor="login-fullname">Full name</Label>
                <Input
                  id="login-fullname"
                  type="text"
                  autoComplete="name"
                  required
                  minLength={2}
                  placeholder="Jane Doe"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="login-email">Email</Label>
              <Input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                placeholder="name@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="login-password">Password</Label>
              <div className="relative">
                <Input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  className="pr-10"
                  placeholder="Enter password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" strokeWidth={1.5} />
                  ) : (
                    <Eye className="h-4 w-4" strokeWidth={1.5} />
                  )}
                </button>
              </div>
            </div>

            <Button type="submit" className="w-full" disabled={loading || demoLoading}>
              {loading
                ? mode === 'login'
                  ? 'Signing in'
                  : 'Creating account'
                : mode === 'login'
                  ? 'Sign in'
                  : 'Create account'}
            </Button>
          </form>

          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <span className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-[11px] uppercase">
              <span className="bg-card px-2 text-muted-foreground">or explore instantly</span>
            </div>
          </div>

          <div className="space-y-1.5">
            <Button
              type="button"
              variant="outline"
              className="w-full border-accent/40 bg-accent/10 text-foreground hover:bg-accent/20"
              disabled={loading || demoLoading}
              onClick={handleTryDemo}
            >
              <Play className="h-3.5 w-3.5 text-accent" strokeWidth={1.75} />
              {demoLoading ? 'Starting live demo…' : 'Try Live Demo'}
            </Button>
            <p className="text-[11px] text-center text-muted-foreground">
              One-click guest sandbox · no email or password required
            </p>
          </div>

          {import.meta.env.DEV && (
            <div className="border-t border-border pt-4 space-y-2.5">
              <div className="text-xs text-muted-foreground">
                Seeded local accounts
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => fillDemo('admin')}>
                  Fill admin
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => fillDemo('analyst')}>
                  Fill analyst
                </Button>
              </div>
              <p className="text-[11px] text-muted-foreground font-mono">
                admin@risklens.io · analyst@risklens.io
              </p>
            </div>
          )}
        </Card>

        <p className="text-xs text-muted-foreground">
          Simulated sandbox only. No live banking rails are connected.
        </p>
      </div>
    </div>
  )
}
