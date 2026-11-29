import { useEffect, useRef, useState } from 'react'
import QRCode from 'qrcode'
import { api, rupees } from '../lib/api'

export interface ReservationResult {
  reservation_id: number
  voucher_code: string
  customer_name: string
  units_reserved: number
  deposit_paid_paise: number
  status: string
  sizes?: Record<string, number> | null
  is_paid: boolean
  upi_uri?: string | null
  payment_mode: string
  message: string
}

interface Props {
  slug: string
  reservation: ReservationResult
  merchantName: string
  onPaid: (r: ReservationResult) => void
}

/**
 * Mock "Pay with Paytm UPI" screen. Clearly labelled demo: the QR's payee is invalid and the
 * button only fires the backend's MOCK payment event. Never calls a real Paytm API.
 */
export default function UpiTokenPay({ slug, reservation, merchantName, onPaid }: Props) {
  const [qr, setQr] = useState<string | null>(null)
  const [paying, setPaying] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // One event id per reservation, so a retry after a network blip replays instead of paying twice.
  const eventId = useRef(`EVT-UPI-${reservation.voucher_code}-${Math.random().toString(36).slice(2, 8)}`)

  useEffect(() => {
    if (!reservation.upi_uri) return
    QRCode.toDataURL(reservation.upi_uri, { margin: 1, width: 220, color: { dark: '#0f172a', light: '#ffffff' } })
      .then(setQr)
      .catch(() => setQr(null))
  }, [reservation.upi_uri])

  const pay = async () => {
    setPaying(true)
    setError(null)
    try {
      const res = await api<ReservationResult>(
        `/public/campaigns/${slug}/reservations/${reservation.voucher_code}/pay`,
        { body: { event_id: eventId.current } },
      )
      if (!res.is_paid) throw new Error(res.message || 'Payment did not go through. Try again.')
      onPaid(res)
    } catch (e: any) {
      setError(e.message || 'Payment failed. Try again.')
    } finally {
      setPaying(false)
    }
  }

  return (
    <div className="p-5 space-y-4">
      <div className="rounded-2xl border-2 border-[#00b9f5] overflow-hidden">
        <div className="bg-[#002e6e] text-white px-4 py-3 flex items-center justify-between">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-sky-200 font-bold">Pay with</div>
            <div className="font-black text-lg leading-none">
              Paytm <span className="text-[#00b9f5]">UPI</span>
            </div>
          </div>
          <span className="text-[10px] font-black bg-amber-400 text-slate-950 px-2 py-1 rounded">DEMO PAYMENT · ENV={reservation.payment_mode}</span>
        </div>

        <div className="p-4 text-center space-y-3 bg-white">
          <div>
            <div className="text-xs text-slate-500">Advance token to {merchantName}</div>
            <div className="text-3xl font-black text-slate-950 tabular-nums">{rupees(reservation.deposit_paid_paise)}</div>
            <div className="text-[11px] text-slate-500">
              {reservation.units_reserved} unit{reservation.units_reserved > 1 ? 's' : ''} · code {reservation.voucher_code}
            </div>
          </div>

          <div className="relative mx-auto w-[180px] h-[180px] rounded-xl border border-slate-200 bg-white flex items-center justify-center">
            {qr ? <img src={qr} alt="Demo UPI QR code (not payable)" className="w-full h-full rounded-xl opacity-90" /> : <span className="text-xs text-slate-400">QR</span>}
            <span className="absolute inset-x-0 bottom-2 mx-auto w-max text-[9px] font-black bg-slate-900/85 text-white px-1.5 py-0.5 rounded">
              DEMO · NOT A REAL PAYEE
            </span>
          </div>

          <button
            onClick={pay}
            disabled={paying}
            className="w-full py-3.5 rounded-xl bg-[#00b9f5] hover:bg-[#00a3d9] text-slate-950 font-black text-sm shadow-sm disabled:opacity-60"
          >
            {paying ? 'Processing demo payment…' : `Simulate payment success · ${rupees(reservation.deposit_paid_paise)}`}
          </button>
          {error && <div className="text-xs font-semibold text-red-700 bg-red-50 border border-red-200 rounded-lg p-2">{error}</div>}
          <p className="text-[10px] text-slate-400 leading-snug">
            This is a mock Paytm UPI screen for the demo. No money moves and no real Paytm API is called.
            Your spots are held until you pay or the shop cancels them.
          </p>
        </div>
      </div>
    </div>
  )
}
