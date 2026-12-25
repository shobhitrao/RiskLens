import React, { createContext, useCallback, useContext, useRef, useState } from 'react'
import { useAuth } from '@/context/AuthContext'
import { LoginModal } from '@/components/auth/LoginModal'

interface GuestAuthContextValue {
  openAuthModal: (opts?: { reason?: string; mode?: 'login' | 'register'; onSuccess?: () => void }) => void
  requireAuth: (reason: string, action: () => void) => boolean
}

const GuestAuthContext = createContext<GuestAuthContextValue | null>(null)

export function GuestModeProvider({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth()
  const [modalOpen, setModalOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const pendingActionRef = useRef<(() => void) | null>(null)

  const openAuthModal = useCallback(
    (opts?: { reason?: string; mode?: 'login' | 'register'; onSuccess?: () => void }) => {
      pendingActionRef.current = opts?.onSuccess ?? null
      setReason(
        opts?.reason || 'Create a free account or sign in to use this feature and save your work.',
      )
      setMode(opts?.mode || 'login')
      setModalOpen(true)
    },
    [],
  )

  const requireAuth = useCallback(
    (actionReason: string, action: () => void): boolean => {
      if (isAuthenticated) {
        action()
        return true
      }
      openAuthModal({ reason: actionReason, mode: 'login', onSuccess: action })
      return false
    },
    [isAuthenticated, openAuthModal],
  )

  const handleClose = useCallback(() => {
    pendingActionRef.current = null
    setModalOpen(false)
  }, [])

  const handleAuthenticated = useCallback(() => {
    setModalOpen(false)
    const pending = pendingActionRef.current
    pendingActionRef.current = null
    if (pending) {
      window.setTimeout(() => pending(), 50)
    }
  }, [])

  return (
    <GuestAuthContext.Provider value={{ openAuthModal, requireAuth }}>
      {children}
      <LoginModal
        open={modalOpen}
        reason={reason}
        initialMode={mode}
        onClose={handleClose}
        onAuthenticated={handleAuthenticated}
      />
    </GuestAuthContext.Provider>
  )
}

export function useRequireAuth() {
  const ctx = useContext(GuestAuthContext)
  if (!ctx) throw new Error('useRequireAuth must be used inside GuestModeProvider')
  return ctx
}

export function ProtectedAction({
  reason,
  onAction,
  children,
}: {
  reason: string
  onAction: () => void
  children: (trigger: () => void) => React.ReactNode
}) {
  const { requireAuth } = useRequireAuth()
  return <>{children(() => requireAuth(reason, onAction))}</>
}

export function RequireAuth({
  reason,
  children,
}: {
  reason: string
  children: React.ReactNode
}) {
  const { isAuthenticated, isLoading } = useAuth()
  const { openAuthModal } = useRequireAuth()

  if (isLoading) return null
  if (!isAuthenticated) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center space-y-3">
        <h2 className="text-base font-semibold text-foreground">Authentication required</h2>
        <p className="text-xs text-muted-foreground max-w-md mx-auto">{reason}</p>
        <div className="flex items-center justify-center gap-2 pt-1">
          <button
            type="button"
            onClick={() => openAuthModal({ reason, mode: 'login' })}
            className="inline-flex h-9 items-center rounded-md bg-primary px-4 text-xs font-medium text-primary-foreground hover:opacity-90 cursor-pointer"
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => openAuthModal({ reason, mode: 'register' })}
            className="inline-flex h-9 items-center rounded-md border border-border bg-background px-4 text-xs font-medium text-foreground hover:bg-secondary cursor-pointer"
          >
            Create Account
          </button>
        </div>
      </div>
    )
  }
  return <>{children}</>
}
