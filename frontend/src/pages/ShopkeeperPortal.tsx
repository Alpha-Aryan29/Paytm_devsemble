import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import BottomNav from '../components/BottomNav'
import { SegmentedControl, SPRING_MOMENTUM, SwipeableDrawer } from '../components/FluidUI'
import { api, rupees } from '../lib/api'
import { compressImageFile, scanProductWithGeminiVision } from '../lib/geminiVision'
import type { MitraStatus, Order, Product, Shop } from '../lib/types'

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
  'Personal Care',
  'Household & Cleaning',
]

const EMOJIS = ['🛍️', '🥛', '🍞', '🧀', '🍎', '🍅', '🍜', '🧃', '📓', '🖨️', '☕', '🍪', '🧼', '🧂']

// Preset sample photos for instant 1-click test snaps
const SAMPLE_SNAPS = [
  {
    name: 'Amul Butter',
    url: 'https://images.unsplash.com/photo-1589985270826-4b7bb135bc9d?auto=format&fit=crop&w=600&q=80',
    hint: '🧈 Amul Butter 100g',
  },
  {
    name: 'Britannia Bread',
    url: 'https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=600&q=80',
    hint: '🍞 Whole Wheat Bread',
  },
  {
    name: 'Dettol Soap',
    url: 'https://images.unsplash.com/photo-1607006314644-846830722161?auto=format&fit=crop&w=600&q=80',
    hint: '🧼 Dettol Soap 125g',
  },
  {
    name: 'Maggi Noodles',
    url: 'https://images.unsplash.com/photo-1612927601601-6638404737ce?auto=format&fit=crop&w=600&q=80',
    hint: '🍜 Maggi Masala Pack',
  },
  {
    name: 'Tata Tea Gold',
    url: 'https://images.unsplash.com/photo-1576092768241-dec231879fc3?auto=format&fit=crop&w=600&q=80',
    hint: '☕ Tata Tea 250g',
  },
]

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
  const [mitraStatus, setMitraStatus] = useState<MitraStatus | null>(null)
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

  // Product addition state
  const [pName, setPName] = useState('')
  const [pCat, setPCat] = useState('Dairy & Bread')
  const [pUnit, setPUnit] = useState('500 ml')
  const [pPrice, setPPrice] = useState('45')
  const [pMrp, setPMrp] = useState('50')
  const [pStock, setPStock] = useState('25')
  const [pEmoji, setPEmoji] = useState('🥛')
  const [pImageUrl, setPImageUrl] = useState<string | null>(null)
  const [pDesc, setPDesc] = useState('')

  // AI Camera Scan state
  const [isScanning, setIsScanning] = useState(false)
  const cameraInputRef = useRef<HTMLInputElement | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // Editing existing product drawer
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [editName, setEditName] = useState('')
  const [editCat, setEditCat] = useState('')
  const [editUnit, setEditUnit] = useState('')
  const [editPrice, setEditPrice] = useState('')
  const [editMrp, setEditMrp] = useState('')
  const [editStock, setEditStock] = useState('')
  const [editDesc, setEditDesc] = useState('')
  const [editAvail, setEditAvail] = useState(true)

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
    const st = await api<MitraStatus>('/api/mitra/status').catch(() => ({
      mitra_online: false,
      mitra_base_url: '',
      env: 'MOCK',
    }))
    setMitraStatus(st)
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
    const incoming = paid.filter((o) => !seenPaidIds.current!.has(o.id))
    if (incoming.length > 0) {
      incoming.forEach((o) => seenPaidIds.current!.add(o.id))
      if (soundOn) {
        incoming.forEach((o) => playPaytmSoundboxAlert(o.total_paise))
      }
      setNotice(`🔊 Paytm Soundbox: Order ${incoming[0].order_code} paid (${rupees(incoming[0].total_paise)})!`)
    }
  }, [orders, selectedShopId, soundOn])

  const enableSound = () => {
    try {
      const Ctx = window.AudioContext || (window as any).webkitAudioContext
      if (Ctx) {
        audioCtx.current = new Ctx()
        if (audioCtx.current.state === 'suspended') {
          audioCtx.current.resume()
        }
      }
      setSoundOn(true)
      playPaytmSoundboxAlert(9900)
      setNotice('🔊 Soundbox chime active! You will hear audible alerts on live customer UPI payments.')
    } catch {
      setSoundOn(true)
    }
  }

  const playPaytmSoundboxAlert = (_paise?: number) => {
    try {
      const ctx = audioCtx.current
      if (!ctx) return
      const now = ctx.currentTime
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.connect(gain)
      gain.connect(ctx.destination)

      osc.type = 'triangle'
      osc.frequency.setValueAtTime(587.33, now) // D5
      osc.frequency.setValueAtTime(880.0, now + 0.1) // A5
      osc.frequency.setValueAtTime(1174.66, now + 0.22) // D6

      gain.gain.setValueAtTime(0.001, now)
      gain.gain.exponentialRampToValueAtTime(0.35, now + 0.05)
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.7)

      osc.start(now)
      osc.stop(now + 0.75)
    } catch {
      /* ignore */
    }
  }

  // Handle Photo Snap & Gemini Vision Auto-Detection
  const handleProcessImage = async (file: File) => {
    setIsScanning(true)
    try {
      const dataUrl = await compressImageFile(file, 800, 800, 0.85)
      setPImageUrl(dataUrl)
      setNotice('🧠 Gemini Vision AI analyzing product photo...')

      const detected = await scanProductWithGeminiVision(dataUrl)
      setPName(detected.name)
      setPCat(detected.category)
      setPUnit(detected.unit_label)
      setPPrice(String(Math.round(detected.price_paise / 100)))
      setPMrp(String(Math.round(detected.mrp_paise / 100)))
      setPStock(String(detected.stock_qty))
      setPEmoji(detected.emoji)
      setPDesc(detected.description)
      setNotice(`✨ Gemini Vision auto-detected "${detected.name}" (${detected.unit_label})! Review & submit live.`)
    } catch (err: any) {
      setNotice(`⚠️ Detection notice: ${err.message || 'Check values and submit'}`)
    } finally {
      setIsScanning(false)
    }
  }

  const handleTestSnapSample = async (sampleUrl: string, sampleHint: string) => {
    setIsScanning(true)
    setPImageUrl(sampleUrl)
    setNotice(`🧠 Gemini Vision scanning ${sampleHint}...`)
    try {
      const detected = await scanProductWithGeminiVision(sampleUrl)
      setPName(detected.name)
      setPCat(detected.category)
      setPUnit(detected.unit_label)
      setPPrice(String(Math.round(detected.price_paise / 100)))
      setPMrp(String(Math.round(detected.mrp_paise / 100)))
      setPStock(String(detected.stock_qty))
      setPEmoji(detected.emoji)
      setPDesc(detected.description)
      setNotice(`✨ Scanned ${sampleHint}: "${detected.name}" autofilled!`)
    } catch (err: any) {
      setNotice(`⚠️ Error: ${err.message}`)
    } finally {
      setIsScanning(false)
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
          image_url: pImageUrl,
          description: pDesc,
        },
      })
      const savedName = pName
      setPName('')
      setPDesc('')
      setPImageUrl(null)
      setNotice(`🚀 "${savedName}" is now LIVE on customer storefront with 9-min delivery!`)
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

  const openEditProduct = (p: Product) => {
    setEditingProduct(p)
    setEditName(p.name)
    setEditCat(p.category)
    setEditUnit(p.unit_label)
    setEditPrice(String(Math.round(p.price_paise / 100)))
    setEditMrp(String(Math.round(p.mrp_paise / 100)))
    setEditStock(String(p.stock_qty))
    setEditDesc(p.description || '')
    setEditAvail(p.is_available)
  }

  const handleSaveProductEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editingProduct) return
    const pricePaise = rupeesInputToPaise(editPrice)
    const mrpPaise = rupeesInputToPaise(editMrp) || pricePaise
    try {
      await api(`/api/products/${editingProduct.id}`, {
        method: 'PATCH',
        body: {
          name: editName.trim(),
          category: editCat,
          unit_label: editUnit.trim(),
          price_paise: pricePaise,
          mrp_paise: Math.max(pricePaise, mrpPaise),
          stock_qty: Number(editStock) || 0,
          description: editDesc.trim(),
          is_available: editAvail,
        },
      })
      setNotice(`✅ Updated "${editName}" successfully!`)
      setEditingProduct(null)
      await loadShopDetails()
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
  }

  const handleDeleteProduct = async (p: Product) => {
    if (!window.confirm(`Delete "${p.name}" from your catalog?`)) return
    try {
      await api(`/api/products/${p.id}`, { method: 'DELETE' })
      setNotice(`🗑️ Deleted "${p.name}".`)
      await loadShopDetails()
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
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

  const handleCreateShop = async (e: React.FormEvent) => {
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
          eta_mins: Number(etaMins) || 10,
          paytm_upi_id: upiId || `${phone}.mock@paytm`,
          mitra_merchant_id: mitraMerchantId ? Number(mitraMerchantId) : null,
        },
      })
      await loadShops()
      setSelectedShopId(created.id)
      setShopName('')
      setOwnerName('')
      setPhone('')
      setAddress('')
      setUpiId('')
      setNotice(`✅ Listed "${created.name}" on Paytm Mitra (${created.locality})! Now snap photos of your products.`)
      setTab('products')
    } catch (err: any) {
      setNotice(`❌ ${err.message}`)
    }
  }

  return (
    <div className="min-h-screen bg-[#F0F4FA] text-[#0F172A] pb-24">
      {/* Hidden inputs for Camera Snap & File Upload */}
      <input
        type="file"
        accept="image/*"
        capture="environment"
        ref={cameraInputRef}
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) handleProcessImage(file)
          e.target.value = ''
        }}
      />
      <input
        type="file"
        accept="image/*"
        ref={fileInputRef}
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) handleProcessImage(file)
          e.target.value = ''
        }}
      />

      {/* Header */}
      <header className="paytm-hero-grad text-white sticky top-0 z-30 shadow-md">
        <div className="max-w-6xl mx-auto px-4 py-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <span className="font-black text-xl text-white tracking-tight">
                Paytm <span className="text-[#00BAF2]">Mitra</span>
              </span>
              <span className="text-[10px] font-black bg-[#002970] text-[#00BAF2] px-2.5 py-0.5 rounded-md border border-[#00BAF2]/30">
                SHOPKEEPER PORTAL
              </span>
            </div>

            <div className="flex items-center gap-2">
              {!soundOn ? (
                <button
                  onClick={enableSound}
                  className="tactile text-xs font-bold bg-[#002970] border border-[#00BAF2]/40 text-white px-3 py-1.5 rounded-xl shadow-xs"
                >
                  🔊 Enable Soundbox
                </button>
              ) : (
                <span className="text-xs font-bold bg-white/20 text-white px-2.5 py-1 rounded-xl flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
                  <span>Soundbox Active</span>
                </span>
              )}
              <Link
                to="/"
                className="tactile text-xs font-bold bg-white text-[#002970] hover:bg-sky-50 px-3.5 py-1.5 rounded-xl shadow-xs"
              >
                ← Customer Storefront
              </Link>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegmentedControl
              layoutId="shopkeeper-tab"
              ariaLabel="Portal section"
              size="md"
              value={tab}
              onChange={setTab}
              options={[
                { value: 'products', label: '📸 Snap & Catalog' },
                { value: 'orders', label: `🛵 Orders (${orders.length})` },
                { value: 'sync', label: '🔄 Mitra Sync' },
                { value: 'onboard', label: '+ Register Shop' },
              ]}
            />

            {shops.length > 0 && (
              <div className="flex items-center gap-2">
                <select
                  aria-label="Active shop selection"
                  value={selectedShopId || ''}
                  onChange={(e) => setSelectedShopId(Number(e.target.value))}
                  className="text-xs font-bold bg-white/15 text-white border border-white/25 rounded-xl px-3 py-1.5 outline-none cursor-pointer"
                >
                  {shops.map((s) => (
                    <option key={s.id} value={s.id} className="text-[#0F172A] bg-white">
                      {s.name} ({s.locality})
                    </option>
                  ))}
                </select>
                {selectedShop && (
                  <button
                    onClick={toggleShopOpen}
                    className={`tactile text-[11px] font-black px-2.5 py-1 rounded-xl shadow-xs ${
                      selectedShop.is_open ? 'bg-emerald-500 text-white' : 'bg-red-500 text-white'
                    }`}
                  >
                    {selectedShop.is_open ? '● OPEN' : '○ CLOSED'}
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-5 space-y-5">
        <AnimatePresence>
          {notice && (
            <motion.div
              key={notice}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={SPRING_MOMENTUM}
              className="bg-[#002970] text-white text-xs font-semibold px-4 py-3 rounded-2xl flex items-center justify-between shadow-md border border-[#00BAF2]/30"
            >
              <span>{notice}</span>
              <button onClick={() => setNotice(null)} className="text-sky-300 hover:text-white ml-4 font-bold">
                ✕
              </button>
            </motion.div>
          )}
        </AnimatePresence>

        {/* TAB 1: PRODUCTS & GEMINI VISION SNAP SCANNER */}
        {tab === 'products' && selectedShop && (
          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-5 space-y-5">
              
              {/* GEMINI VISION SNAP PHOTO CARD */}
              <div className="surface-card rounded-2xl p-5 space-y-4 border-2 border-[#00BAF2]/50 bg-gradient-to-br from-white to-[#F0F8FF] shadow-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="type-micro text-[10px] uppercase font-black text-[#002970] bg-[#E8F8FD] px-2 py-0.5 rounded-full border border-[#00BAF2]/30">
                      Gemini 3.5 Vision AI
                    </span>
                    <h2 className="type-heading font-black text-base text-[#002970] mt-1 flex items-center gap-1.5">
                      <span>📸</span>
                      <span>Snap Photo to Auto-Catalog</span>
                    </h2>
                    <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">
                      Snap or upload a photo of any grocery, pack, or kirana item. Gemini detects brand, pack size, category, and pricing automatically!
                    </p>
                  </div>
                </div>

                {/* Primary Action Buttons */}
                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    disabled={isScanning}
                    onClick={() => cameraInputRef.current?.click()}
                    className="tactile py-3 px-3 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] text-white font-black text-xs shadow-md flex items-center justify-center gap-2 hover:opacity-95 disabled:opacity-50"
                  >
                    <span className="text-base">📸</span>
                    <span>Take Live Photo</span>
                  </button>

                  <button
                    type="button"
                    disabled={isScanning}
                    onClick={() => fileInputRef.current?.click()}
                    className="tactile py-3 px-3 rounded-xl bg-white border border-[#00BAF2] text-[#002970] font-black text-xs shadow-xs flex items-center justify-center gap-2 hover:bg-[#E8F8FD] disabled:opacity-50"
                  >
                    <span className="text-base">📁</span>
                    <span>Upload Image</span>
                  </button>
                </div>

                {/* Quick 1-Click Test Snaps */}
                <div>
                  <div className="text-[10px] font-black text-slate-500 uppercase tracking-wider mb-1.5 flex items-center justify-between">
                    <span>Or Try 1-Click Test Snaps:</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {SAMPLE_SNAPS.map((sample) => (
                      <button
                        key={sample.name}
                        type="button"
                        disabled={isScanning}
                        onClick={() => handleTestSnapSample(sample.url, sample.hint)}
                        className="tactile text-[11px] font-bold bg-white hover:bg-sky-50 border border-slate-200 text-slate-700 px-2.5 py-1 rounded-lg shadow-2xs flex items-center gap-1 disabled:opacity-40"
                      >
                        <span>{sample.hint}</span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Scanning Animation */}
                {isScanning && (
                  <div className="p-4 rounded-xl bg-[#E8F8FD] border border-[#00BAF2] text-center space-y-2">
                    <div className="inline-block animate-spin text-2xl">⚡</div>
                    <div className="text-xs font-black text-[#002970]">
                      Gemini Vision is analyzing the photo...
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Detecting product name, brand, weight, category, and Indian market price
                    </div>
                  </div>
                )}

                {/* Image Preview if snapped */}
                {pImageUrl && !isScanning && (
                  <div className="relative rounded-xl overflow-hidden h-36 border border-slate-200 bg-slate-100 flex items-center justify-center">
                    <img src={pImageUrl} alt="Snapped product preview" className="w-full h-full object-cover" />
                    <span className="absolute top-2 left-2 bg-[#002970] text-white text-[9px] font-black px-2 py-0.5 rounded shadow">
                      ✓ Photo Attached
                    </span>
                    <button
                      type="button"
                      onClick={() => setPImageUrl(null)}
                      className="absolute top-2 right-2 bg-black/60 hover:bg-black/80 text-white text-[10px] font-bold px-2 py-0.5 rounded-md"
                    >
                      Clear
                    </button>
                  </div>
                )}
              </div>

              {/* REVIEW & SUBMIT PRODUCT FORM */}
              <form onSubmit={handleAddProduct} className="surface-card rounded-2xl p-5 space-y-3.5 shadow-sm">
                <div>
                  <h3 className="type-heading font-black text-sm text-[#0F172A]">
                    {pImageUrl ? 'Review Detected Data & Post' : `Add Product to ${selectedShop.name}`}
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Clicking "Post Live" pushes this item directly to the Lodha Heaven customer feed.
                  </p>
                </div>

                {/* Emoji Bar */}
                <div className="flex gap-1.5 overflow-x-auto no-scrollbar pb-1">
                  {EMOJIS.map((em) => (
                    <button
                      type="button"
                      key={em}
                      onClick={() => setPEmoji(em)}
                      className={`tactile w-9 h-9 rounded-xl border text-lg shrink-0 ${
                        pEmoji === em ? 'border-[#00BAF2] bg-[#E8F8FD]' : 'border-slate-200 bg-white'
                      }`}
                    >
                      {em}
                    </button>
                  ))}
                </div>

                {/* Title */}
                <div>
                  <label className="block text-[10px] font-bold text-slate-500 mb-1">Product Title</label>
                  <input
                    required
                    value={pName}
                    onChange={(e) => setPName(e.target.value)}
                    placeholder="e.g. Amul Taaza Toned Milk"
                    className="w-full px-3.5 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                  />
                </div>

                {/* Category & Unit */}
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Category</label>
                    <select
                      value={pCat}
                      onChange={(e) => setPCat(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs bg-white outline-none"
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Unit / Pack Size</label>
                    <input
                      required
                      value={pUnit}
                      onChange={(e) => setPUnit(e.target.value)}
                      placeholder="e.g. 500 ml, 1 kg"
                      className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                    />
                  </div>
                </div>

                {/* Pricing & Stock */}
                <div className="grid grid-cols-3 gap-2.5">
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Selling Price (₹)</label>
                    <input
                      required
                      value={pPrice}
                      onChange={(e) => setPPrice(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">MRP (₹)</label>
                    <input
                      value={pMrp}
                      onChange={(e) => setPMrp(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-500 mb-1">Stock Qty</label>
                    <input
                      value={pStock}
                      onChange={(e) => setPStock(e.target.value)}
                      className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                    />
                  </div>
                </div>

                {/* Description */}
                <div>
                  <label className="block text-[10px] font-bold text-slate-500 mb-1">Description (Optional)</label>
                  <input
                    value={pDesc}
                    onChange={(e) => setPDesc(e.target.value)}
                    placeholder="Short product note or storage instructions"
                    className="w-full px-3.5 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                  />
                </div>

                <button
                  type="submit"
                  disabled={!pName.trim()}
                  className="tactile w-full py-3 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] hover:opacity-95 text-white font-black text-sm shadow-md flex items-center justify-center gap-2 disabled:opacity-40"
                >
                  <span>🚀</span>
                  <span>Post Live to Paytm Mitra</span>
                </button>
              </form>

              {/* Quick Paste Price List */}
              <div className="surface-card rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="type-heading font-black text-sm text-[#0F172A]">Quick Paste Price List</h3>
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
                  rows={3}
                  value={bulkText}
                  onChange={(e) => setBulkText(e.target.value)}
                  placeholder={'Amul Gold Milk 500ml - ₹33, stock 20\nFresh Paneer 200g - ₹95'}
                  className="w-full p-3 border border-slate-300 rounded-xl text-xs font-mono outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
                <button
                  onClick={handleBulkAdd}
                  disabled={!bulkText.trim()}
                  className="tactile w-full py-2 rounded-xl bg-[#002970] text-white font-bold text-xs hover:bg-[#001D52] disabled:opacity-40"
                >
                  Bulk Import Text
                </button>
              </div>
            </div>

            {/* LIVE INVENTORY CATALOG */}
            <div className="lg:col-span-7 surface-card rounded-2xl overflow-hidden shadow-sm">
              <div className="p-5 border-b border-slate-100 flex items-center justify-between">
                <div>
                  <h3 className="type-heading font-black text-base text-[#002970]">
                    {selectedShop.name} · Live Catalog
                  </h3>
                  <p className="text-xs text-slate-500">Items here appear immediately in customer 9-min searches.</p>
                </div>
                <span className="text-xs font-bold text-[#002970] bg-[#E8F8FD] px-2.5 py-1 rounded-full tabular-nums border border-[#00BAF2]/30">
                  {products.length} products
                </span>
              </div>

              <div className="divide-y divide-slate-100 max-h-[700px] overflow-y-auto">
                {products.length === 0 ? (
                  <div className="p-10 text-center text-xs text-slate-400">
                    No products added yet. Use the camera above to snap your first product!
                  </div>
                ) : (
                  products.map((p) => (
                    <div key={p.id} className="p-3.5 flex items-center justify-between gap-3 hover:bg-slate-50/80 transition-colors">
                      <div className="flex items-center gap-3 min-w-0">
                        <div className="w-12 h-12 rounded-xl bg-slate-100 border border-slate-200 overflow-hidden shrink-0 flex items-center justify-center">
                          {p.image_url ? (
                            <img src={p.image_url} alt={p.name} className="w-full h-full object-cover" />
                          ) : (
                            <span className="text-2xl">{p.emoji || '🛍️'}</span>
                          )}
                        </div>
                        <div className="min-w-0">
                          <div className="font-bold text-xs text-[#0F172A] truncate">{p.name}</div>
                          <div className="text-[11px] text-slate-500 tabular-nums">
                            {p.unit_label} · <span className="font-bold text-[#002970]">{rupees(p.price_paise)}</span> · Stock: <strong>{p.stock_qty}</strong>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          onClick={() => bumpStock(p, 5)}
                          className="tactile text-[11px] font-bold px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-800"
                        >
                          +5
                        </button>
                        <button
                          onClick={() => toggleProductAvail(p)}
                          className={`tactile text-[11px] font-bold px-2.5 py-1 rounded-lg border ${
                            p.is_available
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-slate-100 text-slate-500 border-slate-200'
                          }`}
                        >
                          {p.is_available ? 'Live' : 'Hidden'}
                        </button>
                        <button
                          onClick={() => openEditProduct(p)}
                          className="tactile text-[11px] font-bold px-2.5 py-1 rounded-lg bg-[#E8F8FD] text-[#002970] border border-[#00BAF2]/30 hover:bg-sky-100"
                        >
                          ✏️ Edit
                        </button>
                        <button
                          onClick={() => handleDeleteProduct(p)}
                          className="tactile text-[11px] font-bold px-2 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100"
                          title="Delete product"
                        >
                          🗑️
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: LIVE ORDERS */}
        {tab === 'orders' && (
          <div className="surface-card rounded-2xl overflow-hidden shadow-sm">
            <div className="p-5 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h2 className="type-heading font-black text-base text-[#002970]">Incoming Quick-Commerce Orders</h2>
                <p className="text-xs text-slate-500">Auto-refreshes every 3 seconds with Paytm Soundbox alerts.</p>
              </div>
            </div>
            {orders.length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-400">
                No orders yet for {selectedShop?.name || 'this shop'}.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {orders.map((o) => (
                  <div key={o.id} className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-black text-[#0F172A]">{o.order_code}</span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          o.payment_status === 'PAID' ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'
                        }`}>
                          {o.payment_status}
                        </span>
                        <span className="font-bold text-[#002970] bg-[#E8F8FD] px-2 py-0.5 rounded">
                          {o.order_status}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-500 mt-1">
                        {o.customer_name} ({o.customer_phone}) · {o.delivery_address}
                      </div>
                      <div className="text-[11px] text-slate-600 mt-1">
                        Items: {o.items_json.map((i) => `${i.qty}× ${i.name}`).join(', ')}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="font-black text-sm text-[#002970] tabular-nums mr-2">
                        {rupees(o.total_paise)}
                      </div>
                      {['CONFIRMED', 'PACKING', 'OUT_FOR_DELIVERY', 'DELIVERED'].map((st) => (
                        <button
                          key={st}
                          onClick={() => setOrderStatus(o.order_code, st)}
                          className={`tactile text-[10px] font-bold px-2 py-1 rounded-lg ${
                            o.order_status === st ? 'bg-[#002970] text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                          }`}
                        >
                          {st.replace(/_/g, ' ')}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: MITRA SYNC */}
        {tab === 'sync' && (
          <div className="space-y-5">
            <div className="surface-card rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="type-heading font-black text-base text-[#002970]">Paytm Mitra Core Sync</h3>
                  <p className="text-xs text-slate-500">Live integration with Paytm Mitra Merchant Growth AI.</p>
                </div>
                <span className={`px-2.5 py-1 rounded-full text-xs font-bold ${
                  mitraStatus?.mitra_online ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                }`}>
                  {mitraStatus?.mitra_online ? '● Synchronized' : '○ Standalone'}
                </span>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                Pre-order campaigns created in Paytm Mitra Studio automatically surface in the Lodha Heaven community drop feed.
              </p>
            </div>
          </div>
        )}

        {/* TAB 4: ONBOARD NEW SHOP */}
        {tab === 'onboard' && (
          <form onSubmit={handleCreateShop} className="surface-card rounded-2xl p-6 space-y-4 max-w-xl mx-auto shadow-sm">
            <div>
              <h2 className="type-heading font-black text-lg text-[#002970]">Register Local Shop</h2>
              <p className="text-xs text-slate-500 mt-0.5">List your shop on Paytm Mitra for 9-14 minute deliveries in Lodha Heaven.</p>
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-500 mb-1">Shop Name</label>
              <input
                required
                value={shopName}
                onChange={(e) => setShopName(e.target.value)}
                placeholder="e.g. Shree Ganesh Supermarket"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Owner Name</label>
                <input
                  required
                  value={ownerName}
                  onChange={(e) => setOwnerName(e.target.value)}
                  placeholder="e.g. Ramesh Patel"
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Mobile</label>
                <input
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="e.g. 9820112233"
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Locality</label>
                <select
                  value={locality}
                  onChange={(e) => setLocality(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs bg-white outline-none"
                >
                  {LOCALITIES.map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Category</label>
                <select
                  value={shopCat}
                  onChange={(e) => setShopCat(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs bg-white outline-none"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-500 mb-1">Exact Address</label>
              <input
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder="Shop No., Wing/Gate, Lodha Heaven"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Avg Delivery Time (mins)</label>
                <input
                  type="number"
                  min="5"
                  max="60"
                  value={etaMins}
                  onChange={(e) => setEtaMins(Number(e.target.value) || 10)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Paytm UPI ID (Optional)</label>
                <input
                  value={upiId}
                  onChange={(e) => setUpiId(e.target.value)}
                  placeholder="e.g. shop@paytm"
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-500 mb-1">Paytm Mitra Merchant ID (Optional)</label>
              <input
                value={mitraMerchantId}
                onChange={(e) => setMitraMerchantId(e.target.value)}
                placeholder="e.g. 1"
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
              />
            </div>
            <button
              type="submit"
              className="tactile w-full py-3 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] text-white font-black text-sm shadow-md"
            >
              Register Shop on Paytm Mitra
            </button>
          </form>
        )}
      </main>

      {/* EDIT PRODUCT DRAWER */}
      <SwipeableDrawer
        open={!!editingProduct}
        onClose={() => setEditingProduct(null)}
        title={editingProduct ? `Edit "${editingProduct.name}"` : ''}
        subtitle={editingProduct ? `${editingProduct.shop_name || 'Product'} · ID #${editingProduct.id}` : undefined}
      >
        {editingProduct && (
          <form onSubmit={handleSaveProductEdit} className="space-y-4">
            <div>
              <label className="block text-[10px] font-bold text-slate-500 mb-1">Product Title</label>
              <input
                required
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Category</label>
                <select
                  value={editCat}
                  onChange={(e) => setEditCat(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs bg-white outline-none"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Unit Label</label>
                <input
                  required
                  value={editUnit}
                  onChange={(e) => setEditUnit(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Price (₹)</label>
                <input
                  required
                  value={editPrice}
                  onChange={(e) => setEditPrice(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">MRP (₹)</label>
                <input
                  value={editMrp}
                  onChange={(e) => setEditMrp(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-500 mb-1">Stock</label>
                <input
                  value={editStock}
                  onChange={(e) => setEditStock(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs tabular-nums outline-none focus:ring-2 focus:ring-[#00BAF2]"
                />
              </div>
            </div>
            <div>
              <label className="block text-[10px] font-bold text-slate-500 mb-1">Description</label>
              <textarea
                rows={2}
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-xl text-xs outline-none focus:ring-2 focus:ring-[#00BAF2]"
              />
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs font-bold text-slate-700">Visibility:</label>
              <button
                type="button"
                onClick={() => setEditAvail(!editAvail)}
                className={`tactile text-xs font-bold px-3 py-1 rounded-lg border ${
                  editAvail ? 'bg-emerald-50 text-emerald-800 border-emerald-200' : 'bg-slate-100 text-slate-600 border-slate-300'
                }`}
              >
                {editAvail ? '● Visible on Storefront' : '○ Hidden from Customers'}
              </button>
            </div>
            <button
              type="submit"
              className="tactile w-full py-3 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] text-white font-black text-sm shadow-md"
            >
              Save Changes
            </button>
          </form>
        )}
      </SwipeableDrawer>

      <BottomNav maxWidthClass="max-w-6xl" />
    </div>
  )
}
