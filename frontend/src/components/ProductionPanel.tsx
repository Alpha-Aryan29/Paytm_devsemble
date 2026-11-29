import SupplierQuoteNotice from './SupplierQuoteNotice'
import { useEffect, useState } from 'react'
import { api, rupees } from '../lib/api'
import { sizeSummary } from '../lib/sizes'

interface Task {
  task_type: string
  label: string
  start_date: string
  units: number
  details: string
}

interface PlanData {
  paid_units: number
  capacity_per_day: number
  total_batches: number
  start_date: string
  end_date: string
  tasks: Task[]
  total_material_cost_paise: number
  supplier: {
    total_units: number
    sizes: Record<string, number>
    unsized_units: number
    needed_by: string
    message: string
    message_source: string
    whatsapp_url: string
  } | null
  report: Record<string, number>
}

const fmtDate = (iso: string) => new Date(iso + 'T00:00:00').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })

const TASK_ICON: Record<string, string> = {
  ORDER_BLANKS: '📦',
  DESIGN_PROOF: '🎨',
  PRINT_BATCH: '🖨️',
  QC: '🔍',
  PICKUP_READY: '🛍️',
}

/** Shown after launch: production plan, supplier order message and contribution report (all from engine/). */
export default function ProductionPanel({ campaignId, merchantId, refreshKey }: { campaignId: number; merchantId: number; refreshKey: string }) {
  const [data, setData] = useState<PlanData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let cancelled = false
    api<PlanData>(`/api/campaigns/${campaignId}/production-plan`, { merchantId })
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e) => !cancelled && setError(e.message))
    return () => {
      cancelled = true
    }
  }, [campaignId, merchantId, refreshKey])

  if (error) return <div className="bg-amber-50 border border-amber-200 text-amber-900 text-xs p-3 rounded-xl">{error}</div>
  if (!data) return <div className="text-xs text-slate-400">Building production plan…</div>

  const r = data.report
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(data.supplier!.message)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      /* clipboard blocked: the text is selectable */
    }
  }

  return (
    <div className="space-y-6">
      {/* Contribution report */}
      <div className="surface-card rounded-2xl p-5 sm:p-6">
        <h3 className="type-heading font-black text-base text-slate-950 mb-3">Contribution report</h3>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <Stat label="Paid units" value={`${r.paid_units}`} />
          <Stat label="Revenue" value={rupees(r.revenue_paise)} sub={`${rupees(r.variable_cost_paise)} variable + ${rupees(r.fixed_cost_paise)} fixed`} />
          <Stat label="Net contribution" value={rupees(r.net_contribution_paise)} strong />
          <Stat label="Tokens collected (demo)" value={rupees(r.tokens_collected_paise)} sub={`${rupees(r.balance_due_at_pickup_paise)} due at pickup`} />
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        {/* Supplier message */}
        {data.supplier && (
          <div className="surface-card rounded-2xl p-5 sm:p-6 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="type-heading font-black text-base text-slate-950">Supplier order</h3>
              <span className="text-[10px] font-bold text-slate-500 bg-slate-100 px-2.5 py-0.5 rounded-full">
                {data.supplier.message_source === 'ai' ? 'Wording polished by AI · numbers from engine' : 'Computed by engine'}
              </span>
            </div>
            <div className="text-xs text-slate-600">
              <strong className="text-slate-900 tabular-nums">{data.supplier.total_units} blanks</strong> · {sizeSummary(data.supplier.sizes)}
              {data.supplier.unsized_units > 0 && <span className="text-amber-700"> · {data.supplier.unsized_units} size TBC</span>}
              {' · '}needed by <strong className="text-slate-900">{fmtDate(data.supplier.needed_by)}</strong>
            </div>
            <pre className="whitespace-pre-wrap text-xs bg-[#e7ffdb] border border-emerald-200/80 rounded-xl p-3.5 font-sans text-slate-900 leading-relaxed">{data.supplier.message}</pre>
            <div className="flex gap-2">
              <button onClick={copy} className="tactile px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-300/90 bg-white hover:bg-slate-50">
                {copied ? '✓ Copied' : 'Copy message'}
              </button>
              <a href={data.supplier.whatsapp_url} target="_blank" rel="noreferrer"
                className="tactile px-3.5 py-2 rounded-xl text-xs font-bold bg-[#25D366] text-white hover:bg-[#1ebe5a] shadow-sm">
                Send on WhatsApp
              </a>
            </div>
            <SupplierQuoteNotice campaignId={campaignId} merchantId={merchantId} />
          </div>
        )}

        {/* Production timeline */}
        <div className="surface-card rounded-2xl p-5 sm:p-6">
          <div className="flex items-baseline justify-between mb-3.5">
            <h3 className="type-heading font-black text-base text-slate-950">Production plan</h3>
            <span className="text-[11px] text-slate-500 tabular-nums">{data.capacity_per_day}/day · {data.total_batches} print batch{data.total_batches > 1 ? 'es' : ''}</span>
          </div>
          <ol className="relative border-l border-slate-200 ml-2.5 space-y-3.5">
            {data.tasks.map((t, i) => (
              <li key={i} className="ml-4">
                <span className="absolute -left-2.5 flex items-center justify-center w-5 h-5 rounded-full bg-white border border-slate-200 shadow-sm text-[11px]" aria-hidden>
                  {TASK_ICON[t.task_type] || '•'}
                </span>
                <div className="text-[11px] font-bold text-slate-500">{fmtDate(t.start_date)}</div>
                <div className="text-xs font-bold text-slate-950">{t.label}</div>
                <div className="text-[11px] text-slate-500">{t.details}</div>
              </li>
            ))}
          </ol>
          <div className="text-[11px] text-slate-500 mt-4 pt-3 border-t border-slate-100 tabular-nums">
            Material cost: <strong className="text-slate-900">{rupees(data.total_material_cost_paise)}</strong>
          </div>
        </div>
      </div>
    </div>
  )
}

function Stat({ label, value, sub, strong }: { label: string; value: string; sub?: string; strong?: boolean }) {
  return (
    <div className={`p-3.5 rounded-2xl border ${strong ? 'border-emerald-200 bg-emerald-50/90' : 'border-slate-200/80 bg-slate-50/80'}`}>
      <div className="type-micro text-[10px] font-bold uppercase text-slate-500">{label}</div>
      <div className={`text-lg font-black tabular-nums mt-0.5 ${strong ? 'text-emerald-800' : 'text-slate-950'}`}>{value}</div>
      {sub && <div className="text-[10px] text-slate-500 tabular-nums mt-0.5">{sub}</div>}
    </div>
  )
}
