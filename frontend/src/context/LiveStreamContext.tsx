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
  const { isAuthenticated } = useAuth()
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>('disconnected')
  const [streamStatus, setStreamStatus] = useState<StreamStatus>(DEFAULT_STATUS)
  const [liveTransactions, setLiveTransactions] = useState<Transaction[]>([])
  const [liveAlerts, setLiveAlerts] = useState<LiveAlertEvent[]>([])
  const [unreadAlertsCount, setUnreadAlertsCount] = useState(0)

  const wsRef = useRef<WebSocket | null>(null)
  const retryRef = useRef<number>(0)
  const timerRef = useRef<number | null>(null)
  const pingTimerRef = useRef<number | null>(null)
  const unmountedRef = useRef(false)
  const wsRefreshTriedRef = useRef(false)

  useEffect(() => {
    unmountedRef.current = false
    if (!isAuthenticated) {
      setConnectionStatus('disconnected')
      setStreamStatus(DEFAULT_STATUS)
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
      wsRef.current?.close()
      wsRef.current = null
    }
  }, [isAuthenticated])

  const startStream = useCallback(async (opts?: { interval_seconds?: number; fraud_rate?: number }) => {
    const status = await apiFetch<StreamStatus>('/stream/start', {
      method: 'POST',
      body: JSON.stringify(opts || {}),
    })
    setStreamStatus(status)
  }, [])

  const pauseStream = useCallback(async () => {
    const status = await apiFetch<StreamStatus>('/stream/pause', { method: 'POST' })
    setStreamStatus(status)
  }, [])

  const stopStream = useCallback(async () => {
    const status = await apiFetch<StreamStatus>('/stream/stop', { method: 'POST' })
    setStreamStatus(status)
  }, [])

  const simulateBatch = useCallback(async (count = 10, fraudRate = 0.22) => {
    return apiFetch<{ generated: number; flagged: number; items: Transaction[] }>('/stream/simulate', {
      method: 'POST',
      body: JSON.stringify({ count, fraud_rate: fraudRate }),
    })
  }, [])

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
