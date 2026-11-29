import { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, rupees } from '../lib/api'
import type { Campaign, CampaignPatch } from '../lib/types'
import { SPRING_CRISP } from './FluidUI'

interface CurvePoint {
  reserved_units: number
  fulfilled_units: number
  net_contribution_paise: number
}

interface SimResult {
  contribution_paise: number
  break_even_units: number
  buffered_target_units: number
  reservations_for_break_even: number
  reservations_for_target: number
  stress_table: { units: number; net_after_cancellations_paise: number; fulfilled_units: number }[]
  curve: CurvePoint[]
}

interface Props {
  campaign: Campaign
  busy: string | null
  onSave: (patch: CampaignPatch, label: string) => void
}

/** Live what-if: every number comes from POST /api/economics/simulate (pure Python, integer paise). */
export default function WhatIfStudio({ campaign, busy, onSave }: Props) {
  // Slider values are whole rupees / whole percent; converted to paise for the API.
  const [price, setPrice] = useState(Math.round(campaign.target_price_paise / 100))
  const [cost, setCost] = useState(Math.round(campaign.cost_price_paise / 100))
  const [fixed, setFixed] = useState(Math.round(campaign.fixed_cost_paise / 100))
  const [cancel, setCancel] = useState(0)
  const [verified, setVerified] = useState(campaign.costs_verified)
  const [sim, setSim] = useState<SimResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Reset sliders when a different campaign (or a new version) is selected.
  useEffect(() => {
    setPrice(Math.round(campaign.target_price_paise / 100))
    setCost(Math.round(campaign.cost_price_paise / 100))
    setFixed(Math.round(campaign.fixed_cost_paise / 100))
    setVerified(campaign.costs_verified)
  }, [campaign.id, campaign.version]) // eslint-disable-line react-hooks/exhaustive-deps

  const reserved = campaign.reserved_units
  const curveMax = Math.max(80, campaign.max_units, reserved)

  // Fast debounced simulate call; aborts stale requests so fast slider drags never show old numbers.
  const ctrl = useRef<AbortController | null>(null)
  useEffect(() => {
    if (price <= cost) {
      setSim(null)
      setError('Price must be higher than the variable cost.')
      return
    }
    const t = window.setTimeout(async () => {
      ctrl.current?.abort()
      ctrl.current = new AbortController()
      try {
        const data = await api<SimResult>('/api/economics/simulate', {
          body: {
            price_paise: price * 100,
            variable_cost_paise: cost * 100,
            fixed_cost_paise: fixed * 100,
            buffer_pct: 0.2,
            cancellation_pct: cancel,
            units_list: [reserved],
            curve_max_units: curveMax,
          },
          signal: ctrl.current.signal,
        })
        setSim(data)
        setError(null)
      } catch (e: any) {
        if (e.name !== 'AbortError') setError(e.message)
      }
    }, 120)
    return () => window.clearTimeout(t)
  }, [price, cost, fixed, cancel, reserved, curveMax])

  const dirty =
    price * 100 !== campaign.target_price_paise ||
    cost * 100 !== campaign.cost_price_paise ||
    fixed * 100 !== campaign.fixed_cost_paise ||
    verified !== campaign.costs_verified
  const atCurrent = sim?.stress_table[0]

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div className="lg:col-span-5 surface-card rounded-2xl p-5 sm:p-6 space-y-5">
        <div>
          <h3 className="type-heading font-black text-base text-slate-950">What-if</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {campaign.title} · v{campaign.version}. Drag to explore. Nothing changes until you save.
          </p>
        </div>
        <Slider label="Price" value={price} min={100} max={999} step={1} fmt={(v) => `₹${v}`} onChange={setPrice} />
        <Slider label="Variable cost (blank + print)" value={cost} min={50} max={700} step={1} fmt={(v) => `₹${v}`} onChange={setCost} />
        <Slider label="Fixed cost (screens, setup)" value={fixed} min={0} max={20000} step={100} fmt={(v) => `₹${v.toLocaleString('en-IN')}`} onChange={setFixed} />
        <Slider label="Expected cancellations" value={cancel} min={0} max={50} step={1} fmt={(v) => `${v}%`} onChange={setCancel} />
        <label className="flex items-center gap-2.5 text-xs font-semibold text-slate-700 cursor-pointer py-1">
          <input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} className="h-4 w-4 accent-[#00b9f5] rounded" />
          I've checked these costs with my supplier
        </label>
        <div className="flex items-center gap-3 pt-3 border-t border-slate-100">
          <button
            disabled={!dirty || !!busy || price <= cost}
            onClick={() =>
              onSave(
                { target_price_paise: price * 100, cost_price_paise: cost * 100, fixed_cost_paise: fixed * 100, costs_verified: verified },
                'Pricing saved',
              )
            }
            className="tactile px-4 py-2.5 rounded-xl btn-primary font-bold text-xs shadow-sm"
          >
            {busy === 'save' ? 'Saving…' : 'Save to campaign'}
          </button>
          <span className="text-[11px] text-slate-400 leading-snug">
            {dirty ? 'Saving creates a new version and re-runs the launch gate.' : 'Matches the saved campaign.'}
          </span>
        </div>
        <p className="text-[11px] text-slate-400">Cancellation % is for exploring only and isn't saved.</p>
      </div>

      <div className="lg:col-span-7 space-y-4">
        <AnimatePresence>
          {error && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={SPRING_CRISP}
              className="bg-red-50 border border-red-200 text-red-800 text-xs font-semibold p-3 rounded-xl"
            >
              {error}
            </motion.div>
          )}
        </AnimatePresence>
        {sim && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <Stat label="Contribution / unit" value={rupees(sim.contribution_paise)} />
              <Stat label="Break-even" value={`${sim.break_even_units} units`} sub={cancel ? `${sim.reservations_for_break_even} reservations` : undefined} />
              <Stat label="Target (+20%)" value={`${sim.buffered_target_units} units`} sub={cancel ? `${sim.reservations_for_target} reservations` : undefined} />
              <Stat
                label={`At ${reserved} reserved`}
                value={atCurrent ? rupees(atCurrent.net_after_cancellations_paise) : '–'}
                sub={atCurrent && cancel ? `${atCurrent.fulfilled_units} fulfilled` : undefined}
                tone={atCurrent ? (atCurrent.net_after_cancellations_paise >= 0 ? 'good' : 'bad') : undefined}
              />
            </div>
            <div className="surface-card rounded-2xl p-4 sm:p-5">
              <div className="flex items-baseline justify-between mb-2">
                <h4 className="type-heading text-sm font-bold text-slate-900">Profit vs reservations</h4>
                <span className="text-[11px] text-slate-400">net of fixed cost{cancel ? ` and ${cancel}% cancellations` : ''}</span>
              </div>
              <ProfitChart curve={sim.curve} breakEven={sim.reservations_for_break_even} current={reserved} />
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function Slider(p: { label: string; value: number; min: number; max: number; step: number; fmt: (v: number) => string; onChange: (v: number) => void }) {
  const pct = Math.max(0, Math.min(100, ((p.value - p.min) / Math.max(1, p.max - p.min)) * 100))
  return (
    <div>
      <div className="flex justify-between text-xs font-bold text-slate-700 mb-1.5">
        <span>{p.label}</span>
        <span className="text-slate-950 text-sm tabular-nums">{p.fmt(p.value)}</span>
      </div>
      <input
        type="range"
        min={p.min}
        max={p.max}
        step={p.step}
        value={p.value}
        onChange={(e) => p.onChange(Number(e.target.value))}
        className="apple-slider w-full"
        style={{ background: `linear-gradient(to right, #00b9f5 0%, #00b9f5 ${pct}%, #e2e8f0 ${pct}%, #e2e8f0 100%)` }}
        aria-label={p.label}
      />
    </div>
  )
}

function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'good' | 'bad' }) {
  return (
    <div className="surface-card p-3.5 rounded-2xl">
      <div className="type-micro text-[10px] font-bold uppercase text-slate-400">{label}</div>
      <div className="flex items-center gap-1 mt-1">
        {tone && (
          <span aria-hidden className={`text-xs ${tone === 'good' ? 'text-emerald-600' : 'text-red-600'}`}>
            {tone === 'good' ? '▲' : '▼'}
          </span>
        )}
        <span className="text-base font-black text-slate-950 tabular-nums">{value}</span>
      </div>
      {sub && <div className="text-[10px] text-slate-500 mt-0.5 tabular-nums">{sub}</div>}
    </div>
  )
}

const W = 640
const H = 220
const PAD = { l: 56, r: 12, t: 12, b: 28 }

function ProfitChart({ curve, breakEven, current }: { curve: CurvePoint[]; breakEven: number; current: number }) {
  const [hover, setHover] = useState<CurvePoint | null>(null)
  const { x, y, maxX, ticksY, path } = useMemo(() => {
    const maxX = curve[curve.length - 1]?.reserved_units || 1
    const vals = curve.map((p) => p.net_contribution_paise)
    const lo = Math.min(0, ...vals)
    const hi = Math.max(0, ...vals)
    const span = hi - lo || 1
    const x = (u: number) => PAD.l + (u / maxX) * (W - PAD.l - PAD.r)
    const y = (v: number) => PAD.t + (1 - (v - lo) / span) * (H - PAD.t - PAD.b)
    const ticksY = [lo, 0, hi].filter((v, i, a) => a.indexOf(v) === i)
    const path = curve.map((p, i) => `${i ? 'L' : 'M'}${x(p.reserved_units).toFixed(1)},${y(p.net_contribution_paise).toFixed(1)}`).join(' ')
    return { x, y, maxX, ticksY, path }
  }, [curve])

  const nearest = (u: number) => curve.reduce((best, p) => (Math.abs(p.reserved_units - u) < Math.abs(best.reserved_units - u) ? p : best), curve[0])
  const zeroY = y(0)
  const curPoint = nearest(Math.min(current, maxX))

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-auto select-none"
        role="img"
        aria-label={`Profit versus reservations. Break-even at ${breakEven} reservations.`}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
          const sx = ((e.clientX - rect.left) / rect.width) * W
          const u = ((sx - PAD.l) / (W - PAD.l - PAD.r)) * maxX
          setHover(nearest(Math.max(0, Math.min(maxX, u))))
        }}
      >
        {/* loss / profit zones (status, labelled in text) */}
        <rect x={PAD.l} y={PAD.t} width={W - PAD.l - PAD.r} height={Math.max(0, zeroY - PAD.t)} fill="#ecfdf5" rx={4} />
        <rect x={PAD.l} y={zeroY} width={W - PAD.l - PAD.r} height={Math.max(0, H - PAD.b - zeroY)} fill="#fef2f2" rx={4} />
        {/* Line rises left->right, so top-left and bottom-right stay clear of it. */}
        <text x={PAD.l + 6} y={PAD.t + 12} className="fill-slate-500" fontSize="10" fontWeight="700">PROFIT</text>
        <text x={W - PAD.r - 4} y={H - PAD.b - 4} textAnchor="end" className="fill-slate-500" fontSize="10" fontWeight="700">LOSS</text>

        {/* axes */}
        {ticksY.map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} stroke={v === 0 ? '#94a3b8' : '#e2e8f0'} strokeWidth={1} />
            <text x={PAD.l - 6} y={y(v) + 3} textAnchor="end" fontSize="10" className="fill-slate-500">{rupees(v)}</text>
          </g>
        ))}
        {[0, Math.round(maxX / 2), maxX].map((u) => (
          <text key={u} x={x(u)} y={H - 8} textAnchor="middle" fontSize="10" className="fill-slate-500">{u}</text>
        ))}

        {/* break-even + current markers, direct-labelled */}
        {breakEven <= maxX && (
          <g>
            <line x1={x(breakEven)} x2={x(breakEven)} y1={PAD.t} y2={H - PAD.b} stroke="#64748b" strokeDasharray="3 3" />
            <text x={x(breakEven) + 4} y={PAD.t + 24} fontSize="10" fontWeight="700" className="fill-slate-700">break-even {breakEven}</text>
          </g>
        )}

        <path d={path} fill="none" stroke="#00b9f5" strokeWidth={2.5} strokeLinejoin="round" strokeLinecap="round" />

        <motion.circle
          animate={{ cx: x(curPoint.reserved_units), cy: y(curPoint.net_contribution_paise) }}
          transition={SPRING_CRISP}
          r={5}
          fill="#0f172a"
          stroke="#fff"
          strokeWidth={2}
        />
        <text x={x(curPoint.reserved_units) - 6} y={y(curPoint.net_contribution_paise) - 10} textAnchor="end" fontSize="10" fontWeight="700" className="fill-slate-900">
          now: {current}
        </text>

        {hover && (
          <g pointerEvents="none">
            <line x1={x(hover.reserved_units)} x2={x(hover.reserved_units)} y1={PAD.t} y2={H - PAD.b} stroke="#0f172a" strokeOpacity={0.22} />
            <circle cx={x(hover.reserved_units)} cy={y(hover.net_contribution_paise)} r={4.5} fill="#00b9f5" stroke="#fff" strokeWidth={2} />
          </g>
        )}
      </svg>
      <AnimatePresence>
        {hover && (
          <motion.div
            initial={{ opacity: 0, scale: 0.94 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.94 }}
            transition={{ duration: 0.12 }}
            className="absolute top-1 pointer-events-none glass-toast text-white text-[11px] rounded-xl px-3 py-1.5 tabular-nums"
            style={{ left: `${(x(hover.reserved_units) / W) * 100}%`, transform: 'translateX(-50%)' }}
          >
            <div className="font-bold">{hover.reserved_units} reserved</div>
            {hover.fulfilled_units !== hover.reserved_units && <div>{hover.fulfilled_units} fulfilled</div>}
            <div>{rupees(hover.net_contribution_paise)}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
