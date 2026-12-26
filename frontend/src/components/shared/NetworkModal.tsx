import { useCallback, useEffect, useState } from 'react'
import { Network, ShieldAlert, X, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react'
import { API_BASE_URL, apiFetch } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { formatCurrency } from '@/lib/utils'

interface GraphNode {
  id: string
  label: string
  node_type: 'account' | 'merchant' | 'device'
  is_seed: boolean
  tx_count: number
  flagged_count: number
  total_in: number
  total_out: number
}

interface GraphEdge {
  id: string
  source: string
  target: string
  txn_id: number
  txn_ref: string
  tx_type: string
  amount: number
  is_flagged: boolean
  risk_level: string
  timestamp: string | null
}

interface PatternAlert {
  pattern: string
  node: string
  severity: 'high' | 'medium' | 'info'
  summary: string
}

interface NetworkPayload {
  seed: string
  max_hops: number
  nodes: GraphNode[]
  edges: GraphEdge[]
  pattern_alerts: PatternAlert[]
}

export function NetworkModal({
  accountId,
  onClose,
}: {
  accountId: string | null
  onClose: () => void
}) {
  const { isGuest } = useAuth()
  const [data, setData] = useState<NetworkPayload | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDevices, setShowDevices] = useState(true)
  const [zoom, setZoom] = useState(1)
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)

  const load = useCallback(async () => {
    if (!accountId) return
    setLoading(true)
    setError(null)
    try {
      let res: NetworkPayload
      if (isGuest) {
        const resp = await fetch(`${API_BASE_URL}/preview/network/${encodeURIComponent(accountId)}`)
        if (!resp.ok) throw new Error(`Preview network failed (${resp.status})`)
        res = (await resp.json()) as NetworkPayload
      } else {
        res = await apiFetch<NetworkPayload>(`/intelligence/network/${encodeURIComponent(accountId)}?max_hops=2`)
      }
      setData(res)
      setSelectedNode(res.nodes.find((n) => n.is_seed) || res.nodes[0] || null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load entity network')
    } finally {
      setLoading(false)
    }
  }, [accountId, isGuest])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!accountId) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [accountId, onClose])

  if (!accountId) return null

  const visibleNodes = (data?.nodes || []).filter((n) => showDevices || n.node_type !== 'device')
  const visibleNodeIds = new Set(visibleNodes.map((n) => n.id))
  const visibleEdges = (data?.edges || []).filter(
    (e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target),
  )

  // Deterministic radial layout around seed node
  const cx = 320
  const cy = 190
  const coords = new Map<string, { x: number; y: number }>()
  const others = visibleNodes.filter((n) => !n.is_seed)
  visibleNodes.forEach((n) => {
    if (n.is_seed) coords.set(n.id, { x: cx, y: cy })
  })
  others.forEach((n, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, others.length)
    const radius = n.node_type === 'device' ? 145 : 130
    coords.set(n.id, {
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius,
    })
  })

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 backdrop-blur-sm p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Entity fraud ring network"
        className="rl-shadow-drawer w-full max-w-4xl max-h-[90vh] overflow-y-auto rounded-xl border border-border bg-card p-5 sm:p-6 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
          <div className="flex items-center gap-2.5">
            <Network className="h-5 w-5 text-accent" strokeWidth={1.75} />
            <div>
              <h2 className="text-base font-semibold text-foreground">
                Entity &amp; Fraud Ring Network — <span className="font-mono">{accountId}</span>
              </h2>
              <p className="text-xs text-muted-foreground">
                Bounded 2-hop directed transfers and shared device links
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            <Button type="button" size="sm" variant={showDevices ? 'default' : 'outline'} onClick={() => setShowDevices((v) => !v)}>
              {showDevices ? 'Devices: On' : 'Devices: Off'}
            </Button>
            <Button type="button" size="icon" variant="outline" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.7, z - 0.15))}>
              <ZoomOut className="h-3.5 w-3.5" />
            </Button>
            <Button type="button" size="icon" variant="outline" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(1.6, z + 0.15))}>
              <ZoomIn className="h-3.5 w-3.5" />
            </Button>
            <Button type="button" size="icon" variant="outline" aria-label="Reset zoom" onClick={() => setZoom(1)}>
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
            <Button type="button" size="icon" variant="ghost" aria-label="Close network" onClick={onClose}>
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {loading && <div className="py-12 text-center text-xs text-muted-foreground">Loading 2-hop network graph…</div>}
        {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-400">{error}</div>}

        {!loading && data && (
          <>
            {data.pattern_alerts.length > 0 && (
              <div className="space-y-2">
                {data.pattern_alerts.map((pa, i) => (
                  <div
                    key={i}
                    className={`flex items-start gap-2.5 rounded-lg border p-3 text-xs ${
                      pa.severity === 'high'
                        ? 'border-red-500/35 bg-red-500/10 text-red-300'
                        : pa.severity === 'medium'
                          ? 'border-amber-500/35 bg-amber-500/10 text-amber-300'
                          : 'border-border bg-secondary/50 text-foreground'
                    }`}
                  >
                    <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-mono font-medium uppercase mr-2">{pa.pattern.replace(/_/g, ' ')}</span>
                      <span>{pa.summary}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="lg:col-span-2 rounded-lg border border-border bg-background overflow-hidden">
                <svg viewBox="0 0 640 380" className="w-full h-72 sm:h-80 select-none">
                  <g transform={`translate(${320 * (1 - zoom)}, ${190 * (1 - zoom)}) scale(${zoom})`}>
                    <defs>
                      <marker id="arrow-normal" viewBox="0 0 10 10" refX="20" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                        <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
                      </marker>
                      <marker id="arrow-flag" viewBox="0 0 10 10" refX="20" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                        <path d="M 0 1 L 10 5 L 0 9 z" fill="#e5484d" />
                      </marker>
                    </defs>
                    {visibleEdges.map((edge) => {
                      const s = coords.get(edge.source)
                      const t = coords.get(edge.target)
                      if (!s || !t) return null
                      const isDev = edge.tx_type === 'DEVICE_USED'
                      return (
                        <line
                          key={edge.id}
                          x1={s.x}
                          y1={s.y}
                          x2={t.x}
                          y2={t.y}
                          stroke={edge.is_flagged ? '#e5484d' : isDev ? '#8b5cf6' : '#64748b'}
                          strokeWidth={edge.is_flagged ? 2.2 : 1.3}
                          strokeDasharray={isDev ? '4 3' : undefined}
                          markerEnd={isDev ? undefined : edge.is_flagged ? 'url(#arrow-flag)' : 'url(#arrow-normal)'}
                        />
                      )
                    })}
                    {visibleNodes.map((node) => {
                      const p = coords.get(node.id)
                      if (!p) return null
                      const fill = node.is_seed
                        ? '#10b981'
                        : node.node_type === 'device'
                          ? '#8b5cf6'
                          : node.flagged_count > 0
                            ? '#e5484d'
                            : '#3b82f6'
                      return (
                        <g key={node.id} className="cursor-pointer" onClick={() => setSelectedNode(node)}>
                          <circle
                            cx={p.x}
                            cy={p.y}
                            r={node.is_seed ? 16 : 12}
                            fill={fill}
                            stroke={selectedNode?.id === node.id ? '#ffffff' : '#0f172a'}
                            strokeWidth={selectedNode?.id === node.id ? 2.5 : 1.5}
                          />
                          <text
                            x={p.x}
                            y={p.y + (node.is_seed ? 28 : 24)}
                            textAnchor="middle"
                            fontSize="10"
                            fill="currentColor"
                            className="font-mono text-foreground"
                          >
                            {node.label.length > 14 ? `${node.label.slice(0, 12)}…` : node.label}
                          </text>
                        </g>
                      )
                    })}
                  </g>
                </svg>
              </div>

              <div className="rounded-lg border border-border bg-background p-4 space-y-3 text-xs">
                <div className="font-medium text-foreground">
                  {selectedNode ? `Node: ${selectedNode.label}` : 'Node details'}
                </div>
                {selectedNode && (
                  <div className="space-y-1.5 text-muted-foreground">
                    <div className="flex justify-between">
                      <span>Type</span>
                      <Badge variant="outline" className="capitalize">{selectedNode.node_type}</Badge>
                    </div>
                    <div className="flex justify-between">
                      <span>Transactions</span>
                      <span className="font-mono text-foreground">{selectedNode.tx_count}</span>
                    </div>
                    <div className="flex justify-between">
                      <span>Incoming</span>
                      <span className="font-mono text-foreground">{formatCurrency(selectedNode.total_in)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span>Outgoing</span>
                      <span className="font-mono text-foreground">{formatCurrency(selectedNode.total_out)}</span>
                    </div>
                  </div>
                )}

                <div className="border-t border-border pt-2">
                  <div className="font-medium text-foreground mb-1.5">
                    Transfer list ({visibleEdges.filter((e) => e.tx_type !== 'DEVICE_USED').length})
                  </div>
                  <div className="max-h-40 overflow-y-auto space-y-1.5 font-mono text-[11px]">
                    {visibleEdges
                      .filter((e) => e.tx_type !== 'DEVICE_USED')
                      .slice(0, 20)
                      .map((e) => (
                        <div key={e.id} className="flex items-center justify-between gap-2 border-b border-border/50 pb-1">
                          <span className="truncate">
                            {e.source} → {e.target}
                          </span>
                          <span className={e.is_flagged ? 'text-red-400 font-medium' : 'text-foreground'}>
                            {formatCurrency(e.amount)}
                          </span>
                        </div>
                      ))}
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
