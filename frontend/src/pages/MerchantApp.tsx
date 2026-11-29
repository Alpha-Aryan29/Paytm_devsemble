import React, { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { SegmentedControl, SPRING_CRISP, SwipeableDrawer } from '../components/FluidUI'
import GateChecklist from '../components/GateChecklist'
import ParticleField from '../components/ParticleField'
import ProductionPanel from '../components/ProductionPanel'
import ShareKit, { PUBLIC_BASE_URL } from '../components/ShareKit'
import { SoundboxControls, SoundboxToasts, useSoundbox } from '../components/Soundbox'
import { sizeSummary } from '../lib/sizes'
import WhatIfStudio from '../components/WhatIfStudio'
import XrayInputs, { ImportResult } from '../components/XrayInputs'
import { api, AppConfig, DEFAULT_CONFIG, feature, getAuthToken, rupees, setAuthToken, UNAUTHORIZED_EVENT } from '../lib/api'
import { usePolling } from '../lib/usePolling'
import type { Campaign, CampaignPatch, Merchant, ReadinessData, Reservation } from '../lib/types'

interface ScoreBreakdown {
  demand: number
  capability: number
  economics: number
  capacity: number
  timing: number
}

interface Opportunity {
  id?: number
  merchant_id: number
  title: string
  description?: string
  demand_summary?: string
  product_category: string
  estimated_units: number
  evidence_signal_ids: number[]
  confidence_score: number
  rank_score: number
  score_breakdown: ScoreBreakdown
  status: string
  insights?: OpportunityInsights | null
}

/** Deterministic X-RAY extras from the backend (engine/demand_quality.py, engine/event_dates.py). */
interface OpportunityInsights {
  total_mentions: number
  unique_requesters: number
  repeat_mentions: number
  event_date?: string | null
  event_units?: number | null
  other_event_dates?: string[]
  suggested_cutoff?: string | null
  cutoff_feasible?: boolean | null
  cutoff_note?: string | null
}

const shortDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })

const CARD_BLOBS = ['bg-sky-300/35', 'bg-indigo-300/30', 'bg-emerald-300/30']

interface DemandSignal {
  id: number
  source: string
  raw_text: string
  category: string
  detected_quantity?: number
  target_date?: string
  intent_score: number
  status: string
  created_at: string
}

type MerchantTab = 'opportunities' | 'studio' | 'readiness' | 'reservations'

const POLL_MS = 3000

const SCORE_METRICS: { key: keyof ScoreBreakdown; label: string }[] = [
  { key: 'demand', label: 'Demand (30%)' },
  { key: 'capability', label: 'Capability (25%)' },
  { key: 'economics', label: 'Margin (20%)' },
  { key: 'capacity', label: 'Capacity (15%)' },
  { key: 'timing', label: 'Timing (10%)' },
]

function EmptyCampaign() {
  return (
    <div className="surface-card p-8 rounded-2xl text-sm text-slate-500 text-center">
      No campaign yet. Go to <strong>Opportunities</strong> and turn one into a campaign.
    </div>
  )
}

export default function MerchantApp() {
  // Auth state
  const [merchant, setMerchant] = useState<Merchant | null>(() => {
    // A saved profile without a session token (older build, or expired/cleared) means "signed out".
    if (!getAuthToken()) return null
    try {
      const saved = localStorage.getItem('mitra_merchant')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [email, setEmail] = useState('sharma@printstudio.com')
  const [password, setPassword] = useState('sharma123')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [config, setConfig] = useState<AppConfig>(DEFAULT_CONFIG)

  const [activeTab, setActiveTab] = useState<MerchantTab>('opportunities')

  // Opportunities
  const [opportunities, setOpportunities] = useState<Opportunity[]>([])
  const [loadingOpps, setLoadingOpps] = useState(false)
  const [signalStats, setSignalStats] = useState<{ total: number; noise: number } | null>(null)
  const [selectedOpp, setSelectedOpp] = useState<Opportunity | null>(null)
  const [evidenceSignals, setEvidenceSignals] = useState<DemandSignal[]>([])
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [loadingEvidence, setLoadingEvidence] = useState(false)
  // Signals imported this session (id -> source), highlighted as new evidence
  const [newEvidence, setNewEvidence] = useState<Map<number, string>>(new Map())

  // Campaigns + live data
  const [campaigns, setCampaigns] = useState<Campaign[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const selectedCampaign = campaigns.find((c) => c.id === selectedId) || null
  const [readiness, setReadiness] = useState<ReadinessData | null>(null)
  const [reservations, setReservations] = useState<Reservation[]>([])
  // Which campaign the current reservations list was fetched for (null while switching/loading)
  const [reservationsFor, setReservationsFor] = useState<number | null>(null)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)
  const [launchMessage, setLaunchMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  const mid = merchant?.id ?? null
  const liveEnabled = feature(config, 'live_dashboard')

  useEffect(() => {
    api<AppConfig>('/api/config').then(setConfig).catch(() => {})
  }, [])

  // 1. Auth
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoginError(null)
    try {
      const data = await api<{ merchant: Merchant; token: string }>('/api/auth/login', { body: { email, password } })
      setAuthToken(data.token)
      setMerchant(data.merchant)
      try {
        localStorage.setItem('mitra_merchant', JSON.stringify(data.merchant))
      } catch {
        /* private mode: stay logged in for this tab only */
      }
    } catch (err: any) {
      setLoginError(err.message || 'Login failed')
    }
  }

  const handleLogout = useCallback(() => {
    setAuthToken(null)
    setMerchant(null)
    setCampaigns([])
    setSelectedId(null)
    try {
      localStorage.removeItem('mitra_merchant')
    } catch {
      /* ignore */
    }
  }, [])

  // Session expired or rejected by the API -> back to sign-in with a clear message.
  useEffect(() => {
    const onUnauthorized = () => {
      handleLogout()
      setLoginError('Your session ended. Please sign in again.')
    }
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [handleLogout])

  // 2. Opportunities (X-RAY)
  const fetchOpportunities = useCallback(async () => {
    if (!mid) return
    setLoadingOpps(true)
    try {
      const data = await api<{ opportunities: Opportunity[]; total_signals_evaluated: number; noise_signals_filtered: number }>('/api/opportunities/generate', {
        body: { merchant_id: mid },
        merchantId: mid,
      })
      setOpportunities(data.opportunities || [])
      setSignalStats({ total: data.total_signals_evaluated, noise: data.noise_signals_filtered })
    } catch (e) {
      console.warn('Failed to generate opportunities', e)
    } finally {
      setLoadingOpps(false)
    }
  }, [mid])

  // 3. Campaigns. Keeps the current selection; picks the first campaign only if none is selected.
  const fetchCampaigns = useCallback(async () => {
    if (!mid) return
    const data = await api<Campaign[]>('/api/campaigns', { merchantId: mid })
    setCampaigns(data)
    setSelectedId((cur) => (cur && data.some((c) => c.id === cur) ? cur : data[0]?.id ?? null))
  }, [mid])

  // 4. Live data for the selected campaign (readiness re-syncs state server-side).
  const refreshLive = useCallback(async () => {
    if (!mid || !selectedId) return
    const [r, res] = await Promise.all([
      api<ReadinessData>(`/api/campaigns/${selectedId}/readiness`, { merchantId: mid }),
      api<Reservation[]>(`/api/campaigns/${selectedId}/reservations`, { merchantId: mid }),
    ])
    setReadiness(r)
    setReservations(res)
    setReservationsFor(selectedId)
    await fetchCampaigns()
    setLastUpdated(new Date())
  }, [mid, selectedId, fetchCampaigns])

  // Initial load: once per login
  useEffect(() => {
    if (!mid) return
    fetchOpportunities()
    fetchCampaigns().catch((e) => console.warn('Failed to list campaigns', e))
  }, [mid, fetchOpportunities, fetchCampaigns])

  // Switching campaign: clear stale panels and load immediately.
  const lastSelected = useRef<number | null>(null)
  useEffect(() => {
    if (selectedId === lastSelected.current) return
    lastSelected.current = selectedId
    setReadiness(null)
    setReservations([])
    setReservationsFor(null)
    setLaunchMessage(null)
    refreshLive().catch(() => {})
  }, [selectedId, refreshLive])

  // Live dashboard: poll every 3s (FEATURE_LIVE_DASHBOARD).
  usePolling(refreshLive, POLL_MS, liveEnabled && !!mid && !!selectedId)

  // Soundbox: announce newly paid reservations (FEATURE_SOUNDBOX)
  const soundbox = useSoundbox(
    selectedCampaign,
    reservationsFor === selectedId ? reservations : null,
    feature(config, 'soundbox'),
    !!config.premium_voice,
  )
  const paidRes = reservations.filter((r) => r.status === 'CONFIRMED' || r.status === 'REDEEMED')
  const unpaidRes = reservations.filter((r) => r.status === 'PENDING_PAYMENT')

  const onImported = async (res: ImportResult) => {
    setNewEvidence((prev) => {
      const next = new Map(prev)
      res.created.forEach((sig) => next.set(sig.id, sig.source))
      return next
    })
    await fetchOpportunities()
  }

  // Evidence drawer
  const openEvidenceDrawer = async (opp: Opportunity) => {
    setSelectedOpp(opp)
    setDrawerOpen(true)
    setLoadingEvidence(true)
    try {
      const data = await api<DemandSignal[]>(`/api/opportunities/signals?ids=${opp.evidence_signal_ids.join(',')}`, {
        merchantId: mid,
      })
      setEvidenceSignals(data)
    } catch (e) {
      console.warn('Failed to load evidence', e)
    } finally {
      setLoadingEvidence(false)
    }
  }

  // Opportunity -> draft campaign (reference economics: ₹499 / ₹220 / ₹5,000, ₹50 advance token)
  const convertOppToCampaign = async (opp: Opportunity) => {
    if (!mid) return
    try {
      const newC = await api<Campaign>('/api/campaigns', {
        merchantId: mid,
        body: {
          merchant_id: mid,
          opportunity_id: opp.id,
          title: opp.title,
          item_name: opp.product_category === 't_shirt' ? 'Custom Fest T-Shirt' : opp.title,
          target_price_paise: 49900,
          cost_price_paise: 22000,
          fixed_cost_paise: 500000,
          voucher_deposit_paise: 5000,
          min_units: 18,
          max_units: 80,
          production_days: 1,
          costs_verified: false,
        },
      })
      setCampaigns((prev) => [newC, ...prev])
      setSelectedId(newC.id)
      setActiveTab('studio')
    } catch (e: any) {
      alert(`Could not create campaign: ${e.message}`)
    }
  }

  const withBusy = async (key: string, fn: () => Promise<void>) => {
    setBusy(key)
    try {
      await fn()
    } catch (e: any) {
      setLaunchMessage(`❌ ${e.message}`)
    } finally {
      setBusy(null)
    }
  }

  // Edit pricing / deadline / cap (bumps version server-side, re-runs the gate)
  const patchCampaign = (patch: CampaignPatch, label: string, key: string) =>
    withBusy(key, async () => {
      if (!selectedId) return
      await api<Campaign>(`/api/campaigns/${selectedId}`, { method: 'PATCH', body: patch, merchantId: mid })
      setLaunchMessage(`✅ ${label}.`)
      await refreshLive()
    })

  const handlePublish = () =>
    withBusy('publish', async () => {
      if (!selectedId) return
      await api<Campaign>(`/api/campaigns/${selectedId}/publish`, { method: 'POST', merchantId: mid })
      setLaunchMessage('✅ Storefront is live. Share the link to start collecting reservations.')
      await refreshLive()
    })

  const handleLaunch = () =>
    withBusy('launch', async () => {
      if (!selectedId) return
      const data = await api<{ campaign: Campaign }>(`/api/campaigns/${selectedId}/launch`, { method: 'POST', merchantId: mid })
      setLaunchMessage(`🚀 Launched! Version ${data.campaign.version} locked. Production can start.`)
      await refreshLive()
    })

  // Demo (ENV=MOCK): treat the booking deadline as reached; the backend refunds tokens if the gate fails.
  const handleSimulateDeadline = () => {
    if (!window.confirm('Pretend the booking deadline is now? If the launch gate is not passing, every paid token is refunded and bookings close. Reset the demo to undo.')) return
    return withBusy('expiry', async () => {
      if (!selectedId) return
      const out = await api<{ action: string; reason: string; refunded_reservations: number; refunded_paise: number }>(
        `/api/campaigns/${selectedId}/evaluate-expiry`,
        { method: 'POST', body: { simulate_deadline: true }, merchantId: mid },
      )
      setLaunchMessage(
        out.action === 'REFUNDED'
          ? `↩️ Deadline reached with the gate failing: refunded ${out.refunded_reservations} token(s), ${rupees(out.refunded_paise)} (demo payment).`
          : `ℹ️ ${out.reason}`,
      )
      await refreshLive()
    })
  }

  // Demo (ENV=MOCK): accept the working-capital advance offered for the cash gate. No real lending API.
  const handleAcceptLoan = (amountPaise: number) => {
    if (!window.confirm(`Accept a demo working-capital advance of ${rupees(amountPaise)}? It is a demo offer, not a credit decision.`)) return
    return withBusy('loan', async () => {
      if (!selectedId) return
      const out = await api<{ action: string; credit_paise: number }>(
        `/api/campaigns/${selectedId}/loan-offer/accept`,
        { method: 'POST', body: { amount_paise: amountPaise }, merchantId: mid },
      )
      setLaunchMessage(`🏦 Demo working capital ${out.action === 'ACCEPTED' ? 'accepted' : 'already accepted'}: ${rupees(out.credit_paise)} added to your cash for this batch.`)
      await refreshLive()
    })
  }

  const handleCancelReservation = async (reservationId: number) => {
    if (!selectedId) return
    if (!window.confirm('Cancel this reservation? This frees spots and re-runs the launch gate.')) return
    try {
      await api(`/api/campaigns/${selectedId}/reservations/${reservationId}/cancel`, { method: 'POST', merchantId: mid })
      await refreshLive()
    } catch (e) {
      console.warn('Cancellation failed', e)
    }
  }

  // Not signed in: hero + sign-in card
  if (!merchant) {
    return (
      <div className="relative min-h-screen overflow-hidden">
        <ParticleField density={0.9} />
        <div className="blob w-[28rem] h-[28rem] -top-32 -left-24 bg-sky-300/30" />
        <div className="blob w-[24rem] h-[24rem] top-1/3 -right-24 bg-indigo-300/25" />

        <header className="relative z-10 max-w-6xl mx-auto px-5 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="brand-mark w-8 h-8 rounded-xl grid place-items-center text-white font-black text-sm">M</span>
            <span className="font-extrabold text-slate-950 tracking-tight">Paytm Mitra</span>
          </div>
          <span className="type-micro text-[10px] bg-amber-100/90 text-amber-900 font-bold px-2.5 py-1 rounded-full border border-amber-300/70">
            SYNTHETIC DATA / MOCK PAYMENTS
          </span>
        </header>

        <main className="relative z-10 max-w-6xl mx-auto px-5 sm:px-6 pt-6 pb-16 lg:pt-14 grid lg:grid-cols-[1.25fr_1fr] gap-10 lg:gap-14 items-center">
          <div>
            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={SPRING_CRISP}
              className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-slate-200 bg-white/70 backdrop-blur-md text-[11px] font-semibold text-slate-600 shadow-sm"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              Demand intelligence for neighbourhood shops
            </motion.p>
            <motion.h1
              className="mt-5 type-display text-5xl sm:text-6xl lg:text-7xl font-black"
              initial="hidden"
              animate="visible"
              variants={{ hidden: {}, visible: { transition: { staggerChildren: 0.09 } } }}
            >
              {['Discover.', 'Validate.', 'Launch.'].map((word) => (
                <motion.span
                  key={word}
                  className="text-gradient inline-block mr-3 pb-1"
                  variants={{
                    hidden: { opacity: 0, y: 48 },
                    visible: { opacity: 1, y: 0, transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] } },
                  }}
                >
                  {word}
                </motion.span>
              ))}
            </motion.h1>
            <motion.p
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.3, duration: 0.5, ease: [0.25, 0.46, 0.45, 0.94] }}
              className="mt-5 text-base sm:text-lg text-slate-500 max-w-xl leading-relaxed"
            >
              Mitra reads your WhatsApp enquiries, proves demand with ₹50 paid tokens, and unlocks
              production only when the numbers work. If they don't, every token is refunded.
            </motion.p>

            <div className="mt-8 grid grid-cols-1 sm:grid-cols-3 gap-3">
              {[
                { icon: '🔎', title: 'X-RAY demand', body: 'Chats and voice notes become ranked, evidence-linked opportunities.', blob: 'bg-sky-300/40' },
                { icon: '💸', title: 'Paid proof', body: 'Customers reserve with a UPI token. Only paid bookings count.', blob: 'bg-emerald-300/40' },
                { icon: '🛡️', title: 'Launch gate', body: 'Margin, cash, capacity and demand checked in plain Python.', blob: 'bg-indigo-300/40' },
              ].map((f, i) => (
                <motion.div
                  key={f.title}
                  initial={{ opacity: 0, y: 28 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.42 + i * 0.08, duration: 0.5, ease: [0.25, 0.46, 0.45, 0.94] }}
                  className="surface-card surface-card-interactive relative overflow-hidden rounded-2xl p-4"
                >
                  <div className={`blob w-24 h-24 -top-8 -right-8 ${f.blob}`} />
                  <div className="relative">
                    <div className="w-9 h-9 rounded-xl bg-slate-50 border border-slate-100 grid place-items-center text-base shadow-sm">{f.icon}</div>
                    <p className="mt-3 text-sm font-bold text-slate-900">{f.title}</p>
                    <p className="mt-1 text-xs text-slate-500 leading-relaxed">{f.body}</p>
                  </div>
                </motion.div>
              ))}
            </div>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 24, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ ...SPRING_CRISP, delay: 0.15 }}
            className="w-full max-w-md lg:justify-self-end"
          >
            <div className="relative rounded-3xl p-[1px] bg-gradient-to-br from-sky-300/70 via-white to-indigo-300/60 shadow-[0_30px_80px_-30px_rgba(37,99,235,0.45)]">
              <div className="rounded-3xl bg-white/85 backdrop-blur-xl py-8 px-6 sm:px-8">
                <h2 className="type-heading text-2xl font-black text-slate-950">Sign in to your studio</h2>
                <p className="mt-1 text-xs text-slate-500">Sharma Print Studio is ready with a live campaign.</p>
                <form onSubmit={handleLogin} className="mt-6 space-y-4">
                  <AnimatePresence>
                    {loginError && (
                      <motion.div
                        initial={{ opacity: 0, y: -4 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0 }}
                        className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-3 rounded-xl"
                      >
                        {loginError}
                      </motion.div>
                    )}
                  </AnimatePresence>

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">Merchant email</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full px-3.5 py-3 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5] focus:border-[#00b9f5] transition-shadow"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">Password</label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full px-3.5 py-3 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5] focus:border-[#00b9f5] transition-shadow"
                    />
                  </div>

                  <div className="bg-slate-50/90 p-3.5 rounded-xl border border-slate-200/80 text-[11px] text-slate-600 space-y-1">
                    <p className="font-bold text-slate-800">Demo credentials (prefilled)</p>
                    <p>Email: <code className="bg-white px-1.5 py-0.5 rounded border border-slate-200">sharma@printstudio.com</code></p>
                    <p>Password: <code className="bg-white px-1.5 py-0.5 rounded border border-slate-200">sharma123</code></p>
                  </div>

                  <button type="submit" className="btn-primary tactile w-full py-3.5 px-4 rounded-xl font-bold text-sm">
                    Enter the studio →
                  </button>
                </form>
              </div>
            </div>
          </motion.div>
        </main>
      </div>
    )
  }

  return (
    <div className="min-h-screen text-slate-900 pb-16">
      {/* Translucent Frosted Top Navbar */}
      <header className="glass-bar sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16 gap-3">
            {/* Left: Brand & Merchant info */}
            <div className="flex items-center space-x-3 min-w-0">
              <span className="brand-mark w-8 h-8 rounded-xl grid place-items-center text-white font-black text-sm shrink-0">M</span>
              <span className="font-black text-lg text-slate-950 tracking-tight">Mitra</span>
              <span className="text-[11px] font-bold text-[#0284c7] bg-sky-50 px-2 py-0.5 rounded-md border border-sky-200/80">
                PAYTM
              </span>
              <div className="h-5 w-px bg-slate-200/80 hidden sm:block" />
              <div className="hidden sm:flex flex-col min-w-0">
                <span className="text-xs font-bold text-slate-900 truncate">{merchant.name}</span>
                <span className="text-[10px] text-slate-500 tabular-nums">
                  {merchant.capacity_per_day} shirts/day • Budget ₹{(merchant.budget_paise / 100).toLocaleString('en-IN')}
                </span>
              </div>
            </div>

            {/* Right: Soundbox, Environment Badge & Logout */}
            <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
              <SoundboxControls sb={soundbox} />
              <span className="hidden md:inline-flex items-center px-2.5 py-1 rounded-full text-[10px] font-bold bg-amber-100/90 text-amber-900 border border-amber-300/70 type-micro">
                SYNTHETIC DATA / MOCK PAYMENTS
              </span>
              <button
                onClick={handleLogout}
                className="tactile text-xs font-semibold text-slate-600 hover:text-slate-950 bg-slate-200/60 hover:bg-slate-200 px-3 py-1.5 rounded-xl"
              >
                Sign Out
              </button>
            </div>
          </div>

          {/* Segmented Navigation Tabs */}
          <div className="pb-2.5 pt-0.5 overflow-x-auto">
            <SegmentedControl
              layoutId="merchant-nav-tab"
              ariaLabel="Merchant studio sections"
              roleMode="tablist"
              size="md"
              value={activeTab}
              onChange={setActiveTab}
              options={[
                { value: 'opportunities', label: '🎯 Opportunities & Demand' },
                { value: 'studio', label: '🛠️ Studio' },
                {
                  value: 'readiness',
                  label: (
                    <span className="tabular-nums">
                      🛡️ Launch gate ({readiness?.readiness_score || 0}%)
                    </span>
                  ),
                },
                {
                  value: 'reservations',
                  label: (
                    <span className="tabular-nums">
                      📋 Reservations ({reservations.length})
                    </span>
                  ),
                },
              ]}
            />
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-7">
        {activeTab !== 'opportunities' && campaigns.length > 1 && (
          <div className="mb-5 flex items-center gap-2.5 text-xs">
            <label htmlFor="campaign-picker" className="type-micro font-bold uppercase text-slate-500">
              Campaign
            </label>
            <select
              id="campaign-picker"
              value={selectedId ?? ''}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              className="tactile font-bold border border-slate-300/80 rounded-xl px-3 py-1.5 bg-white text-slate-900 shadow-sm max-w-full focus:outline-none focus:ring-2 focus:ring-[#00b9f5]"
            >
              {campaigns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} · {c.state.toLowerCase()} · v{c.version}
                </option>
              ))}
            </select>
          </div>
        )}

        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.16, ease: 'easeOut' }}
          >
            {/* ========================================================================= */}
            {/* TAB 1: OPPORTUNITIES DASHBOARD */}
            {/* ========================================================================= */}
            {activeTab === 'opportunities' && (
              <div className="space-y-6">
                <div className="surface-card relative overflow-hidden flex flex-col sm:flex-row justify-between items-start sm:items-end gap-5 p-6 sm:p-8 rounded-3xl">
                  <ParticleField density={0.6} />
                  <div className="blob w-72 h-72 -top-24 -right-16 bg-sky-300/30" />
                  <div className="blob w-60 h-60 -bottom-28 left-10 bg-indigo-300/25" />
                  <div className="relative">
                    <p className="type-micro text-[10px] font-bold uppercase text-sky-700">X-RAY · demand intelligence</p>
                    <h2 className="mt-1 type-display text-3xl sm:text-4xl font-black text-gradient">What your customers are asking for</h2>
                    <p className="text-sm text-slate-500 mt-2 leading-relaxed max-w-2xl">
                      {signalStats ? `Read ${signalStats.total} customer enquiries (${signalStats.noise} were noise). ` : ''}
                      Ranked by demand, shop capability, margin, capacity and timing. Every card links to its evidence.
                    </p>
                  </div>
                  <button
                    onClick={fetchOpportunities}
                    disabled={loadingOpps}
                    className="relative btn-primary tactile px-5 py-3 rounded-xl font-bold text-xs disabled:opacity-50 flex items-center space-x-1.5 shrink-0"
                  >
                    {loadingOpps ? <span>Analyzing Enquiries...</span> : <span>Re-Scan Demand Signals ↺</span>}
                  </button>
                </div>

                {mid && (
                  <XrayInputs
                    merchantId={mid}
                    whatsappEnabled={feature(config, 'whatsapp_import')}
                    voiceEnabled={feature(config, 'voice')}
                    aiAvailable={config.ai_available}
                    onImported={onImported}
                  />
                )}

                {/* Opportunity Cards */}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {opportunities.map((opp, idx) => (
                    <div
                      key={opp.id ?? idx}
                      className="surface-card surface-card-interactive relative overflow-hidden rounded-2xl p-5 flex flex-col justify-between"
                    >
                      <div className={`blob w-40 h-40 -top-14 -right-14 ${CARD_BLOBS[idx % CARD_BLOBS.length]}`} />
                      <div className="relative">
                        {/* Top Tag & Rank */}
                        <div className="flex items-center justify-between mb-3">
                          <span className="type-micro text-[10px] font-bold uppercase bg-sky-50 text-sky-800 border border-sky-200/80 px-2.5 py-0.5 rounded-full">
                            #{idx + 1} Ranked Opportunity
                          </span>
                          <span className="text-xs font-mono font-bold text-slate-800 bg-slate-100 px-2.5 py-0.5 rounded-full tabular-nums">
                            Score: {(opp.rank_score * 100).toFixed(0)}/100
                          </span>
                        </div>

                        <h3 className="type-heading font-extrabold text-base text-slate-950 mb-1.5">
                          {opp.title}
                        </h3>
                        <p className="text-xs text-slate-600 mb-3 leading-relaxed">
                          {opp.demand_summary}
                        </p>

                        {opp.insights && (
                          <div className="mb-3 space-y-1.5 text-[11px]">
                            <div className="flex flex-wrap gap-1.5">
                              <span className="bg-white/80 border border-slate-200 text-slate-700 font-semibold px-2 py-0.5 rounded-full tabular-nums">
                                💬 {opp.insights.total_mentions} message{opp.insights.total_mentions === 1 ? '' : 's'} from{' '}
                                <strong className="text-slate-950">{opp.insights.unique_requesters}</strong> customer{opp.insights.unique_requesters === 1 ? '' : 's'}
                              </span>
                              {opp.insights.event_date && (
                                <span className="bg-white/80 border border-slate-200 text-slate-700 font-semibold px-2 py-0.5 rounded-full">
                                  📅 Event {shortDate(opp.insights.event_date)}
                                  {opp.insights.other_event_dates?.length ? ` (+${opp.insights.other_event_dates.length} more)` : ''}
                                </span>
                              )}
                            </div>
                            {opp.insights.cutoff_note && (
                              <p
                                className={`px-2.5 py-1.5 rounded-lg border leading-snug ${
                                  opp.insights.cutoff_feasible
                                    ? 'bg-emerald-50/80 border-emerald-200 text-emerald-900'
                                    : 'bg-amber-50/80 border-amber-200 text-amber-900'
                                }`}
                              >
                                {opp.insights.cutoff_feasible ? '⏱️ ' : '⚠️ '}
                                {opp.insights.cutoff_note}
                              </p>
                            )}
                          </div>
                        )}

                        {(() => {
                          const fresh = opp.evidence_signal_ids.filter((id) => newEvidence.has(id))
                          if (!fresh.length) return null
                          const voice = fresh.filter((id) => newEvidence.get(id) === 'voice').length
                          const wa = fresh.length - voice
                          return (
                            <motion.div
                              initial={{ opacity: 0, scale: 0.94 }}
                              animate={{ opacity: 1, scale: 1 }}
                              transition={SPRING_CRISP}
                              className="mb-3 inline-flex flex-wrap gap-1.5 text-[10px] font-bold"
                            >
                              <span className="bg-emerald-600 text-white px-2.5 py-0.5 rounded-full">+{fresh.length} new evidence</span>
                              {wa > 0 && <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-full">💬 {wa} WhatsApp</span>}
                              {voice > 0 && <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-full">🎙️ {voice} voice</span>}
                            </motion.div>
                          )
                        })()}

                        {/* Score Breakdown Bars */}
                        <div className="bg-slate-50/80 backdrop-blur-sm p-3.5 rounded-xl border border-slate-200/60 mb-4 space-y-2 text-[11px]">
                          {SCORE_METRICS.map(({ key, label }) => {
                            const pct = Math.round(opp.score_breakdown[key] * 100)
                            return (
                              <div key={key} className="space-y-1">
                                <div className="flex justify-between items-center">
                                  <span className="text-slate-600">{label}</span>
                                  <span className="font-mono font-semibold text-slate-900 tabular-nums">{pct}%</span>
                                </div>
                                <div className="h-1.5 rounded-full bg-slate-200/80 overflow-hidden">
                                  <div
                                    className="h-full rounded-full bar-gradient transition-all duration-500"
                                    style={{ width: `${pct}%` }}
                                  />
                                </div>
                              </div>
                            )
                          })}
                        </div>
                      </div>

                      {/* Actions */}
                      <div className="relative space-y-2 pt-3 border-t border-slate-100">
                        <button
                          onClick={() => openEvidenceDrawer(opp)}
                          className="tactile w-full py-2 px-3 text-xs font-bold text-slate-700 bg-slate-100 hover:bg-slate-200/80 rounded-xl"
                        >
                          Inspect Evidence ({opp.evidence_signal_ids.length} Inquiries)
                        </button>
                        <button
                          onClick={() => convertOppToCampaign(opp)}
                          className="tactile w-full py-2.5 px-3 text-xs font-bold btn-primary rounded-xl shadow-sm"
                        >
                          Convert to Campaign Draft →
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* ========================================================================= */}
            {/* TAB 2: STUDIO (what-if) */}
            {/* ========================================================================= */}
            {activeTab === 'studio' && (
              selectedCampaign ? (
                <WhatIfStudio campaign={selectedCampaign} busy={busy} onSave={(patch, label) => patchCampaign(patch, label, 'save')} />
              ) : (
                <EmptyCampaign />
              )
            )}

            {/* ========================================================================= */}
            {/* TAB 3: LAUNCH GATE */}
            {/* ========================================================================= */}
            {activeTab === 'readiness' && (
              selectedCampaign ? (
                <div className="space-y-6">
                  <GateChecklist
                    campaign={selectedCampaign}
                    readiness={readiness}
                    reservations={reservations}
                    busy={busy}
                    message={launchMessage}
                    lastUpdated={lastUpdated}
                    live={liveEnabled}
                    storefrontUrl={`${PUBLIC_BASE_URL}/c/${selectedCampaign.slug}`}
                    onPublish={handlePublish}
                    onLaunch={handleLaunch}
                    onPatch={(patch, label) => patchCampaign(patch, label, 'patch')}
                    onSimulateDeadline={feature(config, 'auto_refund') ? handleSimulateDeadline : undefined}
                    onAcceptLoan={feature(config, 'working_capital') ? handleAcceptLoan : undefined}
                  />
                  {['VALIDATING', 'READY', 'APPROVED'].includes(selectedCampaign.state) && mid && feature(config, 'share_kit') && (
                    <ShareKit campaignId={selectedCampaign.id} merchantId={mid} refreshKey={`${selectedCampaign.version}-${selectedCampaign.reserved_units}`} />
                  )}
                  {['APPROVED', 'IN_PRODUCTION', 'FULFILLED'].includes(selectedCampaign.state) && mid && (
                    <ProductionPanel
                      campaignId={selectedCampaign.id}
                      merchantId={mid}
                      refreshKey={`${selectedCampaign.version}-${paidRes.length}`}
                    />
                  )}
                </div>
              ) : (
                <EmptyCampaign />
              )
            )}

            {/* ========================================================================= */}
            {/* TAB 4: RESERVATIONS LIST */}
            {/* ========================================================================= */}
            {activeTab === 'reservations' && (
              <div className="space-y-6 overflow-x-auto">
                <div className="surface-card flex flex-col sm:flex-row justify-between sm:items-center gap-4 p-6 rounded-2xl">
                  <div>
                    <h2 className="type-heading text-xl font-black text-slate-950">Reservations</h2>
                    <p className="text-xs text-slate-500 mt-1">
                      Live pre-order bookings for {selectedCampaign?.title || 'active campaign'}.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs font-bold tabular-nums">
                    <span className="bg-emerald-50 text-emerald-800 border border-emerald-200/80 px-3 py-1.5 rounded-xl">
                      Paid: {paidRes.reduce((s, r) => s + r.units_reserved, 0)} units
                    </span>
                    <span className="bg-amber-50 text-amber-800 border border-amber-200/80 px-3 py-1.5 rounded-xl">
                      Awaiting token: {unpaidRes.reduce((s, r) => s + r.units_reserved, 0)} units
                    </span>
                    <span className="bg-slate-100 text-slate-700 px-3 py-1.5 rounded-xl">
                      Spots held: {selectedCampaign?.reserved_units || 0} / {selectedCampaign?.max_units || 0}
                    </span>
                  </div>
                </div>

                <div className="surface-card rounded-2xl overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50/90 text-slate-600 font-bold border-b border-slate-200/80">
                      <tr>
                        <th className="py-3.5 px-4">Reservation code</th>
                        <th className="py-3.5 px-4">Customer</th>
                        <th className="py-3.5 px-4">Phone</th>
                        <th className="py-3.5 px-4">Units</th>
                        <th className="py-3.5 px-4">Status</th>
                        <th className="py-3.5 px-4 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {reservations.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="py-10 text-center text-slate-400">
                            No reservations recorded yet for this campaign.
                          </td>
                        </tr>
                      ) : (
                        reservations.map((r) => (
                          <tr key={r.id} className="hover:bg-slate-50/70 transition-colors">
                            <td className="py-3 px-4 font-mono font-bold text-slate-900">
                              {r.voucher_code}
                            </td>
                            <td className="py-3 px-4 font-semibold text-slate-800">
                              {r.customer_name}
                            </td>
                            <td className="py-3 px-4 font-mono text-slate-600 tabular-nums">
                              {r.customer_phone}
                            </td>
                            <td className="py-3 px-4">
                              <div className="font-bold tabular-nums">{r.units_reserved}</div>
                              {r.sizes && <div className="text-[10px] text-slate-500 whitespace-nowrap">{sizeSummary(r.sizes)}</div>}
                              {r.line_items && <div className="text-[10px] text-slate-400">group order</div>}
                            </td>
                            <td className="py-3 px-4">
                              <span
                                className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold whitespace-nowrap ${
                                  r.status === 'CONFIRMED' || r.status === 'REDEEMED'
                                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200/80'
                                    : r.status === 'PENDING_PAYMENT'
                                      ? 'bg-amber-50 text-amber-800 border border-amber-200/80'
                                      : 'bg-slate-100 text-slate-500'
                                }`}
                              >
                                {r.status === 'CONFIRMED' ? '✓ Paid' : r.status === 'PENDING_PAYMENT' ? '⏳ Awaiting token' : r.status === 'REDEEMED' ? '✓ Collected' : r.status === 'REFUNDED' ? '↩️ Refunded' : r.status.toLowerCase()}
                              </span>
                            </td>
                            <td className="py-3 px-4 text-right">
                              {r.status !== 'CANCELLED' && (
                                <button
                                  onClick={() => handleCancelReservation(r.id)}
                                  className="tactile text-[11px] font-bold text-red-600 hover:text-red-800 bg-red-50 hover:bg-red-100 px-2.5 py-1 rounded-lg"
                                >
                                  Cancel & Free Spots
                                </button>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </main>
      <SoundboxToasts sb={soundbox} />

      {/* ========================================================================= */}
      {/* SWIPEABLE EVIDENCE DRAWER */}
      {/* ========================================================================= */}
      <SwipeableDrawer
        open={drawerOpen && !!selectedOpp}
        onClose={() => setDrawerOpen(false)}
        title="Demand Evidence Drawer"
        subtitle={selectedOpp ? `${selectedOpp.title} • ${selectedOpp.evidence_signal_ids.length} Signals` : undefined}
        footer={
          selectedOpp && (
            <button
              onClick={() => {
                setDrawerOpen(false)
                convertOppToCampaign(selectedOpp)
              }}
              className="tactile w-full py-2.5 px-4 rounded-xl font-bold text-xs btn-primary shadow-sm"
            >
              Create Campaign from this Evidence →
            </button>
          )
        }
      >
        {loadingEvidence ? (
          <div className="py-12 text-center text-xs text-slate-400">Loading evidence signals...</div>
        ) : (
          [...evidenceSignals]
            .sort((a, b) => Number(newEvidence.has(b.id)) - Number(newEvidence.has(a.id)))
            .map((sig) => (
              <div
                key={sig.id}
                className={`p-3.5 rounded-2xl border space-y-1.5 transition-colors ${
                  newEvidence.has(sig.id)
                    ? 'border-emerald-300 bg-emerald-50/90'
                    : 'border-slate-200/80 bg-white/80'
                }`}
              >
                <div className="flex justify-between items-center text-[10px]">
                  <span className="font-mono font-bold text-slate-500 tabular-nums">
                    Signal #{sig.id}
                    {newEvidence.has(sig.id) && (
                      <span className="ml-1.5 bg-emerald-600 text-white px-1.5 py-0.5 rounded-full font-sans">NEW</span>
                    )}
                  </span>
                  <span className="type-micro bg-sky-100/90 text-sky-800 px-2 py-0.5 rounded-full font-bold uppercase">
                    {sig.source}
                  </span>
                </div>
                <p className="text-xs text-slate-800 leading-relaxed font-sans">“{sig.raw_text}”</p>
                {(sig.detected_quantity || sig.intent_score > 0) && (
                  <div className="flex items-center space-x-3 text-[11px] text-slate-500 pt-1.5 border-t border-slate-100 tabular-nums">
                    {sig.detected_quantity && (
                      <span>
                        Qty: <strong className="text-slate-700">{sig.detected_quantity}</strong>
                      </span>
                    )}
                    {sig.intent_score > 0 && (
                      <span>
                        Intent Score: <strong className="text-slate-700">{sig.intent_score}/100</strong>
                      </span>
                    )}
                  </div>
                )}
              </div>
            ))
        )}
      </SwipeableDrawer>
    </div>
  )
}
