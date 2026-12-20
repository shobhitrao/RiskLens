import { useEffect, useRef, useState } from 'react'
import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { cn } from '@/lib/utils'
import type { ShapContribution } from '@/types'

export function ShapBarChart({
  items,
  height = 240,
}: {
  items: ShapContribution[]
  height?: number
}) {
  if (!items || items.length === 0) {
    return (
      <div className="flex h-36 items-center justify-center rounded-lg border border-dashed border-border text-xs text-muted-foreground">
        No SHAP feature attributions available for this transaction
      </div>
    )
  }

  const topItems = items.slice(0, 8)
  const maxAbs = Math.max(0.01, ...topItems.map((i) => Math.abs(i.impact)))
  const desktopData = [...topItems].reverse().map((item) => ({
    ...item,
    shortLabel: item.label.length > 26 ? `${item.label.slice(0, 25)}…` : item.label,
  }))

  return (
    <>
      {/* Mobile-first stacked rows (<640px): full readable labels + zero colliding axis ticks */}
      <div className="sm:hidden space-y-2.5">
        {topItems.map((item, idx) => {
          const isPos = item.impact >= 0
          const widthPct = Math.max(4, Math.round((Math.abs(item.impact) / maxAbs) * 100))
          return (
            <div key={`${item.feature}-${idx}`} className="space-y-1">
              <div className="flex items-baseline justify-between gap-2 text-xs">
                <span className="text-foreground font-medium leading-snug">
                  {item.label}
                  <span className="ml-1.5 font-mono text-[11px] font-normal text-muted-foreground">
                    ={item.value}
                  </span>
                </span>
                <span
                  className={cn(
                    'font-mono tabular-nums text-[11px] font-medium shrink-0',
                    isPos ? 'text-red-600 dark:text-red-400' : 'text-emerald-700 dark:text-emerald-400',
                  )}
                >
                  {isPos ? '+' : ''}
                  {item.impact.toFixed(3)}
                </span>
              </div>
              <div className="h-1.5 w-full rounded-sm bg-secondary overflow-hidden">
                <div
                  className={cn('rl-bar-grow h-full rounded-sm', isPos ? 'bg-[#e5484d]' : 'bg-[#4cc38a]')}
                  style={{ width: `${widthPct}%` }}
                />
              </div>
            </div>
          )
        })}
      </div>

      {/* Desktop/Tablet diverging Recharts view (>=640px) */}
      <div className="hidden sm:block" style={{ width: '100%', height }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={desktopData} layout="vertical" margin={{ top: 4, right: 20, left: 8, bottom: 4 }}>
            <XAxis
              type="number"
              tickCount={5}
              tick={{ fill: 'hsl(var(--muted-foreground))', fontSize: 11, fontFamily: 'Fira Code, monospace' }}
              axisLine={{ stroke: 'hsl(var(--border))' }}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="shortLabel"
              width={172}
              tick={{ fill: 'hsl(var(--foreground))', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
            />
            <ReferenceLine x={0} stroke="hsl(var(--muted-foreground))" strokeOpacity={0.35} />
            <Tooltip
              cursor={{ fill: 'hsl(var(--secondary))' }}
              contentStyle={{
                backgroundColor: 'hsl(var(--card))',
                border: '1px solid hsl(var(--border))',
                borderRadius: '8px',
                fontSize: '12px',
                color: 'hsl(var(--foreground))',
                boxShadow: 'var(--shadow-card-hover)',
              }}
              labelStyle={{ color: 'hsl(var(--foreground))', fontWeight: 500, marginBottom: '2px' }}
              itemStyle={{ color: 'hsl(var(--foreground))' }}
              formatter={(value: number, _name, props) => {
                const row = props.payload as ShapContribution
                const dir = value >= 0 ? 'Increases risk' : 'Decreases risk'
                return [`${value >= 0 ? '+' : ''}${value.toFixed(4)} (${dir})`, `${row.label} = ${row.value}`]
              }}
            />
            <Bar dataKey="impact" radius={[0, 3, 3, 0]} isAnimationActive animationDuration={320} animationEasing="ease-out">
              {desktopData.map((entry, idx) => (
                <Cell
                  key={`${entry.feature}-${idx}`}
                  fill={entry.impact >= 0 ? '#e5484d' : '#4cc38a'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  )
}

function useTweenedNumber(target: number, durationMs = 320): number {
  const [display, setDisplay] = useState(target)
  const prevRef = useRef(target)

  useEffect(() => {
    const startVal = prevRef.current
    prevRef.current = target
    if (
      startVal === target ||
      typeof window === 'undefined' ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      setDisplay(target)
      return
    }
    let frame = 0
    const startTime = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, (now - startTime) / durationMs)
      const eased = 1 - Math.pow(1 - t, 3)
      setDisplay(startVal + (target - startVal) * eased)
      if (t < 1) {
        frame = window.requestAnimationFrame(tick)
      } else {
        setDisplay(target)
      }
    }
    frame = window.requestAnimationFrame(tick)
    return () => window.cancelAnimationFrame(frame)
  }, [target, durationMs])

  return display
}

export function ScoreGauge({
  score,
  level,
  mlScore,
  ruleScore,
}: {
  score: number
  level: string
  mlScore: number
  ruleScore: number
}) {
  const shownScore = useTweenedNumber(score)
  const shownMl = useTweenedNumber(mlScore)
  const shownRule = useTweenedNumber(ruleScore)
  const pct = Math.max(0, Math.min(100, score))
  const barColor =
    level === 'high' ? 'bg-red-500' : level === 'medium' ? 'bg-amber-500' : 'bg-emerald-500'
  const textColor =
    level === 'high'
      ? 'text-red-600 dark:text-red-400'
      : level === 'medium'
        ? 'text-amber-700 dark:text-amber-400'
        : 'text-emerald-700 dark:text-emerald-400'

  return (
    <div className="space-y-4 rounded-lg border border-border bg-background p-4">
      <div className="flex items-end justify-between gap-2">
        <div>
          <div className="text-xs text-muted-foreground">Hybrid risk score</div>
          <div className={cn('text-3xl font-medium font-mono tabular-nums mt-0.5', textColor)}>
            {shownScore.toFixed(1)}
            <span className="text-sm font-normal text-muted-foreground"> / 100</span>
          </div>
        </div>
        <span className={cn('text-xs font-medium capitalize', textColor)}>
          {level} risk
        </span>
      </div>

      <div className="h-1.5 w-full overflow-hidden rounded-sm bg-secondary">
        <div
          className={cn('h-full w-full origin-left rounded-sm transition-transform duration-300 ease-ui', barColor)}
          style={{ transform: `scaleX(${pct / 100})` }}
        />
      </div>

      <div className="grid grid-cols-2 gap-3 text-xs">
        <div className="rounded-md border border-border bg-card px-3 py-2 flex flex-col justify-between">
          <div className="text-muted-foreground">ML model</div>
          <div className="font-mono font-medium tabular-nums mt-0.5 text-foreground">{shownMl.toFixed(1)} / 100</div>
        </div>
        <div className="rounded-md border border-border bg-card px-3 py-2 flex flex-col justify-between">
          <div className="text-muted-foreground">Rule engine</div>
          <div className="font-mono font-medium tabular-nums mt-0.5 text-foreground">{shownRule.toFixed(1)} / 100</div>
        </div>
      </div>
    </div>
  )
}
