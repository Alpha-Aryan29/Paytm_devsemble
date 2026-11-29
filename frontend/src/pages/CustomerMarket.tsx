import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import BottomNav from '../components/BottomNav'
import CartDrawer, { CartEntry } from '../components/CartDrawer'
import { SPRING_MOMENTUM, SwipeableDrawer } from '../components/FluidUI'
import MitraDropSheet from '../components/MitraDropSheet'
import { api, discountPct, rupees } from '../lib/api'
import type { DemandRequest, MitraDrop, MitraStatus, Order, Product, Shop } from '../lib/types'

const LOCALITIES = [
  'All',
  'Lodha Heaven · Phase 1',
  'Lodha Heaven · Phase 2',
  'Lodha Heaven · Galleria Market',
  'Lodha Heaven · Casa Rio Gate',
]

const CATEGORY_VISUALS: Record<string, { icon: string; bg: string }> = {
  All: { icon: '✨', bg: 'bg-[#E8F8FD]' },
  'Dairy & Bread': { icon: '🥛', bg: 'bg-sky-50' },
  'Fruits & Veggies': { icon: '🥬', bg: 'bg-emerald-50' },
  'Snacks & Instant': { icon: '🍜', bg: 'bg-amber-50' },
  Beverages: { icon: '🧋', bg: 'bg-indigo-50' },
  'Bakery & Café': { icon: '🥐', bg: 'bg-rose-50' },
  'Stationery & Print': { icon: '📓', bg: 'bg-violet-50' },
  'Atta & Staples': { icon: '🌾', bg: 'bg-orange-50' },
  'Kirana & Dairy': { icon: '🛒', bg: 'bg-teal-50' },
}

export default function CustomerMarket() {
  const [params, setParams] = useSearchParams()
  const viewMode = params.get('view') === 'categories' ? 'categories' : 'home'

  const [locality, setLocality] = useState('All')
  const [search, setSearch] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('All')
  const [selectedShopId, setSelectedShopId] = useState<number | null>(null)

  const [shops, setShops] = useState<Shop[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [mitraStatus, setMitraStatus] = useState<MitraStatus | null>(null)
  const [drops, setDrops] = useState<MitraDrop[]>([])
  const [activeDrop, setActiveDrop] = useState<MitraDrop | null>(null)
  const [quickProduct, setQuickProduct] = useState<Product | null>(null)

  const [cart, setCart] = useState<CartEntry[]>([])
  const [cartOpen, setCartOpen] = useState(false)
  const [activeOrder, setActiveOrder] = useState<Order | null>(null)

  const [requestText, setRequestText] = useState('')
  const [requestStatus, setRequestStatus] = useState<DemandRequest | null>(null)
  const [sendingRequest, setSendingRequest] = useState(false)

  const loadMarketplace = useCallback(async () => {
    const [s, p, st, d] = await Promise.all([
      api<Shop[]>('/api/shops'),
      api<Product[]>('/api/products'),
      api<MitraStatus>('/api/mitra/status').catch(() => ({ mitra_online: false, mitra_base_url: '', env: 'MOCK' })),
      api<{ mitra_online: boolean; drops: MitraDrop[] }>('/api/mitra/drops').catch(() => ({ mitra_online: false, drops: [] })),
    ])
    setShops(s)
    setProducts(p)
    setMitraStatus(st)
    setDrops(d.drops || [])
  }, [])

  useEffect(() => {
    loadMarketplace().catch(() => {})
    const id = window.setInterval(() => loadMarketplace().catch(() => {}), 5000)
    return () => window.clearInterval(id)
  }, [loadMarketplace])

  // Poll active order status so buyer sees Pack -> Rider -> Delivered live
  useEffect(() => {
    if (!activeOrder || activeOrder.order_status === 'DELIVERED') return
    const id = window.setInterval(async () => {
      try {
        const list = await api<Order[]>(`/api/orders?shop_id=${activeOrder.shop_id}`)
        const found = list.find((o) => o.order_code === activeOrder.order_code)
        if (found) setActiveOrder(found)
      } catch {
        /* ignore */
      }
    }, 3000)
    return () => window.clearInterval(id)
  }, [activeOrder])

  const categories = useMemo(() => {
    const set = new Set<string>(['All'])
    products.forEach((p) => set.add(p.category))
    return Array.from(set)
  }, [products])

  const visibleShops = useMemo(
    () => shops.filter((s) => locality === 'All' || s.locality === locality),
    [shops, locality],
  )

  const fastestEta = useMemo(() => {
    const openEtas = visibleShops.filter((s) => s.is_open).map((s) => s.eta_mins)
    return openEtas.length ? Math.min(...openEtas) : 10
  }, [visibleShops])

  const filteredProducts = useMemo(() => {
    const q = search.trim().toLowerCase()
    return products.filter((p) => {
      if (locality !== 'All' && p.shop_locality !== locality) return false
      if (selectedShopId !== null && p.shop_id !== selectedShopId) return false
      if (selectedCategory !== 'All' && p.category !== selectedCategory) return false
      if (q && !`${p.name} ${p.category} ${p.shop_name}`.toLowerCase().includes(q)) return false
      return true
    })
  }, [products, locality, selectedShopId, selectedCategory, search])

  const cartShopId = cart[0]?.product.shop_id ?? null
  const cartShop = useMemo(() => shops.find((s) => s.id === cartShopId) || null, [shops, cartShopId])
  const cartCount = cart.reduce((s, e) => s + e.qty, 0)
  const cartSubtotal = cart.reduce((s, e) => s + e.product.price_paise * e.qty, 0)

  const qtyOf = (pid: number) => cart.find((c) => c.product.id === pid)?.qty ?? 0

  const updateCart = (product: Product, delta: number) => {
    if (delta > 0 && cartShopId !== null && cartShopId !== product.shop_id) {
      const replace = window.confirm(
        `Your basket has items from ${cartShop?.name || 'another shop'}. Replace basket with ${product.shop_name} for ${product.shop_eta_mins}-min delivery?`,
      )
      if (!replace) return
      setActiveOrder(null)
      setCart([{ product, qty: 1 }])
      return
    }
    setActiveOrder(null)
    setCart((prev) => {
      const existing = prev.find((e) => e.product.id === product.id)
      if (!existing && delta > 0) return [...prev, { product, qty: 1 }]
      if (!existing) return prev
      const nextQty = Math.min(product.stock_qty, existing.qty + delta)
      if (nextQty <= 0) return prev.filter((e) => e.product.id !== product.id)
      return prev.map((e) => (e.product.id === product.id ? { ...e, qty: nextQty } : e))
    })
  }

  const updateCartById = (productId: number, delta: number) => {
    const entry = cart.find((e) => e.product.id === productId)
    if (entry) updateCart(entry.product, delta)
  }

  const submitDemandRequest = async (textOverride?: string) => {
    const q = (textOverride ?? requestText).trim()
    if (!q) return
    setSendingRequest(true)
    try {
      const res = await api<DemandRequest>('/api/demand-requests', {
        body: {
          query_text: q,
          locality: locality === 'All' ? 'Lodha Heaven · Phase 1' : locality,
          customer_name: 'Lodha Heaven Resident',
          mitra_merchant_id: 1,
        },
      })
      setRequestStatus(res)
      if (!textOverride) setRequestText('')
    } catch {
      /* ignore */
    } finally {
      setSendingRequest(false)
    }
  }

  const renderProductCard = (p: Product) => {
    const qty = qtyOf(p.id)
    const out = p.stock_qty <= 0 || !p.shop_is_open
    const pct = discountPct(p.mrp_paise, p.price_paise)

    return (
      <div
        key={p.id}
        className="surface-card rounded-2xl p-2.5 flex flex-col justify-between bg-white hover:shadow-md transition-shadow duration-150 border border-slate-200/80 group"
      >
        <div>
          {/* Realistic Product Image with Discount Badge */}
          <div className="relative mb-2 rounded-xl overflow-hidden bg-slate-100 aspect-4/3 w-full border border-slate-200/60">
            <button
              type="button"
              onClick={() => setQuickProduct(p)}
              className="w-full h-full select-none active:scale-[0.98] transition-transform flex items-center justify-center overflow-hidden"
              aria-label={`View ${p.name}`}
            >
              {p.image_url ? (
                <img
                  src={p.image_url}
                  alt={p.name}
                  loading="lazy"
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                  onError={(e) => {
                    const target = e.currentTarget as HTMLElement
                    target.style.display = 'none'
                    if (target.parentElement) {
                      const span = document.createElement('span')
                      span.className = 'text-4xl'
                      span.textContent = p.emoji || '🛍️'
                      target.parentElement.appendChild(span)
                    }
                  }}
                />
              ) : (
                <span className="text-4xl">{p.emoji || '🛍️'}</span>
              )}
            </button>

            {pct > 0 && (
              <span className="absolute top-1.5 left-1.5 bg-[#00BAF2] text-[#002970] text-[9px] font-black px-1.5 py-0.5 rounded-md leading-none shadow-xs tabular-nums">
                {pct}% OFF
              </span>
            )}

            <div className="absolute bottom-1.5 left-1.5 bg-white/95 backdrop-blur-xs text-[#002970] text-[9px] font-black px-1.5 py-0.5 rounded shadow-xs tabular-nums flex items-center gap-1 border border-slate-100">
              <span className="text-[10px]">⚡</span>
              <span>{p.shop_eta_mins}m</span>
            </div>
          </div>

          {/* Product Details */}
          <div className="space-y-0.5">
            <h3
              onClick={() => setQuickProduct(p)}
              className="font-bold text-xs text-[#0F172A] leading-snug line-clamp-2 min-h-[2.1rem] cursor-pointer hover:text-[#002970]"
              title={p.name}
            >
              {p.name}
            </h3>
            <div className="text-[10px] text-slate-500 truncate font-medium">
              {p.unit_label} · <span className="text-slate-600 font-semibold">{p.shop_name}</span>
            </div>
          </div>
        </div>

        {/* Responsive Price & ADD / Quantity Counter Row */}
        <div className="mt-2 pt-2 border-t border-slate-100 flex items-center justify-between gap-1.5">
          <div className="min-w-0 tabular-nums">
            <div className="font-black text-xs sm:text-sm text-[#002970] leading-none">
              {rupees(p.price_paise)}
            </div>
            {p.mrp_paise > p.price_paise && (
              <div className="text-[10px] text-slate-400 line-through leading-none mt-0.5">
                {rupees(p.mrp_paise)}
              </div>
            )}
          </div>

          <div className="shrink-0">
            {out ? (
              <span className="inline-block bg-slate-100 border border-slate-200 text-slate-400 text-[10px] font-extrabold px-2 py-1 rounded-lg">
                OUT
              </span>
            ) : qty === 0 ? (
              <button
                onClick={() => updateCart(p, 1)}
                className="tactile px-3 py-1 rounded-lg border border-[#002970] bg-[#E8F8FD] hover:bg-[#002970] text-[#002970] hover:text-white font-black text-[11px] shadow-xs"
              >
                ADD
              </button>
            ) : (
              <div className="flex items-center bg-[#002970] text-white rounded-lg font-black text-[11px] overflow-hidden shadow-xs">
                <button
                  onClick={() => updateCart(p, -1)}
                  className="tactile px-2 py-1 hover:bg-[#001D52]"
                  aria-label={`Remove ${p.name}`}
                >
                  −
                </button>
                <span className="px-1.5 tabular-nums text-white">{qty}</span>
                <button
                  onClick={() => updateCart(p, 1)}
                  className="tactile px-2 py-1 hover:bg-[#001D52]"
                  aria-label={`Add ${p.name}`}
                >
                  +
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#F0F4FA] flex justify-center">
      {/* Responsive App Container (Mobile + Tablet + Desktop friendly) */}
      <div className="w-full max-w-md sm:max-w-xl md:max-w-2xl lg:max-w-4xl bg-[#F8FAFD] min-h-screen shadow-2xl border-x border-slate-200/70 flex flex-col relative pb-36">
        
        {/* Full Paytm Blue Header with White/Cyan Details */}
        <header className="paytm-hero-grad text-white px-4 pt-3.5 pb-3.5 sticky top-0 z-30 shadow-md">
          <div className="flex items-start justify-between gap-2 mb-2.5">
            <div className="min-w-0 flex-1">
              {/* Brand & Sync Pill */}
              <div className="flex items-center gap-2 flex-wrap">
                <div className="flex items-center gap-1 font-black text-xs tracking-wider uppercase">
                  <span className="text-white">Paytm</span>
                  <span className="text-[#00BAF2]">Mitra</span>
                  <span className="text-sky-200/70 text-[10px]">· Lodha Heaven</span>
                </div>
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9px] font-black ${
                    mitraStatus?.mitra_online
                      ? 'bg-emerald-500 text-white'
                      : 'bg-white/20 text-white'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${mitraStatus?.mitra_online ? 'bg-emerald-200 animate-pulse' : 'bg-amber-300'}`} />
                  {mitraStatus?.mitra_online ? 'Paytm Mitra Synced' : 'Standalone'}
                </span>
              </div>

              {/* Delivery ETA */}
              <div className="type-display text-lg sm:text-2xl font-black text-white mt-1 tabular-nums flex items-center gap-1.5">
                <span>Delivery in {fastestEta} minutes</span>
                <span className="text-sm">⚡</span>
              </div>

              {/* Locality Dropdown */}
              <div className="flex items-center gap-1.5 mt-1">
                <span className="text-xs">📍</span>
                <select
                  aria-label="Select Lodha Heaven locality"
                  value={locality}
                  onChange={(e) => {
                    setLocality(e.target.value)
                    setSelectedShopId(null)
                  }}
                  className="text-xs font-bold text-sky-100 bg-white/10 hover:bg-white/20 px-2 py-0.5 rounded-lg border border-white/20 outline-none cursor-pointer truncate max-w-[220px] sm:max-w-xs transition-colors"
                >
                  {LOCALITIES.map((loc) => (
                    <option key={loc} value={loc} className="text-[#0F172A] bg-white font-medium">
                      {loc === 'All' ? 'Lodha Heaven · All Phases ▾' : `${loc} ▾`}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Active order tracker pill */}
            {activeOrder && (
              <button
                onClick={() => setCartOpen(true)}
                className="tactile shrink-0 bg-[#00BAF2] hover:bg-[#00a3d7] text-[#002970] text-[10px] font-black px-3 py-1.5 rounded-xl shadow-sm flex items-center gap-1"
              >
                <span>📦</span>
                <span>Track {activeOrder.order_code}</span>
              </button>
            )}
          </div>

          {/* Search Input with Paytm Focus Ring */}
          <div className="relative">
            <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 text-sm">🔍</span>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder='Search "Amul milk", "atta", "paneer", "Maggi", "notebooks"...'
              className="w-full pl-9 pr-9 py-2.5 rounded-xl bg-white border border-transparent text-xs font-medium text-[#0F172A] placeholder:text-slate-400 shadow-inner focus:outline-none focus:ring-2 focus:ring-[#00BAF2]"
            />
            {search && (
              <button
                onClick={() => setSearch('')}
                className="tactile absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            )}
          </div>
        </header>

        {/* VIEW 1: PAYTM 2-PANE CATEGORIES BROWSER */}
        {viewMode === 'categories' ? (
          <div className="flex flex-1 min-h-0">
            {/* Left Category Rail */}
            <aside className="w-18 sm:w-22 shrink-0 bg-white border-r border-slate-200/80 overflow-y-auto no-scrollbar py-2 space-y-1">
              {categories.map((cat) => {
                const active = selectedCategory === cat
                const vis = CATEGORY_VISUALS[cat] || { icon: '🛍️', bg: 'bg-slate-100' }
                return (
                  <button
                    key={cat}
                    onClick={() => setSelectedCategory(cat)}
                    className={`tactile w-full px-1.5 py-2.5 flex flex-col items-center text-center gap-1 border-l-4 transition-colors ${
                      active
                        ? 'border-[#00BAF2] bg-[#E8F8FD]'
                        : 'border-transparent hover:bg-slate-50'
                    }`}
                  >
                    <span className={`w-10 h-10 sm:w-11 sm:h-11 rounded-2xl flex items-center justify-center text-lg sm:text-xl ${vis.bg}`}>
                      {vis.icon}
                    </span>
                    <span className={`text-[9px] sm:text-[10px] leading-tight line-clamp-2 ${active ? 'font-black text-[#002970]' : 'font-semibold text-slate-600'}`}>
                      {cat}
                    </span>
                  </button>
                )
              })}
            </aside>

            {/* Right Product Grid - Responsive */}
            <div className="flex-1 p-3 sm:p-4 space-y-3 overflow-y-auto">
              <div className="flex items-center justify-between">
                <h2 className="type-heading text-sm sm:text-base font-black text-[#002970]">{selectedCategory}</h2>
                <span className="text-[11px] text-slate-500 tabular-nums font-semibold">{filteredProducts.length} items</span>
              </div>
              <div className="grid grid-cols-1 min-[380px]:grid-cols-2 md:grid-cols-3 gap-2.5">
                {filteredProducts.map(renderProductCard)}
              </div>
            </div>
          </div>
        ) : (
          /* VIEW 2: PAYTM HOME FEED */
          <main className="px-3.5 sm:px-5 py-4 space-y-5 flex-1">
            {/* Category Chips Bar */}
            <div className="flex gap-2 overflow-x-auto no-scrollbar pb-0.5">
              {categories.map((cat) => {
                const active = selectedCategory === cat
                const vis = CATEGORY_VISUALS[cat] || { icon: '🛍️', bg: 'bg-white' }
                return (
                  <button
                    key={cat}
                    onClick={() => setSelectedCategory(cat)}
                    className={`tactile shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-bold border transition-colors ${
                      active
                        ? 'bg-[#002970] text-white border-[#002970] shadow-xs'
                        : 'bg-white text-slate-700 border-slate-200 hover:border-slate-300'
                    }`}
                  >
                    <span>{vis.icon}</span>
                    <span>{cat}</span>
                  </button>
                )
              })}
            </div>

            {/* Synced Paytm Mitra Pre-Order Community Drops */}
            {drops.length > 0 && (
              <section className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="type-heading text-sm font-black text-[#002970] flex items-center gap-1.5">
                    <span>🔥</span>
                    <span>Community Pre-Order Drops</span>
                  </h2>
                  <span className="text-[10px] font-black bg-[#002970] text-[#00BAF2] px-2.5 py-0.5 rounded-full border border-[#00BAF2]/30">
                    Paytm Mitra Live
                  </span>
                </div>
                <div className="flex gap-3 overflow-x-auto no-scrollbar pb-1">
                  {drops.map((d) => (
                    <div
                      key={d.slug}
                      className="shrink-0 w-[290px] sm:w-[320px] rounded-2xl bg-gradient-to-br from-[#002970] via-[#0045A5] to-[#00BAF2] text-white p-3.5 shadow-md flex flex-col justify-between gap-3 border border-white/10"
                    >
                      <div>
                        {d.image_url && (
                          <div className="w-full h-32 rounded-xl overflow-hidden mb-2.5 border border-white/20">
                            <img src={d.image_url} alt={d.item_name} className="w-full h-full object-cover" />
                          </div>
                        )}
                        <div className="flex items-center justify-between text-[10px] font-bold text-sky-200 mb-1">
                          <span className="truncate">{d.local_shop_name || d.merchant_name}</span>
                          <span className="bg-white/20 px-2 py-0.5 rounded-full tabular-nums shrink-0">
                            {d.spots_left}/{d.total_spots} left
                          </span>
                        </div>
                        <div className="font-black text-sm leading-snug">{d.title}</div>
                        <div className="text-[11px] text-sky-100 truncate mt-0.5">{d.item_name}</div>
                      </div>
                      <div className="flex items-center justify-between pt-2 border-t border-white/15">
                        <div className="tabular-nums">
                          <span className="font-black text-base">{rupees(d.target_price_paise)}</span>
                          <span className="text-[10px] text-sky-200 ml-1">({rupees(d.voucher_deposit_paise)} token)</span>
                        </div>
                        <button
                          onClick={() => setActiveDrop(d)}
                          className="tactile px-3.5 py-1.5 rounded-xl bg-white text-[#002970] font-black text-xs shadow-xs hover:bg-[#E8F8FD]"
                        >
                          Reserve ▸
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Local Lodha Heaven Shops Strip with Storefront Photos */}
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="type-heading text-sm font-black text-[#002970]">
                  Lodha Heaven Local Shops ({visibleShops.length})
                </h2>
                {selectedShopId !== null && (
                  <button
                    onClick={() => setSelectedShopId(null)}
                    className="tactile text-[11px] font-black text-[#00BAF2] hover:underline"
                  >
                    View all shops
                  </button>
                )}
              </div>
              <div className="flex gap-3 overflow-x-auto no-scrollbar pb-1">
                {visibleShops.map((shop) => {
                  const active = selectedShopId === shop.id
                  return (
                    <button
                      key={shop.id}
                      onClick={() => setSelectedShopId(active ? null : shop.id)}
                      className={`tactile shrink-0 w-52 sm:w-56 text-left rounded-2xl p-2.5 border transition-all ${
                        active
                          ? 'bg-[#002970] text-white border-[#002970] shadow-md ring-2 ring-[#00BAF2]'
                          : 'surface-card text-[#0F172A] hover:border-slate-300'
                      }`}
                    >
                      {/* Realistic Storefront Photo */}
                      <div className="h-24 w-full rounded-xl overflow-hidden mb-2 bg-slate-100 border border-slate-200/60 relative">
                        {shop.image_url ? (
                          <img src={shop.image_url} alt={shop.name} className="w-full h-full object-cover" />
                        ) : (
                          <div className="w-full h-full flex items-center justify-center text-3xl">🏪</div>
                        )}
                        <span className="absolute top-1.5 left-1.5 bg-[#002970] text-white text-[9px] font-black px-1.5 py-0.5 rounded shadow-xs">
                          ⚡ {shop.eta_mins}m
                        </span>
                        <span className="absolute top-1.5 right-1.5 bg-white/95 text-slate-800 text-[9px] font-black px-1.5 py-0.5 rounded shadow-xs flex items-center gap-0.5">
                          ★ {(shop.rating_tenths / 10).toFixed(1)}
                        </span>
                      </div>
                      <div className="font-black text-xs truncate">{shop.name}</div>
                      <div className={`text-[10px] truncate mt-0.5 ${active ? 'text-sky-200' : 'text-slate-500'}`}>
                        {shop.locality}
                      </div>
                      <div className="mt-1 flex items-center gap-1 text-[9px] font-bold text-[#00BAF2]">
                        <span>🔊</span>
                        <span>Paytm Soundbox Partner</span>
                      </div>
                    </button>
                  )
                })}
              </div>
            </section>

            {/* Quick Commerce Product Grid - Highly Responsive */}
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="type-heading text-sm font-black text-[#002970]">
                  {selectedShopId ? shops.find((s) => s.id === selectedShopId)?.name : 'Bestsellers in Lodha Heaven'}
                </h2>
                <button
                  onClick={() => setParams({ view: 'categories' })}
                  className="text-[11px] font-black text-[#00BAF2] hover:underline"
                >
                  See all ▸
                </button>
              </div>

              {filteredProducts.length === 0 ? (
                <div className="surface-card rounded-2xl p-6 text-center space-y-3">
                  <div className="text-3xl">🔎</div>
                  <div className="font-bold text-xs text-[#0F172A]">
                    No local shop lists “{search || selectedCategory}” yet.
                  </div>
                  {search.trim() && (
                    <button
                      onClick={() => submitDemandRequest(search)}
                      disabled={sendingRequest}
                      className="tactile px-4 py-2 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] text-white font-black text-xs shadow-sm"
                    >
                      {sendingRequest ? 'Syncing to Paytm Mitra…' : `Request "${search}" on Paytm Mitra →`}
                    </button>
                  )}
                </div>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2.5 sm:gap-3">
                  {filteredProducts.map(renderProductCard)}
                </div>
              )}
            </section>

            {/* Ask Local Shops -> Paytm Mitra X-RAY */}
            <section className="surface-card rounded-2xl p-4 space-y-2.5 border border-slate-200/80">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-black text-xs text-[#002970]">Can't find an item in Lodha Heaven?</h3>
                <span className="text-[9px] font-black bg-[#E8F8FD] text-[#002970] px-2 py-0.5 rounded-full border border-[#00BAF2]/30">
                  Paytm Mitra Sync
                </span>
              </div>
              <div className="flex gap-2">
                <input
                  value={requestText}
                  onChange={(e) => setRequestText(e.target.value)}
                  placeholder="e.g. 25 society cricket jerseys, organic jaggery..."
                  className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
                <button
                  onClick={() => submitDemandRequest()}
                  disabled={sendingRequest || !requestText.trim()}
                  className="tactile px-4 py-2 rounded-xl bg-[#002970] hover:bg-[#001D52] text-white font-black text-xs disabled:opacity-40"
                >
                  Ask
                </button>
              </div>
              {requestStatus && (
                <div className="text-[11px] font-semibold text-[#002970] bg-[#E8F8FD] border border-[#00BAF2]/40 rounded-xl px-3 py-1.5 flex items-center gap-1.5">
                  <span className="text-emerald-500 font-bold">✓</span>
                  <span>“{requestStatus.query_text}” — {requestStatus.sync_note}</span>
                </div>
              )}
            </section>
          </main>
        )}

        {/* Floating Paytm Cyan/Navy Cart Bar */}
        <AnimatePresence>
          {cartCount > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 20, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 20, scale: 0.96 }}
              transition={SPRING_MOMENTUM}
              className="fixed bottom-[68px] left-1/2 -translate-x-1/2 w-full max-w-md sm:max-w-xl md:max-w-2xl lg:max-w-4xl px-3.5 z-40"
            >
              <button
                onClick={() => setCartOpen(true)}
                className="tactile w-full bg-gradient-to-r from-[#002970] via-[#0045A5] to-[#00BAF2] hover:opacity-95 text-white rounded-2xl px-4 py-3 shadow-xl flex items-center justify-between border border-white/20"
              >
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-xl bg-white/20 flex items-center justify-center overflow-hidden shrink-0">
                    {cart[0]?.product.image_url ? (
                      <img src={cart[0].product.image_url} alt="Item" className="w-full h-full object-cover" />
                    ) : (
                      <span className="text-base">{cart[0]?.product.emoji || '🛒'}</span>
                    )}
                  </div>
                  <div className="text-left tabular-nums">
                    <div className="text-xs font-black">
                      {cartCount} ITEM{cartCount > 1 ? 'S' : ''} · {rupees(cartSubtotal)}
                    </div>
                    <div className="text-[10px] text-sky-100 truncate max-w-[190px] sm:max-w-xs">
                      {cartShop?.name} · ⚡ {cartShop?.eta_mins} mins
                    </div>
                  </div>
                </div>
                <span className="text-xs font-black tracking-wide bg-white/20 px-3 py-1 rounded-xl">
                  View Basket ▸
                </span>
              </button>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Quick Product Preview Sheet with Real Photo */}
        <SwipeableDrawer
          open={!!quickProduct}
          onClose={() => setQuickProduct(null)}
          title={quickProduct?.name || ''}
          subtitle={quickProduct ? `${quickProduct.shop_name} · ${quickProduct.unit_label}` : undefined}
        >
          {quickProduct && (
            <div className="space-y-4">
              <div className="h-52 w-full rounded-2xl overflow-hidden bg-slate-100 border border-slate-200 flex items-center justify-center relative">
                {quickProduct.image_url ? (
                  <img src={quickProduct.image_url} alt={quickProduct.name} className="w-full h-full object-cover" />
                ) : (
                  <span className="text-7xl">{quickProduct.emoji}</span>
                )}
                <span className="absolute bottom-2 left-2 bg-[#002970] text-white text-[10px] font-black px-2 py-0.5 rounded-lg shadow-sm">
                  ⚡ {quickProduct.shop_eta_mins} mins delivery
                </span>
              </div>
              <div className="flex items-center justify-between">
                <div className="tabular-nums">
                  <div className="text-2xl font-black text-[#002970]">{rupees(quickProduct.price_paise)}</div>
                  {quickProduct.mrp_paise > quickProduct.price_paise && (
                    <div className="text-xs text-slate-400 line-through">MRP {rupees(quickProduct.mrp_paise)}</div>
                  )}
                </div>
                <span className="text-xs font-bold bg-[#E8F8FD] text-[#002970] px-3 py-1 rounded-full border border-[#00BAF2]/30">
                  {quickProduct.stock_qty} in stock
                </span>
              </div>
              {quickProduct.description && (
                <p className="text-xs text-slate-600 leading-relaxed bg-slate-50 p-3 rounded-xl border border-slate-100">
                  {quickProduct.description}
                </p>
              )}
              <div className="text-xs text-slate-600 bg-slate-50 p-3 rounded-xl border border-slate-100 flex items-center justify-between">
                <span>Sold by <strong>{quickProduct.shop_name}</strong></span>
                <span className="text-[10px] text-slate-500">{quickProduct.shop_locality}</span>
              </div>
              <button
                onClick={() => {
                  updateCart(quickProduct, 1)
                  setQuickProduct(null)
                }}
                disabled={quickProduct.stock_qty <= 0 || !quickProduct.shop_is_open}
                className="tactile w-full py-3.5 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] hover:opacity-95 text-white font-black text-sm shadow-md disabled:opacity-40"
              >
                Add to Basket · {rupees(quickProduct.price_paise)}
              </button>
            </div>
          )}
        </SwipeableDrawer>

        <CartDrawer
          open={cartOpen}
          onClose={() => setCartOpen(false)}
          shop={cartShop}
          cart={cart}
          locality={locality === 'All' ? 'Lodha Heaven · Phase 1' : locality}
          onUpdateQty={updateCartById}
          onClearCart={() => setCart([])}
          activeOrder={activeOrder}
          onOrderCreated={setActiveOrder}
          onOrderPaid={setActiveOrder}
        />

        <MitraDropSheet
          drop={activeDrop}
          onClose={() => setActiveDrop(null)}
          onReserved={() => loadMarketplace().catch(() => {})}
        />

        <BottomNav maxWidthClass="max-w-md sm:max-w-xl md:max-w-2xl lg:max-w-4xl" />
      </div>
    </div>
  )
}
