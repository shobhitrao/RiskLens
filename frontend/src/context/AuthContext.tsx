import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { apiFetch, registerAuthExpiredHandler, tokenStorage } from '@/lib/api'
import type { TokenPairResponse, User } from '@/types'

interface AuthContextValue {
  user: User | null
  isLoading: boolean
  isAuthenticated: boolean
  isGuest: boolean
  isAdmin: boolean
  isDemo: boolean
  login: (email: string, password: string) => Promise<void>
  register: (fullName: string, email: string, password: string) => Promise<void>
  demoLogin: () => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const clearSession = useCallback(() => {
    tokenStorage.clear()
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    const access = tokenStorage.getAccess()
    if (!access) {
      setUser(null)
      setIsLoading(false)
      return
    }
    try {
      const me = await apiFetch<User>('/auth/me')
      setUser(me)
    } catch {
      clearSession()
    } finally {
      setIsLoading(false)
    }
  }, [clearSession])

  useEffect(() => {
    registerAuthExpiredHandler(clearSession)
    void refreshUser()
  }, [clearSession, refreshUser])

  const login = useCallback(async (email: string, password: string) => {
    const pair = await apiFetch<TokenPairResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
    tokenStorage.setPair(pair.access_token, pair.refresh_token)
    setUser(pair.user)
  }, [])

  const register = useCallback(async (fullName: string, email: string, password: string) => {
    const pair = await apiFetch<TokenPairResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ full_name: fullName, email, password }),
    })
    tokenStorage.setPair(pair.access_token, pair.refresh_token)
    setUser(pair.user)
  }, [])

  const demoLogin = useCallback(async () => {
    const pair = await apiFetch<TokenPairResponse>('/auth/demo', {
      method: 'POST',
    })
    tokenStorage.setPair(pair.access_token, pair.refresh_token)
    setUser(pair.user)
  }, [])

  const logout = useCallback(async () => {
    const refreshToken = tokenStorage.getRefresh()
    try {
      await apiFetch('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
    } catch {
      // proceed clearing local state regardless
    } finally {
      clearSession()
    }
  }, [clearSession])

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        isGuest: !isLoading && !user,
        isAdmin: user?.role === 'admin',
        isDemo: user?.role === 'demo',
        login,
        register,
        demoLogin,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
