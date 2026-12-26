import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Briefcase,
  FileBarChart2,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Play,
  Radio,
  ScanSearch,
  ScrollText,
  Search,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sun,
  Upload,
  Users,
  X,
  type LucideIcon,
} from 'lucide-react'
import { apiFetch } from '@/lib/api'
import type { Paginated, Transaction } from '@/types'
import { useAuth } from '@/context/AuthContext'
import { useDemoData } from '@/context/DemoDataContext'
import { useRequireAuth } from '@/context/GuestAuthContext'
import { useTheme } from '@/context/ThemeContext'
import { useLiveStream } from '@/context/LiveStreamContext'
import { Button } from '@/components/ui/button'
import { RecruiterTour } from '@/components/tour/RecruiterTour'
import { cn } from '@/lib/utils'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  adminOnly?: boolean
}

const CORE_NAV: NavItem[] = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/live', label: 'Live monitor', icon: Radio },
  { to: '/analyze', label: 'Manual analysis', icon: ScanSearch },
  { to: '/alerts', label: 'Fraud alerts', icon: ShieldAlert },
  { to: '/cases', label: 'Cases', icon: Briefcase },
  { to: '/transactions', label: 'Transactions', icon: History },
]

const ANALYSIS_NAV: NavItem[] = [
  { to: '/explainability', label: 'Explainability', icon: SlidersHorizontal },
  { to: '/models', label: 'Model performance', icon: BarChart3 },
  { to: '/batch', label: 'Batch CSV', icon: Upload },
  { to: '/reports', label: 'Reports & export', icon: FileBarChart2 },
]

const ADMIN_NAV: NavItem[] = [
  { to: '/users', label: 'Users', icon: Users, adminOnly: true },
  { to: '/audit-logs', label: 'Audit logs', icon: ScrollText, adminOnly: true },
  { to: '/settings', label: 'Settings & rules', icon: Settings },
]

export function BrandLogo({ className }: { className?: string }) {
  const { theme } = useTheme()
  return (
    <img
      src={
        theme === 'dark'
          ? '/brand/risklens-logo-dark.png?v=3'
          : '/brand/risklens-logo-light.png?v=3'
      }
      alt="RiskLens"
      width={192}
      height={42}
      decoding="async"
      className={cn('h-10 w-auto max-w-full object-contain select-none', className)}
      draggable={false}
    />
  )
}

export function AppShell() {
  const { user, isAdmin, isDemo, isGuest, logout } = useAuth()
  const { bundle: demoBundle } = useDemoData()
  const { openAuthModal } = useRequireAuth()
  const { theme, toggleTheme } = useTheme()
  const { connectionStatus, streamStatus, unreadAlertsCount, clearUnreadAlerts } = useLiveStream()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [paletteQuery, setPaletteQuery] = useState('')
  const [paletteTxns, setPaletteTxns] = useState<Transaction[]>([])
  const [paletteIdx, setPaletteIdx] = useState(0)
  const [tourOpen, setTourOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  const filteredNavItems = [...CORE_NAV, ...ANALYSIS_NAV, ...ADMIN_NAV].filter(
    (item) => (!item.adminOnly || isAdmin) && item.label.toLowerCase().includes(paletteQuery.trim().toLowerCase()),
  )
  const totalPaletteResults = filteredNavItems.length + paletteTxns.length

  useEffect(() => {
    setPaletteIdx(0)
  }, [paletteQuery, paletteOpen])

  const executePaletteIndex = (idx: number) => {
    if (idx < filteredNavItems.length) {
      const item = filteredNavItems[idx]
      if (!item) return
      setPaletteOpen(false)
      navigate(item.to)
      return
    }
    const txn = paletteTxns[idx - filteredNavItems.length]
    if (!txn) return
    setPaletteOpen(false)
    navigate(`/transactions?search=${encodeURIComponent(txn.txn_ref)}`)
  }

  useEffect(() => {
    const onShortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((v) => !v)
      } else if (e.key === 'Escape') {
        setPaletteOpen(false)
        setSidebarOpen(false)
      }
    }
    window.addEventListener('keydown', onShortcut)
    return () => window.removeEventListener('keydown', onShortcut)
  }, [])

  useEffect(() => {
    if (!paletteOpen || !paletteQuery.trim()) {
      setPaletteTxns([])
      return
    }
    const timer = window.setTimeout(() => {
      if (isGuest) {
        const q = paletteQuery.trim().toLowerCase()
        const filtered = demoBundle.transactions.filter(
          (t) =>
            t.txn_ref.toLowerCase().includes(q) ||
            (t.merchant_name || '').toLowerCase().includes(q) ||
            (t.location || '').toLowerCase().includes(q),
        )
        setPaletteTxns(filtered.slice(0, 5))
        return
      }
      const params = new URLSearchParams({ search: paletteQuery.trim(), page_size: '5' })
      void apiFetch<Paginated<Transaction>>(`/transactions?${params.toString()}`)
        .then((res) => setPaletteTxns(res.items))
        .catch(() => setPaletteTxns([]))
    }, 150)
    return () => window.clearTimeout(timer)
  }, [paletteOpen, paletteQuery, isGuest, demoBundle.transactions])

  const handleLogout = async () => {
    await logout()
    navigate('/')
  }

  const statusText = isGuest
    ? 'Preview dataset'
    : connectionStatus === 'connected'
      ? streamStatus.state === 'running'
        ? 'Connected · live'
        : streamStatus.state === 'paused'
          ? 'Connected · paused'
          : 'Connected'
      : connectionStatus === 'reconnecting'
        ? 'Reconnecting'
        : connectionStatus === 'connecting'
          ? 'Connecting'
          : 'Offline'

  const statusDotClass = isGuest
    ? 'bg-accent'
    : connectionStatus === 'connected'
      ? 'bg-emerald-500'
      : connectionStatus === 'disconnected'
        ? 'bg-red-500'
        : 'bg-amber-500'

  const renderGroup = (title: string, items: NavItem[], first = false) => {
    const visible = items.filter((item) => !item.adminOnly || isAdmin)
    if (visible.length === 0) return null
    return (
      <div className={cn(first ? '' : 'mt-6')}>
        <div className="px-3 mb-2 text-xs font-normal text-muted-foreground">
          {title}
        </div>
        <div className="space-y-1">
          {visible.map((item) => {
            const Icon = item.icon
            const badgeCount = item.to === '/alerts' ? unreadAlertsCount : 0
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={() => {
                  setSidebarOpen(false)
                  if (item.to === '/alerts') clearUnreadAlerts()
                }}
                className={({ isActive }) =>
                  cn(
                    'group relative flex h-10 lg:h-9 items-center justify-between gap-2 rounded-lg px-3 text-[13px] font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui active:scale-[0.98]',
                    isActive
                      ? 'rl-shadow-control bg-secondary text-foreground'
                      : 'text-muted-foreground hover:bg-secondary/60 hover:text-foreground hover:translate-x-[2px]',
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span
                        aria-hidden="true"
                        className="absolute left-0 top-1/2 -translate-y-1/2 h-4 w-0.5 rounded-r-full bg-[hsl(var(--accent))]"
                      />
                    )}
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon className="h-4 w-4 shrink-0 transition-transform duration-150 ease-ui group-hover:translate-x-[1px]" strokeWidth={1.5} />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {badgeCount > 0 && (
                      <span className="text-[11px] font-mono tabular-nums text-red-600 dark:text-red-400">
                        {badgeCount > 99 ? '99+' : badgeCount}
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            )
          })}
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[80] focus:rounded-lg focus:border focus:border-border focus:bg-card focus:px-3.5 focus:py-2 focus:text-xs focus:font-medium focus:text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
      >
        Skip to main content
      </a>
      {sidebarOpen && (
        <div
          className="rl-backdrop-in fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={cn(
          'rl-shadow-sidebar fixed inset-y-0 left-0 z-40 flex w-60 shrink-0 flex-col border-r border-border bg-[hsl(var(--sidebar))] transition-transform duration-200 ease-ui lg:sticky lg:top-0 lg:h-screen lg:h-dvh lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 lg:h-[72px] shrink-0 items-center justify-between lg:justify-center border-b border-border px-4 lg:px-6">
          <NavLink
            to="/"
            onClick={() => setSidebarOpen(false)}
            className="flex items-center lg:justify-center min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md"
          >
            <BrandLogo className="w-[146px] lg:w-[192px] h-auto" />
          </NavLink>
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden shrink-0"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </Button>
        </div>

        <nav aria-label="Primary navigation" className="flex-1 min-h-0 overflow-y-auto px-3 py-4">
          {renderGroup('Monitoring', CORE_NAV, true)}
          {renderGroup('Analysis', ANALYSIS_NAV)}
          {renderGroup('Governance', ADMIN_NAV)}
        </nav>

        <div className="shrink-0 border-t border-border p-4 space-y-3">
          {isGuest ? (
            <>
              <div className="space-y-0.5">
                <div className="text-[13px] font-medium text-foreground">Guest Visitor</div>
                <div className="text-xs text-muted-foreground">Exploring in Preview Mode</div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Button variant="outline" size="sm" onClick={() => openAuthModal({ mode: 'login' })}>
                  Sign In
                </Button>
                <Button size="sm" onClick={() => openAuthModal({ mode: 'register' })}>
                  Sign Up
                </Button>
              </div>
            </>
          ) : (
            <>
              <div className="flex items-center justify-between gap-2 min-w-0">
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium text-foreground">{user?.full_name}</div>
                  <div className="truncate text-xs text-muted-foreground">{user?.email}</div>
                </div>
                <span className="text-[11px] font-mono text-muted-foreground capitalize shrink-0">
                  {user?.role}
                </span>
              </div>
              <Button variant="outline" size="sm" className="w-full justify-start" onClick={handleLogout}>
                <LogOut className="h-4 w-4 text-muted-foreground" strokeWidth={1.5} />
                {isDemo ? 'Exit Demo' : 'Sign out'}
              </Button>
            </>
          )}
        </div>
      </aside>

      <div className="flex flex-1 min-w-0 flex-col">
        <header className="rl-shadow-header sticky top-0 z-20 flex h-14 lg:h-[72px] items-center justify-between gap-3 border-b border-border bg-background px-3 sm:px-4 md:px-6">
          <div className="flex items-center gap-2.5 sm:gap-4 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden -ml-1 shrink-0"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" strokeWidth={1.5} />
            </Button>
            {isGuest && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/35 bg-accent/10 px-2.5 py-0.5 text-[11px] font-medium text-accent shrink-0">
                <span className="h-1.5 w-1.5 rounded-full bg-accent" />
                Preview Mode
              </span>
            )}
            {isDemo && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/35 bg-amber-500/12 px-2.5 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300 shrink-0">
                <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
                Demo Mode
              </span>
            )}
            <span className="text-xs text-muted-foreground hidden sm:inline whitespace-nowrap">
              Sandbox · simulated data
            </span>
            <span className="inline-flex items-center gap-2 text-xs text-muted-foreground font-mono truncate">
              <span className="relative flex h-2 w-2 items-center justify-center shrink-0">
                {streamStatus.state === 'running' && connectionStatus === 'connected' && (
                  <span className="rl-live-ring absolute inline-flex h-2 w-2 rounded-full bg-emerald-500" />
                )}
                <span className={cn('relative inline-flex h-1.5 w-1.5 rounded-full', statusDotClass)} />
              </span>
              <span className="truncate">{statusText}</span>
            </span>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setTourOpen(true)}
              className="hidden md:inline-flex gap-1.5 border-accent/40 text-accent hover:bg-accent/10 text-xs"
            >
              <Play className="h-3.5 w-3.5" strokeWidth={1.75} />
              Start 60-second demo
            </Button>
            {isGuest && (
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => openAuthModal({ mode: 'login' })}
                  className="text-xs"
                >
                  Sign In
                </Button>
                <Button
                  type="button"
                  size="sm"
                  onClick={() => openAuthModal({ mode: 'register' })}
                  className="hidden sm:inline-flex text-xs"
                >
                  Sign Up
                </Button>
              </div>
            )}
            {isDemo && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleLogout}
                className="hidden sm:inline-flex text-xs"
              >
                Exit Demo
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setPaletteQuery('')
                setPaletteOpen(true)
              }}
              aria-label="Open quick jump search"
              className="gap-2 text-muted-foreground"
            >
              <Search className="h-3.5 w-3.5" strokeWidth={1.5} />
              <span className="hidden sm:inline text-xs">Quick jump</span>
              <kbd className="hidden md:inline-flex items-center rounded border border-border bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                Ctrl+K
              </kbd>
            </Button>

            <Button
              variant="ghost"
              size="icon"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 transition-transform duration-200 ease-ui group-hover:rotate-12" strokeWidth={1.5} />
              ) : (
                <Moon className="h-4 w-4 transition-transform duration-200 ease-ui group-hover:-rotate-12" strokeWidth={1.5} />
              )}
            </Button>
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 sm:p-6 max-w-[1520px] w-full mx-auto">
          <div key={location.pathname} className="rl-page-enter space-y-5 sm:space-y-6">
            <Outlet />
          </div>
        </main>

        <footer className="border-t border-border px-4 sm:px-6 py-3 text-xs text-muted-foreground flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1.5 no-print">
          <span>
            Simulated environment — stream and manual entries are tagged <code className="font-mono text-foreground">is_simulated</code>. No live banking rails connected.
          </span>
          <span className="font-mono shrink-0">v1.0</span>
        </footer>
      </div>

      {paletteOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-16 sm:pt-24 px-4 rl-backdrop-in">
          <div className="absolute inset-0" onClick={() => setPaletteOpen(false)} />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Quick jump navigation"
            className="rl-modal-in rl-shadow-drawer relative z-10 w-full max-w-lg overflow-hidden rounded-xl border border-border bg-card"
          >
            <div className="flex items-center gap-2 border-b border-border px-4 py-3">
              <Search className="h-4 w-4 text-muted-foreground shrink-0" strokeWidth={1.5} />
              <input
                autoFocus
                type="text"
                value={paletteQuery}
                onChange={(e) => setPaletteQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (totalPaletteResults === 0) return
                  if (e.key === 'ArrowDown') {
                    e.preventDefault()
                    setPaletteIdx((i) => (i + 1) % totalPaletteResults)
                  } else if (e.key === 'ArrowUp') {
                    e.preventDefault()
                    setPaletteIdx((i) => (i - 1 + totalPaletteResults) % totalPaletteResults)
                  } else if (e.key === 'Enter') {
                    e.preventDefault()
                    executePaletteIndex(paletteIdx)
                  }
                }}
                placeholder="Jump to module or search TXN ref / location"
                className="flex-1 bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
              />
              <Button type="button" variant="ghost" size="icon" onClick={() => setPaletteOpen(false)} aria-label="Close quick jump">
                <X className="h-4 w-4" strokeWidth={1.5} />
              </Button>
            </div>
            <div className="max-h-80 overflow-y-auto divide-y divide-border p-2 text-xs">
              {totalPaletteResults === 0 ? (
                <div className="px-3 py-6 text-center text-muted-foreground">
                  No matching modules or transactions
                </div>
              ) : (
                <>
                  {filteredNavItems.length > 0 && (
                    <div className="py-1">
                      <div className="px-2 py-1 text-[11px] text-muted-foreground">Modules</div>
                      {filteredNavItems.map((item, idx) => {
                        const Icon = item.icon
                        const active = idx === paletteIdx
                        return (
                          <button
                            key={item.to}
                            type="button"
                            onMouseEnter={() => setPaletteIdx(idx)}
                            onClick={() => executePaletteIndex(idx)}
                            className={cn(
                              'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-foreground cursor-pointer transition-colors',
                              active ? 'bg-secondary font-medium' : 'hover:bg-secondary/70',
                            )}
                          >
                            <Icon className="h-4 w-4 text-muted-foreground shrink-0" strokeWidth={1.5} />
                            <span>{item.label}</span>
                          </button>
                        )
                      })}
                    </div>
                  )}
                  {paletteTxns.length > 0 && (
                    <div className="py-1">
                      <div className="px-2 py-1 text-[11px] text-muted-foreground">Matching transactions</div>
                      {paletteTxns.map((txn, tIdx) => {
                        const flatIdx = filteredNavItems.length + tIdx
                        const active = flatIdx === paletteIdx
                        return (
                          <button
                            key={txn.id}
                            type="button"
                            onMouseEnter={() => setPaletteIdx(flatIdx)}
                            onClick={() => executePaletteIndex(flatIdx)}
                            className={cn(
                              'flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left cursor-pointer transition-colors',
                              active ? 'bg-secondary' : 'hover:bg-secondary/70',
                            )}
                          >
                            <span className="font-mono font-medium text-foreground">{txn.txn_ref} · {txn.tx_type}</span>
                            <span className="font-mono tabular-nums text-muted-foreground">{txn.combined_score.toFixed(0)} · {txn.risk_level}</span>
                          </button>
                        )
                      })}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
      <RecruiterTour open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  )
}
