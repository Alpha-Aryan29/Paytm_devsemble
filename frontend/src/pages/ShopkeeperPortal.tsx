import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import BottomNav from '../components/BottomNav'
import { SegmentedControl, SPRING_CRISP, SPRING_MOMENTUM } from '../components/FluidUI'
import { api, MITRA_DASHBOARD_URL, rupees } from '../lib/api'
import type { DemandRequest, MitraDrop, MitraStatus, Order, Product, Shop } from '../lib/types'

const LOCALITIES = [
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
]

const EMOJIS = ['🛍️', '🥛', '🍞', '🧀', '🍎', '🍅', '🍜', '🧃', '📓', '🖨️', '☕', '🍪']

function rupeesInputToPaise(raw: string): number {
  const cleaned = raw.trim().replace(/[^\d.]/g, '')
  if (!cleaned) return 0
  const [rStr, pStr = ''] = cleaned.split('.', 2)
  const r = parseInt(rStr || '0', 10)
  const p = parseInt((pStr + '00').slice(0, 2), 10)
  return r * 100 + p
}

export default function ShopkeeperPortal() {
  const [shops, setShops] = useState<Shop[]>([])
  const [selectedShopId, setSelectedShopId] = useState<number | null>(null)
  const [tab, setTab] = useState<'products' | 'orders' | 'onboard' | 'sync'>('products')

  const [products, setProducts] = useState<Product[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [requests, setRequests] = useState<DemandRequest[]>([])
  const [mitraStatus, setMitraStatus] = useState<MitraStatus | null>(null)
  const [drops, setDrops] = useState<MitraDrop[]>([])
  const [notice, setNotice] = useState<string | null>(null)

  // Soundbox alert on incoming paid orders
  const [soundOn, setSoundOn] = useState(false)
  const seenPaidIds = useRef<Set<number> | null>(null)
  const audioCtx = useRef<AudioContext | null>(null)

  // New shop form
  const [shopName, setShopName] = useState('')
  const [ownerName, setOwnerName] = useState('')
  const [phone, setPhone] = useState('')
  const [locality, setLocality] = useState(LOCALITIES[0])
  const [address, setAddress] = useState('')
  const [shopCat, setShopCat] = useState('Kirana & Dairy')
  const [etaMins, setEtaMins] = useState(10)
  const [upiId, setUpiId] = useState('')
  const [mitraMerchantId, setMitraMerchantId] = useState('1')

  // Single product form
  const [pName, setPName] = useState('')
  const [pCat, setPCat] = useState('Dairy & Bread')
  const [pUnit, setPUnit] = useState('500 ml')
  const [pPrice, setPPrice] = useState('45')
  const [pMrp, setPMrp] = useState('50')
  const [pStock, setPStock] = useState('25')
  const [pEmoji, setPEmoji] = useState('🥛')

  // Bulk paste form
  const [bulkText, setBulkText] = useState('')
  const [bulkCat, setBulkCat] = useState('Kirana & Dairy')

  const selectedShop = shops.find((s) => s.id === selectedShopId) || null

  const loadShops = useCallback(async () => {
    const list = await api<Shop[]>('/api/shops')
    setShops(list)
    setSelectedShopId((cur) => (cur && list.some((s) => s.id === cur) ? cur : list[0]?.id ?? null))
  }, [])

  const loadShopDetails = useCallback(async () => {
    if (!selectedShopId) return
    const [prods, ords] = await Promise.all([
      api<Product[]>(`/api/products?shop_id=${selectedShopId}&include_unavailable=true`),
      api<Order[]>(`/api/orders?shop_id=${selectedShopId}`),
    ])
    setProducts(prods)
    setOrders(ords)
  }, [selectedShopId])

  const loadSyncData = useCallback(async () => {
    const [st, d, reqs] = await Promise.all([
      api<MitraStatus>('/api/mitra/status').catch(() => ({ mitra_online: false, mitra_base_url: '', env: 'MOCK' })),
      api<{ drops: MitraDrop[] }>('/api/mitra/drops').catch(() => ({ drops: [] })),
      api<DemandRequest[]>('/api/demand-requests').catch(() => []),
    ])
    setMitraStatus(st)
    setDrops(d.drops || [])
    setRequests(reqs)
  }, [])

  useEffect(() => {
    loadShops().catch(() => {})
    loadSyncData().catch(() => {})
  }, [loadShops, loadSyncData])

  useEffect(() => {
    seenPaidIds.current = null
    loadShopDetails().catch(() => {})
  }, [selectedShopId, loadShopDetails])

  // Poll orders every 3s for Soundbox alerts
  useEffect(() => {
    const id = window.setInterval(() => {
      loadShopDetails().catch(() => {})
      loadSyncData().catch(() => {})
    }, 3000)
    return () => window.clearInterval(id)
  }, [loadShopDetails, loadSyncData])

  useEffect(() => {
    if (!selectedShopId) return
    const paid = orders.filter((o) => o.payment_status === 'PAID')
    if (seenPaidIds.current === null) {
      seenPaidIds.current = new Set(paid.map((o) => o.id))
      return
    }
    const fresh = paid.filter((o) => !seenPaidIds.current!.has(o.id))
    fresh.forEach((o) => seenPaidIds.current!.add(o.id))
    if (fresh.length > 0) {
      const latest = fresh[0]
      setNotice(`🔔 New paid order ${latest.order_code} · ${rupees(latest.total_paise)} (${latest.delivery_address})`)
      if (soundOn) {
        try {
          const ctx = audioCtx.current
          if (ctx) {
            const now = ctx.currentTime
            ;[880, 1320].forEach((freq, i) => {
              const osc = ctx.createOscillator()
              const gain = ctx.createGain()
              osc.frequency.value = freq
              gain.gain.setValueAtTime(0.0001, now + i * 0.12)
              gain.gain.exponentialRampToValueAtTime(0.25, now + i * 0.12 + 0.02)
              gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.12 + 0.35)
              osc.connect(gain).connect(ctx.destination)
              osc.start(now + i * 0.12)
              osc.stop(now + i * 0.12 + 0.4)
            })
          }
          if ('speechSynthesis' in window) {
            const u = new SpeechSynthesisUtterance(
              `Naya order. ${Math.round(latest.total_paise / 100)} rupaye. ${latest.delivery_address}.`,
            )
            u.lang = 'hi-IN'
            window.speechSynthesis.cancel()
            window.speechSynthesis.speak(u)
          }
        } catch {
          /* ignore */
        }
      }
    }
  }, [orders, selectedShopId, soundOn])

  const enableSound = () => {
    try {
      audioCtx.current = audioCtx.current || new AudioContext()
      audioCtx.current.resume()
    } catch {
      /* ignore */
    }
    setSoundOn(true)
    setNotice('🔊 Shopkeeper Soundbox alerts enabled.')
  }

  const handleRegisterShop = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const created = await api<Shop>('/api/shops', {
        body: {
          name: shopName,
          owner_name: ownerName,
          phone,
          locality,
          address,
          category: shopCat,
          eta_mins: Number(etaMins) || 12,
          paytm_upi_id: upiId || `${shopName.toLowerCase().replace(/\W+/g, '')}.mock@paytm`,
          mitra_merchant_id: mitraMerchantId ? Number(mitraMerchantId) : null,
        },
      })
      setShops((prev) => [...prev, created])
      setSelectedShopId(created.id)
      setShopName('')
      setOwnerName('')
      setPhone('')
      setAddress('')
      setUpiId('')
      setNotice(`✅ Listed "${created.name}" on Mitra Local (${created.locality})! Now add your products.`)
      setTab('products')
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
  }

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!selectedShopId) return
    const pricePaise = rupeesInputToPaise(pPrice)
    const mrpPaise = rupeesInputToPaise(pMrp) || pricePaise
    if (pricePaise <= 0) return setNotice('❌ Enter a valid price.')
    try {
      await api<Product>(`/api/shops/${selectedShopId}/products`, {
        body: {
          name: pName,
          category: pCat,
          unit_label: pUnit,
          price_paise: pricePaise,
          mrp_paise: Math.max(pricePaise, mrpPaise),
          stock_qty: Number(pStock) || 0,
          emoji: pEmoji,
        },
      })
      setPName('')
      setNotice(`✅ Added "${pName}" to ${selectedShop?.name}. Live on customer storefront!`)
      await Promise.all([loadShopDetails(), loadShops()])
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
  }

  const handleBulkAdd = async () => {
    if (!selectedShopId || !bulkText.trim()) return
    try {
      const created = await api<Product[]>(`/api/shops/${selectedShopId}/products/bulk`, {
        body: { text: bulkText, default_category: bulkCat },
      })
      setBulkText('')
      setNotice(`✅ Added ${created.length} products to ${selectedShop?.name}.`)
      await Promise.all([loadShopDetails(), loadShops()])
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
  }

  const toggleProductAvail = async (p: Product) => {
    await api(`/api/products/${p.id}`, { method: 'PATCH', body: { is_available: !p.is_available } })
    await loadShopDetails()
  }

  const bumpStock = async (p: Product, delta: number) => {
    await api(`/api/products/${p.id}`, { method: 'PATCH', body: { stock_qty: Math.max(0, p.stock_qty + delta) } })
    await loadShopDetails()
  }

  const toggleShopOpen = async () => {
    if (!selectedShop) return
    await api(`/api/shops/${selectedShop.id}`, { method: 'PATCH', body: { is_open: !selectedShop.is_open } })
    await loadShops()
  }

  const setOrderStatus = async (orderCode: string, status: string) => {
    await api(`/api/orders/${orderCode}/status`, { method: 'PATCH', body: { order_status: status } })
    await loadShopDetails()
  }

  return (
    <div className="min-h-screen bg-[#F4F6FB] text-[#1C1C1C] pb-24">
      <header className="glass-bar sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 py-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="font-black text-xl text-[#002970] tracking-tight">Paytm <span className="text-[#00BAF2]">Mitra</span></span>
              <span className="text-[10px] font-black bg-[#002970] text-[#00BAF2] px-2.5 py-0.5 rounded-md border border-[#00BAF2]/30">SHOPKEEPER PORTAL</span>
            </div>

            <div className="flex items-center gap-2">
              {!soundOn ? (
                <button onClick={enableSound} className="tactile text-xs font-bold bg-slate-900 text-white px-3 py-1.5 rounded-xl">
                  🔊 Enable Soundbox
                </button>
              ) : (
                <span className="text-xs font-bold bg-emerald-50 text-emerald-800 border border-emerald-200 px-2.5 py-1 rounded-xl">
                  🔊 Soundbox On
                </span>
              )}
              <Link to="/" className="tactile text-xs font-bold bg-white border border-slate-300 text-slate-800 hover:bg-slate-50 px-3.5 py-1.5 rounded-xl">
                ← Customer Storefront
              </Link>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegmentedControl
              layoutId="shopkeeper-tab"
              ariaLabel="Shopkeeper portal sections"
              size="md"
              value={tab}
              onChange={setTab}
              options={[
                { value: 'products', label: `📦 Products (${products.length})` },
                { value: 'orders', label: `🛵 Live Orders (${orders.length})` },
                { value: 'onboard', label: '➕ List New Shop' },
                { value: 'sync', label: '🔗 Paytm Mitra Sync' },
              ]}
            />

            {tab !== 'onboard' && shops.length > 0 && (
              <div className="flex items-center gap-2">
                <select
                  aria-label="Active shop"
                  value={selectedShopId ?? ''}
                  onChange={(e) => setSelectedShopId(Number(e.target.value))}
                  className="text-xs font-bold border border-slate-300/90 rounded-xl px-3 py-1.5 bg-white text-slate-900 outline-none focus:ring-2 focus:ring-[#00b9f5]"
                >
                  {shops.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} ({s.locality})
                    </option>
                  ))}
                </select>
                {selectedShop && (
                  <button
                    onClick={toggleShopOpen}
                    className={`tactile text-[11px] font-bold px-2.5 py-1.5 rounded-xl border ${
                      selectedShop.is_open
                        ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                        : 'bg-red-50 text-red-700 border-red-200'
                    }`}
                  >
                    {selectedShop.is_open ? '● Open' : '○ Closed'}
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-6">
        <AnimatePresence>
          {notice && (
            <motion.div
              key={notice}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={SPRING_MOMENTUM}
              className="bg-slate-900 text-white text-xs font-semibold px-4 py-3 rounded-2xl flex items-center justify-between shadow-md"
            >
              <span>{notice}</span>
              <button onClick={() => setNotice(null)} className="text-slate-400 hover:text-white ml-4">
                ✕
              </button>
            </motion.div>
          )}
        </AnimatePresence>

        {/* TAB 1: PRODUCTS */}
        {tab === 'products' && selectedShop && (
          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5 space-y-5">
              <form onSubmit={handleAddProduct} className="surface-card rounded-2xl p-5 space-y-3.5">
                <div>
                  <h2 className="type-heading font-black text-base text-slate-950">Add Product to {selectedShop.name}</h2>
                  <p className="text-xs text-slate-500 mt-0.5">Paytm UPI: <code>{selectedShop.paytm_upi_id}</code></p>
                </div>

                <div className="flex gap-1.5 overflow-x-auto no-scrollbar pb-1">
                  {EMOJIS.map((em) => (
                    <button
                      type="button"
                      key={em}
                      onClick={() => setPEmoji(em)}
                      className={`tactile w-9 h-9 rounded-xl border text-lg shrink-0 ${
                        pEmoji === em ? 'border-[#00b9f5] bg-sky-50' : 'border-slate-200 bg-white'
                      }`}
                    >
                      {em}
                    </button>
                  ))}
                </div>

                <input
                  required
                  value={pName}
                  onChange={(e) => setPName(e.target.value)}
                  placeholder="Product name (e.g. Amul Gold Milk)"
                  className="w-full px-3.5 py-2 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]"
                />

                <div className="grid grid-cols-2 gap-2.5">
                  <select
                    value={pCat}
                    onChange={(e) => setPCat(e.target.value)}
                    className="px-3 py-2 border border-slate-300/90 rounded-xl text-xs bg-white outline-none"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                  <input
                    required
                    value={pUnit}
                    onChange={(e) => setPUnit(e.target.value)}
                    placeholder="Pack / unit (e.g. 500 ml)"
                    className="px-3 py-2 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]"
                  />
                </div>

                <div className="grid grid-cols-3 gap-2.5">
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Price (₹)</label>
                    <input
                      required
                      value={pPrice}
                      onChange={(e) => setPPrice(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300/90 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00b9f5]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">MRP (₹)</label>
                    <input
                      value={pMrp}
                      onChange={(e) => setPMrp(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300/90 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00b9f5]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Stock</label>
                    <input
                      value={pStock}
                      onChange={(e) => setPStock(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300/90 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00b9f5]"
                    />
                  </div>
                </div>

                <button type="submit" className="tactile w-full py-2.5 rounded-xl bg-[#00b9f5] hover:bg-[#00a3d9] text-slate-950 font-black text-xs shadow-sm">
                  + Add to Storefront
                </button>
              </form>

              <div className="surface-card rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="type-heading font-black text-sm text-slate-950">Quick Paste Price List</h3>
                  <select
                    value={bulkCat}
                    onChange={(e) => setBulkCat(e.target.value)}
                    className="text-[11px] font-bold border border-slate-300 rounded-lg px-2 py-1 bg-white"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </div>
                <textarea
                  rows={4}
                  value={bulkText}
                  onChange={(e) => setBulkText(e.target.value)}
                  placeholder={'Amul Gold Milk 500ml - ₹33, stock 20\nFresh Paneer 200g - ₹95\nMasala Chai Pack 250g - ₹120'}
                  className="w-full p-3 border border-slate-300/90 rounded-xl text-xs font-mono outline-none focus:ring-2 focus:ring-[#00b9f5]"
                />
                <button
                  onClick={handleBulkAdd}
                  disabled={!bulkText.trim()}
                  className="tactile w-full py-2 rounded-xl bg-slate-900 text-white font-bold text-xs hover:bg-slate-800 disabled:opacity-40"
                >
                  Bulk Import Products
                </button>
              </div>
            </div>

            <div className="lg:col-span-7 surface-card rounded-2xl overflow-hidden">
              <div className="p-5 border-b border-slate-100 flex items-center justify-between">
                <div>
                  <h3 className="type-heading font-black text-base text-slate-950">Live Catalog</h3>
                  <p className="text-xs text-slate-500">Updates reflect immediately in the Lodha Heaven customer feed.</p>
                </div>
                <span className="text-xs font-bold text-slate-500 tabular-nums">{products.length} items</span>
              </div>
              <div className="divide-y divide-slate-100">
                {products.map((p) => (
                  <div key={p.id} className="p-4 flex items-center justify-between gap-3 hover:bg-slate-50/70">
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="text-2xl shrink-0">{p.emoji}</span>
                      <div className="min-w-0">
                        <div className="font-bold text-xs text-slate-950 truncate">{p.name}</div>
                        <div className="text-[11px] text-slate-500 tabular-nums">
                          {p.unit_label} · {rupees(p.price_paise)} · Stock: <strong>{p.stock_qty}</strong>
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        onClick={() => bumpStock(p, 5)}
                        className="tactile text-[11px] font-bold px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800"
                      >
                        +5 stock
                      </button>
                      <button
                        onClick={() => toggleProductAvail(p)}
                        className={`tactile text-[11px] font-bold px-2.5 py-1 rounded-lg border ${
                          p.is_available
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : 'bg-slate-100 text-slate-500 border-slate-200'
                        }`}
                      >
                        {p.is_available ? 'Visible' : 'Hidden'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: LIVE ORDERS */}
        {tab === 'orders' && (
          <div className="surface-card rounded-2xl overflow-hidden">
            <div className="p-5 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h2 className="type-heading font-black text-base text-slate-950">Incoming Quick-Commerce Orders</h2>
                <p className="text-xs text-slate-500">Auto-refreshes every 3 seconds with Paytm Soundbox alerts.</p>
              </div>
            </div>
            {orders.length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-400">
                No orders yet for {selectedShop?.name}. Place a test order from the Customer Storefront!
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {orders.map((o) => (
                  <div key={o.id} className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-black text-xs text-slate-950">{o.order_code}</span>
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          o.payment_status === 'PAID' ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}>
                          {o.payment_status === 'PAID' ? '✓ Paytm UPI Paid' : '⏳ Awaiting UPI'}
                        </span>
                        <span className="text-[10px] font-bold bg-sky-50 text-[#0077b6] px-2 py-0.5 rounded-full">
                          {o.order_status}
                        </span>
                      </div>
                      <div className="text-xs font-semibold text-slate-800">
                        {o.customer_name} · {o.delivery_address}
                      </div>
                      <div className="text-[11px] text-slate-500 tabular-nums">
                        {o.items_json.map((i) => `${i.qty}× ${i.name}`).join(', ')} · <strong>{rupees(o.total_paise)}</strong>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {o.order_status === 'CONFIRMED' && (
                        <button onClick={() => setOrderStatus(o.order_code, 'PACKING')} className="tactile px-3 py-1.5 rounded-xl bg-amber-100 text-amber-900 font-bold text-xs">
                          Start Packing
                        </button>
                      )}
                      {o.order_status === 'PACKING' && (
                        <button onClick={() => setOrderStatus(o.order_code, 'OUT_FOR_DELIVERY')} className="tactile px-3 py-1.5 rounded-xl bg-sky-100 text-sky-900 font-bold text-xs">
                          Out for Delivery
                        </button>
                      )}
                      {o.order_status === 'OUT_FOR_DELIVERY' && (
                        <button onClick={() => setOrderStatus(o.order_code, 'DELIVERED')} className="tactile px-3 py-1.5 rounded-xl bg-emerald-600 text-white font-bold text-xs">
                          Mark Delivered
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: SELF-LIST NEW SHOP */}
        {tab === 'onboard' && (
          <motion.form
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={SPRING_CRISP}
            onSubmit={handleRegisterShop}
            className="surface-card rounded-2xl p-6 max-w-2xl mx-auto space-y-4"
          >
            <div>
              <h2 className="type-heading font-black text-lg text-slate-950">Self-List Your Local Paytm Shop</h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Get listed on Mitra Local (e.g. Lodha Heaven neighborhood) in 30 seconds and optionally link your Paytm Mitra account.
              </p>
            </div>

            <div className="grid sm:grid-cols-2 gap-3.5">
              <input required value={shopName} onChange={(e) => setShopName(e.target.value)} placeholder="Shop Name (e.g. Lodha Heaven Organic Mart)"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]" />
              <input required value={ownerName} onChange={(e) => setOwnerName(e.target.value)} placeholder="Shopkeeper Name"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]" />
              <input required value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="WhatsApp / Mobile Number"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5] tabular-nums" />
              <select value={locality} onChange={(e) => setLocality(e.target.value)}
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs bg-white outline-none">
                {LOCALITIES.map((l) => <option key={l}>{l}</option>)}
              </select>
              <input required value={address} onChange={(e) => setAddress(e.target.value)} placeholder="Shop Address (e.g. Shop 8, Phase 1 Market)"
                className="sm:col-span-2 px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]" />
              <select value={shopCat} onChange={(e) => setShopCat(e.target.value)}
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs bg-white outline-none">
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </select>
              <input type="number" min={5} max={60} value={etaMins} onChange={(e) => setEtaMins(Number(e.target.value))} placeholder="Delivery ETA (mins)"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5] tabular-nums" />
              <input required value={upiId} onChange={(e) => setUpiId(e.target.value)} placeholder="Paytm UPI ID (Mock, e.g. myshop.mock@paytm)"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5]" />
              <input value={mitraMerchantId} onChange={(e) => setMitraMerchantId(e.target.value)} placeholder="Linked Paytm Mitra Merchant ID (optional, e.g. 1)"
                className="px-3.5 py-2.5 border border-slate-300/90 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00b9f5] tabular-nums" />
            </div>

            <button type="submit" className="tactile w-full py-3 rounded-xl bg-[#00b9f5] hover:bg-[#00a3d9] text-slate-950 font-black text-sm shadow-sm">
              List Shop on Lodha Heaven Storefront →
            </button>
          </motion.form>
        )}

        {/* TAB 4: PAYTM MITRA SYNC */}
        {tab === 'sync' && (
          <div className="space-y-6">
            <div className="surface-card rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="type-heading font-black text-base text-slate-950">Paytm Mitra Integration Status</h2>
                  <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full ${
                    mitraStatus?.mitra_online ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-amber-50 text-amber-800 border border-amber-200'
                  }`}>
                    {mitraStatus?.mitra_online ? '● Connected (:8000)' : '○ Offline'}
                  </span>
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Active Mitra pre-order campaigns appear automatically on the Lodha Heaven storefront, and unmet resident searches sync back to Mitra X-RAY.
                </p>
              </div>
              <a
                href={MITRA_DASHBOARD_URL}
                target="_blank"
                rel="noreferrer"
                className="tactile px-4 py-2 rounded-xl bg-[#002e6e] text-white font-bold text-xs shrink-0"
              >
                Open Paytm Mitra Studio ↗
              </a>
            </div>

            <div className="grid md:grid-cols-2 gap-6">
              <div className="surface-card rounded-2xl p-5 space-y-3">
                <h3 className="type-heading font-black text-sm text-slate-950">Synced Pre-Order Campaigns ({drops.length})</h3>
                {drops.length === 0 ? (
                  <p className="text-xs text-slate-400">No active Mitra campaigns synced right now.</p>
                ) : (
                  <div className="space-y-2.5">
                    {drops.map((d) => (
                      <div key={d.slug} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-1">
                        <div className="font-bold text-slate-950">{d.title}</div>
                        <div className="text-slate-500 tabular-nums">
                          {rupees(d.target_price_paise)} · {d.spots_left}/{d.total_spots} spots left · State: <strong>{d.state}</strong>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="surface-card rounded-2xl p-5 space-y-3">
                <h3 className="type-heading font-black text-sm text-slate-950">Resident Demand Signals → Mitra X-RAY ({requests.length})</h3>
                <div className="space-y-2.5 max-h-72 overflow-y-auto">
                  {requests.map((r) => (
                    <div key={r.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-1">
                      <div className="font-bold text-slate-900">“{r.query_text}”</div>
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <span>{r.locality}</span>
                        <span className={r.synced_to_mitra ? 'text-emerald-700 font-bold' : 'text-amber-700 font-semibold'}>
                          {r.synced_to_mitra ? '✓ In Mitra X-RAY' : 'Queued locally'}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
      <BottomNav maxWidthClass="max-w-6xl" />
    </div>
  )
}
