import React, { useEffect, useState } from 'react'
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
  Radio,
  ScanSearch,
  ScrollText,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sun,
  Upload,
  Users,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { useLiveStream } from '@/context/LiveStreamContext'
import { Button } from '@/components/ui/button'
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

export function BrandMark({ className }: { className?: string }) {
  return (
    <img
      src="/brand/risklens-mark.png?v=3"
      alt="RiskLens"
      className={cn('h-7 w-7 shrink-0 object-contain select-none', className)}
      draggable={false}
    />
  )
}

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
      className={cn('h-10 w-auto max-w-full object-contain select-none', className)}
      draggable={false}
    />
  )
}

export function AppShell() {
  const { user, isAdmin, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const { connectionStatus, streamStatus, unreadAlertsCount, clearUnreadAlerts } = useLiveStream()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    if (!sidebarOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSidebarOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [sidebarOpen])

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  const statusText =
    connectionStatus === 'connected'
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

  const statusDotClass =
    connectionStatus === 'connected'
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
                    'flex h-10 lg:h-9 items-center justify-between gap-2 rounded-lg px-3 text-[13px] font-medium transition-[color,background-color,box-shadow,transform] duration-150 ease-ui active:scale-[0.98]',
                    isActive
                      ? 'rl-shadow-control bg-secondary text-foreground'
                      : 'text-muted-foreground hover:bg-secondary/60 hover:text-foreground hover:translate-x-[2px]',
                  )
                }
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} />
                  <span className="truncate">{item.label}</span>
                </span>
                {badgeCount > 0 && (
                  <span className="text-[11px] font-mono tabular-nums text-red-600 dark:text-red-400">
                    {badgeCount > 99 ? '99+' : badgeCount}
                  </span>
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
      {sidebarOpen && (
        <div
          className="rl-backdrop-in fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={cn(
          'rl-shadow-sidebar fixed inset-y-0 left-0 z-40 flex w-60 shrink-0 flex-col border-r border-border bg-[hsl(var(--sidebar))] transition-transform duration-200 ease-ui lg:static lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 lg:h-[72px] items-center justify-between lg:justify-center border-b border-border px-4 lg:px-6">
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

        <nav className="flex-1 overflow-y-auto px-3 py-4">
          {renderGroup('Monitoring', CORE_NAV, true)}
          {renderGroup('Analysis', ANALYSIS_NAV)}
          {renderGroup('Governance', ADMIN_NAV)}
        </nav>

        <div className="border-t border-border p-4 space-y-3">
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
            Sign out
          </Button>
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
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1520px] w-full mx-auto">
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
    </div>
  )
}
