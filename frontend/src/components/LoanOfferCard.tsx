import { rupees } from '../lib/api'
import type { LoanOffer } from '../lib/types'

/** FEATURE_WORKING_CAPITAL: demo advance offered when paid demand is proven but cash falls short.
 *  Amounts and eligibility come from backend/app/engine/working_capital.py; nothing is computed here. */
export default function LoanOfferCard({ offer, busy, onAccept }: { offer: LoanOffer; busy?: string | null; onAccept: (amountPaise: number) => void }) {
  return (
    <div className="surface-card relative overflow-hidden rounded-2xl p-5 text-xs text-slate-700">
      <div className="blob w-48 h-48 -top-16 -right-12 bg-sky-300/35" />
      <div className="relative">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-sky-700">Paytm Merchant Finance · demo</p>
          <h3 className="type-heading text-lg font-black text-gradient mt-0.5">
            {offer.eligible ? `Working capital of ${rupees(offer.amount_paise)} available` : 'Working capital not available yet'}
          </h3>
        </div>
        <span className="px-2 py-0.5 rounded-full border border-amber-300 bg-amber-50 text-amber-800 text-[10px] font-bold">ENV=MOCK</span>
      </div>

      <p className="mt-2 leading-relaxed">{offer.reason}</p>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-center">
        <Stat label="Cash short by" value={rupees(offer.shortfall_paise)} />
        <Stat label="Paid order value" value={rupees(offer.pipeline_paise)} />
        <Stat label="Limit (35%)" value={rupees(offer.limit_paise)} />
      </dl>

      {offer.eligible && (
        <button
          disabled={!!busy}
          onClick={() => onAccept(offer.amount_paise)}
          className="btn-primary tactile mt-3 w-full sm:w-auto px-5 py-3 rounded-xl font-bold text-xs disabled:opacity-50"
        >
          {busy === 'loan' ? 'Accepting…' : `Accept demo advance of ${rupees(offer.amount_paise)}`}
        </button>
      )}
      <p className="mt-2 text-[10px] text-slate-500">{offer.disclaimer}</p>
      </div>
    </div>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white/70 backdrop-blur-sm border border-slate-200/80 px-2 py-2">
      <dt className="text-[10px] text-slate-500">{label}</dt>
      <dd className="font-extrabold text-slate-900 tabular-nums">{value}</dd>
    </div>
  )
}
