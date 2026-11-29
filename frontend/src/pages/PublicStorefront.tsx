import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import UpiTokenPay, { ReservationResult } from '../components/UpiTokenPay'
import { api, AppConfig, DEFAULT_CONFIG, feature, rupees } from '../lib/api'
import { countSizes, GroupRow, parseGroupList, Size, SIZES, sizeSummary } from '../lib/sizes'
import { usePolling } from '../lib/usePolling'
import { Lang, makeT, T } from '../lib/storefrontI18n'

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
  merchant_name?: string | null
  copy_hi?: Partial<Record<'title' | 'item_name' | 'description' | 'marketing_copy' | 'terms', string | null>> | null
  guarantee?: Guarantee | null
}

interface Guarantee {
  target_units: number
  paid_units: number
  deadline: string | null
  token_paise: number
  refunded: boolean
}

const MAX_SINGLE = 5
const newKey = () => `idem_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`

// Per-viewer convenience: resume an unpaid reservation after a reload. Never required.
const pendingKey = (slug: string) => `mitra_pending_${slug}`
function loadPending(slug: string): ReservationResult | null {
  try {
    const raw = sessionStorage.getItem(pendingKey(slug))
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}
function savePending(slug: string, r: ReservationResult | null) {
  try {
    if (r) sessionStorage.setItem(pendingKey(slug), JSON.stringify(r))
    else sessionStorage.removeItem(pendingKey(slug))
  } catch {
    /* storage unavailable: resume just won't work */
  }
}

export default function PublicStorefront() {
  const { slug = '' } = useParams<{ slug: string }>()
  const [campaign, setCampaign] = useState<PublicCampaign | null>(null)
  const [loading, setLoading] = useState(true)
  const [fetchError, setFetchError] = useState<string | null>(null)
  const [config, setConfig] = useState<AppConfig>(DEFAULT_CONFIG)
  // Per-viewer language preference (English / हिंदी); safe if storage is unavailable.
  const [lang, setLangState] = useState<Lang>(() => {
    try {
      return localStorage.getItem('mitra_store_lang') === 'hi' ? 'hi' : 'en'
    } catch {
      return 'en'
    }
  })
  const setLang = (l: Lang) => {
    setLangState(l)
    try {
      localStorage.setItem('mitra_store_lang', l)
    } catch {
      /* ignore */
    }
  }

  // Form
  const [mode, setMode] = useState<'single' | 'group'>('single')
  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [customerEmail, setCustomerEmail] = useState('')
  const [size, setSize] = useState<Size>('M')
  const [quantity, setQuantity] = useState(1)
  const [rows, setRows] = useState<GroupRow[]>([{ name: '', size: 'M' }])
  const [pasteOpen, setPasteOpen] = useState(false)
  const [pasteText, setPasteText] = useState('')
  const [consent, setConsent] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [idempotencyKey, setIdempotencyKey] = useState(newKey)

  // Result: pending (show UPI screen) or paid (show confirmation)
  const [reservation, setReservation] = useState<ReservationResult | null>(() => loadPending(slug))

  const loadCampaign = useCallback(async () => {
    const data = await api<PublicCampaign>(`/public/campaigns/${slug}`)
    setCampaign(data)
  }, [slug])

  useEffect(() => {
    setLoading(true)
    loadCampaign()
      .catch((e) => setFetchError(e.message))
      .finally(() => setLoading(false))
    api<AppConfig>('/api/config').then(setConfig).catch(() => {})
  }, [loadCampaign])

  // Bring the pay screen / confirmation into view when it appears (the form above it is long on phones).
  useEffect(() => {
    if (reservation) document.getElementById('booking')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [reservation?.voucher_code, reservation?.is_paid]) // eslint-disable-line react-hooks/exhaustive-deps

  // Keep "spots left" honest while the page is open.
  usePolling(loadCampaign, 10_000, !!campaign)

  const groupEnabled = feature(config, 'bulk_order')
  const hindiAvailable = feature(config, 'hindi') && !!campaign?.copy_hi
  const activeLang: Lang = hindiAvailable ? lang : 'en'
  const t = makeT(activeLang)
  const validRows = rows.filter((r) => r.name.trim())
  const units = mode === 'group' ? validRows.length : quantity

  const onPaid = (r: ReservationResult) => {
    savePending(slug, null)
    setReservation(r)
    loadCampaign().catch(() => {})
  }

  const handleReservation = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!campaign) return
    if (!customerName.trim() || !customerPhone.trim()) {
      setSubmitError(t('errNamePhone'))
      return
    }
    if (mode === 'group' && validRows.length === 0) {
      setSubmitError(t('errGroupEmpty'))
      return
    }
    if (units > campaign.spots_left) {
      setSubmitError(t('errTooMany', { n: campaign.spots_left }))
      return
    }
    if (!consent) {
      setSubmitError(t('errConsent'))
      return
    }
    setSubmitting(true)
    setSubmitError(null)
    try {
      const body: Record<string, unknown> = {
        customer_name: customerName.trim(),
        customer_phone: customerPhone.trim(),
        customer_email: customerEmail.trim() || undefined,
        idempotency_key: idempotencyKey,
        consent: true,
      }
      if (mode === 'group') body.items = validRows.map((r) => ({ name: r.name.trim(), size: r.size }))
      else Object.assign(body, { units: quantity, size })

      const res = await api<ReservationResult>(`/public/campaigns/${slug}/reservations`, { body })
      setReservation(res)
      if (!res.is_paid) savePending(slug, res)
      setIdempotencyKey(newKey()) // next booking gets a fresh key; this one replays safely
      loadCampaign().catch(() => {})
    } catch (err: any) {
      setSubmitError(err.message || 'Something went wrong. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const resetForAnother = () => {
    savePending(slug, null)
    setReservation(null)
    setConsent(false)
    setRows([{ name: '', size: 'M' }])
    setQuantity(1)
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
          <div className="h-12 w-12 rounded-full bg-red-100 text-red-600 flex items-center justify-center mx-auto mb-4 text-xl font-bold">!</div>
          <h2 className="text-lg font-bold text-slate-900 mb-2">Campaign unavailable</h2>
          <p className="text-sm text-slate-600 mb-6">{fetchError || 'This campaign could not be loaded.'}</p>
          <Link to="/" className="inline-flex items-center justify-center px-4 py-2 border border-slate-300 text-sm font-semibold rounded-lg text-slate-700 bg-white hover:bg-slate-50">
            ← Back
          </Link>
        </div>
      </div>
    )
  }

  const merchantName = campaign.merchant_name || 'the shop'
  // Campaign copy: stored Hindi translation when हिंदी is selected, else the original.
  const hi = activeLang === 'hi' ? campaign.copy_hi : null
  const copy = (k: 'title' | 'item_name' | 'description' | 'marketing_copy' | 'terms') => hi?.[k] || campaign[k] || ''
  const isSoldOut = campaign.spots_left <= 0
  const savingsPaise = Math.max(0, campaign.base_price_paise - campaign.target_price_paise)
  const tokenPaise = campaign.voucher_deposit_paise * Math.max(1, units)
  const spotsPct = Math.min(100, Math.round(((campaign.total_spots - campaign.spots_left) / Math.max(1, campaign.total_spots)) * 100))

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 pb-16">
      <div className="bg-amber-500 text-slate-950 font-bold px-4 py-2 text-center text-[11px] tracking-wide uppercase border-b border-amber-600">
        Demo payment · ENV={config.env} · no real money moves
      </div>

      <div className="max-w-md mx-auto sm:max-w-lg bg-white shadow-md border-x border-slate-200 min-h-screen flex flex-col">
        <div className="px-5 py-3 border-b border-slate-100 flex items-center justify-between bg-white sticky top-0 z-20">
          <div className="flex items-center space-x-1.5">
            <span className="font-extrabold text-base tracking-tight text-slate-900">Mitra</span>
            <span className="text-xs font-bold text-[#00b9f5] bg-sky-50 px-1.5 py-0.5 rounded">PAYTM</span>
          </div>
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-[11px] font-semibold text-slate-700 truncate">{merchantName}</span>
            {hindiAvailable && (
              <div className="flex bg-slate-100 rounded-lg p-0.5 text-[11px] font-bold shrink-0" role="group" aria-label="Language">
                {(['en', 'hi'] as const).map((l) => (
                  <button key={l} onClick={() => setLang(l)} aria-pressed={activeLang === l}
                    className={`px-2 py-0.5 rounded-md ${activeLang === l ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}>
                    {l === 'hi' ? 'हिंदी' : 'English'}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Product */}
        <div className="p-5 border-b border-slate-100 bg-gradient-to-b from-sky-50/50 to-white">
          <div className="flex items-center gap-2 mb-2.5">
            <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider bg-[#002e6e] text-white">{t('preorder')}</span>
            <span className="text-xs font-medium text-slate-500 truncate">{copy('item_name')}</span>
          </div>
          <h1 className="text-2xl font-black text-slate-950 leading-tight tracking-tight mb-2">{copy('title')}</h1>
          {copy('marketing_copy') && (
            <p className="text-xs text-sky-900 font-medium bg-sky-100/70 p-2.5 rounded-lg mb-3 border border-sky-200/50 leading-relaxed">{copy('marketing_copy')}</p>
          )}
          <div className="flex items-baseline gap-3 mb-2">
            <span className="text-3xl font-black text-slate-950">{rupees(campaign.target_price_paise)}</span>
            {savingsPaise > 0 && (
              <>
                <span className="text-sm font-semibold text-slate-400 line-through">{rupees(campaign.base_price_paise)}</span>
                <span className="text-xs font-bold text-emerald-700 bg-emerald-100/80 px-2 py-0.5 rounded">{t('save', { amount: rupees(savingsPaise) })}</span>
              </>
            )}
          </div>
          <p className="text-[11px] text-slate-500">
            {t('tokenLine', { token: rupees(campaign.voucher_deposit_paise) })}
          </p>
        </div>

        {/* Spots + deadline */}
        <div className="px-5 py-4 bg-slate-50 border-b border-slate-200">
          <div className="flex items-center justify-between mb-1.5 text-xs font-bold">
            <span className={isSoldOut ? 'text-red-600' : 'text-slate-800'}>
              {isSoldOut ? t('batchFull') : t('spotsLeft', { left: campaign.spots_left, total: campaign.total_spots })}
            </span>
            <span className="text-slate-600">{t('reservedPct', { pct: spotsPct })}</span>
          </div>
          <div className="w-full bg-slate-200 h-2.5 rounded-full overflow-hidden">
            <div className={`h-full transition-all duration-500 ${isSoldOut ? 'bg-red-500' : 'bg-[#00b9f5]'}`} style={{ width: `${spotsPct}%` }} />
          </div>
          {campaign.ends_at && <Countdown endsAt={campaign.ends_at} t={t} />}
        </div>

        {campaign.guarantee && <GuaranteeBadge g={campaign.guarantee} lang={activeLang} t={t} />}

        {/* Pay / confirmation / form */}
        <div id="booking" className="scroll-mt-14" />
        {reservation && !reservation.is_paid && (
          <>
            <UpiTokenPay slug={slug} reservation={reservation} merchantName={merchantName} onPaid={onPaid} t={t} />
            <button onClick={resetForAnother} className="mx-5 mb-5 text-xs font-semibold text-slate-500 underline">
              {t('startOver')}
            </button>
          </>
        )}

        {reservation && reservation.is_paid && (
          <Confirmation reservation={reservation} campaign={campaign} merchantName={merchantName} onAnother={resetForAnother} t={t} />
        )}

        {!reservation && (
          <div className="p-5 border-b border-slate-100">
            <h2 className="text-base font-extrabold text-slate-950 mb-3">{t('reserveYours')}</h2>

            {campaign.is_active && !isSoldOut ? (
              <form onSubmit={handleReservation} className="space-y-4">
                {groupEnabled && (
                  <div className="grid grid-cols-2 gap-1 bg-slate-100 p-1 rounded-xl text-xs font-bold" role="tablist">
                    {(['single', 'group'] as const).map((m) => (
                      <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
                        className={`py-2 rounded-lg transition-all ${mode === m ? 'bg-white shadow-sm text-slate-950' : 'text-slate-500'}`}>
                        {m === 'single' ? t('justMe') : t('group')}
                      </button>
                    ))}
                  </div>
                )}

                {mode === 'single' ? (
                  <>
                    <Field label={t('size')}>
                      <div className="grid grid-cols-5 gap-2">
                        {SIZES.map((s) => (
                          <button key={s} type="button" onClick={() => setSize(s)} aria-pressed={size === s}
                            className={`py-2 text-xs font-bold rounded-lg border transition-all ${size === s ? 'bg-slate-950 text-white border-slate-950' : 'bg-white text-slate-700 border-slate-300 hover:border-slate-400'}`}>
                            {s}
                          </button>
                        ))}
                      </div>
                    </Field>
                    <Field label={t('quantity', { max: Math.min(MAX_SINGLE, campaign.spots_left) })}>
                      <div className="flex items-center gap-3">
                        <div className="flex items-center border border-slate-300 rounded-lg overflow-hidden h-10">
                          <button type="button" onClick={() => setQuantity((q) => Math.max(1, q - 1))} className="px-3 h-full bg-slate-50 hover:bg-slate-100 font-bold" aria-label="Fewer">−</button>
                          <span className="px-4 font-bold text-sm tabular-nums">{quantity}</span>
                          <button type="button" onClick={() => setQuantity((q) => Math.min(MAX_SINGLE, campaign.spots_left, q + 1))} className="px-3 h-full bg-slate-50 hover:bg-slate-100 font-bold" aria-label="More">+</button>
                        </div>
                        <span className="text-xs text-slate-500">{quantity} × {size}</span>
                      </div>
                    </Field>
                  </>
                ) : (
                  <GroupRows rows={rows} setRows={setRows} pasteOpen={pasteOpen} setPasteOpen={setPasteOpen}
                    pasteText={pasteText} setPasteText={setPasteText} spotsLeft={campaign.spots_left} t={t} />
                )}

                <Field label={mode === 'group' ? t('organiser') : t('fullName')}>
                  <input type="text" required value={customerName} onChange={(e) => setCustomerName(e.target.value)} placeholder="e.g. Aman Verma"
                    className="block w-full px-3 py-2.5 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-[#00b9f5] focus:border-[#00b9f5] outline-none" />
                </Field>
                <Field label={t('mobile')}>
                  <div className="flex">
                    <span className="inline-flex items-center px-3 rounded-l-lg border border-r-0 border-slate-300 bg-slate-50 text-slate-500 text-sm">+91</span>
                    <input type="tel" inputMode="numeric" required value={customerPhone} onChange={(e) => setCustomerPhone(e.target.value.replace(/[^\d]/g, '').slice(0, 10))} placeholder="98765 43210"
                      className="block w-full px-3 py-2.5 border border-slate-300 rounded-r-lg text-sm focus:ring-2 focus:ring-[#00b9f5] focus:border-[#00b9f5] outline-none" />
                  </div>
                </Field>
                <Field label={t('email')}>
                  <input type="email" value={customerEmail} onChange={(e) => setCustomerEmail(e.target.value)} placeholder="you@example.com"
                    className="block w-full px-3 py-2.5 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-[#00b9f5] focus:border-[#00b9f5] outline-none" />
                </Field>

                <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs space-y-1">
                  <Row k={t('order')} v={`${units} × ${rupees(campaign.target_price_paise)} = ${rupees(units * campaign.target_price_paise)}`} />
                  <Row k={t('tokenNow')} v={rupees(tokenPaise)} strong />
                  <Row k={t('balance')} v={rupees(Math.max(0, units * campaign.target_price_paise - tokenPaise))} />
                </div>

                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[#00b9f5]" />
                  <span className="text-xs text-slate-600 leading-snug">
                    {t('consent', { token: rupees(tokenPaise) })}
                  </span>
                </label>

                {submitError && <div className="bg-red-50 border border-red-200 text-red-800 text-xs font-semibold p-3 rounded-lg">{submitError}</div>}

                <button type="submit" disabled={submitting || units < 1}
                  className="w-full py-3.5 rounded-xl bg-[#00b9f5] hover:bg-[#00a3d9] text-slate-950 font-black text-sm shadow-sm disabled:opacity-60">
                  {submitting ? t('reserving') : t('reserveBtn', { units, token: rupees(tokenPaise) })}
                </button>
              </form>
            ) : (
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-sm text-slate-600">
                {campaign.guarantee?.refunded ? t('refundedLine') : isSoldOut ? t('soldOut') : t('inactive')}
              </div>
            )}
          </div>
        )}

        {copy('terms') && (
          <div className="p-5 bg-slate-50 flex-1">
            <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wider mb-2">{t('terms')}</h3>
            <p className="text-[11px] text-slate-600 leading-relaxed whitespace-pre-line">{copy('terms')}</p>
          </div>
        )}
        <div className="px-5 py-3 text-center text-[10px] text-slate-400 border-t border-slate-200">
          Powered by Paytm Mitra · Demo · ENV={config.env}
        </div>
      </div>
    </div>
  )
}

function GuaranteeBadge({ g, lang, t }: { g: Guarantee; lang: string; t: T }) {
  if (g.refunded) {
    return (
      <div className="mx-5 my-4 rounded-xl border border-slate-300 bg-slate-100 p-3 text-xs text-slate-700" role="status">
        <p className="font-extrabold text-slate-900">↩️ {t('refundedTitle')}</p>
      </div>
    )
  }
  const deadline = g.deadline
    ? new Date(g.deadline.endsWith('Z') || g.deadline.includes('+') ? g.deadline : g.deadline + 'Z')
        .toLocaleDateString(lang === 'hi' ? 'hi-IN' : 'en-IN', { day: 'numeric', month: 'short' })
    : '—'
  const met = g.paid_units >= g.target_units
  return (
    <div className="mx-5 my-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
      <p className="font-extrabold">🛡️ {t('guaranteeTitle')}</p>
      <p className="mt-1 leading-relaxed">{t('guaranteeLine', { deadline, target: g.target_units, token: rupees(g.token_paise) })}</p>
      <p className="mt-1.5 font-bold">
        {met ? t('guaranteeMet', { paid: g.paid_units }) : t('guaranteeProgress', { paid: g.paid_units, target: g.target_units })}
      </p>
    </div>
  )
}

function Countdown({ endsAt, t }: { endsAt: string; t: T }) {
  const end = useMemo(() => new Date(endsAt.endsWith('Z') || endsAt.includes('+') ? endsAt : endsAt + 'Z').getTime(), [endsAt])
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [])
  const ms = Math.max(0, end - now)
  const d = Math.floor(ms / 86_400_000)
  const h = Math.floor((ms % 86_400_000) / 3_600_000)
  const m = Math.floor((ms % 3_600_000) / 60_000)
  const s = Math.floor((ms % 60_000) / 1000)
  return (
    <div className="mt-3 flex items-center justify-between text-xs bg-white p-2.5 rounded-lg border border-slate-200">
      <span className="font-medium text-slate-500">{ms ? t('closesIn') : t('closed')}</span>
      {ms > 0 && (
        <span className="font-mono font-bold text-slate-900 tabular-nums">
          {d > 0 && `${d}d `}{String(h).padStart(2, '0')}h {String(m).padStart(2, '0')}m {String(s).padStart(2, '0')}s
        </span>
      )}
    </div>
  )
}

function GroupRows(p: {
  rows: GroupRow[]
  setRows: (r: GroupRow[]) => void
  pasteOpen: boolean
  setPasteOpen: (b: boolean) => void
  pasteText: string
  setPasteText: (s: string) => void
  spotsLeft: number
  t: T
}) {
  const { rows, setRows, t } = p
  const valid = rows.filter((r) => r.name.trim())
  const update = (i: number, patch: Partial<GroupRow>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const importPaste = () => {
    const parsed = parseGroupList(p.pasteText, 'M')
    if (parsed.length) {
      setRows([...valid, ...parsed])
      p.setPasteText('')
      p.setPasteOpen(false)
    }
  }
  const over = valid.length > p.spotsLeft
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold text-slate-700">{t('onePerRow')}</span>
        <button type="button" onClick={() => p.setPasteOpen(!p.pasteOpen)} className="text-[11px] font-bold text-[#0077b6] underline">
          {p.pasteOpen ? t('close') : t('pasteList')}
        </button>
      </div>
      {p.pasteOpen && (
        <div className="space-y-2 bg-sky-50 border border-sky-200 rounded-lg p-2.5">
          <textarea value={p.pasteText} onChange={(e) => p.setPasteText(e.target.value)} rows={5}
            placeholder={'Aman, L\nPriya - S\nRahul M\nSneha (XL)'}
            className="w-full text-xs font-mono p-2 border border-slate-300 rounded-md outline-none focus:ring-2 focus:ring-[#00b9f5]" />
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-slate-500">{t('pasteHint')}</span>
            <button type="button" onClick={importPaste} className="text-xs font-bold bg-slate-900 text-white px-3 py-1.5 rounded-md">{t('addRows')}</button>
          </div>
        </div>
      )}
      <div className="max-h-72 overflow-y-auto space-y-1.5 pr-1">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1.5">
            <span className="w-6 text-[10px] text-slate-400 font-mono pt-2.5 text-right shrink-0">{i + 1}</span>
            <input value={r.name} onChange={(e) => update(i, { name: e.target.value })} placeholder="Name" aria-label={`Name ${i + 1}`}
              className="flex-1 min-w-0 px-2.5 py-2 border border-slate-300 rounded-lg text-sm outline-none focus:ring-2 focus:ring-[#00b9f5]" />
            <select value={r.size} onChange={(e) => update(i, { size: e.target.value as Size })} aria-label={`Size ${i + 1}`}
              className="px-2 py-2 border border-slate-300 rounded-lg text-sm bg-white font-bold">
              {SIZES.map((s) => <option key={s}>{s}</option>)}
            </select>
            <button type="button" onClick={() => setRows(rows.length > 1 ? rows.filter((_, j) => j !== i) : [{ name: '', size: 'M' }])}
              className="px-2 text-slate-400 hover:text-red-600 text-lg leading-none" aria-label={`Remove row ${i + 1}`}>×</button>
          </div>
        ))}
      </div>
      <button type="button" onClick={() => setRows([...rows, { name: '', size: rows[rows.length - 1]?.size || 'M' }])}
        className="w-full py-2 text-xs font-bold border border-dashed border-slate-300 rounded-lg text-slate-600 hover:bg-slate-50">
        {t('addPerson')}
      </button>
      <div className={`text-[11px] font-semibold ${over ? 'text-red-700' : 'text-slate-500'}`}>
        {t('people', { n: valid.length })} · {sizeSummary(countSizes(valid)) || '–'}
        {over && ` · ${t('onlySpots', { n: p.spotsLeft })}`}
      </div>
    </div>
  )
}

function Confirmation({ reservation: r, campaign, merchantName, onAnother, t }: {
  reservation: ReservationResult
  campaign: PublicCampaign
  merchantName: string
  onAnother: () => void
  t: T
}) {
  const orderValue = r.units_reserved * campaign.target_price_paise
  return (
    <div className="p-5 space-y-4 border-b border-slate-100">
      <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-4 text-center">
        <div className="text-3xl" aria-hidden>✅</div>
        <div className="font-black text-lg text-emerald-900 mt-1">{t('confirmed')}</div>
        <div className="text-xs text-emerald-800">{t('tokenReceived')}</div>
      </div>
      <div className="bg-white border border-slate-200 rounded-xl p-4 text-xs space-y-1.5">
        <Row k={t('code')} v={r.voucher_code} strong mono />
        <Row k={t('name')} v={r.customer_name} />
        <Row k={t('pieces')} v={`${r.units_reserved}${r.sizes ? ` (${sizeSummary(r.sizes)})` : ''}`} />
        <Row k={t('tokenPaid')} v={rupees(r.deposit_paid_paise)} />
        <Row k={t('balance')} v={rupees(Math.max(0, orderValue - r.deposit_paid_paise))} strong />
      </div>
      <p className="text-[11px] text-slate-500 leading-snug">
        {t('showCode', { shop: merchantName })}
      </p>
      <button onClick={onAnother} className="w-full py-2.5 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50">
        {t('another')}
      </button>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="block text-xs font-bold text-slate-700 mb-1.5">{label}</div>
      {children}
    </div>
  )
}

function Row({ k, v, strong, mono }: { k: string; v: string; strong?: boolean; mono?: boolean }) {
  return (
    <div className="flex justify-between gap-3">
      <span className="text-slate-500">{k}</span>
      <span className={`${strong ? 'font-black text-slate-950' : 'font-semibold text-slate-800'} ${mono ? 'font-mono' : ''} text-right`}>{v}</span>
    </div>
  )
}
