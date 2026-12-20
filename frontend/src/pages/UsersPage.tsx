import { useCallback, useEffect, useRef, useState } from 'react'
import { KeyRound, UserPlus } from 'lucide-react'
import { apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Input, Label, Select, Skeleton, Switch } from '@/components/ui/form-controls'
import { ErrorBanner, NoticeBanner, PageHeader } from '@/components/shared/StatusUI'
import { formatDateTime } from '@/lib/utils'
import type { RoleType, User } from '@/types'

export function UsersPage() {
  const { user: currentUser, isAdmin } = useAuth()
  const [users, setUsers] = useState<User[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const toastTimerRef = useRef<number | null>(null)

  const showToast = useCallback((msg: string) => {
    setSuccess(msg)
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
    toastTimerRef.current = window.setTimeout(() => setSuccess(null), 2600)
  }, [])

  useEffect(() => () => {
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current)
  }, [])

  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<RoleType>('analyst')
  const [creating, setCreating] = useState(false)
  const [resetTarget, setResetTarget] = useState<User | null>(null)
  const [resetPassword, setResetPassword] = useState('')
  const [resetting, setResetting] = useState(false)

  const load = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false)
      return
    }
    try {
      setError(null)
      const list = await apiFetch<User[]>('/users')
      setUsers(list)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load users')
    } finally {
      setLoading(false)
    }
  }, [isAdmin])

  useEffect(() => {
    void load()
  }, [load])

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setCreating(true)
    setError(null)
    setSuccess(null)
    try {
      await apiFetch<User>('/users', {
        method: 'POST',
        body: JSON.stringify({ email, full_name: fullName, password, role }),
      })
      setEmail('')
      setFullName('')
      setPassword('')
      setRole('analyst')
      showToast('User created and recorded in audit log.')
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create user')
    } finally {
      setCreating(false)
    }
  }

  const updateUser = async (id: number, body: Record<string, unknown>, feedback = 'User account updated.') => {
    setError(null)
    const prevUsers = users
    setUsers((prev) => prev.map((u) => (u.id === id ? ({ ...u, ...body } as User) : u)))
    try {
      const updated = await apiFetch<User>(`/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)))
      showToast(feedback)
    } catch (err) {
      setUsers(prevUsers)
      setError(err instanceof Error ? err.message : 'Failed to update user')
    }
  }

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!resetTarget || resetPassword.length < 8) return
    setResetting(true)
    try {
      await updateUser(resetTarget.id, { password: resetPassword }, `Password updated for ${resetTarget.email}.`)
      setResetTarget(null)
      setResetPassword('')
    } finally {
      setResetting(false)
    }
  }

  if (!isAdmin) {
    return (
      <NoticeBanner
        variant="warning"
        title="Administrator access required"
        description="User management is restricted to admin accounts by backend RBAC."
      />
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users"
        subtitle="Manage admin and fraud analyst accounts"
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {success && (
        <div
          role="status"
          aria-live="polite"
          className="rl-toast-in rl-shadow-drawer fixed bottom-5 right-5 z-50 flex items-center gap-2.5 rounded-lg border border-border bg-card px-3.5 py-2.5 text-xs text-foreground"
        >
          <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Create user</CardTitle>
          <CardDescription>Passwords are hashed with bcrypt on the backend</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-5 gap-3 items-end">
            <div className="space-y-1.5">
              <Label htmlFor="u-name">Full name</Label>
              <Input id="u-name" required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Priya Sharma" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="u-email">Email</Label>
              <Input id="u-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="priya@risklens.io" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="u-pass">Password (min 8)</Label>
              <Input id="u-pass" type="password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="u-role">Role</Label>
              <Select id="u-role" value={role} onChange={(e) => setRole(e.target.value as RoleType)}>
                <option value="analyst">Fraud analyst</option>
                <option value="admin">Admin</option>
              </Select>
            </div>
            <Button type="submit" disabled={creating}>
              <UserPlus className="h-4 w-4" strokeWidth={1.5} /> {creating ? 'Creating' : 'Create user'}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Accounts ({users.length})</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {resetTarget && (
            <form
              onSubmit={handleResetPassword}
              className="flex flex-col sm:flex-row sm:items-end gap-3 rounded-lg border border-border bg-secondary/40 p-3.5"
            >
              <div className="flex-1 space-y-1.5">
                <Label htmlFor="reset-pass">
                  New password for <span className="font-mono text-foreground">{resetTarget.email}</span> (min 8 chars)
                </Label>
                <Input
                  id="reset-pass"
                  type="password"
                  minLength={8}
                  required
                  value={resetPassword}
                  onChange={(e) => setResetPassword(e.target.value)}
                  placeholder="Enter new password"
                />
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Button type="submit" size="sm" disabled={resetting || resetPassword.length < 8}>
                  {resetting ? 'Saving' : 'Save password'}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setResetTarget(null)
                    setResetPassword('')
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          )}
          {loading ? (
            <Skeleton className="h-44 w-full" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="border-b border-border text-left text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Name</th>
                    <th className="py-2 pr-3 font-medium">Email</th>
                    <th className="py-2 pr-3 font-medium">Role</th>
                    <th className="py-2 pr-3 font-medium">Active</th>
                    <th className="py-2 pr-3 font-medium">Last login</th>
                    <th className="py-2 pr-3 font-medium">Created</th>
                    <th className="py-2 font-medium text-right">Security</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {users.map((u) => {
                    const isSelf = u.id === currentUser?.id
                    return (
                      <tr key={u.id}>
                        <td className="py-2.5 pr-3 font-medium text-foreground">
                          {u.full_name} {isSelf && <Badge variant="secondary" className="ml-1.5">You</Badge>}
                        </td>
                        <td className="py-2.5 pr-3 font-mono">{u.email}</td>
                        <td className="py-2.5 pr-3">
                          <Select
                            aria-label={`Role for ${u.email}`}
                            className="h-8 w-32 text-xs"
                            value={u.role}
                            disabled={isSelf}
                            onChange={(e) => void updateUser(u.id, { role: e.target.value }, `Updated role for ${u.email}.`)}
                          >
                            <option value="analyst">Analyst</option>
                            <option value="admin">Admin</option>
                          </Select>
                        </td>
                        <td className="py-2.5 pr-3">
                          <Switch
                            aria-label={`Toggle active state for ${u.email}`}
                            checked={u.is_active}
                            disabled={isSelf}
                            onCheckedChange={(checked) =>
                              void updateUser(
                                u.id,
                                { is_active: checked },
                                `${checked ? 'Activated' : 'Disabled'} account ${u.email}.`,
                              )
                            }
                          />
                        </td>
                        <td className="py-2.5 pr-3 text-muted-foreground whitespace-nowrap font-mono">{formatDateTime(u.last_login_at)}</td>
                        <td className="py-2.5 pr-3 text-muted-foreground whitespace-nowrap font-mono">{formatDateTime(u.created_at)}</td>
                        <td className="py-2.5 text-right whitespace-nowrap">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setResetTarget(u)
                              setResetPassword('')
                            }}
                          >
                            <KeyRound className="h-3.5 w-3.5" strokeWidth={1.5} /> Reset password
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
