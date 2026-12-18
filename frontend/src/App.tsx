import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { AppShell } from '@/components/layout/AppShell'
import { LoginPage } from '@/pages/LoginPage'
import { OverviewPage } from '@/pages/OverviewPage'
import { LiveMonitorPage } from '@/pages/LiveMonitorPage'
import { AnalyzePage } from '@/pages/AnalyzePage'
import { AlertsPage } from '@/pages/AlertsPage'
import { CasesPage } from '@/pages/CasesPage'
import { TransactionsPage } from '@/pages/TransactionsPage'
import { ExplainabilityPage } from '@/pages/ExplainabilityPage'
import { ModelsPage } from '@/pages/ModelsPage'
import { BatchPage } from '@/pages/BatchPage'
import { ReportsPage } from '@/pages/ReportsPage'
import { UsersPage } from '@/pages/UsersPage'
import { AuditLogsPage } from '@/pages/AuditLogsPage'
import { SettingsPage } from '@/pages/SettingsPage'

function ProtectedLayout() {
  const { isAuthenticated, isLoading } = useAuth()
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-sm text-muted-foreground">
        Loading RiskLens workspace…
      </div>
    )
  }
  if (!isAuthenticated) return <Navigate to="/login" replace />
  return <AppShell />
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedLayout />}>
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
        <Route path="/users" element={<UsersPage />} />
        <Route path="/audit-logs" element={<AuditLogsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
export default App
