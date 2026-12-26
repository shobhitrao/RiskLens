import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { apiFetch, buildWsUrl, tokenStorage, tryRefreshToken } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import type { StreamStatus, Transaction } from '@/types'

export type ConnectionStatus = 'disconnected' | 'connecting' | 'connected' | 'reconnecting'

export interface LiveAlertEvent {
  id: string
  message: string
  transaction: Transaction
  receivedAt: string
}

interface LiveStreamContextValue {
  connectionStatus: ConnectionStatus
  streamStatus: StreamStatus
  liveTransactions: Transaction[]
  liveAlerts: LiveAlertEvent[]
  unreadAlertsCount: number
  clearUnreadAlerts: () => void
  startStream: (opts?: { interval_seconds?: number; fraud_rate?: number }) => Promise<void>
  pauseStream: () => Promise<void>
  stopStream: () => Promise<void>
  simulateBatch: (count?: number, fraudRate?: number) => Promise<{ generated: number; flagged: number }>
  clearFeed: () => void
}

const DEFAULT_STATUS: StreamStatus = {
  state: 'stopped',
  interval_seconds: 2.0,
  fraud_rate: 0.14,
  emitted_count: 0,
  flagged_count: 0,
  connected_clients: 0,
  started_at: null,
  last_event_at: null,
  is_simulated: true,
}

const LiveStreamContext = createContext<LiveStreamContextValue | null>(null)

export function LiveStreamProvider({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isDemo } = useAuth()
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('disconnected')
  const [streamStatus, setStreamStatus] = useState<StreamStatus>(DEFAULT_STATUS)
  const [liveTransactions, setLiveTransactions] = useState<Transaction[]>([])
  const [liveAlerts, setLiveAlerts] = useState<LiveAlertEvent[]>([])
  const [unreadAlertsCount, setUnreadAlertsCount] = useState(0)

  const wsRef = useRef<WebSocket | null>(null)
  const retryRef = useRef<number>(0)
  const timerRef = useRef<number | null>(null)
  const pingTimerRef = useRef<number | null>(null)
  const demoStreamTimerRef = useRef<number | null>(null)
  const unmountedRef = useRef(false)
  const wsRefreshTriedRef = useRef(false)

  useEffect(() => {
    unmountedRef.current = false
    if (!isAuthenticated) {
      setConnectionStatus('disconnected')
      setStreamStatus(DEFAULT_STATUS)
      setLiveTransactions([])
      setLiveAlerts([])
      setUnreadAlertsCount(0)
      return
    }

    const connect = () => {
      if (unmountedRef.current) return
      const token = tokenStorage.getAccess()
      if (!token) return

      setConnectionStatus(retryRef.current > 0 ? 'reconnecting' : 'connecting')
      const ws = new WebSocket(buildWsUrl())
      wsRef.current = ws

      ws.onopen = () => {
        ws.send(JSON.stringify({ type: 'auth', token }))
        retryRef.current = 0
        wsRefreshTriedRef.current = false
        setConnectionStatus('connected')
        pingTimerRef.current = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send('ping')
          }
        }, 25_000)
      }

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data)
          if (msg.event === 'stream_status' && msg.payload) {
            setStreamStatus(msg.payload as StreamStatus)
          } else if (msg.event === 'transaction' && msg.payload) {
            const txn = msg.payload as Transaction
            setLiveTransactions((prev) => {
              if (prev.some((p) => p.txn_ref === txn.txn_ref)) return prev
              return [txn, ...prev].slice(0, 80)
            })
          } else if (msg.event === 'fraud_alert' && msg.payload?.transaction) {
            const txn = msg.payload.transaction as Transaction
            const alertItem: LiveAlertEvent = {
              id: `${txn.txn_ref}-${Date.now()}`,
              message: String(msg.payload.message || `Flagged ${txn.txn_ref}`),
              transaction: txn,
              receivedAt: new Date().toISOString(),
            }
            setLiveAlerts((prev) => [alertItem, ...prev].slice(0, 25))
            setUnreadAlertsCount((c) => c + 1)
          }
        } catch {
          // ignore malformed frames
        }
      }

      ws.onclose = (event) => {
        if (pingTimerRef.current) {
          window.clearInterval(pingTimerRef.current)
          pingTimerRef.current = null
        }
        wsRef.current = null
        if (unmountedRef.current || event.code === 4403) {
          setConnectionStatus('disconnected')
          return
        }
        if (event.code === 4401) {
          if (wsRefreshTriedRef.current) {
            setConnectionStatus('disconnected')
            return
          }
          wsRefreshTriedRef.current = true
          setConnectionStatus('reconnecting')
          void tryRefreshToken().then((fresh) => {
            if (!unmountedRef.current && fresh) {
              retryRef.current = 0
              connect()
            } else {
              setConnectionStatus('disconnected')
            }
          })
          return
        }
        setConnectionStatus('reconnecting')
        const delay = Math.min(12_000, 1000 * Math.pow(2, retryRef.current))
        retryRef.current += 1
        timerRef.current = window.setTimeout(connect, delay)
      }

      ws.onerror = () => {
        ws.close()
      }
    }

    connect()

    return () => {
      unmountedRef.current = true
      if (timerRef.current) window.clearTimeout(timerRef.current)
      if (pingTimerRef.current) window.clearInterval(pingTimerRef.current)
      if (demoStreamTimerRef.current) {
        window.clearInterval(demoStreamTimerRef.current)
        demoStreamTimerRef.current = null
      }
      wsRef.current?.close()
      wsRef.current = null
    }
  }, [isAuthenticated])

  const ingestItems = useCallback((items: Transaction[]) => {
    if (!items.length) return
    setLiveTransactions((prev) => {
      const seen = new Set(prev.map((p) => p.txn_ref))
      const fresh = items.filter((item) => !seen.has(item.txn_ref))
      return [...fresh, ...prev].slice(0, 80)
    })
    const flagged = items.filter((t) => t.is_flagged)
    if (flagged.length) {
      setLiveAlerts((prev) => [
        ...flagged.map((txn) => ({
          id: `${txn.txn_ref}-${Date.now()}`,
          message: `Simulated alert ${txn.txn_ref} (${txn.risk_level.toUpperCase()}, ${txn.combined_score.toFixed(1)})`,
          transaction: txn,
          receivedAt: new Date().toISOString(),
        })),
        ...prev,
      ].slice(0, 25))
      setUnreadAlertsCount((c) => c + flagged.length)
    }
  }, [])

  const simulateBatch = useCallback(async (count = 10, fraudRate = 0.22) => {
    const res = await apiFetch<{ generated: number; flagged: number; items: Transaction[] }>('/stream/simulate', {
      method: 'POST',
      body: JSON.stringify({ count, fraud_rate: fraudRate }),
    })
    if (isDemo && res.items?.length) {
      ingestItems(res.items)
      setStreamStatus((prev) => ({
        ...prev,
        emitted_count: prev.emitted_count + res.generated,
        flagged_count: prev.flagged_count + res.flagged,
        last_event_at: new Date().toISOString(),
      }))
    }
    return res
  }, [ingestItems, isDemo])

  const startStream = useCallback(async (opts?: { interval_seconds?: number; fraud_rate?: number }) => {
    if (isDemo) {
      if (demoStreamTimerRef.current) {
        window.clearInterval(demoStreamTimerRef.current)
      }
      const intervalSec = Math.max(1.0, opts?.interval_seconds ?? 2.0)
      const fraudRate = opts?.fraud_rate ?? 0.14
      setStreamStatus((prev) => ({
        ...prev,
        state: 'running',
        interval_seconds: intervalSec,
        fraud_rate: fraudRate,
        started_at: prev.started_at || new Date().toISOString(),
      }))
      demoStreamTimerRef.current = window.setInterval(() => {
        void simulateBatch(1, fraudRate).catch(() => {
          if (demoStreamTimerRef.current) {
            window.clearInterval(demoStreamTimerRef.current)
            demoStreamTimerRef.current = null
          }
          setStreamStatus((prev) => ({ ...prev, state: 'stopped' }))
        })
      }, intervalSec * 1000)
      return
    }
    const status = await apiFetch<StreamStatus>('/stream/start', {
      method: 'POST',
      body: JSON.stringify(opts || {}),
    })
    setStreamStatus(status)
  }, [isDemo, simulateBatch])

  const pauseStream = useCallback(async () => {
    if (isDemo) {
      if (demoStreamTimerRef.current) {
        window.clearInterval(demoStreamTimerRef.current)
        demoStreamTimerRef.current = null
      }
      setStreamStatus((prev) => ({ ...prev, state: 'paused' }))
      return
    }
    const status = await apiFetch<StreamStatus>('/stream/pause', { method: 'POST' })
    setStreamStatus(status)
  }, [isDemo])

  const stopStream = useCallback(async () => {
    if (isDemo) {
      if (demoStreamTimerRef.current) {
        window.clearInterval(demoStreamTimerRef.current)
        demoStreamTimerRef.current = null
      }
      setStreamStatus((prev) => ({ ...prev, state: 'stopped' }))
      return
    }
    const status = await apiFetch<StreamStatus>('/stream/stop', { method: 'POST' })
    setStreamStatus(status)
  }, [isDemo])

  return (
    <LiveStreamContext.Provider
      value={{
        connectionStatus,
        streamStatus,
        liveTransactions,
        liveAlerts,
        unreadAlertsCount,
        clearUnreadAlerts: () => setUnreadAlertsCount(0),
        startStream,
        pauseStream,
        stopStream,
        simulateBatch,
        clearFeed: () => {
          setLiveTransactions([])
          setLiveAlerts([])
        },
      }}
    >
      {children}
    </LiveStreamContext.Provider>
  )
}

export function useLiveStream() {
  const ctx = useContext(LiveStreamContext)
  if (!ctx) throw new Error('useLiveStream must be used inside LiveStreamProvider')
  return ctx
}
