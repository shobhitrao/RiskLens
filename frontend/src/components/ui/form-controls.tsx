import * as React from 'react'
import { createPortal } from 'react-dom'
import { Check, ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, type, ...props }, ref) => (
    <input
      ref={ref}
      type={type}
      className={cn(
        'rl-shadow-control flex h-10 sm:h-9 w-full rounded-lg border border-input bg-background px-3 py-1.5 text-base sm:text-[13px] text-foreground transition-[color,background-color,border-color,box-shadow] duration-150 ease-ui placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-45',
        className,
      )}
      {...props}
    />
  ),
)
Input.displayName = 'Input'

export const Label = React.forwardRef<HTMLLabelElement, React.LabelHTMLAttributes<HTMLLabelElement>>(
  ({ className, ...props }, ref) => (
    <label
      ref={ref}
      className={cn('text-xs font-medium text-muted-foreground leading-4', className)}
      {...props}
    />
  ),
)
Label.displayName = 'Label'

interface ParsedOption {
  value: string
  label: string
  disabled?: boolean
}

function extractText(node: React.ReactNode): string {
  if (node === null || node === undefined || typeof node === 'boolean') return ''
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractText).join('')
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractText(node.props.children)
  }
  return ''
}

function parseSelectOptions(children: React.ReactNode): ParsedOption[] {
  const options: ParsedOption[] = []
  React.Children.forEach(children, (child) => {
    if (!child) return
    if (Array.isArray(child)) {
      options.push(...parseSelectOptions(child))
      return
    }
    if (!React.isValidElement<{ value?: string | number; disabled?: boolean; children?: React.ReactNode }>(child)) {
      return
    }
    if (child.type === React.Fragment) {
      options.push(...parseSelectOptions(child.props.children))
      return
    }
    if (child.type === 'option') {
      const label = extractText(child.props.children).trim()
      const rawVal = child.props.value
      const value = rawVal !== undefined ? String(rawVal) : label
      options.push({
        value,
        label: label || value,
        disabled: Boolean(child.props.disabled),
      })
    }
  })
  return options
}

export interface CustomSelectProps {
  id?: string
  value?: string | number
  defaultValue?: string | number
  disabled?: boolean
  className?: string
  'aria-label'?: string
  onChange?: (event: React.ChangeEvent<HTMLSelectElement>) => void
  children?: React.ReactNode
}

export const Select = React.forwardRef<HTMLButtonElement, CustomSelectProps>(
  ({ id, value, defaultValue, disabled, className, 'aria-label': ariaLabel, onChange, children }, ref) => {
    const options = React.useMemo(() => parseSelectOptions(children), [children])
    const currentValue = value !== undefined ? String(value) : defaultValue !== undefined ? String(defaultValue) : (options[0]?.value ?? '')
    const selectedOption = options.find((o) => o.value === currentValue) ?? options[0]

    const [open, setOpen] = React.useState(false)
    const [activeIdx, setActiveIdx] = React.useState<number>(-1)
    const [coords, setCoords] = React.useState<{
      top: number
      left: number
      width: number
      maxHeight: number
      flipAbove: boolean
    }>({
      top: 0,
      left: 0,
      width: 180,
      maxHeight: 256,
      flipAbove: false,
    })

    const triggerRef = React.useRef<HTMLButtonElement | null>(null)
    const menuRef = React.useRef<HTMLDivElement | null>(null)
    const closeTimerRef = React.useRef<number | null>(null)
    const openedByHoverRef = React.useRef(false)

    const cancelPendingClose = React.useCallback(() => {
      if (closeTimerRef.current !== null) {
        window.clearTimeout(closeTimerRef.current)
        closeTimerRef.current = null
      }
    }, [])

    const scheduleHoverClose = React.useCallback(() => {
      cancelPendingClose()
      if (!openedByHoverRef.current) return
      closeTimerRef.current = window.setTimeout(() => {
        setOpen(false)
        openedByHoverRef.current = false
      }, 160)
    }, [cancelPendingClose])

    React.useEffect(() => () => cancelPendingClose(), [cancelPendingClose])

    const setRefs = React.useCallback(
      (node: HTMLButtonElement | null) => {
        triggerRef.current = node
        if (typeof ref === 'function') ref(node)
        else if (ref) ref.current = node
      },
      [ref],
    )

    const updatePosition = React.useCallback(() => {
      const el = triggerRef.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      const spaceBelow = window.innerHeight - rect.bottom - 10
      const estMenuHeight = Math.min(256, options.length * 36 + 12)
      const flipAbove = spaceBelow < 72 && rect.top > estMenuHeight + 12
      const maxHeight = flipAbove
        ? Math.min(256, Math.max(88, rect.top - 12))
        : Math.min(256, Math.max(88, spaceBelow))
      const top = flipAbove ? Math.max(8, rect.top - Math.min(estMenuHeight, maxHeight) - 4) : rect.bottom + 4
      const left = Math.max(8, Math.min(rect.left, window.innerWidth - Math.max(rect.width, 160) - 8))
      setCoords({
        top,
        left,
        width: Math.max(rect.width, 150),
        maxHeight,
        flipAbove,
      })
    }, [options.length])

    React.useEffect(() => {
      if (!open) return
      updatePosition()
      const idx = options.findIndex((o) => o.value === currentValue)
      setActiveIdx(idx >= 0 ? idx : 0)

      const onScrollOrResize = () => updatePosition()
      const onPointerDown = (e: MouseEvent) => {
        const target = e.target as Node
        if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) return
        openedByHoverRef.current = false
        setOpen(false)
      }
      const onKeyDown = (e: KeyboardEvent) => {
        if (e.key === 'Escape' || e.key === 'Tab') {
          openedByHoverRef.current = false
          setOpen(false)
        }
      }
      window.addEventListener('resize', onScrollOrResize)
      window.addEventListener('scroll', onScrollOrResize, true)
      window.addEventListener('mousedown', onPointerDown)
      window.addEventListener('keydown', onKeyDown)
      return () => {
        window.removeEventListener('resize', onScrollOrResize)
        window.removeEventListener('scroll', onScrollOrResize, true)
        window.removeEventListener('mousedown', onPointerDown)
        window.removeEventListener('keydown', onKeyDown)
      }
    }, [open, updatePosition, options, currentValue])

    const pickOption = (opt: ParsedOption) => {
      if (opt.disabled) return
      cancelPendingClose()
      openedByHoverRef.current = false
      setOpen(false)
      if (onChange) {
        const synthetic = {
          target: { value: opt.value },
          currentTarget: { value: opt.value },
        } as unknown as React.ChangeEvent<HTMLSelectElement>
        onChange(synthetic)
      }
      triggerRef.current?.focus()
    }

    const handleTriggerKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>) => {
      if (disabled) return
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        if (!open) {
          openedByHoverRef.current = false
          setOpen(true)
          return
        }
        if (e.key === 'ArrowDown') {
          setActiveIdx((i) => Math.min(options.length - 1, i + 1))
        } else if (e.key === 'ArrowUp') {
          setActiveIdx((i) => Math.max(0, i - 1))
        } else if (e.key === 'Enter' && activeIdx >= 0 && options[activeIdx]) {
          pickOption(options[activeIdx])
        }
      }
    }

    return (
      <>
        <button
          ref={setRefs}
          id={id}
          type="button"
          role="combobox"
          aria-expanded={open}
          aria-haspopup="listbox"
          aria-label={ariaLabel}
          disabled={disabled}
          onMouseEnter={() => {
            if (disabled) return
            cancelPendingClose()
            if (!open) {
              openedByHoverRef.current = true
              setOpen(true)
            }
          }}
          onMouseLeave={scheduleHoverClose}
          onClick={() => {
            if (disabled) return
            cancelPendingClose()
            if (open && openedByHoverRef.current) {
              openedByHoverRef.current = false
              return
            }
            openedByHoverRef.current = false
            setOpen((v) => !v)
          }}
          onKeyDown={handleTriggerKeyDown}
          className={cn(
            'rl-shadow-control flex h-10 sm:h-9 w-full items-center justify-between gap-2 rounded-lg border border-input bg-background px-3 py-1.5 text-left text-base sm:text-[13px] text-foreground transition-[color,background-color,border-color,box-shadow] duration-150 ease-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-45 cursor-pointer',
            open && 'ring-2 ring-ring border-transparent',
            className,
          )}
        >
          <span className="truncate">{selectedOption?.label ?? 'Select'}</span>
          <ChevronDown
            className={cn('h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-150 ease-ui', open && 'rotate-180')}
            strokeWidth={1.5}
          />
        </button>

        {open &&
          createPortal(
            <div
              ref={menuRef}
              role="listbox"
              aria-label={ariaLabel}
              onMouseEnter={cancelPendingClose}
              onMouseLeave={scheduleHoverClose}
              style={{
                top: coords.top,
                left: coords.left,
                width: coords.width,
                maxHeight: coords.maxHeight,
              }}
              className={cn(
                'rl-shadow-drawer fixed z-[70] overflow-y-auto rounded-xl border border-border bg-card p-1 text-foreground',
                coords.flipAbove ? 'rl-menu-up' : 'rl-menu-down',
              )}
            >
              {options.map((opt, idx) => {
                const isSelected = opt.value === currentValue
                const isActive = idx === activeIdx
                return (
                  <button
                    key={`${opt.value}-${idx}`}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    disabled={opt.disabled}
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => pickOption(opt)}
                    className={cn(
                      'flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-45',
                      isSelected
                        ? 'bg-secondary text-foreground font-medium'
                        : isActive
                          ? 'bg-secondary/65 text-foreground'
                          : 'text-foreground hover:bg-secondary/65',
                    )}
                  >
                    <span className="truncate">{opt.label}</span>
                    {isSelected && (
                      <Check className="h-3.5 w-3.5 shrink-0 text-[hsl(var(--accent))]" strokeWidth={1.5} />
                    )}
                  </button>
                )
              })}
            </div>,
            document.body,
          )}
      </>
    )
  },
)
Select.displayName = 'Select'

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      'rl-shadow-control flex min-h-[84px] w-full rounded-lg border border-input bg-background px-3 py-2 text-base sm:text-[13px] text-foreground transition-[color,background-color,border-color,box-shadow] duration-150 ease-ui placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-45',
      className,
    )}
    {...props}
  />
))
Textarea.displayName = 'Textarea'

export function Switch({
  checked,
  onCheckedChange,
  disabled,
  id,
  'aria-label': ariaLabel,
}: {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
  disabled?: boolean
  id?: string
  'aria-label'?: string
}) {
  return (
    <button
      id={id}
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel}
      disabled={disabled}
      onClick={() => onCheckedChange(!checked)}
      className={cn(
        'relative inline-flex h-6 w-10 shrink-0 cursor-pointer items-center rounded-full border-0 transition-colors duration-150 ease-ui focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:opacity-45',
        checked ? 'bg-[hsl(var(--accent))]' : 'bg-muted-foreground/30',
      )}
    >
      <span
        className={cn(
          'rl-shadow-thumb pointer-events-none inline-block h-4 w-4 rounded-full bg-white transition-transform duration-150 ease-ui',
          checked ? 'translate-x-5' : 'translate-x-1',
        )}
      />
    </button>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('rl-skeleton rounded-xl border border-border bg-secondary/60', className)} />
}
