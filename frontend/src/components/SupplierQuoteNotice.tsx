import { useCallback, useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, rupees } from '../lib/api'
import { SPRING_MOMENTUM } from './FluidUI'

/** Supplier quote + what the batch earns at that rate (backend engine/supplier_quote.py). */
export interface SupplierQuote {
  id: number
  campaign_id: number
  supplier_name: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  units: number
  unit_quote_paise: number
  planned_unit_cost_paise: number
  quote_total_paise: number
  revenue_paise: number
  fixed_cost_paise: number
  profit_paise: number
  planned_profit_paise: number
  profit_change_paise: number
  margin_bps: number
  approvable: boolean
  verdict: string
}

const pct = (bps: number) => `${(bps / 100).toFixed(1)}%`
const signed = (paise: number) => `${paise >= 0 ? '+' : '−'}${rupees(Math.abs(paise))}`

/**
 * After launch: the supplier's reply to the blank-stock order arrives as a notification with the
 * rate, total and the profit at that rate; the merchant approves or rejects it.
 * The reply is simulated in the demo (ENV=MOCK); nothing is sent and no money moves.
 */
export default function SupplierQuoteNotice({ campaignId, merchantId }: { campaignId: number; merchantId: number }) {
  const [quote, setQuote] = useState<SupplierQuote | null>(null)
  const [disabled, setDisabled] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [toastOpen, setToastOpen] = useState(false)
  const base = `/api/campaigns/${campaignId}/supplier-quote`

  useEffect(() => {
    let cancelled = false
    api<SupplierQuote | null>(base, { merchantId })
      .then((q) => !cancelled && setQuote(q))
      .catch((e) => !cancelled && e.status === 400 && setDisabled(true)) // feature switched off
    return () => {
      cancelled = true
    }
  }, [base, merchantId])

  const run = useCallback(async (key: string, fn: () => Promise<void>) => {
    setBusy(key)
    setError(null)
    try {
      await fn()
    } catch (e: any) {
      setError(e.message || 'Something went wrong')
    } finally {
      setBusy(null)
    }
  }, [])

  const simulate = () =>
    run('simulate', async () => {
      // A short pause so it feels like a reply arriving, not an instant calculation
      await new Promise((r) => window.setTimeout(r, 900))
      const q = await api<SupplierQuote>(`${base}/simulate`, { method: 'POST', merchantId })
      setQuote(q)
      setToastOpen(q.status === 'PENDING')
      chime()
    })

  const decide = (approve: boolean) =>
    run(approve ? 'approve' : 'reject', async () => {
      if (!quote) return
      const q = await api<SupplierQuote>(`${base}/${quote.id}/decision`, { method: 'POST', body: { approve }, merchantId })
      setQuote(q)
      setToastOpen(false)
    })

  if (disabled) return null

  return (
    <>
      <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <p className="font-bold text-slate-900">Supplier's quote</p>
          <StatusPill status={quote?.status} waiting={busy === 'simulate'} />
        </div>

        {!quote && (
          <p className="text-slate-500">
            Send the order on WhatsApp. When the supplier replies with a rate, you'll get a notification showing your profit at that rate.
          </p>
        )}
        {quote && <QuoteFigures q={quote} />}

        {error && <p className="text-red-700 font-semibold">{error}</p>}

        <div className="flex flex-wrap gap-2">
          {quote?.status === 'PENDING' && (
            <DecisionButtons q={quote} busy={busy} onDecide={decide} />
          )}
          {(!quote || quote.status === 'REJECTED') && (
            <button
              onClick={simulate}
              disabled={!!busy}
              className="tactile px-3 py-1.5 rounded-lg text-[11px] font-bold border border-dashed border-slate-400 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {busy === 'simulate' ? 'Waiting for supplier…' : quote ? '↻ Demo: ask for a better rate' : '📩 Demo: simulate supplier reply'}
            </button>
          )}
        </div>
      </div>

      {/* Floating notification */}
      <AnimatePresence>
        {toastOpen && quote && quote.status === 'PENDING' && (
          <motion.div
            role="alertdialog"
            aria-label="Supplier quote received"
            initial={{ opacity: 0, x: 40, scale: 0.96 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: 40, scale: 0.96 }}
            transition={SPRING_MOMENTUM}
            className="fixed z-50 top-20 right-3 left-3 sm:left-auto sm:w-[380px] rounded-2xl p-[1px] bg-gradient-to-br from-sky-300 via-white to-indigo-300 shadow-[0_24px_60px_-20px_rgba(37,99,235,0.5)]"
          >
            <div className="rounded-2xl bg-white/95 backdrop-blur-xl p-4 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-wider text-sky-700">📩 New notification · demo</p>
                  <p className="mt-0.5 text-sm font-black text-slate-950">Supplier quote received</p>
                  <p className="text-[11px] text-slate-500">{quote.supplier_name}</p>
                </div>
                <button
                  onClick={() => setToastOpen(false)}
                  className="tactile text-slate-400 hover:text-slate-700 px-1.5 rounded-md"
                  aria-label="Close notification"
                >
                  ✕
                </button>
              </div>
              <div className="mt-3">
                <QuoteFigures q={quote} />
              </div>
              <div className="mt-3 flex gap-2">
                <DecisionButtons q={quote} busy={busy} onDecide={decide} />
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

function QuoteFigures({ q }: { q: SupplierQuote }) {
  const better = q.profit_change_paise >= 0
  return (
    <div className="space-y-2">
      <p className="text-slate-700">
        <strong className="text-slate-950 tabular-nums">{rupees(q.unit_quote_paise)}</strong> per unit for{' '}
        <strong className="tabular-nums">{q.units}</strong> units ={' '}
        <strong className="text-slate-950 tabular-nums">{rupees(q.quote_total_paise)}</strong>
        <span className="text-slate-500"> (planned {rupees(q.planned_unit_cost_paise)}/unit)</span>
      </p>
      <div className="grid grid-cols-3 gap-2 text-center">
        <Fig label="Profit at this rate" value={rupees(q.profit_paise)} strong tone={q.approvable ? 'good' : 'bad'} />
        <Fig label="vs plan" value={signed(q.profit_change_paise)} tone={better ? 'good' : 'warn'} />
        <Fig label="Margin" value={pct(q.margin_bps)} />
      </div>
      <p className={`leading-snug ${q.approvable ? 'text-slate-600' : 'text-red-700 font-semibold'}`}>{q.verdict}</p>
    </div>
  )
}

function DecisionButtons({ q, busy, onDecide }: { q: SupplierQuote; busy: string | null; onDecide: (approve: boolean) => void }) {
  return (
    <>
      <button
        onClick={() => onDecide(true)}
        disabled={!!busy || !q.approvable}
        title={q.approvable ? '' : 'This rate loses money'}
        className="btn-primary tactile px-4 py-2 rounded-xl text-xs font-bold disabled:opacity-50"
      >
        {busy === 'approve' ? 'Approving…' : `Approve ${rupees(q.quote_total_paise)}`}
      </button>
      <button
        onClick={() => onDecide(false)}
        disabled={!!busy}
        className="tactile px-4 py-2 rounded-xl text-xs font-bold border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50"
      >
        {busy === 'reject' ? 'Rejecting…' : 'Reject'}
      </button>
    </>
  )
}

function Fig({ label, value, strong, tone }: { label: string; value: string; strong?: boolean; tone?: 'good' | 'bad' | 'warn' }) {
  const color = tone === 'good' ? 'text-emerald-700' : tone === 'bad' ? 'text-red-700' : tone === 'warn' ? 'text-amber-700' : 'text-slate-900'
  return (
    <div className="rounded-lg bg-white border border-slate-200/80 px-2 py-1.5">
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className={`tabular-nums ${strong ? 'font-black' : 'font-bold'} ${color}`}>{value}</div>
    </div>
  )
}

function StatusPill({ status, waiting }: { status?: SupplierQuote['status']; waiting?: boolean }) {
  if (waiting) return <span className="text-[10px] font-bold text-sky-700 bg-sky-50 border border-sky-200 px-2 py-0.5 rounded-full animate-pulse">Waiting…</span>
  if (!status) return <span className="text-[10px] font-bold text-slate-500 bg-white border border-slate-200 px-2 py-0.5 rounded-full">No reply yet</span>
  const map = {
    PENDING: ['Needs your approval', 'text-amber-800 bg-amber-50 border-amber-200'],
    APPROVED: ['✓ Approved', 'text-emerald-800 bg-emerald-50 border-emerald-200'],
    REJECTED: ['Rejected', 'text-slate-600 bg-slate-100 border-slate-200'],
  } as const
  const [label, cls] = map[status]
  return <span className={`text-[10px] font-bold border px-2 py-0.5 rounded-full ${cls}`}>{label}</span>
}

/** Short two-note chime for the incoming notification (no-op if audio is unavailable). */
function chime() {
  try {
    const Ctx = window.AudioContext || (window as any).webkitAudioContext
    if (!Ctx) return
    const ctx = new Ctx()
    const now = ctx.currentTime
    ;[660, 990].forEach((f, i) => {
      const o = ctx.createOscillator()
      const g = ctx.createGain()
      o.frequency.value = f
      g.gain.setValueAtTime(0.0001, now + i * 0.1)
      g.gain.exponentialRampToValueAtTime(0.18, now + i * 0.1 + 0.02)
      g.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.1 + 0.3)
      o.connect(g).connect(ctx.destination)
      o.start(now + i * 0.1)
      o.stop(now + i * 0.1 + 0.35)
    })
    window.setTimeout(() => ctx.close(), 800)
  } catch {
    /* audio blocked */
  }
}
