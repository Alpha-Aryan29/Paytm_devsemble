import { AnimatePresence, motion } from 'motion/react'
import { rupees } from '../lib/api'
import LoanOfferCard from './LoanOfferCard'
import type { Campaign, CampaignPatch, ReadinessData, Reservation } from '../lib/types'
import { SPRING_CRISP, SPRING_MOMENTUM } from './FluidUI'

const GATE_ORDER: { key: string; label: string }[] = [
  { key: 'demand', label: 'Demand vs buffered target' },
  { key: 'positive_margin', label: 'Margin per unit' },
  { key: 'cash', label: 'Cash needed vs budget' },
  { key: 'capacity', label: 'Capacity by the deadline' },
  { key: 'costs_verified', label: 'Costs verified' },
]

const LIVE_STATES = ['VALIDATING', 'READY', 'APPROVED']

interface Props {
  campaign: Campaign
  readiness: ReadinessData | null
  reservations: Reservation[]
  busy: string | null
  message: string | null
  lastUpdated: Date | null
  live: boolean
  storefrontUrl: string
  onPublish: () => void
  onLaunch: () => void
  onPatch: (patch: CampaignPatch, label: string) => void
  /** FEATURE_AUTO_REFUND: demo button that treats the booking deadline as reached now. */
  onSimulateDeadline?: () => void
  /** FEATURE_WORKING_CAPITAL: accept the demo advance shown when the cash gate fails. */
  onAcceptLoan?: (amountPaise: number) => void
}

export default function GateChecklist(p: Props) {
  const { campaign: c, readiness: r } = p
  const paid = p.reservations.filter((x) => x.status === 'CONFIRMED' || x.status === 'REDEEMED')
  const tokensPaise = paid.reduce((s, x) => s + x.deposit_paid_paise, 0)
  const isLive = LIVE_STATES.includes(c.state)
  const launched = c.state === 'APPROVED' || c.state === 'IN_PRODUCTION' || c.state === 'FULFILLED'
  const canLaunch = !!r?.is_ready && (c.state === 'VALIDATING' || c.state === 'READY')
  const expired = c.state === 'EXPIRED_REFUNDED'
  const refunded = p.reservations.filter((x) => x.status === 'REFUNDED')
  const refundedPaise = refunded.reduce((s, x) => s + x.deposit_paid_paise, 0)

  return (
    <div className="space-y-6">
      {/* Header: state + primary actions */}
      <div className="surface-card p-5 sm:p-6 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="type-heading text-xl font-black text-slate-950">Launch gate</h2>
            <StateBadge state={c.state} />
            <span className="text-[11px] text-slate-400 tabular-nums">v{c.version}</span>
          </div>
          <p className="text-xs text-slate-500 mt-1">
            {c.title}. Launch unlocks only when every check below passes. All checks run in Python, never the AI.
          </p>
          {isLive && (
            <a href={p.storefrontUrl} target="_blank" rel="noreferrer" className="inline-block mt-1 text-xs font-bold text-[#008ec2] hover:underline break-all">
              Storefront: {p.storefrontUrl} ↗
            </a>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <LiveDot live={p.live} lastUpdated={p.lastUpdated} />
          {(c.state === 'DRAFT' || c.state === 'PAUSED') && (
            <button
              onClick={p.onPublish}
              disabled={!!p.busy}
              className="tactile px-4 py-2.5 rounded-xl bg-slate-900 text-white font-bold text-xs hover:bg-slate-800 disabled:opacity-50 shadow-sm"
            >
              {p.busy === 'publish' ? 'Publishing…' : 'Publish storefront'}
            </button>
          )}
          {!launched && !expired && (
            <button
              onClick={p.onLaunch}
              disabled={!canLaunch || !!p.busy}
              title={canLaunch ? '' : 'Fix the failed checks first'}
              className="tactile px-4 py-2.5 rounded-xl btn-primary font-bold text-xs shadow-sm"
            >
              {p.busy === 'launch' ? 'Launching…' : 'Launch campaign'}
            </button>
          )}
        </div>
      </div>

      {expired && (
        <div className="bg-slate-100 border border-slate-300 text-slate-800 text-xs px-4 py-3 rounded-xl">
          <span className="font-bold">↩️ Deadline passed without the gate passing.</span>{' '}
          Refunded {refunded.length} advance token(s), {rupees(refundedPaise)} in total, through the mock Paytm adapter (ENV=MOCK).
          Nothing was printed, so nothing was lost.
        </div>
      )}

      <AnimatePresence>
        {p.message && (
          <motion.div
            key={p.message}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={SPRING_CRISP}
            className="bg-slate-900 text-white text-xs font-semibold px-4 py-3 rounded-2xl shadow-sm"
          >
            {p.message}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Live numbers */}
      {r && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Tile label="Paid reservations" value={`${r.confirmed_units} units`} sub={`target ${r.buffered_target_units} (break-even ${r.break_even_units})${r.pending_units ? ` · +${r.pending_units} unpaid, not counted` : ''}`} good={r.confirmed_units >= r.buffered_target_units} />
          <Tile label="Capacity by deadline" value={`${r.capacity_units} units`} sub={`${c.production_days} day(s) × ${r.capacity_units / Math.max(1, c.production_days)}/day`} good={r.confirmed_units <= r.capacity_units} />
          <Tile label="Advance tokens (demo)" value={rupees(tokensPaise)} sub={`${paid.length} booking(s)`} />
          <Tile label="Projected contribution" value={rupees(r.projected_margin_paise)} sub={`${rupees(r.unit_contribution_paise)}/unit − fixed ${rupees(c.fixed_cost_paise)}`} good={r.projected_margin_paise >= 0} />
        </div>
      )}

      {/* Checklist */}
      <div className="surface-card rounded-2xl divide-y divide-slate-100">
        {!r && <div className="p-6 text-sm text-slate-400">Checking gates…</div>}
        {r &&
          GATE_ORDER.map(({ key, label }) => {
            const g = r.gates[key]
            if (!g) return null
            return (
              <div key={key} className="p-4 sm:p-5 flex gap-3.5 items-start">
                <motion.span
                  key={`${key}-${g.passed}`}
                  initial={{ scale: 0.78 }}
                  animate={{ scale: 1 }}
                  transition={SPRING_MOMENTUM}
                  className="text-xl leading-none mt-0.5 shrink-0"
                  aria-label={g.passed ? 'passed' : 'failed'}
                >
                  {g.passed ? '✅' : '❌'}
                </motion.span>
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-sm text-slate-950">{label}</div>
                  <div className={`text-xs mt-0.5 ${g.passed ? 'text-slate-500' : 'text-red-700 font-semibold'}`}>
                    {g.passed ? describePass(key, r, c) : g.fix || g.reason}
                  </div>
                  {!g.passed && <GateAction gateKey={key} gate={g} campaign={c} busy={p.busy} onPatch={p.onPatch} storefrontUrl={p.storefrontUrl} />}
                </div>
              </div>
            )
          })}
      </div>

      {p.onAcceptLoan && r?.loan_offer && !launched && !expired && (
        <LoanOfferCard offer={r.loan_offer} busy={p.busy} onAccept={p.onAcceptLoan} />
      )}

      {p.onSimulateDeadline && !launched && !expired && isLive && (
        <details className="bg-white/80 rounded-2xl border border-dashed border-slate-300 p-4 text-xs text-slate-600">
          <summary className="font-bold text-slate-700 cursor-pointer select-none">Demo tools: auto-refund guarantee</summary>
          <p className="mt-2 leading-relaxed">
            At the booking deadline, if the gate has not passed, every paid token is refunded automatically and bookings close.
            This button pretends the deadline is now. It cannot be undone except by resetting the demo.
          </p>
          <button
            disabled={!!p.busy}
            onClick={p.onSimulateDeadline}
            className="tactile mt-2.5 px-3 py-1.5 rounded-xl text-[11px] font-bold border bg-slate-50 border-slate-300 text-slate-800 hover:bg-slate-100 disabled:opacity-50"
          >
            {p.busy === 'expiry' ? 'Checking…' : 'Simulate deadline now'}
          </button>
        </details>
      )}
    </div>
  )
}

function describePass(key: string, r: ReadinessData, c: Campaign): string {
  switch (key) {
    case 'demand':
      return `${r.confirmed_units} paid ≥ ${r.buffered_target_units} needed (break-even ${r.break_even_units} + 20% buffer).`
    case 'positive_margin':
      return `${rupees(c.target_price_paise)} price − ${rupees(c.cost_price_paise)} cost = ${rupees(r.unit_contribution_paise)} per unit.`
    case 'cash':
      return `Needs ${rupees(r.required_cash_paise)} of the ${rupees(r.merchant_budget_paise)} budget.`
    case 'capacity':
      return `${r.confirmed_units} reserved ≤ ${r.capacity_units} you can print in ${c.production_days} day(s).`
    default:
      return 'Price and costs confirmed by you.'
  }
}

function GateAction(props: {
  gateKey: string
  gate: { details: Record<string, any> }
  campaign: Campaign
  busy: string | null
  storefrontUrl: string
  onPatch: (patch: CampaignPatch, label: string) => void
}) {
  const { gateKey, gate, campaign, busy, onPatch } = props
  const btn = 'tactile mt-2.5 mr-2 px-3 py-1.5 rounded-xl text-[11px] font-bold border disabled:opacity-50'
  if (gateKey === 'capacity' && gate.details.suggested_production_days) {
    const days = gate.details.suggested_production_days as number
    const extra = days - campaign.production_days
    return (
      <button disabled={!!busy} className={`${btn} bg-amber-50 border-amber-300 text-amber-900 hover:bg-amber-100`}
        onClick={() => onPatch({ production_days: days }, `Deadline extended by ${extra} day(s)`)}>
        Extend deadline by {extra} day{extra > 1 ? 's' : ''}
      </button>
    )
  }
  if (gateKey === 'costs_verified') {
    return (
      <button disabled={!!busy} className={`${btn} bg-sky-50 border-sky-300 text-sky-900 hover:bg-sky-100`}
        onClick={() => onPatch({ costs_verified: true }, 'Costs marked as verified')}>
        I've checked my costs
      </button>
    )
  }
  if (gateKey === 'cash' && gate.details.suggested_max_units) {
    const cap = gate.details.suggested_max_units as number
    return (
      <button disabled={!!busy} className={`${btn} bg-amber-50 border-amber-300 text-amber-900 hover:bg-amber-100`}
        onClick={() => onPatch({ max_units: cap }, `Reservations capped at ${cap}`)}>
        Cap reservations at {cap}
      </button>
    )
  }
  if (gateKey === 'demand') {
    return (
      <button className={`${btn} bg-emerald-50 border-emerald-300 text-emerald-900 hover:bg-emerald-100`}
        onClick={() => navigator.clipboard?.writeText(props.storefrontUrl)}>
        Copy storefront link
      </button>
    )
  }
  return null
}

function StateBadge({ state }: { state: string }) {
  const map: Record<string, [string, string]> = {
    DRAFT: ['Draft', 'bg-slate-100 text-slate-600 border-slate-200'],
    VALIDATING: ['Live · collecting reservations', 'bg-sky-50 text-sky-800 border-sky-200'],
    READY: ['Ready to launch', 'bg-emerald-50 text-emerald-800 border-emerald-200'],
    APPROVED: ['Launched', 'bg-emerald-600 text-white border-emerald-600'],
    IN_PRODUCTION: ['In production', 'bg-emerald-600 text-white border-emerald-600'],
    PAUSED: ['Paused', 'bg-amber-50 text-amber-800 border-amber-200'],
    EXPIRED_REFUNDED: ['Expired · tokens refunded', 'bg-slate-200 text-slate-700 border-slate-300'],
  }
  const [label, cls] = map[state] || [state, 'bg-slate-100 text-slate-600 border-slate-200']
  return <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full border ${cls}`}>{label}</span>
}

function LiveDot({ live, lastUpdated }: { live: boolean; lastUpdated: Date | null }) {
  if (!live) return null
  return (
    <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-bold text-slate-500 mr-1" title={lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString()}` : ''}>
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
        <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
      </span>
      LIVE
    </span>
  )
}

function Tile({ label, value, sub, good }: { label: string; value: string; sub?: string; good?: boolean }) {
  const tone = good === undefined ? 'text-slate-950' : good ? 'text-emerald-700' : 'text-red-700'
  return (
    <div className="surface-card p-4 rounded-2xl">
      <div className="type-micro text-[10px] font-bold uppercase text-slate-400">{label}</div>
      <div className={`text-lg font-black mt-1 tabular-nums ${tone}`}>{value}</div>
      {sub && <div className="text-[10px] text-slate-500 mt-0.5 tabular-nums">{sub}</div>}
    </div>
  )
}
