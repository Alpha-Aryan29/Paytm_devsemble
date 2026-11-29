import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import BottomNav from '../components/BottomNav'
import { SegmentedControl, SPRING_CRISP, SwipeableDrawer } from '../components/FluidUI'
import { api, MITRA_DASHBOARD_URL, rupees } from '../lib/api'
import type { AdminOverview, DemandRequest, Order, Product, Shop } from '../lib/types'

const LOCALITIES = [
  'All',
  'Lodha Heaven · Phase 1',
  'Lodha Heaven · Phase 2',
  'Lodha Heaven · Galleria Market',
  'Lodha Heaven · Casa Rio Gate',
]

const CATEGORIES = [
  'Kirana & Dairy',
  'Dairy & Bread',
  'Fruits & Veggies',
  'Snacks & Instant',
  'Beverages',
  'Bakery & Café',
  'Stationery & Print',
  'Atta & Staples',
  'Personal Care',
  'Household & Cleaning',
]

export default function SuperAdminPortal() {
  const [adminKey, setAdminKey] = useState<string | null>(() => {
    try {
      return localStorage.getItem('mitra_local_admin_key')
    } catch {
      return null
    }
  })
  const [email, setEmail] = useState('admin@mitralocal.in')
  const [password, setPassword] = useState('admin123')
  const [loginError, setLoginError] = useState<string | null>(null)

  const [tab, setTab] = useState<'shops' | 'orders' | 'products' | 'demand'>('shops')
  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [shops, setShops] = useState<Shop[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [demand, setDemand] = useState<DemandRequest[]>([])
  const [notice, setNotice] = useState<string | null>(null)

  // Filters & Shop Inspector
  const [search, setSearch] = useState('')
  const [locFilter, setLocFilter] = useState('All')
  const [statusFilter, setStatusFilter] = useState('All')
  const [inspectShop, setInspectShop] = useState<Shop | null>(null)

  // Product Moderation & Editing
  const [productSearch, setProductSearch] = useState('')
  const [productShopFilter, setProductShopFilter] = useState('All')
  const [productAvailabilityFilter, setProductAvailabilityFilter] = useState<'All' | 'Live' | 'Hidden' | 'Out of Stock'>('All')
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [editForm, setEditForm] = useState<{
    name: string
    category: string
    unit_label: string
    price_rupees: string
    mrp_rupees: string
    stock_qty: string
    description: string
    image_url: string
    is_available: boolean
    emoji: string
  }>({
    name: '',
    category: 'Kirana & Dairy',
    unit_label: '1 unit',
    price_rupees: '0',
    mrp_rupees: '0',
    stock_qty: '0',
    description: '',
    image_url: '',
    is_available: true,
    emoji: '🛍️',
  })
  const [isSavingProduct, setIsSavingProduct] = useState(false)

  const loadAll = useCallback(async () => {
    if (!adminKey) return
    try {
      const [ov, sh, ords, prods, dem] = await Promise.all([
        api<AdminOverview>('/api/admin/overview', { adminKey }),
        api<Shop[]>('/api/admin/shops', { adminKey }),
        api<Order[]>('/api/admin/orders', { adminKey }),
        api<Product[]>('/api/admin/products', { adminKey }),
        api<DemandRequest[]>('/api/admin/demand-requests', { adminKey }),
      ])
      setOverview(ov)
      setShops(sh)
      setOrders(ords)
      setProducts(prods)
      setDemand(dem)
    } catch (err: any) {
      if (String(err.message).toLowerCase().includes('super admin')) {
        setAdminKey(null)
        try {
          localStorage.removeItem('mitra_local_admin_key')
        } catch {
          /* ignore */
        }
      }
    }
  }, [adminKey])

  useEffect(() => {
    loadAll()
    if (!adminKey) return
    const id = window.setInterval(loadAll, 5000)
    return () => window.clearInterval(id)
  }, [adminKey, loadAll])

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoginError(null)
    try {
      const res = await api<{ token: string }>('/api/admin/login', { body: { email, password } })
      setAdminKey(res.token)
      try {
        localStorage.setItem('mitra_local_admin_key', res.token)
      } catch {
        /* ignore */
      }
    } catch (err: any) {
      setLoginError(err.message || 'Invalid credentials')
    }
  }

  const handleLogout = () => {
    setAdminKey(null)
    try {
      localStorage.removeItem('mitra_local_admin_key')
    } catch {
      /* ignore */
    }
  }

  const patchShop = async (shop: Shop, patch: Record<string, unknown>, label: string) => {
    if (!adminKey) return
    await api(`/api/admin/shops/${shop.id}`, { method: 'PATCH', body: patch, adminKey })
    setNotice(`✅ ${shop.name}: ${label}`)
    await loadAll()
  }

  const deleteShop = async (shop: Shop) => {
    if (!adminKey) return
    if (!window.confirm(`Remove "${shop.name}" and all its products/orders?`)) return
    await api(`/api/admin/shops/${shop.id}`, { method: 'DELETE', adminKey })
    setNotice(`🗑️ Deleted ${shop.name}`)
    if (inspectShop?.id === shop.id) setInspectShop(null)
    await loadAll()
  }

  const toggleProductMod = async (p: Product) => {
    await api(`/api/products/${p.id}`, { method: 'PATCH', body: { is_available: !p.is_available }, adminKey })
    await loadAll()
  }

  const openEditProduct = (p: Product) => {
    setEditingProduct(p)
    setEditForm({
      name: p.name,
      category: p.category || 'Kirana & Dairy',
      unit_label: p.unit_label || '1 unit',
      price_rupees: (p.price_paise / 100).toFixed(0),
      mrp_rupees: ((p.mrp_paise || p.price_paise) / 100).toFixed(0),
      stock_qty: String(p.stock_qty),
      description: p.description || '',
      image_url: p.image_url || '',
      is_available: p.is_available,
      emoji: p.emoji || '🛍️',
    })
  }

  const handleSaveProduct = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingProduct || !adminKey) return
    setIsSavingProduct(true)
    try {
      const pricePaise = Math.round(parseFloat(editForm.price_rupees || '0') * 100)
      const mrpPaise = Math.round(parseFloat(editForm.mrp_rupees || editForm.price_rupees || '0') * 100)
      const patch = {
        name: editForm.name.trim(),
        category: editForm.category,
        unit_label: editForm.unit_label.trim(),
        price_paise: pricePaise,
        mrp_paise: mrpPaise,
        stock_qty: parseInt(editForm.stock_qty || '0', 10),
        description: editForm.description.trim() || null,
        image_url: editForm.image_url.trim() || null,
        is_available: editForm.is_available,
        emoji: editForm.emoji,
      }
      await api(`/api/admin/products/${editingProduct.id}`, {
        method: 'PATCH',
        body: patch,
        adminKey,
      })
      setNotice(`✅ Updated product "${patch.name}"`)
      setEditingProduct(null)
      await loadAll()
    } catch (err: any) {
      alert(`Error updating product: ${err.message}`)
    } finally {
      setIsSavingProduct(false)
    }
  }

  const handleDeleteProduct = async (p: Product) => {
    if (!adminKey) return
    if (!window.confirm(`Delete product "${p.name}"? This cannot be undone.`)) return
    try {
      await api(`/api/admin/products/${p.id}`, {
        method: 'DELETE',
        adminKey,
      })
      setNotice(`🗑️ Deleted product "${p.name}"`)
      if (editingProduct?.id === p.id) setEditingProduct(null)
      await loadAll()
    } catch (err: any) {
      alert(`Error deleting product: ${err.message}`)
    }
  }

  const handleQuickStock = async (p: Product, addQty: number) => {
    if (!adminKey) return
    try {
      const newQty = Math.max(0, p.stock_qty + addQty)
      await api(`/api/admin/products/${p.id}`, {
        method: 'PATCH',
        body: { stock_qty: newQty },
        adminKey,
      })
      setNotice(`📦 Stock for "${p.name}" updated to ${newQty}`)
      await loadAll()
    } catch (err: any) {
      alert(`Failed to update stock: ${err.message}`)
    }
  }

  const syncQueuedDemand = async () => {
    if (!adminKey) return
    const res = await api<{ checked: number; synced: number }>('/api/admin/demand-requests/sync-queued', {
      method: 'POST',
      adminKey,
    })
    setNotice(`🔗 Checked ${res.checked} queued demand signal(s); synced ${res.synced} to Paytm Mitra X-RAY.`)
    await loadAll()
  }

  const filteredShops = useMemo(() => {
    const q = search.trim().toLowerCase()
    return shops.filter((s) => {
      if (locFilter !== 'All' && s.locality !== locFilter) return false
      if (statusFilter !== 'All' && s.approval_status !== statusFilter) return false
      if (q && !`${s.name} ${s.owner_name} ${s.phone} ${s.paytm_upi_id} ${s.locality}`.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [shops, search, locFilter, statusFilter])

  const inspectProducts = useMemo(
    () => (inspectShop ? products.filter((p) => p.shop_id === inspectShop.id) : []),
    [products, inspectShop],
  )
  const inspectOrders = useMemo(
    () => (inspectShop ? orders.filter((o) => o.shop_id === inspectShop.id) : []),
    [orders, inspectShop],
  )

  const filteredProducts = useMemo(() => {
    const q = productSearch.trim().toLowerCase()
    return products.filter((p) => {
      if (productShopFilter !== 'All' && String(p.shop_id) !== productShopFilter) return false
      if (productAvailabilityFilter === 'Live' && !p.is_available) return false
      if (productAvailabilityFilter === 'Hidden' && p.is_available) return false
      if (productAvailabilityFilter === 'Out of Stock' && p.stock_qty > 0) return false
      if (q) {
        const text = `${p.name} ${p.category} ${p.shop_name || ''} ${p.unit_label} ${p.description || ''}`.toLowerCase()
        if (!text.includes(q)) return false
      }
      return true
    })
  }, [products, productSearch, productShopFilter, productAvailabilityFilter])

  if (!adminKey) {
    return (
      <div className="min-h-screen bg-[#ECEFF5] flex flex-col justify-center py-12 px-4 pb-24">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={SPRING_CRISP}
          className="max-w-md w-full mx-auto surface-card rounded-3xl p-7 space-y-5 bg-white"
        >
          <div className="text-center space-y-2">
            <div className="inline-flex items-center gap-2 bg-[#FFF5CC] border border-[#F8CB46] px-3.5 py-1 rounded-full">
              <span className="font-black text-sm text-[#1C1C1C]">BlinkMitra</span>
              <span className="text-[10px] font-black bg-[#1C1C1C] text-[#F8CB46] px-2 py-0.5 rounded">
                SUPER ADMIN
              </span>
            </div>
            <h1 className="type-display text-2xl font-black text-[#1C1C1C]">Super Admin Access</h1>
            <p className="text-xs text-slate-500">
              View all registered local shops, monitor GMV, approve/suspend stores, and inspect Paytm Mitra sync.
            </p>
          </div>

          <form onSubmit={handleLogin} className="space-y-3.5">
            {loginError && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-3 rounded-xl">
                {loginError}
              </div>
            )}
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Admin Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-[#0C831F]"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm outline-none focus:ring-2 focus:ring-[#0C831F]"
              />
            </div>
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200 text-[11px] text-slate-600 space-y-0.5">
              <div className="font-bold text-slate-800">Super Admin Credentials</div>
              <div>Email: <code className="bg-white px-1 rounded border">admin@mitralocal.in</code></div>
              <div>Password: <code className="bg-white px-1 rounded border">admin123</code></div>
            </div>
            <button
              type="submit"
              className="tactile w-full py-3 rounded-xl bg-[#1C1C1C] hover:bg-black text-[#F8CB46] font-black text-sm shadow-sm"
            >
              Sign In as Super Admin →
            </button>
          </form>
        </motion.div>
        <BottomNav maxWidthClass="max-w-md" />
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#F4F6FB] text-[#1C1C1C] pb-24">
      <header className="glass-bar sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-4 py-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="font-black text-lg text-[#002970] tracking-tight">Paytm <span className="text-[#00BAF2]">Mitra</span></span>
              <span className="text-[10px] font-black bg-[#002970] text-[#00BAF2] px-2 py-0.5 rounded-md border border-[#00BAF2]/30">
                SUPER ADMIN
              </span>
              <span className={`hidden sm:inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full ${
                overview?.mitra.mitra_online ? 'bg-emerald-50 text-[#0C831F] border border-emerald-200' : 'bg-amber-50 text-amber-800 border border-amber-200'
              }`}>
                <span className={`w-1.5 h-1.5 rounded-full ${overview?.mitra.mitra_online ? 'bg-[#0C831F]' : 'bg-amber-500'}`} />
                {overview?.mitra.mitra_online ? 'Mitra :8000 Connected' : 'Mitra :8000 Offline'}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <a
                href={MITRA_DASHBOARD_URL}
                target="_blank"
                rel="noreferrer"
                className="tactile text-[11px] font-bold bg-[#002E6E] text-white px-3 py-1.5 rounded-xl"
              >
                Mitra Studio ↗
              </a>
              <button
                onClick={handleLogout}
                className="tactile text-[11px] font-bold bg-slate-200/80 hover:bg-slate-200 text-slate-700 px-3 py-1.5 rounded-xl"
              >
                Sign Out
              </button>
            </div>
          </div>

          <div className="overflow-x-auto no-scrollbar">
            <SegmentedControl
              layoutId="admin-tab"
              ariaLabel="Super Admin sections"
              size="md"
              value={tab}
              onChange={setTab}
              options={[
                { value: 'shops', label: `🏪 Shops (${shops.length})` },
                { value: 'orders', label: `🛵 Orders (${orders.length})` },
                { value: 'products', label: `📦 Products (${products.length})` },
                { value: 'demand', label: `📡 Mitra Demand (${demand.length})` },
              ]}
            />
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-4 py-5 space-y-5">
        <AnimatePresence>
          {notice && (
            <motion.div
              key={notice}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={SPRING_CRISP}
              className="bg-[#1C1C1C] text-white text-xs font-semibold px-4 py-3 rounded-2xl flex items-center justify-between"
            >
              <span>{notice}</span>
              <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white ml-4">✕</button>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Overview KPI Tiles */}
        {overview && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <KpiCard
              label="Registered Shops"
              value={`${overview.shops.total}`}
              sub={`${overview.shops.approved} approved · ${overview.shops.suspended} suspended`}
            />
            <KpiCard
              label="Total GMV (Demo)"
              value={rupees(overview.orders.gmv_paise)}
              sub={`${overview.orders.paid} paid of ${overview.orders.total} orders`}
              tone="green"
            />
            <KpiCard
              label="Catalog SKUs"
              value={`${overview.products.total}`}
              sub={`${overview.products.available} live · ${overview.products.out_of_stock} out`}
            />
            <KpiCard
              label="Mitra Synced Shops"
              value={`${overview.shops.mitra_linked}`}
              sub={`${overview.demand.synced_to_mitra}/${overview.demand.total} signals in X-RAY`}
            />
          </div>
        )}

        {/* TAB 1: ALL REGISTERED LOCAL SHOPS */}
        {tab === 'shops' && (
          <section className="space-y-4">
            <div className="surface-card rounded-2xl p-4 flex flex-col sm:flex-row gap-2.5">
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search shop name, owner, phone, or Paytm UPI ID..."
                className="flex-1 px-3.5 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:ring-2 focus:ring-[#0C831F]"
              />
              <select
                value={locFilter}
                onChange={(e) => setLocFilter(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-xs font-bold bg-white"
              >
                {LOCALITIES.map((l) => (
                  <option key={l} value={l}>{l === 'All' ? 'All Localities' : l}</option>
                ))}
              </select>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-xs font-bold bg-white"
              >
                <option value="All">All Statuses</option>
                <option value="APPROVED">Approved</option>
                <option value="PENDING">Pending</option>
                <option value="SUSPENDED">Suspended</option>
              </select>
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              {filteredShops.map((s) => (
                <div key={s.id} className="surface-card rounded-2xl p-4 space-y-3 bg-white">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <h3 className="type-heading font-black text-sm text-[#1C1C1C] truncate">{s.name}</h3>
                        <span className={`text-[10px] font-black px-2 py-0.5 rounded-full ${
                          s.approval_status === 'APPROVED'
                            ? 'bg-emerald-50 text-[#0C831F] border border-emerald-200'
                            : s.approval_status === 'SUSPENDED'
                              ? 'bg-red-50 text-red-700 border border-red-200'
                              : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}>
                          {s.approval_status}
                        </span>
                        {s.is_featured && (
                          <span className="text-[10px] font-black bg-[#FFF5CC] text-[#1C1C1C] px-2 py-0.5 rounded-full border border-[#F8CB46]">
                            ★ Featured
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        {s.locality} · {s.category} · ⚡ {s.eta_mins} mins
                      </p>
                    </div>
                    <span className={`text-[10px] font-bold shrink-0 px-2 py-0.5 rounded-full ${
                      s.is_open ? 'bg-slate-100 text-[#0C831F]' : 'bg-red-50 text-red-600'
                    }`}>
                      {s.is_open ? '● Open' : '○ Closed'}
                    </span>
                  </div>

                  <div className="bg-[#F4F6FB] rounded-xl p-3 text-[11px] space-y-1 text-slate-700">
                    <div className="flex justify-between">
                      <span>Owner: <strong>{s.owner_name}</strong></span>
                      <span className="font-mono tabular-nums">{s.phone}</span>
                    </div>
                    <div className="truncate text-slate-500">{s.address}</div>
                    <div className="flex justify-between pt-1 border-t border-slate-200/70">
                      <span>Paytm UPI: <code className="font-bold text-[#002E6E]">{s.paytm_upi_id}</code></span>
                      {s.mitra_merchant_id && <span className="font-bold text-[#0C831F]">Mitra #{s.mitra_merchant_id}</span>}
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center bg-slate-50 rounded-xl p-2 text-[11px] tabular-nums">
                    <div>
                      <div className="font-black text-[#1C1C1C]">{s.product_count}</div>
                      <div className="text-slate-400">SKUs</div>
                    </div>
                    <div>
                      <div className="font-black text-[#1C1C1C]">{s.order_count}</div>
                      <div className="text-slate-400">Orders</div>
                    </div>
                    <div>
                      <div className="font-black text-[#0C831F]">{rupees(s.revenue_paise)}</div>
                      <div className="text-slate-400">GMV</div>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    <button
                      onClick={() => setInspectShop(s)}
                      className="tactile px-3 py-1.5 rounded-xl bg-[#1C1C1C] text-white font-bold text-[11px]"
                    >
                      Inspect Shop
                    </button>
                    {s.approval_status !== 'APPROVED' ? (
                      <button
                        onClick={() => patchShop(s, { approval_status: 'APPROVED' }, 'Approved')}
                        className="tactile px-3 py-1.5 rounded-xl bg-[#0C831F] text-white font-bold text-[11px]"
                      >
                        Approve
                      </button>
                    ) : (
                      <button
                        onClick={() => patchShop(s, { approval_status: 'SUSPENDED' }, 'Suspended')}
                        className="tactile px-3 py-1.5 rounded-xl bg-amber-100 text-amber-900 font-bold text-[11px]"
                      >
                        Suspend
                      </button>
                    )}
                    <button
                      onClick={() => patchShop(s, { is_featured: !s.is_featured }, s.is_featured ? 'Unfeatured' : 'Featured')}
                      className="tactile px-3 py-1.5 rounded-xl bg-[#FFF5CC] text-[#1C1C1C] font-bold text-[11px] border border-[#F8CB46]"
                    >
                      {s.is_featured ? 'Unfeature' : '★ Feature'}
                    </button>
                    <button
                      onClick={() => patchShop(s, { is_open: !s.is_open }, s.is_open ? 'Closed' : 'Opened')}
                      className="tactile px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 font-bold text-[11px]"
                    >
                      {s.is_open ? 'Force Close' : 'Open'}
                    </button>
                    <button
                      onClick={() => deleteShop(s)}
                      className="tactile px-3 py-1.5 rounded-xl bg-red-50 text-red-700 font-bold text-[11px] ml-auto"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* TAB 2: GLOBAL ORDERS */}
        {tab === 'orders' && (
          <div className="surface-card rounded-2xl divide-y divide-slate-100 bg-white overflow-hidden">
            {orders.length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-400">No orders placed yet across registered shops.</div>
            ) : (
              orders.map((o) => (
                <div key={o.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-black text-[#1C1C1C]">{o.order_code}</span>
                      <span className="font-bold text-[#002E6E]">{o.shop_name}</span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        o.payment_status === 'PAID' ? 'bg-emerald-50 text-[#0C831F]' : 'bg-amber-50 text-amber-800'
                      }`}>
                        {o.payment_status} · {o.order_status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      {o.customer_name} ({o.customer_phone}) · {o.delivery_address}
                    </div>
                  </div>
                  <div className="font-black text-sm text-[#1C1C1C] tabular-nums">{rupees(o.total_paise)}</div>
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 3: GLOBAL PRODUCTS */}
        {tab === 'products' && (
          <section className="space-y-4">
            {/* Filter & Search Bar */}
            <div className="surface-card rounded-2xl p-4 bg-white space-y-3">
              <div className="flex flex-col sm:flex-row gap-2.5">
                <div className="relative flex-1">
                  <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 text-sm">🔍</span>
                  <input
                    type="text"
                    value={productSearch}
                    onChange={(e) => setProductSearch(e.target.value)}
                    placeholder="Search by product name, category, shop..."
                    className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none focus:border-[#00BAF2] bg-slate-50 focus:bg-white transition-colors"
                  />
                  {productSearch && (
                    <button
                      onClick={() => setProductSearch('')}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-400 hover:text-slate-600"
                    >
                      ✕
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={productShopFilter}
                    onChange={(e) => setProductShopFilter(e.target.value)}
                    className="text-xs px-3 py-2 rounded-xl border border-slate-200 bg-white font-medium text-slate-700 focus:outline-none focus:border-[#00BAF2]"
                  >
                    <option value="All">All Shops ({shops.length})</option>
                    {shops.map((s) => (
                      <option key={s.id} value={String(s.id)}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Status pills */}
              <div className="flex flex-wrap gap-1.5 pt-1 text-xs">
                {(['All', 'Live', 'Hidden', 'Out of Stock'] as const).map((filterOpt) => {
                  const count =
                    filterOpt === 'All'
                      ? products.length
                      : filterOpt === 'Live'
                      ? products.filter((p) => p.is_available).length
                      : filterOpt === 'Hidden'
                      ? products.filter((p) => !p.is_available).length
                      : products.filter((p) => p.stock_qty <= 0).length
                  const active = productAvailabilityFilter === filterOpt
                  return (
                    <button
                      key={filterOpt}
                      onClick={() => setProductAvailabilityFilter(filterOpt)}
                      className={`px-3 py-1.5 rounded-xl font-bold transition-all text-[11px] ${
                        active
                          ? 'bg-[#002970] text-white shadow-sm'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {filterOpt} <span className="opacity-70">({count})</span>
                    </button>
                  )
                })}
                <span className="ml-auto text-[11px] text-slate-400 self-center">
                  Showing {filteredProducts.length} of {products.length}
                </span>
              </div>
            </div>

            {/* Products List */}
            {filteredProducts.length === 0 ? (
              <div className="surface-card rounded-2xl p-12 text-center text-xs text-slate-400 bg-white">
                No products found matching your filters.
              </div>
            ) : (
              <div className="surface-card rounded-2xl divide-y divide-slate-100 bg-white overflow-hidden shadow-sm">
                {filteredProducts.map((p) => (
                  <div
                    key={p.id}
                    className="p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs hover:bg-slate-50/70 transition-colors"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      {p.image_url ? (
                        <img
                          src={p.image_url}
                          alt={p.name}
                          className="w-13 h-13 sm:w-14 sm:h-14 rounded-xl object-cover border border-slate-200/80 shrink-0 bg-slate-50"
                        />
                      ) : (
                        <div className="w-13 h-13 sm:w-14 sm:h-14 rounded-xl bg-slate-100 flex items-center justify-center text-2xl shrink-0 border border-slate-200/60">
                          {p.emoji || '🛍️'}
                        </div>
                      )}
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-[#1C1C1C] text-sm truncate">{p.name}</span>
                          <span className="px-2 py-0.5 rounded-md bg-blue-50 text-[#002970] font-semibold text-[10px] shrink-0">
                            {p.shop_name || `Shop #${p.shop_id}`}
                          </span>
                          <span className="px-1.5 py-0.5 rounded-md bg-slate-100 text-slate-600 text-[10px] shrink-0">
                            {p.category}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-2 flex-wrap">
                          <span>{p.unit_label}</span>
                          <span>•</span>
                          <span className="font-bold text-[#0C831F] text-xs tabular-nums">
                            {rupees(p.price_paise)}
                          </span>
                          {p.mrp_paise && p.mrp_paise > p.price_paise ? (
                            <span className="line-through text-slate-400 text-[10px] tabular-nums">
                              {rupees(p.mrp_paise)}
                            </span>
                          ) : null}
                          <span>•</span>
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                              p.stock_qty <= 0
                                ? 'bg-red-50 text-red-700'
                                : p.stock_qty <= 5
                                ? 'bg-amber-50 text-amber-800'
                                : 'bg-emerald-50 text-[#0C831F]'
                            }`}
                          >
                            {p.stock_qty <= 0 ? 'Out of Stock' : `${p.stock_qty} in stock`}
                          </span>
                        </div>
                        {p.description && (
                          <div className="text-[10px] text-slate-400 line-clamp-1 mt-0.5">
                            {p.description}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Actions */}
                    <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                      <button
                        onClick={() => openEditProduct(p)}
                        className="tactile px-3 py-1.5 rounded-xl bg-[#002970] text-white font-bold text-[11px] flex items-center gap-1 shadow-sm"
                        title="Edit product details, prices, stock"
                      >
                        <span>✏️</span> Edit
                      </button>
                      <button
                        onClick={() => handleQuickStock(p, 10)}
                        className="tactile px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-[11px]"
                        title="Add +10 stock"
                      >
                        +10
                      </button>
                      <button
                        onClick={() => toggleProductMod(p)}
                        className={`tactile px-3 py-1.5 rounded-xl font-bold text-[11px] border ${
                          p.is_available
                            ? 'bg-emerald-50 text-[#0C831F] border-emerald-200'
                            : 'bg-slate-100 text-slate-500 border-slate-200'
                        }`}
                        title="Toggle visibility"
                      >
                        {p.is_available ? 'Live' : 'Hidden'}
                      </button>
                      <button
                        onClick={() => handleDeleteProduct(p)}
                        className="tactile px-2.5 py-1.5 rounded-xl bg-red-50 hover:bg-red-100 text-red-600 font-bold text-[11px]"
                        title="Delete product"
                      >
                        🗑️
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* TAB 4: MITRA DEMAND SYNC */}
        {tab === 'demand' && (
          <div className="space-y-4">
            <div className="surface-card rounded-2xl p-4 flex items-center justify-between gap-3 bg-white">
              <div className="text-xs text-slate-600">
                Push any offline-queued resident searches into <strong>Paytm Mitra X-RAY</strong> (`:8000`).
              </div>
              <button
                onClick={syncQueuedDemand}
                className="tactile px-4 py-2 rounded-xl bg-[#002E6E] text-white font-bold text-xs shrink-0"
              >
                Sync Queued to Mitra ↻
              </button>
            </div>
            <div className="surface-card rounded-2xl divide-y divide-slate-100 bg-white overflow-hidden">
              {demand.map((d) => (
                <div key={d.id} className="p-4 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-bold text-[#1C1C1C]">“{d.query_text}”</div>
                    <div className="text-[11px] text-slate-500">{d.locality} · {d.sync_note}</div>
                  </div>
                  <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full shrink-0 ${
                    d.synced_to_mitra ? 'bg-emerald-50 text-[#0C831F]' : 'bg-amber-50 text-amber-800'
                  }`}>
                    {d.synced_to_mitra ? '✓ Synced' : 'Queued'}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      {/* Shop Inspector Drawer */}
      <SwipeableDrawer
        open={!!inspectShop}
        onClose={() => setInspectShop(null)}
        title={inspectShop?.name || ''}
        subtitle={inspectShop ? `${inspectShop.owner_name} · ${inspectShop.locality}` : undefined}
      >
        {inspectShop && (
          <div className="space-y-4 text-xs">
            <div className="surface-card rounded-2xl p-3.5 space-y-1">
              <div><strong>Address:</strong> {inspectShop.address}</div>
              <div><strong>Phone:</strong> {inspectShop.phone}</div>
              <div><strong>Paytm UPI:</strong> <code>{inspectShop.paytm_upi_id}</code></div>
              <div><strong>Mitra Link:</strong> {inspectShop.mitra_merchant_id ? `Merchant #${inspectShop.mitra_merchant_id}` : 'Not linked'}</div>
            </div>

            <div className="space-y-2">
              <div className="font-black text-[#1C1C1C]">Products ({inspectProducts.length})</div>
              {inspectProducts.length === 0 ? (
                <div className="text-slate-400">No products listed.</div>
              ) : (
                inspectProducts.map((p) => (
                  <div key={p.id} className="flex justify-between items-center bg-white border border-slate-200 rounded-xl px-3 py-2 gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      {p.image_url ? (
                        <img src={p.image_url} alt="" className="w-8 h-8 rounded-lg object-cover shrink-0 border border-slate-200" />
                      ) : (
                        <span className="text-base shrink-0">{p.emoji || '🛍️'}</span>
                      )}
                      <div className="min-w-0">
                        <div className="font-bold truncate text-[#1C1C1C]">{p.name}</div>
                        <div className="text-[10px] text-slate-500">{p.unit_label}</div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="font-bold tabular-nums text-[#0C831F]">{rupees(p.price_paise)}</span>
                      <span className="text-[10px] text-slate-500">({p.stock_qty} qty)</span>
                      <button
                        onClick={() => openEditProduct(p)}
                        className="tactile px-2 py-1 rounded-lg bg-[#002970] text-white font-bold text-[10px]"
                      >
                        Edit
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="space-y-2">
              <div className="font-black text-[#1C1C1C]">Recent Orders ({inspectOrders.length})</div>
              {inspectOrders.length === 0 ? (
                <div className="text-slate-400">No orders yet.</div>
              ) : (
                inspectOrders.map((o) => (
                  <div key={o.id} className="flex justify-between items-center bg-white border border-slate-200 rounded-xl px-3 py-2">
                    <span>{o.order_code} · {o.order_status}</span>
                    <span className="font-bold tabular-nums">{rupees(o.total_paise)}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </SwipeableDrawer>

      {/* Product Edit & Moderation Drawer */}
      <SwipeableDrawer
        open={!!editingProduct}
        onClose={() => setEditingProduct(null)}
        title={editingProduct ? `Edit: ${editingProduct.name}` : ''}
        subtitle={editingProduct ? `Shop: ${editingProduct.shop_name || `Shop #${editingProduct.shop_id}`} · ID #${editingProduct.id}` : undefined}
      >
        {editingProduct && (
          <form onSubmit={handleSaveProduct} className="space-y-4 text-xs">
            {/* Image Preview & URL */}
            <div className="surface-card rounded-2xl p-3.5 bg-slate-50 border border-slate-200/80 space-y-3">
              <div className="text-[11px] font-bold text-[#1C1C1C]">Product Photo / Thumbnail</div>
              <div className="flex items-center gap-3">
                {editForm.image_url ? (
                  <img
                    src={editForm.image_url}
                    alt={editForm.name}
                    className="w-16 h-16 rounded-xl object-cover border border-slate-300 bg-white shrink-0 shadow-sm"
                  />
                ) : (
                  <div className="w-16 h-16 rounded-xl bg-white border border-slate-200 flex items-center justify-center text-3xl shrink-0">
                    {editForm.emoji}
                  </div>
                )}
                <div className="flex-1 space-y-1.5 min-w-0">
                  <input
                    type="url"
                    value={editForm.image_url}
                    onChange={(e) => setEditForm((f) => ({ ...f, image_url: e.target.value }))}
                    placeholder="https://... image URL (optional)"
                    className="w-full px-3 py-1.5 rounded-lg border border-slate-200 text-xs bg-white focus:outline-none focus:border-[#00BAF2]"
                  />
                  <div className="text-[10px] text-slate-500">
                    Photos auto-captured via Gemini Vision are saved as high-res optimized URLs.
                  </div>
                </div>
              </div>
            </div>

            {/* Title & Category */}
            <div className="space-y-1.5">
              <label className="font-bold text-[#1C1C1C] text-[11px]">Product Title / Name *</label>
              <input
                type="text"
                required
                value={editForm.name}
                onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="e.g. Amul Salted Butter"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2] font-semibold"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <label className="font-bold text-[#1C1C1C] text-[11px]">Category</label>
                <select
                  value={editForm.category}
                  onChange={(e) => setEditForm((f) => ({ ...f, category: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white focus:outline-none focus:border-[#00BAF2]"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="font-bold text-[#1C1C1C] text-[11px]">Pack / Unit Label</label>
                <input
                  type="text"
                  value={editForm.unit_label}
                  onChange={(e) => setEditForm((f) => ({ ...f, unit_label: e.target.value }))}
                  placeholder="e.g. 500g, 1L, Pack of 4"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2]"
                />
              </div>
            </div>

            {/* Price, MRP, Stock */}
            <div className="grid grid-cols-3 gap-2.5">
              <div className="space-y-1.5">
                <label className="font-bold text-[#1C1C1C] text-[11px]">Selling Price (₹) *</label>
                <input
                  type="number"
                  min="0"
                  step="0.5"
                  required
                  value={editForm.price_rupees}
                  onChange={(e) => setEditForm((f) => ({ ...f, price_rupees: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2] font-bold text-[#0C831F]"
                />
              </div>

              <div className="space-y-1.5">
                <label className="font-bold text-[#1C1C1C] text-[11px]">MRP (₹)</label>
                <input
                  type="number"
                  min="0"
                  step="0.5"
                  value={editForm.mrp_rupees}
                  onChange={(e) => setEditForm((f) => ({ ...f, mrp_rupees: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2]"
                />
              </div>

              <div className="space-y-1.5">
                <label className="font-bold text-[#1C1C1C] text-[11px]">Stock Qty</label>
                <input
                  type="number"
                  min="0"
                  value={editForm.stock_qty}
                  onChange={(e) => setEditForm((f) => ({ ...f, stock_qty: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2] font-bold"
                />
              </div>
            </div>

            {/* Description */}
            <div className="space-y-1.5">
              <label className="font-bold text-[#1C1C1C] text-[11px]">Description / Key Highlights</label>
              <textarea
                rows={2}
                value={editForm.description}
                onChange={(e) => setEditForm((f) => ({ ...f, description: e.target.value }))}
                placeholder="Product description detected by AI or manual notes..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#00BAF2]"
              />
            </div>

            {/* Availability toggle */}
            <label className="flex items-center gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={editForm.is_available}
                onChange={(e) => setEditForm((f) => ({ ...f, is_available: e.target.checked }))}
                className="rounded text-[#002970] focus:ring-[#00BAF2] w-4 h-4"
              />
              <div>
                <div className="font-bold text-[#1C1C1C] text-xs">Show in Customer Store (Live)</div>
                <div className="text-[10px] text-slate-500">Uncheck to hide this product without deleting it</div>
              </div>
            </label>

            {/* Save & Delete actions */}
            <div className="flex items-center gap-2 pt-2">
              <button
                type="submit"
                disabled={isSavingProduct}
                className="flex-1 py-2.5 rounded-xl bg-[#002970] text-white font-bold text-xs shadow hover:bg-[#002058] transition-colors disabled:opacity-50"
              >
                {isSavingProduct ? 'Saving...' : '💾 Save Changes'}
              </button>
              <button
                type="button"
                onClick={() => setEditingProduct(null)}
                className="px-4 py-2.5 rounded-xl bg-slate-100 text-slate-700 font-bold text-xs hover:bg-slate-200 transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => handleDeleteProduct(editingProduct)}
                className="px-3 py-2.5 rounded-xl bg-red-50 text-red-700 font-bold text-xs hover:bg-red-100 transition-colors"
                title="Delete this product"
              >
                🗑️
              </button>
            </div>
          </form>
        )}
      </SwipeableDrawer>

      <BottomNav maxWidthClass="max-w-5xl" />
    </div>
  )
}

function KpiCard({ label, value, sub, tone }: { label: string; value: string; sub: string; tone?: 'green' }) {
  return (
    <div className="surface-card rounded-2xl p-4 bg-white">
      <div className="type-micro text-[10px] font-bold uppercase text-slate-400">{label}</div>
      <div className={`type-display text-2xl font-black mt-1 tabular-nums ${tone === 'green' ? 'text-[#0C831F]' : 'text-[#1C1C1C]'}`}>
        {value}
      </div>
      <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">{sub}</div>
    </div>
  )
}
