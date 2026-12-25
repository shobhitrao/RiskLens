import { Suspense, lazy, type ComponentType } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { RequireAuth } from '@/context/GuestAuthContext'
import { AppShell } from '@/components/layout/AppShell'

function lazyNamed(
  loader: () => Promise<Record<string, ComponentType>>,
  exportName: string,
) {
  return lazy(() => loader().then((mod) => ({ default: mod[exportName] })))
}

const LoginPage = lazyNamed(() => import('@/pages/LoginPage'), 'LoginPage')
const DemoPage = lazyNamed(() => import('@/pages/DemoPage'), 'DemoPage')
const OverviewPage = lazyNamed(() => import('@/pages/OverviewPage'), 'OverviewPage')
const LiveMonitorPage = lazyNamed(() => import('@/pages/LiveMonitorPage'), 'LiveMonitorPage')
const AnalyzePage = lazyNamed(() => import('@/pages/AnalyzePage'), 'AnalyzePage')
const AlertsPage = lazyNamed(() => import('@/pages/AlertsPage'), 'AlertsPage')
const CasesPage = lazyNamed(() => import('@/pages/CasesPage'), 'CasesPage')
const TransactionsPage = lazyNamed(() => import('@/pages/TransactionsPage'), 'TransactionsPage')
const ExplainabilityPage = lazyNamed(() => import('@/pages/ExplainabilityPage'), 'ExplainabilityPage')
const ModelsPage = lazyNamed(() => import('@/pages/ModelsPage'), 'ModelsPage')
const BatchPage = lazyNamed(() => import('@/pages/BatchPage'), 'BatchPage')
const ReportsPage = lazyNamed(() => import('@/pages/ReportsPage'), 'ReportsPage')
const UsersPage = lazyNamed(() => import('@/pages/UsersPage'), 'UsersPage')
const AuditLogsPage = lazyNamed(() => import('@/pages/AuditLogsPage'), 'AuditLogsPage')
const SettingsPage = lazyNamed(() => import('@/pages/SettingsPage'), 'SettingsPage')

function PageFallback() {
  return (
    <div className="min-h-[40vh] flex items-center justify-center text-sm text-muted-foreground">
      Loading view…
    </div>
  )
}

function WorkspaceLayout() {
  const { isLoading } = useAuth()
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-sm text-muted-foreground">
        Loading RiskLens workspace…
      </div>
    )
  }
  return <AppShell />
}

export function App() {
  return (
    <Suspense fallback={<PageFallback />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/demo" element={<DemoPage />} />
        <Route element={<WorkspaceLayout />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/live" element={<LiveMonitorPage />} />
          <Route path="/analyze" element={<AnalyzePage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/cases" element={<CasesPage />} />
          <Route path="/transactions" element={<TransactionsPage />} />
          <Route path="/explainability" element={<ExplainabilityPage />} />
          <Route path="/models" element={<ModelsPage />} />
          <Route path="/batch" element={<BatchPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route
            path="/users"
            element={
              <RequireAuth reason="Sign in with an administrator account to manage workspace users.">
                <UsersPage />
              </RequireAuth>
            }
          />
          <Route
            path="/audit-logs"
            element={
              <RequireAuth reason="Sign in with an administrator account to view audit logs.">
                <AuditLogsPage />
              </RequireAuth>
            }
          />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}
export default App
