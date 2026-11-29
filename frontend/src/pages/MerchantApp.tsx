import React, { useEffect, useState, useCallback } from 'react'
import { Link } from 'react-router-dom'

interface Merchant {
  id: number
  name: string
  email: string
  capabilities: string[]
  capacity_per_day: number
  budget_paise: number
}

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

interface Campaign {
  id: number
  merchant_id: number
  title: string
  slug: string
  item_name: string
  version: number
  state: string
  base_price_paise: number
  target_price_paise: number
  cost_price_paise: number
  fixed_cost_paise: number
  voucher_deposit_paise: number
  min_units: number
  max_units: number
  reserved_units: number
  production_days: number
  costs_verified: boolean
  approved_version?: number
  marketing_copy?: string
  terms?: string
}

interface GateResult {
  passed: boolean
  reason: string
  details: Record<string, any>
}

interface ReadinessData {
  campaign_id: number
  state: string
  version: number
  is_ready: boolean
  readiness_score: number
  break_even_units: number
  buffered_target_units: number
  confirmed_units: number
  capacity_units: number
  required_cash_paise: number
  merchant_budget_paise: number
  unit_contribution_paise: number
  projected_margin_paise: number
  gates: Record<string, GateResult>
}

interface StressRow {
  units: number
  revenue_paise: number
  variable_cost_paise: number
  fixed_cost_paise: number
  total_cost_paise: number
  net_contribution_paise: number
  is_profitable: boolean
}

interface Reservation {
  id: number
  customer_name: string
  customer_phone: string
  customer_email?: string
  units_reserved: number
  deposit_paid_paise: number
  idempotency_key: string
  voucher_code: string
  status: string
  consent_at?: string
  created_at?: string
}

const API_BASE = 'http://localhost:8000'

export default function MerchantApp() {
  // Auth state
  const [merchant, setMerchant] = useState<Merchant | null>(() => {
    const saved = localStorage.getItem('mitra_merchant')
    return saved ? JSON.parse(saved) : null
  })
  const [email, setEmail] = useState('sharma@printstudio.com')
  const [password, setPassword] = useState('sharma123')
  const [loginError, setLoginError] = useState<string | null>(null)

  // Navigation tab
  const [activeTab, setActiveTab] = useState<'opportunities' | 'studio' | 'readiness' | 'reservations'>('opportunities')

  // Opportunities state
  const [opportunities, setOpportunities] = useState<Opportunity[]>([])
  const [loadingOpps, setLoadingOpps] = useState(false)
  const [selectedOpp, setSelectedOpp] = useState<Opportunity | null>(null)
  const [evidenceSignals, setEvidenceSignals] = useState<DemandSignal[]>([])
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [loadingEvidence, setLoadingEvidence] = useState(false)

  // Campaigns state
  const [campaigns, setCampaigns] = useState<Campaign[]>([])
  const [selectedCampaign, setSelectedCampaign] = useState<Campaign | null>(null)

  // Launch Studio parameters
  const [targetPriceRs, setTargetPriceRs] = useState(399)
  const [costPriceRs, setCostPriceRs] = useState(180)
  const [fixedCostRs, setFixedCostRs] = useState(5000)
  const [maxCapacity, setMaxCapacity] = useState(50)
  const [bufferPct, setBufferPct] = useState(20)
  const [costsVerified, setCostsVerified] = useState(true)

  // Live simulation state
  const [simData, setSimData] = useState<{
    contribution_paise: number
    break_even_units: number
    buffered_target_units: number
    stress_table: StressRow[]
  } | null>(null)
  const [simulating, setSimulating] = useState(false)

  // Readiness state
  const [readiness, setReadiness] = useState<ReadinessData | null>(null)
  const [launchMessage, setLaunchMessage] = useState<string | null>(null)
  const [launching, setLaunching] = useState(false)

  // Reservations state
  const [reservations, setReservations] = useState<Reservation[]>([])

  // 1. Auth handlers
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoginError(null)
    try {
      const res = await fetch(`${API_BASE}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || 'Login failed')
      }
      const data = await res.json()
      setMerchant(data.merchant)
      localStorage.setItem('mitra_merchant', JSON.stringify(data.merchant))
    } catch (err: any) {
      setLoginError(err.message || 'Login failed')
    }
  }

  const handleLogout = () => {
    setMerchant(null)
    localStorage.removeItem('mitra_merchant')
  }

  // 2. Fetch opportunities
  const fetchOpportunities = useCallback(async () => {
    if (!merchant) return
    setLoadingOpps(true)
    try {
      const res = await fetch(`${API_BASE}/api/opportunities/generate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Merchant-Id': String(merchant.id),
        },
        body: JSON.stringify({ merchant_id: merchant.id }),
      })
      if (res.ok) {
        const data = await res.json()
        setOpportunities(data.opportunities || [])
      }
    } catch (e) {
      console.error('Failed to generate opportunities', e)
    } finally {
      setLoadingOpps(false)
    }
  }, [merchant])

  // 3. Fetch campaigns
  const fetchCampaigns = useCallback(async () => {
    if (!merchant) return
    try {
      const res = await fetch(`${API_BASE}/api/campaigns?merchant_id=${merchant.id}`, {
        headers: { 'X-Merchant-Id': String(merchant.id) },
      })
      if (res.ok) {
        const data: Campaign[] = await res.json()
        setCampaigns(data)
        if (data.length > 0 && !selectedCampaign) {
          selectCampaign(data[0])
        }
      }
    } catch (e) {
      console.error('Failed to list campaigns', e)
    }
  }, [merchant, selectedCampaign])

  const selectCampaign = (c: Campaign) => {
    setSelectedCampaign(c)
    setTargetPriceRs(Math.round(c.target_price_paise / 100))
    setCostPriceRs(Math.round(c.cost_price_paise / 100))
    setFixedCostRs(Math.round(c.fixed_cost_paise / 100))
    setMaxCapacity(c.max_units)
    setCostsVerified(c.costs_verified)
  }

  // 4. Live economics simulation
  const runSimulation = useCallback(async () => {
    if (targetPriceRs <= costPriceRs) return
    setSimulating(true)
    try {
      const payload = {
        price_paise: targetPriceRs * 100,
        variable_cost_paise: costPriceRs * 100,
        fixed_cost_paise: fixedCostRs * 100,
        buffer_pct: bufferPct / 100.0,
        units_list: [10, 18, 25, 35, 50, 60],
      }
      const res = await fetch(`${API_BASE}/api/economics/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        const data = await res.json()
        setSimData(data)
      }
    } catch (e) {
      console.error('Economics simulation failed', e)
    } finally {
      setSimulating(false)
    }
  }, [targetPriceRs, costPriceRs, fixedCostRs, bufferPct])

  // 5. Fetch readiness
  const fetchReadiness = useCallback(async (campaignId: number) => {
    if (!merchant) return
    try {
      const res = await fetch(`${API_BASE}/api/campaigns/${campaignId}/readiness`, {
        headers: { 'X-Merchant-Id': String(merchant.id) },
      })
      if (res.ok) {
        const data: ReadinessData = await res.json()
        setReadiness(data)
      }
    } catch (e) {
      console.error('Readiness check failed', e)
    }
  }, [merchant])

  // 6. Fetch reservations
  const fetchReservations = useCallback(async (campaignId: number) => {
    if (!merchant) return
    try {
      const res = await fetch(`${API_BASE}/api/campaigns/${campaignId}/reservations`, {
        headers: { 'X-Merchant-Id': String(merchant.id) },
      })
      if (res.ok) {
        const data = await res.json()
        setReservations(data)
      }
    } catch (e) {
      console.error('Failed to fetch reservations', e)
    }
  }, [merchant])

  // Initial load when logged in
  useEffect(() => {
    if (merchant) {
      fetchOpportunities()
      fetchCampaigns()
    }
  }, [merchant, fetchOpportunities, fetchCampaigns])

  // Re-run simulation when studio inputs change
  useEffect(() => {
    runSimulation()
  }, [runSimulation])

  // Fetch readiness and reservations when selected campaign changes
  useEffect(() => {
    if (selectedCampaign) {
      fetchReadiness(selectedCampaign.id)
      fetchReservations(selectedCampaign.id)
    }
  }, [selectedCampaign, fetchReadiness, fetchReservations])

  // Open evidence drawer
  const openEvidenceDrawer = async (opp: Opportunity) => {
    setSelectedOpp(opp)
    setDrawerOpen(true)
    setLoadingEvidence(true)
    try {
      const idQuery = opp.evidence_signal_ids.join(',')
      const res = await fetch(`${API_BASE}/api/opportunities/signals?ids=${idQuery}`, {
        headers: { 'X-Merchant-Id': String(merchant?.id ?? '') },
      })
      if (res.ok) {
        const data = await res.json()
        setEvidenceSignals(data)
      }
    } catch (e) {
      console.error('Failed to load evidence', e)
    } finally {
      setLoadingEvidence(false)
    }
  }

  // Create campaign draft from opportunity
  const convertOppToCampaign = async (opp: Opportunity) => {
    if (!merchant) return
    try {
      const payload = {
        merchant_id: merchant.id,
        opportunity_id: opp.id,
        title: opp.title,
        item_name: opp.product_category === 't_shirt' ? 'Custom Fest T-Shirt' : opp.title,
        target_price_paise: 39900,
        cost_price_paise: 18000,
        fixed_cost_paise: 500000,
        voucher_deposit_paise: 5000,
        min_units: 18,
        max_units: 50,
        production_days: 1,
        costs_verified: true,
      }
      const res = await fetch(`${API_BASE}/api/campaigns`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Merchant-Id': String(merchant.id),
        },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        const newC: Campaign = await res.json()
        setCampaigns((prev) => [newC, ...prev])
        selectCampaign(newC)
        setActiveTab('studio')
      }
    } catch (e) {
      console.error('Failed to create draft', e)
    }
  }

  // Update campaign parameters (bumps version)
  const handleUpdateParameters = async () => {
    if (!selectedCampaign || !merchant) return
    try {
      const payload = {
        target_price_paise: targetPriceRs * 100,
        cost_price_paise: costPriceRs * 100,
        fixed_cost_paise: fixedCostRs * 100,
        max_units: maxCapacity,
        costs_verified: costsVerified,
      }
      const res = await fetch(`${API_BASE}/api/campaigns/${selectedCampaign.id}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'X-Merchant-Id': String(merchant.id),
        },
        body: JSON.stringify(payload),
      })
      if (res.ok) {
        const updated: Campaign = await res.json()
        setSelectedCampaign(updated)
        setCampaigns((prev) => prev.map((c) => (c.id === updated.id ? updated : c)))
        fetchReadiness(updated.id)
        alert(`Parameters updated! Campaign bumped to Version ${updated.version}. Approval invalidated.`)
      }
    } catch (e) {
      console.error('Update failed', e)
    }
  }

  // Transactional Launch
  const handleLaunch = async () => {
    if (!selectedCampaign || !merchant) return
    setLaunching(true)
    setLaunchMessage(null)
    try {
      const res = await fetch(`${API_BASE}/api/campaigns/${selectedCampaign.id}/launch`, {
        method: 'POST',
        headers: { 'X-Merchant-Id': String(merchant.id) },
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || 'Launch failed')
      }
      const data = await res.json()
      setSelectedCampaign(data.campaign)
      setCampaigns((prev) => prev.map((c) => (c.id === data.campaign.id ? data.campaign : c)))
      setLaunchMessage(`🚀 Launched! Version ${data.campaign.version} snapshot locked.`)
      fetchReadiness(data.campaign.id)
    } catch (err: any) {
      setLaunchMessage(`❌ ${err.message}`)
    } finally {
      setLaunching(false)
    }
  }

  // Cancel reservation
  const handleCancelReservation = async (reservationId: number) => {
    if (!selectedCampaign || !merchant) return
    if (!window.confirm('Cancel this reservation? This frees spots and recomputes readiness.')) return
    try {
      const res = await fetch(
        `${API_BASE}/api/campaigns/${selectedCampaign.id}/reservations/${reservationId}/cancel`,
        {
          method: 'POST',
          headers: { 'X-Merchant-Id': String(merchant.id) },
        }
      )
      if (res.ok) {
        fetchReservations(selectedCampaign.id)
        fetchReadiness(selectedCampaign.id)
        fetchCampaigns()
      }
    } catch (e) {
      console.error('Cancellation failed', e)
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
            Sign in to analyze inventory turns, simulate margins, and launch flash campaigns.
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
            <div className="flex items-center space-x-3">
              <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-900 border border-amber-300">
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
              🛠️ Launch Studio & Economics
            </button>
            <button
              onClick={() => setActiveTab('readiness')}
              className={`py-3 border-b-2 whitespace-nowrap transition-all ${
                activeTab === 'readiness'
                  ? 'border-[#00b9f5] text-slate-950'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              🛡️ Readiness Gates ({readiness?.readiness_score || 0}%)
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
        {/* ========================================================================= */}
        {/* TAB 1: OPPORTUNITIES DASHBOARD */}
        {/* ========================================================================= */}
        {activeTab === 'opportunities' && (
          <div className="space-y-6">
            <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
              <div>
                <h2 className="text-xl font-black text-slate-950">AI Demand Intelligence</h2>
                <p className="text-xs text-slate-500 mt-1">
                  Synthesized from 40 incoming customer enquiries. Ranked by volume, shop capability, and margin potential.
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
        {/* TAB 2: LAUNCH STUDIO & ECONOMICS SIMULATOR */}
        {/* ========================================================================= */}
        {activeTab === 'studio' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
            {/* Left 5 Cols: Editable Parameters */}
            <div className="lg:col-span-5 space-y-6">
              <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 space-y-4">
                <div className="flex justify-between items-center pb-3 border-b border-slate-100">
                  <div>
                    <h3 className="font-black text-base text-slate-950">Campaign Pricing & Capacity</h3>
                    <p className="text-xs text-slate-400">
                      {selectedCampaign ? `${selectedCampaign.title} (v${selectedCampaign.version})` : 'Select or create a campaign'}
                    </p>
                  </div>
                  {campaigns.length > 0 && (
                    <select
                      value={selectedCampaign?.id || ''}
                      onChange={(e) => {
                        const found = campaigns.find((c) => c.id === Number(e.target.value))
                        if (found) selectCampaign(found)
                      }}
                      className="text-xs font-bold border border-slate-300 rounded-lg px-2 py-1 bg-white text-slate-700"
                    >
                      {campaigns.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.title} (v{c.version})
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                <div className="bg-amber-50 p-3 rounded-lg border border-amber-200 text-[11px] text-amber-800 leading-snug">
                  ⚠️ <strong>Hard Rule #2 & Invalidation:</strong> Editing pricing, cost, or capacity increments campaign version and revokes existing approval.
                </div>

                {/* Offer Price Input */}
                <div>
                  <div className="flex justify-between text-xs font-bold text-slate-700 mb-1">
                    <span>Offer Selling Price</span>
                    <span className="text-[#00b9f5] text-sm">₹{targetPriceRs}</span>
                  </div>
                  <input
                    type="range"
                    min={250}
                    max={999}
                    step={10}
                    value={targetPriceRs}
                    onChange={(e) => setTargetPriceRs(Number(e.target.value))}
                    className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-[#00b9f5]"
                  />
                  <div className="flex justify-between text-[10px] text-slate-400 mt-1">
                    <span>₹250</span>
                    <span>₹999</span>
                  </div>
                </div>

                {/* Variable Cost Input */}
                <div>
                  <div className="flex justify-between text-xs font-bold text-slate-700 mb-1">
                    <span>Variable Production Cost (Blank + Print)</span>
                    <span className="text-slate-900 text-sm">₹{costPriceRs}</span>
                  </div>
                  <input
                    type="range"
                    min={100}
                    max={400}
                    step={5}
                    value={costPriceRs}
                    onChange={(e) => setCostPriceRs(Number(e.target.value))}
                    className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-slate-700"
                  />
                  <div className="flex justify-between text-[10px] text-slate-400 mt-1">
                    <span>₹100</span>
                    <span>₹400</span>
                  </div>
                </div>

                {/* Fixed Cost Input */}
                <div>
                  <div className="flex justify-between text-xs font-bold text-slate-700 mb-1">
                    <span>Fixed Overhead / Setup Cost</span>
                    <span className="text-slate-900 text-sm">₹{fixedCostRs}</span>
                  </div>
                  <input
                    type="number"
                    value={fixedCostRs}
                    onChange={(e) => setFixedCostRs(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono"
                  />
                </div>

                {/* Max Capacity */}
                <div>
                  <div className="flex justify-between text-xs font-bold text-slate-700 mb-1">
                    <span>Print Batch Max Capacity Spots</span>
                    <span className="text-slate-900 text-sm">{maxCapacity} units</span>
                  </div>
                  <input
                    type="range"
                    min={10}
                    max={100}
                    step={5}
                    value={maxCapacity}
                    onChange={(e) => setMaxCapacity(Number(e.target.value))}
                    className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-slate-700"
                  />
                </div>

                {/* Safety Buffer */}
                <div>
                  <div className="flex justify-between text-xs font-bold text-slate-700 mb-1">
                    <span>Safety Buffer %</span>
                    <span className="text-slate-900 text-sm">{bufferPct}%</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={50}
                    step={5}
                    value={bufferPct}
                    onChange={(e) => setBufferPct(Number(e.target.value))}
                    className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-slate-700"
                  />
                </div>

                {/* Costs Verified Checkbox */}
                <div className="pt-2">
                  <label className="flex items-center space-x-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={costsVerified}
                      onChange={(e) => setCostsVerified(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-[#00b9f5] focus:ring-[#00b9f5]"
                    />
                    <span className="text-xs font-semibold text-slate-700">
                      Merchant Costs Formally Verified
                    </span>
                  </label>
                </div>

                <button
                  onClick={handleUpdateParameters}
                  disabled={!selectedCampaign}
                  className="w-full py-3 px-4 rounded-xl font-bold text-xs text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] disabled:opacity-50 transition-all shadow-sm"
                >
                  Save & Bump Version (Regresses Approval) →
                </button>
              </div>
            </div>

            {/* Right 7 Cols: Live Economics & Stress Table */}
            <div className="lg:col-span-7 space-y-6">
              {/* Summary KPIs */}
              <div className="grid grid-cols-3 gap-4">
                <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-200 text-center">
                  <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                    Unit Margin
                  </span>
                  <span className="text-2xl font-black text-slate-950">
                    ₹{simData ? (simData.contribution_paise / 100).toFixed(0) : '0'}
                  </span>
                  <span className="text-[10px] text-emerald-600 block mt-0.5 font-bold">
                    {targetPriceRs > 0 ? `${Math.round(((targetPriceRs - costPriceRs) / targetPriceRs) * 100)}% margin` : ''}
                  </span>
                </div>

                <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-200 text-center">
                  <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                    Break-Even Units
                  </span>
                  <span className="text-2xl font-black text-slate-950">
                    {simData?.break_even_units || 0}
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">
                    Covers ₹{fixedCostRs} overhead
                  </span>
                </div>

                <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-200 text-center">
                  <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
                    Buffered Target ({bufferPct}%)
                  </span>
                  <span className="text-2xl font-black text-[#00b9f5]">
                    {simData?.buffered_target_units || 0}
                  </span>
                  <span className="text-[10px] text-slate-400 block mt-0.5">
                    Minimum for launch
                  </span>
                </div>
              </div>

              {/* Stress Sensitivity Table */}
              <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6">
                <div className="flex justify-between items-center mb-4">
                  <div>
                    <h3 className="font-black text-base text-slate-950">Volume Sensitivity & Stress Table</h3>
                    <p className="text-xs text-slate-400">
                      Deterministic engine projections across unit order sizes (paise exact).
                    </p>
                  </div>
                  {simulating && (
                    <span className="text-xs text-slate-400 animate-pulse">Calculating...</span>
                  )}
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200">
                      <tr>
                        <th className="py-2.5 px-3">Units</th>
                        <th className="py-2.5 px-3">Revenue</th>
                        <th className="py-2.5 px-3">Total Cost</th>
                        <th className="py-2.5 px-3">Net Profit/Loss</th>
                        <th className="py-2.5 px-3">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono">
                      {simData?.stress_table.map((row, i) => (
                        <tr
                          key={i}
                          className={`${
                            row.units === simData.break_even_units
                              ? 'bg-sky-50/50 font-bold'
                              : row.units === simData.buffered_target_units
                              ? 'bg-emerald-50/50 font-bold'
                              : ''
                          }`}
                        >
                          <td className="py-2.5 px-3 font-sans font-bold flex items-center space-x-1.5">
                            <span>{row.units}</span>
                            {row.units === simData.break_even_units && (
                              <span className="text-[10px] bg-sky-100 text-sky-800 px-1.5 py-0.2 rounded font-sans">
                                Break-even
                              </span>
                            )}
                            {row.units === simData.buffered_target_units && (
                              <span className="text-[10px] bg-emerald-100 text-emerald-800 px-1.5 py-0.2 rounded font-sans">
                                Target
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 px-3">
                            ₹{(row.revenue_paise / 100).toLocaleString('en-IN')}
                          </td>
                          <td className="py-2.5 px-3 text-slate-500">
                            ₹{(row.total_cost_paise / 100).toLocaleString('en-IN')}
                          </td>
                          <td
                            className={`py-2.5 px-3 font-bold ${
                              row.net_contribution_paise >= 0 ? 'text-emerald-600' : 'text-red-500'
                            }`}
                          >
                            ₹{(row.net_contribution_paise / 100).toLocaleString('en-IN')}
                          </td>
                          <td className="py-2.5 px-3">
                            {row.is_profitable ? (
                              <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded text-[10px] font-bold">
                                Profitable
                              </span>
                            ) : (
                              <span className="text-red-700 bg-red-50 px-2 py-0.5 rounded text-[10px] font-bold">
                                Loss
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 3: READINESS GATES & LAUNCH BUTTON */}
        {/* ========================================================================= */}
        {activeTab === 'readiness' && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
              <div>
                <h2 className="text-xl font-black text-slate-950">Pre-Flight Readiness Gates</h2>
                <p className="text-xs text-slate-500 mt-1">
                  All 5 gates must clear before transactional launch to protect shop cash and capacity.
                </p>
              </div>
              <div className="flex items-center space-x-3">
                <div className="text-right">
                  <span className="text-2xl font-black text-slate-950">
                    {readiness?.readiness_score || 0}%
                  </span>
                  <span className="text-[10px] text-slate-400 block font-bold">
                    {readiness?.is_ready ? 'READY FOR LAUNCH' : 'GATES PENDING'}
                  </span>
                </div>
              </div>
            </div>

            {/* 5 Gate Cards */}
            <div className="space-y-3">
              {readiness &&
                Object.entries(readiness.gates).map(([key, gate]) => (
                  <div
                    key={key}
                    className={`p-4 rounded-xl border flex items-start space-x-3 transition-all ${
                      gate.passed
                        ? 'bg-emerald-50/40 border-emerald-200'
                        : 'bg-red-50/40 border-red-200'
                    }`}
                  >
                    <div
                      className={`h-6 w-6 rounded-full flex items-center justify-center font-bold text-xs shrink-0 ${
                        gate.passed ? 'bg-emerald-500 text-white' : 'bg-red-500 text-white'
                      }`}
                    >
                      {gate.passed ? '✓' : '✕'}
                    </div>
                    <div className="flex-1">
                      <div className="flex justify-between items-center mb-0.5">
                        <span className="text-xs font-bold text-slate-900 uppercase tracking-wide">
                          Gate: {key.replace('_', ' ')}
                        </span>
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                            gate.passed
                              ? 'bg-emerald-100 text-emerald-800'
                              : 'bg-red-100 text-red-800'
                          }`}
                        >
                          {gate.passed ? 'PASSED' : 'BLOCKED'}
                        </span>
                      </div>
                      <p className="text-xs text-slate-600">{gate.reason}</p>
                    </div>
                  </div>
                ))}
            </div>

            {/* Launch Action Section */}
            <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 text-center space-y-4">
              {launchMessage && (
                <div className="p-3 bg-sky-50 border border-sky-200 text-sky-900 text-xs font-medium rounded-lg">
                  {launchMessage}
                </div>
              )}

              <div className="max-w-md mx-auto space-y-2">
                <button
                  onClick={handleLaunch}
                  disabled={!readiness?.is_ready || launching || selectedCampaign?.state === 'APPROVED'}
                  className="w-full py-4 px-6 rounded-2xl font-black text-sm tracking-wide text-slate-950 bg-[#00b9f5] hover:bg-[#00a3d9] disabled:bg-slate-200 disabled:text-slate-400 disabled:cursor-not-allowed shadow-md transition-all flex items-center justify-center space-x-2"
                >
                  {launching ? (
                    <span>Executing Transactional Launch...</span>
                  ) : selectedCampaign?.state === 'APPROVED' ? (
                    <span>Campaign Already Launched & Version Locked ✓</span>
                  ) : readiness?.is_ready ? (
                    <span>🚀 Launch Flash Campaign to Storefront</span>
                  ) : (
                    <span>Launch Disabled (Clear All 5 Gates to Unlock)</span>
                  )}
                </button>

                {selectedCampaign && (
                  <p className="text-xs text-slate-400">
                    Public Storefront link:{' '}
                    <Link
                      to={`/c/${selectedCampaign.slug}`}
                      target="_blank"
                      className="text-[#00b9f5] font-bold hover:underline"
                    >
                      /c/{selectedCampaign.slug} ↗
                    </Link>
                  </p>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* TAB 4: RESERVATIONS LIST */}
        {/* ========================================================================= */}
        {activeTab === 'reservations' && (
          <div className="space-y-6">
            <div className="flex justify-between items-center bg-white p-6 rounded-2xl shadow-sm border border-slate-200">
              <div>
                <h2 className="text-xl font-black text-slate-950">Voucher Reservations</h2>
                <p className="text-xs text-slate-500 mt-1">
                  Live pre-order bookings for {selectedCampaign?.title || 'active campaign'}.
                </p>
              </div>
              <span className="text-xs font-bold bg-slate-100 text-slate-700 px-3 py-1.5 rounded-lg">
                Total Units Reserved: {selectedCampaign?.reserved_units || 0} / {selectedCampaign?.max_units || 0}
              </span>
            </div>

            <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200">
                  <tr>
                    <th className="py-3 px-4">Voucher Code</th>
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
                        <td className="py-3 px-4 font-bold">{r.units_reserved}</td>
                        <td className="py-3 px-4">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              r.status === 'CONFIRMED'
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                : 'bg-slate-100 text-slate-500'
                            }`}
                          >
                            {r.status}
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
                  evidenceSignals.map((sig) => (
                    <div
                      key={sig.id}
                      className="p-3.5 rounded-xl border border-slate-200 bg-slate-50 space-y-1.5"
                    >
                      <div className="flex justify-between items-center text-[10px]">
                        <span className="font-mono font-bold text-slate-500">Signal #{sig.id}</span>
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
                        <span>Intent Score: <strong>{sig.intent_score}/100</strong></span>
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
