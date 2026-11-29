import { useState } from 'react'
import { api, MITRA_DASHBOARD_URL, rupees } from '../lib/api'
import type { MitraDrop } from '../lib/types'
import { SwipeableDrawer } from './FluidUI'

const SIZES = ['S', 'M', 'L', 'XL', 'XXL'] as const

interface Props {
  drop: MitraDrop | null
  onClose: () => void
  onReserved: () => void
}

export default function MitraDropSheet({ drop, onClose, onReserved }: Props) {
  const [size, setSize] = useState<string>('M')
  const [units, setUnits] = useState(2)
  const [name, setName] = useState('Riya Deshmukh')
  const [phone, setPhone] = useState('9876501234')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [voucher, setVoucher] = useState<{
    voucher_code: string
    deposit_paid_paise: number
    units_reserved: number
    is_paid: boolean
  } | null>(null)

  const reserve = async () => {
    if (!drop) return
    setBusy(true)
    setError(null)
    try {
      const res = await api<any>(`/api/mitra/drops/${drop.slug}/reserve`, {
        body: {
          customer_name: name.trim(),
          customer_phone: phone.trim(),
          units,
          size,
          idempotency_key: `ml_drop_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
          consent: true,
        },
      })
      setVoucher(res)
      onReserved()
    } catch (e: any) {
      setError(e.message || 'Reservation failed')
    } finally {
      setBusy(false)
    }
  }

  const payToken = async () => {
    if (!drop || !voucher) return
    setBusy(true)
    setError(null)
    try {
      const paid = await api<any>(`/api/mitra/drops/${drop.slug}/reservations/${voucher.voucher_code}/pay`, {
        body: { event_id: `EVT-ML-DROP-${voucher.voucher_code}` },
      })
      setVoucher(paid)
      onReserved()
    } catch (e: any) {
      setError(e.message || 'Payment simulation failed')
    } finally {
      setBusy(false)
    }
  }

  const resetAndClose = () => {
    setVoucher(null)
    setError(null)
    onClose()
  }

  return (
    <SwipeableDrawer
      open={!!drop}
      onClose={resetAndClose}
      title={drop ? drop.title : ''}
      subtitle={drop ? `Synced from Paytm Mitra · ${drop.local_shop_name || drop.merchant_name}` : undefined}
    >
      {drop && (
        <div className="space-y-4">
          <div className="bg-gradient-to-br from-[#002970] via-[#0045A5] to-[#00BAF2] text-white rounded-2xl p-4 space-y-2.5 shadow-md">
            {drop.image_url && (
              <div className="h-36 rounded-xl overflow-hidden border border-white/20 shadow-inner">
                <img src={drop.image_url} alt={drop.item_name} className="w-full h-full object-cover" />
              </div>
            )}
            <div className="flex items-center justify-between text-[11px] font-bold text-sky-200">
              <span className="bg-white/15 px-2 py-0.5 rounded-full">PRE-ORDER BATCH</span>
              <span className="tabular-nums font-black">{drop.spots_left} of {drop.total_spots} spots left</span>
            </div>
            <div className="text-lg font-black">{drop.item_name}</div>
            <div className="flex items-baseline gap-2.5 tabular-nums">
              <span className="text-2xl font-black">{rupees(drop.target_price_paise)}</span>
              {drop.base_price_paise > drop.target_price_paise && (
                <span className="text-xs line-through text-sky-200/70">{rupees(drop.base_price_paise)}</span>
              )}
              <span className="text-xs bg-white/20 px-2 py-0.5 rounded-full font-bold">
                {rupees(drop.voucher_deposit_paise)} token/unit
              </span>
            </div>
            {drop.guarantee && (
              <p className="text-[11px] text-sky-100 leading-relaxed bg-white/10 p-2.5 rounded-xl border border-white/15">
                🛡️ <strong>100% Paytm Auto-Refund Guarantee</strong> if target ({drop.guarantee.target_units} bookings) isn't reached. {drop.guarantee.paid_units} confirmed so far.
              </p>
            )}
          </div>

          {!voucher ? (
            <div className="space-y-3.5">
              <div>
                <div className="text-xs font-bold text-slate-700 mb-1.5">Size</div>
                <div className="grid grid-cols-5 gap-2">
                  {SIZES.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setSize(s)}
                      className={`tactile py-2 text-xs font-bold rounded-xl border ${
                        size === s ? 'bg-slate-950 text-white border-slate-950' : 'bg-white text-slate-700 border-slate-300'
                      }`}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs font-bold text-slate-700 mb-1.5">Quantity</div>
                <div className="inline-flex items-center border border-slate-300 rounded-xl overflow-hidden bg-white">
                  <button type="button" onClick={() => setUnits((u) => Math.max(1, u - 1))} className="tactile px-3.5 py-2 bg-slate-50 font-bold">−</button>
                  <span className="px-4 font-bold text-sm tabular-nums">{units}</span>
                  <button type="button" onClick={() => setUnits((u) => Math.min(5, drop.spots_left, u + 1))} className="tactile px-3.5 py-2 bg-slate-50 font-bold">+</button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your name"
                  className="px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]"
                />
                <input
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="Mobile"
                  className="px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5] tabular-nums"
                />
              </div>

              {error && <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-3 rounded-xl">{error}</div>}

              <button
                onClick={reserve}
                disabled={busy || !drop.is_active || drop.spots_left < 1}
                className="tactile w-full py-3.5 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] hover:opacity-95 text-white font-black text-sm shadow-md disabled:opacity-50"
              >
                {busy ? 'Reserving on Paytm Mitra…' : `Reserve ${units} Units · Pay ${rupees(drop.voucher_deposit_paise * units)} Token`}
              </button>
            </div>
          ) : !voucher.is_paid ? (
            <div className="surface-card rounded-2xl p-4 space-y-3 text-center">
              <div className="text-xs font-bold text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-2">
                Hold created on Paytm Mitra ({voucher.voucher_code}) · Awaiting Mock UPI Token
              </div>
              <div className="text-2xl font-black text-slate-950 tabular-nums">{rupees(voucher.deposit_paid_paise)}</div>
              {error && <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-2.5 rounded-xl">{error}</div>}
              <button
                onClick={payToken}
                disabled={busy}
                className="tactile w-full py-3 rounded-xl bg-[#00b9f5] hover:bg-[#00a3d9] text-slate-950 font-black text-sm"
              >
                {busy ? 'Confirming…' : `Simulate Paytm UPI Success · ${rupees(voucher.deposit_paid_paise)}`}
              </button>
            </div>
          ) : (
            <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-4 text-center space-y-2">
              <div className="text-2xl">✅</div>
              <div className="font-black text-emerald-950">Booked & Synced with Paytm Mitra!</div>
              <div className="text-xs text-emerald-800 font-mono font-bold">{voucher.voucher_code}</div>
              <p className="text-[11px] text-emerald-700">
                Your paid reservation now counts directly toward the merchant's Paytm Mitra Launch Gate & Soundbox!
              </p>
            </div>
          )}

          <div className="pt-2 border-t border-slate-100 text-center">
            <a
              href={`${MITRA_DASHBOARD_URL}/c/${drop.slug}`}
              target="_blank"
              rel="noreferrer"
              className="text-xs font-bold text-[#0077b6] hover:underline"
            >
              Open full bilingual Mitra storefront ↗
            </a>
          </div>
        </div>
      )}
    </SwipeableDrawer>
  )
}
