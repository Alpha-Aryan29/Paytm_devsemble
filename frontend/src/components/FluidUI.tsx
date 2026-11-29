import React, { useEffect } from 'react'
import { AnimatePresence, motion, type PanInfo } from 'motion/react'

/** Critically damped Apple-style default spring (bounce 0, smooth settle). */
export const SPRING_CRISP = { type: 'spring' as const, bounce: 0, duration: 0.36 }

/** Slightly bouncy spring reserved for momentum-driven / alert arrivals. */
export const SPRING_MOMENTUM = { type: 'spring' as const, bounce: 0.2, duration: 0.38 }

/** Apple's exponential-decay momentum projection (Designing Fluid Interfaces, WWDC 2018). */
export function projectMomentum(velocityPxPerSec: number, decelerationRate = 0.99): number {
  return (velocityPxPerSec / 1000) * (decelerationRate / (1 - decelerationRate))
}

export interface SegmentedOption<T extends string> {
  value: T
  label: React.ReactNode
  badge?: React.ReactNode
}

interface SegmentedControlProps<T extends string> {
  options: SegmentedOption<T>[]
  value: T
  onChange: (value: T) => void
  layoutId: string
  ariaLabel: string
  roleMode?: 'tablist' | 'group'
  size?: 'sm' | 'md'
  fullWidth?: boolean
  bare?: boolean
  className?: string
}

/**
 * Tactile segmented control with a shared-layout spring pill that interrupts cleanly on rapid taps.
 */
export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  layoutId,
  ariaLabel,
  roleMode = 'group',
  size = 'sm',
  fullWidth = false,
  bare = false,
  className = '',
}: SegmentedControlProps<T>) {
  const pad = size === 'sm' ? 'px-2.5 py-1 text-[11px]' : 'px-3 py-2 text-xs'
  return (
    <div
      role={roleMode}
      aria-label={ariaLabel}
      className={`inline-flex items-center rounded-xl gap-0.5 ${bare ? '' : 'bg-slate-200/75 p-1'} ${fullWidth ? 'grid w-full' : ''} ${className}`}
      style={fullWidth ? { gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` } : undefined}
    >
      {options.map((opt) => {
        const active = opt.value === value
        return (
          <button
            key={opt.value}
            type="button"
            role={roleMode === 'tablist' ? 'tab' : undefined}
            aria-selected={roleMode === 'tablist' ? active : undefined}
            aria-pressed={roleMode === 'group' ? active : undefined}
            onClick={() => onChange(opt.value)}
            className={`relative tactile rounded-lg font-bold whitespace-nowrap select-none flex items-center justify-center gap-1.5 ${pad} ${
              active ? 'text-slate-950' : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            {active && (
              <motion.span
                layoutId={layoutId}
                transition={SPRING_CRISP}
                className="absolute inset-0 bg-white rounded-lg shadow-sm border border-slate-950/5"
              />
            )}
            <span className="relative z-10 flex items-center gap-1.5">
              {opt.label}
              {opt.badge}
            </span>
          </button>
        )
      })}
    </div>
  )
}

interface SwipeableDrawerProps {
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  children: React.ReactNode
  footer?: React.ReactNode
}

/**
 * Right-anchored translucent sheet with 1:1 swipe-to-dismiss, rubber-banding on left overscroll,
 * momentum projection at release, and symmetric right-edge enter/exit path.
 */
export function SwipeableDrawer({ open, onClose, title, subtitle, children, footer }: SwipeableDrawerProps) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const handleDragEnd = (_: MouseEvent | TouchEvent | PointerEvent, info: PanInfo) => {
    const projectedX = info.offset.x + projectMomentum(info.velocity.x, 0.985)
    if (projectedX > 150 || info.offset.x > 120) {
      onClose()
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 overflow-hidden" role="dialog" aria-modal="true" aria-label={title}>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.22, ease: 'easeOut' }}
            className="absolute inset-0 bg-slate-950/35 backdrop-blur-[2px]"
            onClick={onClose}
          />

          <div className="fixed inset-y-0 right-0 max-w-full flex pl-8 sm:pl-12 pointer-events-none">
            <motion.div
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={SPRING_CRISP}
              drag="x"
              dragConstraints={{ left: 0 }}
              dragElastic={{ left: 0.12, right: 0.55 }}
              dragMomentum={false}
              onDragEnd={handleDragEnd}
              className="pointer-events-auto w-screen max-w-md glass-sheet flex flex-col touch-pan-y"
            >
              {/* Subtle grab indicator + frosted header */}
              <div className="px-5 pt-3 pb-4 border-b border-slate-200/70 flex items-center justify-between bg-white/75 backdrop-blur-md">
                <div className="min-w-0 pr-3">
                  <h3 className="type-heading font-black text-slate-950 text-base truncate">{title}</h3>
                  {subtitle && <p className="text-xs text-slate-500 mt-0.5 truncate">{subtitle}</p>}
                </div>
                <button
                  type="button"
                  onClick={onClose}
                  aria-label="Close drawer"
                  className="tactile w-8 h-8 rounded-full bg-slate-200/80 hover:bg-slate-300/80 font-bold flex items-center justify-center text-slate-700 shrink-0"
                >
                  ✕
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-5 space-y-3">{children}</div>

              {footer && (
                <div className="p-4 border-t border-slate-200/70 bg-white/80 backdrop-blur-md">{footer}</div>
              )}
            </motion.div>
          </div>
        </div>
      )}
    </AnimatePresence>
  )
}
