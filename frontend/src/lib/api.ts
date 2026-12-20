import type { TokenPairResponse } from '@/types'

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || '/api/v1'

export function buildWsUrl(): string {
  const configured = import.meta.env.VITE_WS_URL?.trim()
  if (configured) {
    return configured
  }
  if (/^https?:\/\//i.test(API_BASE_URL)) {
    const apiUrl = new URL(API_BASE_URL)
    const wsProto = apiUrl.protocol === 'https:' ? 'wss:' : 'ws:'
    return `${wsProto}//${apiUrl.host}/ws/live`
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${proto}//${window.location.host}/ws/live`
}

const ACCESS_KEY = 'risklens_access_token'
const REFRESH_KEY = 'risklens_refresh_token'

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  setPair: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS_KEY, access)
    localStorage.setItem(REFRESH_KEY, refresh)
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  },
}

export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
    this.detail = detail
  }
}

let refreshInFlight: Promise<string | null> | null = null

export async function tryRefreshToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight
  const refreshToken = tokenStorage.getRefresh()
  if (!refreshToken) return null

  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })
      if (!resp.ok) {
        tokenStorage.clear()
        return null
      }
      const pair = (await resp.json()) as TokenPairResponse
      tokenStorage.setPair(pair.access_token, pair.refresh_token)
      return pair.access_token
    } catch {
      return null
    } finally {
      refreshInFlight = null
    }
  })()

  return refreshInFlight
}

let onAuthExpired: (() => void) | null = null
export function registerAuthExpiredHandler(cb: () => void) {
  onAuthExpired = cb
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<T> {
  const token = tokenStorage.getAccess()
  const headers = new Headers(options.headers || {})

  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, { ...options, headers })

  if (resp.status === 401 && retry && !path.startsWith('/auth/login') && !path.startsWith('/auth/refresh')) {
    const newAccess = await tryRefreshToken()
    if (newAccess) {
      return apiFetch<T>(path, options, false)
    }
    tokenStorage.clear()
    onAuthExpired?.()
  }

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`
    try {
      const errBody = await resp.json()
      if (typeof errBody?.detail === 'string') {
        detail = errBody.detail
      } else if (Array.isArray(errBody?.errors) && errBody.errors[0]?.msg) {
        detail = errBody.errors[0].msg
      }
    } catch {
      // keep fallback detail
    }
    throw new ApiError(resp.status, detail)
  }

  if (resp.status === 204) {
    return undefined as T
  }
  return (await resp.json()) as T
}

export async function downloadAuthenticatedCsv(
  path: string,
  filename: string,
  retry = true,
): Promise<void> {
  const token = tokenStorage.getAccess()
  const headers = new Headers()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const resp = await fetch(`${API_BASE_URL}${path}`, { headers })
  if (resp.status === 401 && retry) {
    const newAccess = await tryRefreshToken()
    if (newAccess) {
      return downloadAuthenticatedCsv(path, filename, false)
    }
    tokenStorage.clear()
    onAuthExpired?.()
  }
  if (!resp.ok) {
    throw new ApiError(resp.status, `Export failed (${resp.status})`)
  }
  const blob = await resp.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
