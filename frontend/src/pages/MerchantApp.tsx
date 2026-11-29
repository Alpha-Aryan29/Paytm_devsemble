import React, { useCallback, useEffect, useRef, useState } from 'react'
import GateChecklist from '../components/GateChecklist'
import ProductionPanel from '../components/ProductionPanel'
import ShareKit, { PUBLIC_BASE_URL } from '../components/ShareKit'
import { SoundboxControls, SoundboxToasts, useSoundbox } from '../components/Soundbox'
import { sizeSummary } from '../lib/sizes'
import WhatIfStudio from '../components/WhatIfStudio'
import XrayInputs, { ImportResult } from '../components/XrayInputs'
import { api, AppConfig, DEFAULT_CONFIG, feature, rupees } from '../lib/api'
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
}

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

const POLL_MS = 3000

function EmptyCampaign() {
  return (
    <div className="bg-white p-8 rounded-2xl border border-slate-200 text-sm text-slate-500 text-center">
      No campaign yet. Go to <strong>Opportunities</strong> and turn one into a campaign.
    </div>
  )
}

export default function MerchantApp() {
  // Auth state
  const [merchant, setMerchant] = useState<Merchant | null>(() => {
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

  const [activeTab, setActiveTab] = useState<'opportunities' | 'studio' | 'readiness' | 'reservations'>('opportunities')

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
      const data = await api<{ merchant: Merchant }>('/api/auth/login', { body: { email, password } })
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

  const handleLogout = () => {
    setMerchant(null)
    setCampaigns([])
    setSelectedId(null)
    try {
      localStorage.removeItem('mitra_merchant')
    } catch {
      /* ignore */
    }
  }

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

  // Initial load: once per login (the old code re-ran X-RAY on every campaign selection).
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
  const soundbox = useSoundbox(selectedCampaign, reservationsFor === selectedId ? reservations : null, feature(config, 'soundbox'))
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

  // If not logged in, render Paytm Blue Login View
  if (!merchant) {
    return (
      <div className="min-h-screen bg-slate-100 flex flex-col justify-center py-12 sm:px-6 lg:px-8">
        <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
          <div className="inline-flex items-center space-x-2 bg-white px-4 py-1.5 rounded-full shadow-sm border border-slate-200 mb-4">
            <span className="font-extrabold text-lg text-slate-900 tracking-tight">MITRA</span>
            <span className="text-sm font-bold text-[#00b9f5] bg-sky-50 px-2 py-0.5 rounded">PAYTM</span>
            <span className="text-xs bg-amber-100 text-amber-900 font-bold px-2.5 py-0.5 rounded border border-amber-300">
              SYNTHETIC DATA / MOCK PAYMENTS
            </span>
          </div>
          <h2 className="text-2xl font-black text-slate-900">Merchant Growth Studio</h2>
          <p className="mt-1 text-xs text-slate-500">
            Sign in to spot unmet demand, test it with paid reservations, and launch only when the numbers work.
          </p>
        </div>

        <div className="mt-6 sm:mx-auto sm:w-full sm:max-w-md">
          <div className="bg-white py-8 px-6 shadow-md rounded-2xl border border-slate-200 sm:px-10">
            <form onSubmit={handleLogin} className="space-y-4">
              {loginError && (
                <div className="bg-red-50 border border-red-200 text-red-700 text-xs p-3 rounded-lg">
                  {loginError}
                </div>
              )}

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Merchant Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5]"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  Password
                </label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-[#00b9f5]"
                />
              </div>

              <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-[11px] text-slate-600 space-y-1">
                <p className="font-semibold text-slate-800">Seeded Credentials:</p>
                <p>Email: <code className="bg-white px-1 py-0.5 rounded border">sharma@printstudio.com</code></p>
                <p>Password: <code className="bg-white px-1 py-0.5 rounded border">sharma123</code></p>
              </div>

              <button
                type="submit"
                className="w-full py-3 px-4 rounded-xl font-bold text-sm text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] shadow-sm transition-all"
              >
                Sign In to Studio →
              </button>
            </form>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 pb-16">
      {/* Top Navbar */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            {/* Left: Brand & Merchant info */}
            <div className="flex items-center space-x-3">
              <span className="font-black text-xl text-slate-950 tracking-tight">MITRA</span>
              <span className="text-xs font-bold text-[#00b9f5] bg-sky-50 px-2 py-0.5 rounded border border-sky-200">
                PAYTM
              </span>
              <div className="h-5 w-px bg-slate-200 hidden sm:block"></div>
              <div className="hidden sm:flex flex-col">
                <span className="text-xs font-bold text-slate-900">{merchant.name}</span>
                <span className="text-[10px] text-slate-400">
                  Capacity: {merchant.capacity_per_day} shirts/day • Budget: ₹{(merchant.budget_paise / 100).toLocaleString('en-IN')}
                </span>
              </div>
            </div>

            {/* Right: Environment Badge & Logout */}
            <div className="flex items-center gap-2 sm:gap-3">
              <SoundboxControls sb={soundbox} />
              <span className="hidden md:inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-900 border border-amber-300">
                SYNTHETIC DATA / MOCK PAYMENTS
              </span>
              <button
                onClick={handleLogout}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800 bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg transition-all"
              >
                Sign Out
              </button>
            </div>
          </div>

          {/* Navigation Tabs */}
          <div className="flex space-x-6 -mb-px overflow-x-auto text-xs font-bold border-t border-slate-100">
            <button
              onClick={() => setActiveTab('opportunities')}
              className={`py-3 border-b-2 whitespace-nowrap transition-all ${
                activeTab === 'opportunities'
                  ? 'border-[#00b9f5] text-slate-950'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              🎯 Opportunities & Demand
            </button>
            <button
              onClick={() => setActiveTab('studio')}
              className={`py-3 border-b-2 whitespace-nowrap transition-all ${
                activeTab === 'studio'
                  ? 'border-[#00b9f5] text-slate-950'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              🛠️ Studio
            </button>
            <button
              onClick={() => setActiveTab('readiness')}
              className={`py-3 border-b-2 whitespace-nowrap transition-all ${
                activeTab === 'readiness'
                  ? 'border-[#00b9f5] text-slate-950'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              🛡️ Launch gate ({readiness?.readiness_score || 0}%)
            </button>
            <button
              onClick={() => setActiveTab('reservations')}
              className={`py-3 border-b-2 whitespace-nowrap transition-all ${
                activeTab === 'reservations'
                  ? 'border-[#00b9f5] text-slate-950'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              📋 Reservations ({reservations.length})
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab !== 'opportunities' && campaigns.length > 1 && (
          <div className="mb-4 flex items-center gap-2 text-xs">
            <label htmlFor="campaign-picker" className="font-bold text-slate-500">Campaign</label>
            <select
              id="campaign-picker"
              value={selectedId ?? ''}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              className="font-bold border border-slate-300 rounded-lg px-2 py-1.5 bg-white text-slate-800 max-w-full"
            >
              {campaigns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} · {c.state.toLowerCase()} · v{c.version}
                </option>
              ))}
            </select>
          </div>
        )}
        {/* ========================================================================= */}
        {/* TAB 1: OPPORTUNITIES DASHBOARD */}
        {/* ========================================================================= */}
        {activeTab === 'opportunities' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
              <div>
                <h2 className="text-xl font-black text-slate-950">AI Demand Intelligence</h2>
                <p className="text-xs text-slate-500 mt-1">
                  {signalStats ? `X-RAY read ${signalStats.total} customer enquiries (${signalStats.noise} were noise). ` : ''}Ranked by demand, shop capability, margin, capacity and timing. Every card links to its evidence.
                </p>
              </div>
              <button
                onClick={fetchOpportunities}
                disabled={loadingOpps}
                className="px-4 py-2.5 rounded-xl bg-[#00b9f5] text-slate-950 font-bold text-xs shadow-sm hover:bg-[#00a3d9] disabled:opacity-50 transition-all flex items-center space-x-1.5"
              >
                {loadingOpps ? (
                  <span>Analyzing Enquiries...</span>
                ) : (
                  <span>Re-Scan Demand Signals ↺</span>
                )}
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
                  key={idx}
                  className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 flex flex-col justify-between hover:border-[#00b9f5] transition-all"
                >
                  <div>
                    {/* Top Tag & Rank */}
                    <div className="flex items-center justify-between mb-3">
                      <span className="text-[10px] font-bold uppercase tracking-wider bg-sky-50 text-sky-800 border border-sky-200 px-2 py-0.5 rounded-full">
                        #{idx + 1} Ranked Opportunity
                      </span>
                      <span className="text-xs font-mono font-bold text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                        Score: {(opp.rank_score * 100).toFixed(0)}/100
                      </span>
                    </div>

                    <h3 className="font-extrabold text-base text-slate-900 mb-1.5 leading-snug">
                      {opp.title}
                    </h3>
                    <p className="text-xs text-slate-600 mb-3 leading-relaxed">
                      {opp.demand_summary}
                    </p>
                    {(() => {
                      const fresh = opp.evidence_signal_ids.filter((id) => newEvidence.has(id))
                      if (!fresh.length) return null
                      const voice = fresh.filter((id) => newEvidence.get(id) === 'voice').length
                      const wa = fresh.length - voice
                      return (
                        <div className="mb-3 inline-flex flex-wrap gap-1.5 text-[10px] font-bold">
                          <span className="bg-emerald-600 text-white px-2 py-0.5 rounded-full">+{fresh.length} new evidence</span>
                          {wa > 0 && <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-full">💬 {wa} WhatsApp</span>}
                          {voice > 0 && <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-2 py-0.5 rounded-full">🎙️ {voice} voice</span>}
                        </div>
                      )
                    })()}

                    {/* Score Breakdown Pills */}
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-100 mb-4 space-y-1.5 text-[11px]">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Demand Volume (30%)</span>
                        <span className="font-mono font-semibold text-slate-800">
                          {(opp.score_breakdown.demand * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Merchant Capability (25%)</span>
                        <span className="font-mono font-semibold text-slate-800">
                          {(opp.score_breakdown.capability * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Unit Economics (20%)</span>
                        <span className="font-mono font-semibold text-slate-800">
                          {(opp.score_breakdown.economics * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Capacity Fit (15%)</span>
                        <span className="font-mono font-semibold text-slate-800">
                          {(opp.score_breakdown.capacity * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Fest Season Timing (10%)</span>
                        <span className="font-mono font-semibold text-slate-800">
                          {(opp.score_breakdown.timing * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="space-y-2 pt-2 border-t border-slate-100">
                    <button
                      onClick={() => openEvidenceDrawer(opp)}
                      className="w-full py-2 px-3 text-xs font-bold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg transition-all"
                    >
                      Inspect Evidence ({opp.evidence_signal_ids.length} Inquiries)
                    </button>
                    <button
                      onClick={() => convertOppToCampaign(opp)}
                      className="w-full py-2 px-3 text-xs font-bold text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] rounded-lg transition-all shadow-sm"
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
            <div className="flex justify-between items-center bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
              <div>
                <h2 className="text-xl font-black text-slate-950">Reservations</h2>
                <p className="text-xs text-slate-500 mt-1">
                  Live pre-order bookings for {selectedCampaign?.title || 'active campaign'}.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 text-xs font-bold">
                <span className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-3 py-1.5 rounded-lg">
                  Paid: {paidRes.reduce((s, r) => s + r.units_reserved, 0)} units
                </span>
                <span className="bg-amber-50 text-amber-800 border border-amber-200 px-3 py-1.5 rounded-lg">
                  Awaiting token: {unpaidRes.reduce((s, r) => s + r.units_reserved, 0)} units
                </span>
                <span className="bg-slate-100 text-slate-700 px-3 py-1.5 rounded-lg">
                  Spots held: {selectedCampaign?.reserved_units || 0} / {selectedCampaign?.max_units || 0}
                </span>
              </div>
            </div>

            <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4">Reservation code</th>
                    <th className="py-3 px-4">Customer</th>
                    <th className="py-3 px-4">Phone</th>
                    <th className="py-3 px-4">Units</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {reservations.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 text-center text-slate-400">
                        No reservations recorded yet for this campaign.
                      </td>
                    </tr>
                  ) : (
                    reservations.map((r) => (
                      <tr key={r.id} className="hover:bg-slate-50/50">
                        <td className="py-3 px-4 font-mono font-bold text-slate-900">
                          {r.voucher_code}
                        </td>
                        <td className="py-3 px-4 font-semibold text-slate-800">
                          {r.customer_name}
                        </td>
                        <td className="py-3 px-4 font-mono text-slate-600">
                          {r.customer_phone}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-bold">{r.units_reserved}</div>
                          {r.sizes && <div className="text-[10px] text-slate-500 whitespace-nowrap">{sizeSummary(r.sizes)}</div>}
                          {r.line_items && <div className="text-[10px] text-slate-400">group order</div>}
                        </td>
                        <td className="py-3 px-4">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold whitespace-nowrap ${
                              r.status === 'CONFIRMED' || r.status === 'REDEEMED'
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                : r.status === 'PENDING_PAYMENT'
                                  ? 'bg-amber-50 text-amber-800 border border-amber-200'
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
                              className="text-[11px] font-bold text-red-600 hover:text-red-800 bg-red-50 hover:bg-red-100 px-2.5 py-1 rounded transition-all"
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
      </main>
      <SoundboxToasts sb={soundbox} />

      {/* ========================================================================= */}
      {/* EVIDENCE DRAWER SLIDE-OVER */}
      {/* ========================================================================= */}
      {drawerOpen && selectedOpp && (
        <div className="fixed inset-0 z-50 overflow-hidden">
          <div
            className="absolute inset-0 bg-slate-950/40 backdrop-blur-sm transition-opacity"
            onClick={() => setDrawerOpen(false)}
          ></div>

          <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
            <div className="w-screen max-w-md bg-white shadow-2xl border-l border-slate-200 flex flex-col">
              {/* Drawer Header */}
              <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-slate-50">
                <div>
                  <h3 className="font-black text-slate-900 text-base">Demand Evidence Drawer</h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {selectedOpp.title} • {selectedOpp.evidence_signal_ids.length} Signals
                  </p>
                </div>
                <button
                  onClick={() => setDrawerOpen(false)}
                  className="w-8 h-8 rounded-full bg-slate-200 hover:bg-slate-300 font-bold flex items-center justify-center text-slate-700"
                >
                  ✕
                </button>
              </div>

              {/* Drawer Content */}
              <div className="flex-1 overflow-y-auto p-5 space-y-3">
                {loadingEvidence ? (
                  <div className="py-12 text-center text-xs text-slate-400">Loading evidence signals...</div>
                ) : (
                  [...evidenceSignals].sort((a, b) => Number(newEvidence.has(b.id)) - Number(newEvidence.has(a.id))).map((sig) => (
                    <div
                      key={sig.id}
                      className={`p-3.5 rounded-xl border space-y-1.5 ${newEvidence.has(sig.id) ? 'border-emerald-300 bg-emerald-50' : 'border-slate-200 bg-slate-50'}`}
                    >
                      <div className="flex justify-between items-center text-[10px]">
                        <span className="font-mono font-bold text-slate-500">
                          Signal #{sig.id}
                          {newEvidence.has(sig.id) && <span className="ml-1.5 bg-emerald-600 text-white px-1.5 py-0.5 rounded font-sans">NEW</span>}
                        </span>
                        <span className="bg-sky-100 text-sky-800 px-1.5 py-0.5 rounded font-semibold uppercase">
                          {sig.source}
                        </span>
                      </div>
                      <p className="text-xs text-slate-800 leading-relaxed font-sans">
                        "{sig.raw_text}"
                      </p>
                      <div className="flex items-center space-x-3 text-[11px] text-slate-500 pt-1 border-t border-slate-100">
                        {sig.detected_quantity && (
                          <span>Qty: <strong>{sig.detected_quantity}</strong></span>
                        )}
                        {sig.intent_score > 0 && <span>Intent Score: <strong>{sig.intent_score}/100</strong></span>}
                      </div>
                    </div>
                  ))
                )}
              </div>

              {/* Drawer Footer */}
              <div className="p-4 border-t border-slate-200 bg-slate-50">
                <button
                  onClick={() => {
                    setDrawerOpen(false)
                    convertOppToCampaign(selectedOpp)
                  }}
                  className="w-full py-2.5 px-4 rounded-xl font-bold text-xs text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] transition-all"
                >
                  Create Campaign from this Evidence →
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
