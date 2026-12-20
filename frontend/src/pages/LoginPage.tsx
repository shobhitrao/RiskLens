import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Eye, EyeOff, Moon, Sun } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { BrandLogo } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, Label } from '@/components/ui/form-controls'
import { ErrorBanner } from '@/components/shared/StatusUI'

export function LoginPage() {
  const { login } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await login(email.trim(), password)
      navigate('/')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed')
    } finally {
      setLoading(false)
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
          <div className="space-y-1">
            <h1 className="text-base font-medium text-foreground">Sign in</h1>
            <p className="text-xs text-muted-foreground">
              Use your workspace credentials
            </p>
          </div>

          {error && <ErrorBanner message={error} />}

          <form onSubmit={handleSubmit} className="space-y-4">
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

            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? 'Signing in' : 'Sign in'}
            </Button>
          </form>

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
