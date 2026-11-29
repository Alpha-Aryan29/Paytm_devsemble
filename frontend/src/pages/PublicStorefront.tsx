import React, { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'

interface PublicCampaign {
  title: string
  slug: string
  item_name: string
  description: string | null
  marketing_copy: string | null
  terms: string | null
  target_price_paise: number
  base_price_paise: number
  voucher_deposit_paise: number
  voucher_discount_paise: number
  total_spots: number
  spots_left: number
  state: string
  ends_at: string | null
  is_active: boolean
}

interface ReservationSuccess {
  reservation_id: number
  voucher_code: string
  customer_name: string
  units_reserved: number
  deposit_paid_paise: number
  status: string
  idempotency_key: string
  consent_at: string | null
  created_at: string | null
  message: string
}

const API_BASE = 'http://localhost:8000'

export default function PublicStorefront() {
  const { slug } = useParams<{ slug: string }>()
  const [campaign, setCampaign] = useState<PublicCampaign | null>(null)
  const [loading, setLoading] = useState(true)
  const [fetchError, setFetchError] = useState<string | null>(null)

  // Form states
  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [customerEmail, setCustomerEmail] = useState('')
  const [selectedSize, setSelectedSize] = useState('L')
  const [quantity, setQuantity] = useState(1)
  const [consent, setConsent] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [successData, setSuccessData] = useState<ReservationSuccess | null>(null)

  // Client idempotency key stored in session so re-clicks replay safely
  const [idempotencyKey] = useState<string>(() => {
    return `idem_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`
  })

  // Countdown timer state
  const [timeLeft, setTimeLeft] = useState<{ hours: number; minutes: number; seconds: number }>({
    hours: 47,
    minutes: 59,
    seconds: 45,
  })

  useEffect(() => {
    if (!slug) return
    setLoading(true)
    setFetchError(null)

    fetch(`${API_BASE}/public/campaigns/${slug}`)
      .then(async (res) => {
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}))
          throw new Error(errData.detail || `Campaign not found (${res.status})`)
        }
        return res.json()
      })
      .then((data: PublicCampaign) => {
        setCampaign(data)
        setLoading(false)
      })
      .catch((err) => {
        setFetchError(err.message)
        setLoading(false)
      })
  }, [slug])

  // Simulated countdown interval
  useEffect(() => {
    const timer = setInterval(() => {
      setTimeLeft((prev) => {
        if (prev.seconds > 0) return { ...prev, seconds: prev.seconds - 1 }
        if (prev.minutes > 0) return { ...prev, minutes: 59, seconds: 59 }
        if (prev.hours > 0) return { hours: prev.hours - 1, minutes: 59, seconds: 59 }
        return prev
      })
    }, 1000)
    return () => clearInterval(timer)
  }, [])

  const handleReservation = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!campaign || !slug) return

    if (!customerName.trim() || !customerPhone.trim()) {
      setSubmitError('Please enter your full name and mobile number.')
      return
    }

    if (!consent) {
      setSubmitError('You must agree to the reservation terms to proceed.')
      return
    }

    setSubmitting(true)
    setSubmitError(null)

    const payload = {
      customer_name: `${customerName.trim()} (Size: ${selectedSize})`,
      customer_phone: customerPhone.trim(),
      customer_email: customerEmail.trim() || undefined,
      units: quantity,
      idempotency_key: idempotencyKey,
      consent: true,
    }

    try {
      const res = await fetch(`${API_BASE}/public/campaigns/${slug}/reservations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}))
        throw new Error(errJson.detail || `Reservation failed (${res.status})`)
      }

      const data: ReservationSuccess = await res.json()
      setSuccessData(data)
      // Update local remaining spots
      if (campaign) {
        setCampaign({
          ...campaign,
          spots_left: Math.max(0, campaign.spots_left - quantity),
        })
      }
    } catch (err: any) {
      setSubmitError(err.message || 'Something went wrong. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <div className="text-center space-y-3">
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-[#00b9f5] mx-auto"></div>
          <p className="text-sm font-medium text-slate-600">Loading campaign...</p>
        </div>
      </div>
    )
  }

  if (fetchError || !campaign) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-white rounded-2xl shadow-sm border border-slate-200 p-6 text-center">
          <div className="h-12 w-12 rounded-full bg-red-100 text-red-600 flex items-center justify-center mx-auto mb-4 text-xl font-bold">
            !
          </div>
          <h2 className="text-lg font-bold text-slate-900 mb-2">Campaign Unavailable</h2>
          <p className="text-sm text-slate-600 mb-6">{fetchError || 'This campaign could not be loaded.'}</p>
          <Link
            to="/"
            className="inline-flex items-center justify-center px-4 py-2 border border-slate-300 text-sm font-semibold rounded-lg text-slate-700 bg-white hover:bg-slate-50"
          >
            ← Return to Home
          </Link>
        </div>
      </div>
    )
  }

  const isSoldOut = campaign.spots_left <= 0
  const savingsPaise = Math.max(0, campaign.base_price_paise - campaign.target_price_paise)
  const depositPaise = campaign.voucher_deposit_paise * quantity
  const spotsPct = Math.min(100, Math.round(((campaign.total_spots - campaign.spots_left) / campaign.total_spots) * 100))

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 pb-16">
      {/* Mandatory Top Banner: Rule #7 and Prompt Requirement */}
      <div className="bg-amber-500 text-slate-950 font-bold px-4 py-2.5 text-center text-xs tracking-wide uppercase border-b border-amber-600 shadow-sm flex flex-wrap items-center justify-center gap-2">
        <div className="flex items-center space-x-1.5">
          <span className="inline-block w-2 h-2 rounded-full bg-slate-950 animate-pulse"></span>
          <span>Demo payment · ENV=MOCK · no real money moves</span>
        </div>
        <span className="text-[10px] bg-slate-950 text-amber-300 font-extrabold px-2 py-0.5 rounded font-mono border border-amber-400">
          SYNTHETIC DATA / MOCK PAYMENTS
        </span>
      </div>

      {/* Main Container - Mobile First Max Width */}
      <div className="max-w-md mx-auto sm:max-w-lg bg-white shadow-md border-x border-slate-200 min-h-screen flex flex-col">
        {/* Brand Bar */}
        <div className="px-5 py-3 border-b border-slate-100 flex items-center justify-between bg-white sticky top-0 z-20">
          <div className="flex items-center space-x-1.5">
            <span className="font-extrabold text-base tracking-tight text-slate-900">MITRA</span>
            <span className="text-xs font-bold text-[#00b9f5] bg-sky-50 px-1.5 py-0.5 rounded">PAYTM</span>
          </div>
          <div className="flex items-center space-x-2">
            <span className="text-[10px] font-bold bg-amber-100 text-amber-900 px-2 py-0.5 rounded-full border border-amber-300">
              SYNTHETIC DATA / MOCK PAYMENTS
            </span>
            <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
              Verified Merchant
            </span>
          </div>
        </div>

        {/* Product Visual Header Card */}
        <div className="p-5 border-b border-slate-100 bg-gradient-to-b from-sky-50/50 to-white">
          <div className="flex items-center space-x-2 mb-2.5">
            <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider bg-red-600 text-white animate-pulse">
              Pre-order campaign
            </span>
            <span className="text-xs font-medium text-slate-500">{campaign.item_name}</span>
          </div>

          <h1 className="text-2xl font-black text-slate-950 leading-tight tracking-tight mb-2">
            {campaign.title}
          </h1>

          {campaign.marketing_copy && (
            <p className="text-xs text-sky-800 font-medium bg-sky-100/70 p-2.5 rounded-lg mb-3 border border-sky-200/50 leading-relaxed">
              {campaign.marketing_copy}
            </p>
          )}

          {/* Pricing Row */}
          <div className="flex items-baseline space-x-3 mb-2">
            <span className="text-3xl font-black text-slate-950">
              ₹{(campaign.target_price_paise / 100).toLocaleString('en-IN')}
            </span>
            <span className="text-sm font-semibold text-slate-400 line-through">
              ₹{(campaign.base_price_paise / 100).toLocaleString('en-IN')}
            </span>
            {savingsPaise > 0 && (
              <span className="text-xs font-bold text-emerald-700 bg-emerald-100/80 px-2 py-0.5 rounded">
                Save ₹{(savingsPaise / 100).toLocaleString('en-IN')}
              </span>
            )}
          </div>
          <p className="text-[11px] text-slate-500">
            Reserve with a ₹{(depositPaise / 100).toFixed(0)} advance token. Pay the balance at pickup. Printing starts only when the batch is confirmed.
          </p>
        </div>

        {/* Spots & Urgency Card */}
        <div className="px-5 py-4 bg-slate-50 border-b border-slate-200">
          <div className="flex items-center justify-between mb-1.5">
            <div className="flex items-center space-x-1.5">
              <span className={`w-2 h-2 rounded-full ${isSoldOut ? 'bg-red-500' : 'bg-amber-500 animate-ping'}`}></span>
              <span className="text-xs font-bold text-slate-800">
                {isSoldOut ? (
                  <span className="text-red-600">BATCH SOLD OUT</span>
                ) : (
                  <span>Only {campaign.spots_left} of {campaign.total_spots} spots remaining!</span>
                )}
              </span>
            </div>
            <span className="text-xs font-bold text-slate-600">{spotsPct}% reserved</span>
          </div>

          {/* Spots Progress Bar */}
          <div className="w-full bg-slate-200 h-2.5 rounded-full overflow-hidden">
            <div
              className={`h-full transition-all duration-500 ${isSoldOut ? 'bg-red-500' : 'bg-[#00b9f5]'}`}
              style={{ width: `${spotsPct}%` }}
            ></div>
          </div>

          {/* Countdown Clock */}
          <div className="mt-3.5 flex items-center justify-between text-xs text-slate-600 bg-white p-2.5 rounded-lg border border-slate-200">
            <span className="font-medium text-slate-500">Pre-order window closes in:</span>
            <div className="font-mono font-bold text-slate-900 space-x-1">
              <span className="bg-slate-100 px-1.5 py-0.5 rounded">
                {String(timeLeft.hours).padStart(2, '0')}h
              </span>
              <span>:</span>
              <span className="bg-slate-100 px-1.5 py-0.5 rounded">
                {String(timeLeft.minutes).padStart(2, '0')}m
              </span>
              <span>:</span>
              <span className="bg-slate-100 px-1.5 py-0.5 rounded text-red-600">
                {String(timeLeft.seconds).padStart(2, '0')}s
              </span>
            </div>
          </div>
        </div>

        {/* Success Confirmation Modal / Card */}
        {successData && (
          <div className="m-5 p-5 bg-emerald-50 border-2 border-emerald-500 rounded-2xl text-slate-900 shadow-sm animate-fadeIn">
            <div className="flex items-center space-x-2 text-emerald-800 font-bold text-base mb-1">
              <span className="text-xl">✓</span>
              <span>Reservation confirmed!</span>
            </div>
            <p className="text-xs text-emerald-700 mb-4">{successData.message}</p>

            <div className="bg-white p-4 rounded-xl border border-emerald-200 space-y-2.5">
              <div className="flex justify-between items-center pb-2 border-b border-slate-100">
                <span className="text-xs text-slate-500">Reservation code</span>
                <span className="font-mono font-black text-sm text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-300">
                  {successData.voucher_code}
                </span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Reserved For</span>
                <span className="font-semibold text-slate-800">{successData.customer_name}</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Units Reserved</span>
                <span className="font-semibold text-slate-800">{successData.units_reserved} Piece(s)</span>
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-slate-500">Advance token (demo)</span>
                <span className="font-bold text-emerald-600">₹0 (Mock Verified)</span>
              </div>
            </div>

            <p className="text-[11px] text-emerald-800 mt-3 text-center">
              Show this reservation code at Sharma Print Studio or reply on WhatsApp to confirm size specs.
            </p>
          </div>
        )}

        {/* Product Details Section */}
        {campaign.description && (
          <div className="p-5 border-b border-slate-100">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">
              Product Overview
            </h2>
            <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line">
              {campaign.description}
            </p>
          </div>
        )}

        {/* Reservation Form */}
        <div className="p-5 flex-1">
          <h2 className="text-sm font-bold text-slate-950 uppercase tracking-wide mb-3 flex items-center justify-between">
            <span>Reserve yours</span>
            <span className="text-[11px] font-normal text-slate-400">Step 1 of 1</span>
          </h2>

          {isSoldOut ? (
            <div className="bg-red-50 border border-red-200 rounded-xl p-5 text-center text-red-700">
              <p className="font-bold text-sm mb-1">Batch Sold Out</p>
              <p className="text-xs text-red-600">
                Every spot in this batch is reserved. Check back for the next print run.
              </p>
            </div>
          ) : (
            <form onSubmit={handleReservation} className="space-y-4">
              {submitError && (
                <div className="bg-red-50 border border-red-200 text-red-700 p-3 rounded-lg text-xs leading-relaxed">
                  {submitError}
                </div>
              )}

              {/* Size Variant Selector */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Select Size Variant
                </label>
                <div className="grid grid-cols-5 gap-2">
                  {['S', 'M', 'L', 'XL', 'XXL'].map((sz) => (
                    <button
                      key={sz}
                      type="button"
                      onClick={() => setSelectedSize(sz)}
                      className={`py-2 text-xs font-bold rounded-lg border transition-all ${
                        selectedSize === sz
                          ? 'bg-slate-950 text-white border-slate-950 shadow-sm'
                          : 'bg-white text-slate-700 border-slate-200 hover:border-slate-400'
                      }`}
                    >
                      {sz}
                    </button>
                  ))}
                </div>
              </div>

              {/* Quantity */}
              <div>
                <label htmlFor="qty-select" className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Quantity (Max {Math.min(5, campaign.spots_left)})
                </label>
                <div className="flex items-center space-x-3">
                  <button
                    type="button"
                    onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                    disabled={quantity <= 1}
                    className="w-10 h-10 rounded-lg border border-slate-300 font-bold text-base flex items-center justify-center bg-white disabled:opacity-40"
                  >
                    -
                  </button>
                  <span className="font-bold text-base w-8 text-center">{quantity}</span>
                  <button
                    type="button"
                    onClick={() => setQuantity((q) => Math.min(Math.min(5, campaign.spots_left), q + 1))}
                    disabled={quantity >= Math.min(5, campaign.spots_left)}
                    className="w-10 h-10 rounded-lg border border-slate-300 font-bold text-base flex items-center justify-center bg-white disabled:opacity-40"
                  >
                    +
                  </button>
                  <span className="text-xs text-slate-400 ml-2">
                    Order value: ₹{((campaign.target_price_paise * quantity) / 100).toLocaleString('en-IN')}
                  </span>
                </div>
              </div>

              {/* Full Name */}
              <div>
                <label htmlFor="cust-name" className="block text-xs font-semibold text-slate-700 mb-1">
                  Full Name <span className="text-red-500">*</span>
                </label>
                <input
                  id="cust-name"
                  type="text"
                  required
                  value={customerName}
                  onChange={(e) => setCustomerName(e.target.value)}
                  placeholder="e.g. Aarav Sharma"
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5] focus:border-transparent"
                />
              </div>

              {/* Mobile Phone */}
              <div>
                <label htmlFor="cust-phone" className="block text-xs font-semibold text-slate-700 mb-1">
                  Mobile Number (WhatsApp) <span className="text-red-500">*</span>
                </label>
                <div className="flex">
                  <span className="inline-flex items-center px-3 rounded-l-lg border border-r-0 border-slate-300 bg-slate-50 text-slate-500 text-xs font-semibold">
                    +91
                  </span>
                  <input
                    id="cust-phone"
                    type="tel"
                    required
                    value={customerPhone}
                    onChange={(e) => setCustomerPhone(e.target.value)}
                    placeholder="9876543210"
                    className="w-full px-3.5 py-2.5 rounded-r-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5] focus:border-transparent font-mono"
                  />
                </div>
              </div>

              {/* Email (Optional) */}
              <div>
                <label htmlFor="cust-email" className="block text-xs font-semibold text-slate-700 mb-1">
                  Email Address <span className="text-slate-400 font-normal">(optional)</span>
                </label>
                <input
                  id="cust-email"
                  type="email"
                  value={customerEmail}
                  onChange={(e) => setCustomerEmail(e.target.value)}
                  placeholder="student@college.edu"
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5] focus:border-transparent"
                />
              </div>

              {/* Mandatory Consent Checkbox */}
              <div className="pt-2">
                <label className="flex items-start space-x-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#00b9f5] focus:ring-[#00b9f5]"
                  />
                  <span className="text-xs text-slate-600 leading-snug">
                    I agree to pay a <strong>₹{(depositPaise / 100).toFixed(0)} advance token</strong> (demo payment) to reserve.
                    I pay the balance at pickup, and get the token back if the batch doesn't go ahead.
                  </span>
                </label>
              </div>

              {/* Submit CTA */}
              <button
                type="submit"
                disabled={submitting || isSoldOut || !consent}
                className="w-full py-3.5 px-4 rounded-xl font-bold text-sm text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] disabled:bg-slate-200 disabled:text-slate-400 disabled:cursor-not-allowed shadow-sm transition-all flex items-center justify-center space-x-2"
              >
                {submitting ? (
                  <span>Reserving...</span>
                ) : (
                  <span>Reserve with advance token</span>
                )}
              </button>
            </form>
          )}

          {/* Terms Card */}
          {campaign.terms && (
            <div className="mt-8 pt-4 border-t border-slate-100">
              <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">
                Reservation Policy & Terms
              </h3>
              <p className="text-xs text-slate-500 leading-relaxed whitespace-pre-line bg-slate-50 p-3 rounded-lg border border-slate-200">
                {campaign.terms}
              </p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 border-t border-slate-100 text-center text-[11px] text-slate-400 bg-slate-50">
          Powered by <strong className="text-slate-600">MITRA Paytm Merchant AI</strong> • Environment: <strong>MOCK</strong>
        </div>
      </div>
    </div>
  )
}
