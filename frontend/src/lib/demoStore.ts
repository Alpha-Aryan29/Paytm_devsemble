import type { AdminOverview, DemandRequest, MitraDrop, Order, Product, Shop } from './types'

const STORAGE_KEY = 'paytm_mitra_local_state_v3'
const ADMIN_EMAIL = 'admin@mitralocal.in'
const ADMIN_PASS = 'admin123'
const ADMIN_TOKEN = 'mitra_super_admin_token'

interface DemoState {
  nextShopId: number
  nextProductId: number
  nextOrderId: number
  nextDemandId: number
  shops: Shop[]
  products: Product[]
  orders: Order[]
  demand: DemandRequest[]
  drops: MitraDrop[]
}

function initialState(): DemoState {
  const shops: Shop[] = [
    {
      id: 1,
      name: 'Patel Fresh Mart',
      slug: 'patel-fresh-mart',
      owner_name: 'Mahesh Patel',
      phone: '9820112233',
      locality: 'Lodha Heaven · Phase 1',
      address: 'Shop 4, Tower A Ground, Lodha Heaven',
      category: 'Kirana & Dairy',
      eta_mins: 9,
      paytm_upi_id: 'patelfresh.mock@paytm',
      is_open: true,
      approval_status: 'APPROVED',
      is_featured: true,
      rating_tenths: 49,
      badge_text: '9-min Gate Delivery',
      image_url: 'https://images.unsplash.com/photo-1578916171728-46686eac8d58?auto=format&fit=crop&w=600&q=80',
      product_count: 6,
      order_count: 0,
      revenue_paise: 0,
    },
    {
      id: 2,
      name: 'Heaven Bake & Dairy',
      slug: 'heaven-bake-dairy',
      owner_name: 'Sunita Deshmukh',
      phone: '9820445566',
      locality: 'Lodha Heaven · Galleria Market',
      address: 'Shop 12, Galleria Arcade, Lodha Heaven',
      category: 'Bakery & Café',
      eta_mins: 12,
      paytm_upi_id: 'heavenbake.mock@paytm',
      is_open: true,
      approval_status: 'APPROVED',
      is_featured: false,
      rating_tenths: 48,
      badge_text: 'Fresh Oven Batches',
      image_url: 'https://images.unsplash.com/photo-1517433670267-08bbd4be890f?auto=format&fit=crop&w=600&q=80',
      product_count: 4,
      order_count: 0,
      revenue_paise: 0,
    },
    {
      id: 3,
      name: 'Sharma Print & Stationery',
      slug: 'sharma-print-stationery',
      owner_name: 'Ramesh Sharma',
      phone: '9876500001',
      locality: 'Lodha Heaven · Casa Rio Gate',
      address: 'Shop 2, Near College & Main Gate, Lodha Heaven',
      category: 'Stationery & Print',
      eta_mins: 14,
      paytm_upi_id: 'sharmaprint.mock@paytm',
      mitra_merchant_id: 1,
      mitra_campaign_slug: 'college-fest-tshirts',
      is_open: true,
      approval_status: 'APPROVED',
      is_featured: true,
      rating_tenths: 49,
      badge_text: 'Paytm Mitra Partner',
      image_url: 'https://images.unsplash.com/photo-1568667256549-094345857637?auto=format&fit=crop&w=600&q=80',
      product_count: 3,
      order_count: 0,
      revenue_paise: 0,
    },
    {
      id: 4,
      name: 'Kisan Greens Express',
      slug: 'kisan-greens-express',
      owner_name: 'Vikram More',
      phone: '9820778899',
      locality: 'Lodha Heaven · Phase 2',
      address: 'Stall 7, Phase 2 Gate, Lodha Heaven',
      category: 'Fruits & Veggies',
      eta_mins: 10,
      paytm_upi_id: 'kisangreens.mock@paytm',
      is_open: true,
      approval_status: 'APPROVED',
      is_featured: false,
      rating_tenths: 47,
      badge_text: 'Morning Farm Pick',
      image_url: 'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=600&q=80',
      product_count: 4,
      order_count: 0,
      revenue_paise: 0,
    },
  ]

  const products: Product[] = [
    {
      id: 1,
      shop_id: 1,
      name: 'Amul Taaza Toned Milk',
      category: 'Dairy & Bread',
      unit_label: '500 ml',
      price_paise: 2800,
      mrp_paise: 2900,
      stock_qty: 40,
      is_available: true,
      emoji: '🥛',
      image_url: 'https://images.unsplash.com/photo-1550583724-b2692b85b150?auto=format&fit=crop&w=600&q=80',
      description: 'Pasteurised fresh toned milk pouch, ideal for morning chai and coffee.',
    },
    {
      id: 2,
      shop_id: 1,
      name: 'Amul Masti Dahi Cup',
      category: 'Dairy & Bread',
      unit_label: '400 g',
      price_paise: 3500,
      mrp_paise: 3800,
      stock_qty: 24,
      is_available: true,
      emoji: '🥣',
      image_url: 'https://images.unsplash.com/photo-1488477181946-6428a0291777?auto=format&fit=crop&w=600&q=80',
      description: 'Thick, creamy and naturally set dahi prepared from pasteurised toned milk.',
    },
    {
      id: 3,
      shop_id: 1,
      name: 'Aashirvaad Shudh Chakki Atta',
      category: 'Atta & Staples',
      unit_label: '5 kg',
      price_paise: 24500,
      mrp_paise: 27500,
      stock_qty: 18,
      is_available: true,
      emoji: '🌾',
      image_url: 'https://images.unsplash.com/photo-1574323347407-f5e1ad6d020b?auto=format&fit=crop&w=600&q=80',
      description: '100% whole wheat flour ground through traditional stone chakkis for super soft rotis.',
    },
    {
      id: 4,
      shop_id: 1,
      name: 'Maggi 2-Minute Masala Noodles',
      category: 'Snacks & Instant',
      unit_label: '4-pack (280 g)',
      price_paise: 5600,
      mrp_paise: 6000,
      stock_qty: 35,
      is_available: true,
      emoji: '🍜',
      image_url: 'https://images.unsplash.com/photo-1612927601601-6638404737ce?auto=format&fit=crop&w=600&q=80',
      description: 'Signature Indian blend of 10 roasted spices with fortified iron in every serving.',
    },
    {
      id: 5,
      shop_id: 1,
      name: "Lay's India's Magic Masala",
      category: 'Snacks & Instant',
      unit_label: '50 g',
      price_paise: 2000,
      mrp_paise: 2000,
      stock_qty: 50,
      is_available: true,
      emoji: '🥔',
      image_url: 'https://images.unsplash.com/photo-1566478989037-eec170784d0b?auto=format&fit=crop&w=600&q=80',
      description: 'Crispy ridged potato chips seasoned with pungent red chillies, coriander & cloves.',
    },
    {
      id: 6,
      shop_id: 1,
      name: 'Cold Brew Iced Coffee',
      category: 'Beverages',
      unit_label: '250 ml can',
      price_paise: 6500,
      mrp_paise: 8000,
      stock_qty: 22,
      is_available: true,
      emoji: '🧋',
      image_url: 'https://images.unsplash.com/photo-1517701604599-bb29b565090c?auto=format&fit=crop&w=600&q=80',
      description: '16-hour cold-steeped Arabica roast with zero chicory and silky chocolate undertones.',
    },
    {
      id: 7,
      shop_id: 2,
      name: 'Artisan Whole Wheat Loaf',
      category: 'Dairy & Bread',
      unit_label: '400 g',
      price_paise: 5500,
      mrp_paise: 6500,
      stock_qty: 16,
      is_available: true,
      emoji: '🍞',
      image_url: 'https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=600&q=80',
      description: 'Baked freshly every morning in Galleria Arcade with toasted sesame and golden crust.',
    },
    {
      id: 8,
      shop_id: 2,
      name: 'Fresh Malai Paneer',
      category: 'Dairy & Bread',
      unit_label: '200 g block',
      price_paise: 9200,
      mrp_paise: 10500,
      stock_qty: 20,
      is_available: true,
      emoji: '🧀',
      image_url: 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?auto=format&fit=crop&w=600&q=80',
      description: 'Melt-in-mouth creamy paneer made from pure buffalo milk without starch.',
    },
    {
      id: 9,
      shop_id: 2,
      name: 'Hot Veg Samosa Box',
      category: 'Bakery & Café',
      unit_label: '4 pcs',
      price_paise: 8000,
      mrp_paise: 9600,
      stock_qty: 15,
      is_available: true,
      emoji: '🥟',
      image_url: 'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=600&q=80',
      description: 'Flaky golden pastry cones filled with tempered potatoes, cumin, and fresh mint chutney.',
    },
    {
      id: 10,
      shop_id: 2,
      name: 'Belgian Dark Choco Brownie',
      category: 'Bakery & Café',
      unit_label: '1 pc (120 g)',
      price_paise: 9500,
      mrp_paise: 12000,
      stock_qty: 14,
      is_available: true,
      emoji: '🍫',
      image_url: 'https://images.unsplash.com/photo-1606313564200-e75d5e30476c?auto=format&fit=crop&w=600&q=80',
      description: 'Rich gooey brownie crafted from 55% Belgian couverture chocolate and roasted walnuts.',
    },
    {
      id: 11,
      shop_id: 3,
      name: 'Classmate Spiral Notebook A4',
      category: 'Stationery & Print',
      unit_label: '240 pages',
      price_paise: 11000,
      mrp_paise: 13500,
      stock_qty: 30,
      is_available: true,
      emoji: '📓',
      image_url: 'https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?auto=format&fit=crop&w=600&q=80',
      description: 'Bleed-resistant 70 GSM ruled white paper with durable multi-subject spiral spine.',
    },
    {
      id: 12,
      shop_id: 3,
      name: 'Pilot G2 Gel Pens',
      category: 'Stationery & Print',
      unit_label: 'Pack of 3 (Blue/Black)',
      price_paise: 15000,
      mrp_paise: 18000,
      stock_qty: 25,
      is_available: true,
      emoji: '🖊️',
      image_url: 'https://images.unsplash.com/photo-1583485088034-697b5bc54ccd?auto=format&fit=crop&w=600&q=80',
      description: 'Ultra-smooth Japanese gel ink refill with contoured soft rubber comfort grip.',
    },
    {
      id: 13,
      shop_id: 3,
      name: 'Express Colour Printout Pack',
      category: 'Stationery & Print',
      unit_label: '10 A4 sheets',
      price_paise: 9900,
      mrp_paise: 15000,
      stock_qty: 90,
      is_available: true,
      emoji: '🖨️',
      image_url: 'https://images.unsplash.com/photo-1586075010923-2dd4570fb338?auto=format&fit=crop&w=600&q=80',
      description: 'Digital Xerox colour laser prints on 100 GSM glossy stock, picked up in 14 minutes.',
    },
    {
      id: 14,
      shop_id: 4,
      name: 'Fresh Coriander & Mint Combo',
      category: 'Fruits & Veggies',
      unit_label: '200 g bunch',
      price_paise: 2500,
      mrp_paise: 3500,
      stock_qty: 30,
      is_available: true,
      emoji: '🌿',
      image_url: 'https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=600&q=80',
      description: 'Lush fragrant organic green coriander and fresh spearmint bunch.',
    },
    {
      id: 15,
      shop_id: 4,
      name: 'Desi Hybrid Tomatoes',
      category: 'Fruits & Veggies',
      unit_label: '500 g',
      price_paise: 3200,
      mrp_paise: 4200,
      stock_qty: 40,
      is_available: true,
      emoji: '🍅',
      image_url: 'https://images.unsplash.com/photo-1592924357228-91a4daadcfea?auto=format&fit=crop&w=600&q=80',
      description: 'Naturally sun-ripened Indian hybrid red tomatoes with rich pulp and tangy balance.',
    },
    {
      id: 16,
      shop_id: 4,
      name: 'Robusta Bananas',
      category: 'Fruits & Veggies',
      unit_label: '6 pcs',
      price_paise: 4500,
      mrp_paise: 5500,
      stock_qty: 28,
      is_available: true,
      emoji: '🍌',
      image_url: 'https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?auto=format&fit=crop&w=600&q=80',
      description: 'Sweet, spotless, energy-packed yellow bananas sourced from Jalgaon farms.',
    },
    {
      id: 17,
      shop_id: 4,
      name: 'Nashik Red Onions',
      category: 'Fruits & Veggies',
      unit_label: '1 kg',
      price_paise: 4800,
      mrp_paise: 6000,
      stock_qty: 35,
      is_available: true,
      emoji: '🧅',
      image_url: 'https://images.unsplash.com/photo-1618512496248-a07fe83aa8cb?auto=format&fit=crop&w=600&q=80',
      description: 'Premium dry-skinned pungent red onions directly from Nashik wholesale mandis.',
    },
  ]

  const drops: MitraDrop[] = [
    {
      title: 'College Fest 2026 T-Shirt',
      slug: 'college-fest-tshirts',
      item_name: 'Black Cotton Fest Tee (180 GSM)',
      target_price_paise: 49900,
      base_price_paise: 69900,
      voucher_deposit_paise: 5000,
      total_spots: 80,
      spots_left: 22,
      state: 'VALIDATING',
      is_active: true,
      merchant_name: 'Sharma Print Studio',
      image_url: 'https://images.unsplash.com/photo-1521572267360-ee0c2909d518?auto=format&fit=crop&w=600&q=80',
      local_shop_id: 3,
      local_shop_name: 'Sharma Print & Stationery',
      local_locality: 'Lodha Heaven · Casa Rio Gate',
      mitra_merchant_id: 1,
      guarantee: { target_units: 22, paid_units: 58, token_paise: 5000, refunded: false },
    },
  ]

  const demand: DemandRequest[] = [
    {
      id: 1,
      query_text: 'Need 30 customized Lodha Heaven cricket jersey tees for Sunday society league',
      locality: 'Lodha Heaven · Phase 1',
      customer_name: 'Rohan (Tower C)',
      synced_to_mitra: true,
      mitra_merchant_id: 1,
      sync_note: 'Demo mode: queued in Paytm Mitra X-RAY',
      created_at: new Date().toISOString(),
    },
  ]

  return { nextShopId: 5, nextProductId: 18, nextOrderId: 1, nextDemandId: 2, shops, products, orders: [], demand, drops }
}

function loadState(): DemoState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) return JSON.parse(raw) as DemoState
  } catch {
    /* ignore */
  }
  const s = initialState()
  saveState(s)
  return s
}

function saveState(s: DemoState) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(s))
  } catch {
    /* ignore */
  }
}

function enrichShop(s: Shop, st: DemoState): Shop {
  const prods = st.products.filter((p) => p.shop_id === s.id)
  const ords = st.orders.filter((o) => o.shop_id === s.id)
  const rev = ords.filter((o) => o.payment_status === 'PAID').reduce((acc, o) => acc + o.total_paise, 0)
  return { ...s, product_count: prods.length, order_count: ords.length, revenue_paise: rev }
}

function enrichProduct(p: Product, st: DemoState): Product {
  const s = st.shops.find((x) => x.id === p.shop_id)
  return {
    ...p,
    shop_name: s?.name,
    shop_locality: s?.locality,
    shop_eta_mins: s?.eta_mins,
    shop_is_open: s?.is_open,
  }
}

function parseBulkLines(raw: string, defaultCategory: string) {
  const out: { name: string; unit_label: string; price_paise: number; stock_qty: number; emoji: string }[] = []
  for (const lineRaw of raw.split(/\r?\n/)) {
    const line = lineRaw.trim().replace(/^[•\-*\s]+/, '')
    if (!line) continue
    let work = line
    let stockQty = 20
    const sm = work.match(/\bstock\s*[:=]?\s*(\d+)\b/i)
    if (sm) {
      stockQty = Math.max(0, Math.min(10000, parseInt(sm[1], 10)))
      work = (work.slice(0, sm.index) + work.slice((sm.index || 0) + sm[0].length)).trim()
    }
    const pm = work.match(/(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d{1,2})?)\s*$/i)
    if (!pm) continue
    const [r, p = ''] = pm[1].split('.', 2)
    const pricePaise = parseInt(r, 10) * 100 + parseInt((p + '00').slice(0, 2), 10)
    if (pricePaise <= 0) continue
    let rest = work.slice(0, pm.index).replace(/[\s,;\-:|]+$/, '').trim()
    let unit = '1 unit'
    const um = rest.match(/\b(\d+(?:\.\d+)?\s*(?:ml|l|ltr|kg|g|gm|pcs?|pack|sheets?))\b/i)
    if (um) {
      unit = um[1].trim()
      rest = (rest.slice(0, um.index) + rest.slice((um.index || 0) + um[0].length)).replace(/[\s,;\-()]+$/, '').trim()
    }
    if (!rest) continue
    const emoji = /milk|dairy/i.test(rest + defaultCategory) ? '🥛' : /paneer/i.test(rest) ? '🧀' : /bread/i.test(rest) ? '🍞' : '🛍️'
    out.push({ name: rest, unit_label: unit, price_paise: pricePaise, stock_qty: stockQty, emoji })
  }
  return out
}

export async function handleDemoRequest<T>(
  path: string,
  opts: { method?: string; body?: any; adminKey?: string | null },
): Promise<T> {
  const url = new URL(path, 'https://demo.local')
  const pathname = url.pathname
  const method = (opts.method || (opts.body !== undefined ? 'POST' : 'GET')).toUpperCase()
  const st = loadState()

  // Admin auth
  if (pathname === '/api/admin/login' && method === 'POST') {
    if (opts.body?.email?.trim().toLowerCase() !== ADMIN_EMAIL || opts.body?.password !== ADMIN_PASS) {
      throw new Error('Invalid super admin credentials.')
    }
    return { token: ADMIN_TOKEN, admin: { name: 'Super Admin', email: ADMIN_EMAIL, role: 'SUPER_ADMIN' } } as T
  }

  if (pathname.startsWith('/api/admin/')) {
    if (opts.adminKey !== ADMIN_TOKEN) throw new Error('Super Admin access required.')
  }

  if (pathname === '/api/admin/overview' && method === 'GET') {
    const paid = st.orders.filter((o) => o.payment_status === 'PAID')
    const ov: AdminOverview = {
      shops: {
        total: st.shops.length,
        approved: st.shops.filter((s) => s.approval_status === 'APPROVED').length,
        pending: st.shops.filter((s) => s.approval_status === 'PENDING').length,
        suspended: st.shops.filter((s) => s.approval_status === 'SUSPENDED').length,
        open_now: st.shops.filter((s) => s.is_open && s.approval_status === 'APPROVED').length,
        mitra_linked: st.shops.filter((s) => s.mitra_merchant_id != null).length,
      },
      products: {
        total: st.products.length,
        available: st.products.filter((p) => p.is_available && p.stock_qty > 0).length,
        out_of_stock: st.products.filter((p) => p.stock_qty <= 0).length,
      },
      orders: {
        total: st.orders.length,
        paid: paid.length,
        delivered: st.orders.filter((o) => o.order_status === 'DELIVERED').length,
        gmv_paise: paid.reduce((acc, o) => acc + o.total_paise, 0),
      },
      demand: {
        total: st.demand.length,
        synced_to_mitra: st.demand.filter((d) => d.synced_to_mitra).length,
      },
      mitra: { mitra_online: true, mitra_base_url: 'demo://local', env: 'MOCK', app: 'Paytm Mitra (Browser Demo)' },
    }
    return ov as T
  }

  if (pathname === '/api/admin/shops' && method === 'GET') {
    return [...st.shops].reverse().map((s) => enrichShop(s, st)) as T
  }

  if (pathname.startsWith('/api/admin/shops/') && method === 'PATCH') {
    const sid = Number(pathname.split('/').pop())
    const shop = st.shops.find((s) => s.id === sid)
    if (!shop) throw new Error('Shop not found.')
    Object.assign(shop, opts.body)
    saveState(st)
    return enrichShop(shop, st) as T
  }

  if (pathname.startsWith('/api/admin/shops/') && method === 'DELETE') {
    const sid = Number(pathname.split('/').pop())
    st.shops = st.shops.filter((s) => s.id !== sid)
    st.products = st.products.filter((p) => p.shop_id !== sid)
    st.orders = st.orders.filter((o) => o.shop_id !== sid)
    saveState(st)
    return { deleted: true, id: sid } as T
  }

  if (pathname === '/api/admin/orders' && method === 'GET') {
    return [...st.orders].reverse() as T
  }

  if (pathname === '/api/admin/products' && method === 'GET') {
    return [...st.products].reverse().map((p) => enrichProduct(p, st)) as T
  }

  if (pathname === '/api/admin/demand-requests' && method === 'GET') {
    return [...st.demand].reverse() as T
  }

  if (pathname === '/api/admin/demand-requests/sync-queued' && method === 'POST') {
    let synced = 0
    st.demand.forEach((d) => {
      if (!d.synced_to_mitra) {
        d.synced_to_mitra = true
        d.sync_note = 'Synced in browser demo'
        synced += 1
      }
    })
    saveState(st)
    return { checked: synced, synced } as T
  }

  // Public & Shopkeeper APIs
  if (pathname === '/api/shops' && method === 'GET') {
    const includeUnapproved = url.searchParams.get('include_unapproved') === 'true'
    return st.shops
      .filter((s) => includeUnapproved || s.approval_status === 'APPROVED')
      .sort((a, b) => Number(b.is_featured) - Number(a.is_featured) || a.eta_mins - b.eta_mins)
      .map((s) => enrichShop(s, st)) as T
  }

  if (pathname === '/api/shops' && method === 'POST') {
    const b = opts.body
    const shop: Shop = {
      id: st.nextShopId++,
      name: b.name,
      slug: `${b.name.toLowerCase().replace(/\W+/g, '-')}-${st.nextShopId}`,
      owner_name: b.owner_name,
      phone: b.phone,
      locality: b.locality,
      address: b.address,
      category: b.category,
      eta_mins: Number(b.eta_mins) || 12,
      paytm_upi_id: b.paytm_upi_id,
      mitra_merchant_id: b.mitra_merchant_id ?? null,
      is_open: true,
      approval_status: 'APPROVED',
      is_featured: false,
      rating_tenths: 48,
      badge_text: `${b.eta_mins || 12}-min Local Delivery`,
      product_count: 0,
      order_count: 0,
      revenue_paise: 0,
    }
    st.shops.push(shop)
    saveState(st)
    return shop as T
  }

  if (pathname.startsWith('/api/shops/') && method === 'PATCH') {
    const sid = Number(pathname.split('/')[3])
    const shop = st.shops.find((s) => s.id === sid)
    if (!shop) throw new Error('Shop not found.')
    Object.assign(shop, opts.body)
    saveState(st)
    return enrichShop(shop, st) as T
  }

  if (pathname === '/api/products' && method === 'GET') {
    const shopIdParam = url.searchParams.get('shop_id')
    const includeUnavail = url.searchParams.get('include_unavailable') === 'true'
    const approvedIds = new Set(st.shops.filter((s) => s.approval_status === 'APPROVED').map((s) => s.id))
    return st.products
      .filter((p) => approvedIds.has(p.shop_id))
      .filter((p) => (shopIdParam ? p.shop_id === Number(shopIdParam) : true))
      .filter((p) => includeUnavail || p.is_available)
      .map((p) => enrichProduct(p, st)) as T
  }

  if (/^\/api\/shops\/\d+\/products$/.test(pathname) && method === 'POST') {
    const sid = Number(pathname.split('/')[3])
    const b = opts.body
    const prod: Product = {
      id: st.nextProductId++,
      shop_id: sid,
      name: b.name,
      category: b.category,
      unit_label: b.unit_label || '1 unit',
      price_paise: Number(b.price_paise) || 0,
      mrp_paise: Math.max(Number(b.price_paise) || 0, Number(b.mrp_paise) || Number(b.price_paise) || 0),
      stock_qty: Number(b.stock_qty) || 0,
      is_available: b.is_available !== undefined ? Boolean(b.is_available) : true,
      emoji: b.emoji || '🛍️',
      image_url: b.image_url || null,
      description: b.description || null,
    }
    st.products.unshift(prod)
    saveState(st)
    return enrichProduct(prod, st) as T
  }

  if (/^\/api\/shops\/\d+\/products\/bulk$/.test(pathname) && method === 'POST') {
    const sid = Number(pathname.split('/')[3])
    const parsed = parseBulkLines(opts.body.text, opts.body.default_category || 'Groceries')
    if (!parsed.length) throw new Error("Could not parse lines. Use 'Amul Milk 500ml - 28'.")
    const created = parsed.map((item) => {
      const prod: Product = {
        id: st.nextProductId++,
        shop_id: sid,
        name: item.name,
        category: opts.body.default_category || 'Groceries',
        unit_label: item.unit_label,
        price_paise: item.price_paise,
        mrp_paise: item.price_paise,
        stock_qty: item.stock_qty,
        is_available: true,
        emoji: item.emoji,
      }
      st.products.unshift(prod)
      return enrichProduct(prod, st)
    })
    saveState(st)
    return created as T
  }

  if ((/^\/api\/products\/\d+$/.test(pathname) || /^\/api\/admin\/products\/\d+$/.test(pathname)) && (method === 'PATCH' || method === 'PUT')) {
    const pid = Number(pathname.split('/').pop())
    const prod = st.products.find((p) => p.id === pid)
    if (!prod) throw new Error('Product not found.')
    Object.assign(prod, opts.body)
    saveState(st)
    return enrichProduct(prod, st) as T
  }

  if ((/^\/api\/products\/\d+$/.test(pathname) || /^\/api\/admin\/products\/\d+$/.test(pathname)) && method === 'DELETE') {
    const pid = Number(pathname.split('/').pop())
    const idx = st.products.findIndex((p) => p.id === pid)
    if (idx === -1) throw new Error('Product not found.')
    const deleted = st.products.splice(idx, 1)[0]
    saveState(st)
    return { success: true, deleted_id: pid, product: enrichProduct(deleted, st) } as T
  }

  if (pathname === '/api/orders' && method === 'GET') {
    const sid = url.searchParams.get('shop_id')
    return [...st.orders]
      .filter((o) => (sid ? o.shop_id === Number(sid) : true))
      .reverse() as T
  }

  if (pathname === '/api/orders' && method === 'POST') {
    const b = opts.body
    const shop = st.shops.find((s) => s.id === b.shop_id)
    if (!shop || !shop.is_open) throw new Error('Shop unavailable.')
    let subtotal = 0
    const lines = b.items.map((it: { product_id: number; qty: number }) => {
      const prod = st.products.find((p) => p.id === it.product_id && p.shop_id === shop.id)
      if (!prod || prod.stock_qty < it.qty) throw new Error(`Insufficient stock for ${prod?.name || 'item'}.`)
      prod.stock_qty -= it.qty
      const lineTotal = prod.price_paise * it.qty
      subtotal += lineTotal
      return {
        product_id: prod.id,
        name: prod.name,
        unit_label: prod.unit_label,
        qty: it.qty,
        unit_price_paise: prod.price_paise,
        line_total_paise: lineTotal,
        emoji: prod.emoji,
      }
    })
    const fee = subtotal >= 9900 ? 0 : 1500
    const total = subtotal + fee
    const code = `ML-${Math.random().toString(36).slice(2, 8).toUpperCase()}`
    const rupeesVal = Math.floor(total / 100)
    const paiseVal = total % 100
    const order: Order = {
      id: st.nextOrderId++,
      order_code: code,
      shop_id: shop.id,
      shop_name: shop.name,
      shop_eta_mins: shop.eta_mins,
      customer_name: b.customer_name,
      customer_phone: b.customer_phone,
      locality: b.locality,
      delivery_address: b.delivery_address,
      items_json: lines,
      subtotal_paise: subtotal,
      delivery_fee_paise: fee,
      total_paise: total,
      payment_status: 'PENDING',
      order_status: 'PLACED',
      upi_uri: `upi://pay?pa=demo.not.real@mock&pn=Demo&am=${rupeesVal}.${String(paiseVal).padStart(2, '0')}&cu=INR&tn=${code}`,
      payment_mode: 'MOCK',
      created_at: new Date().toISOString(),
    }
    st.orders.push(order)
    saveState(st)
    return order as T
  }

  if (/^\/api\/orders\/[^/]+\/pay$/.test(pathname) && method === 'POST') {
    const code = pathname.split('/')[3]
    const order = st.orders.find((o) => o.order_code === code)
    if (!order) throw new Error('Order not found.')
    order.payment_status = 'PAID'
    order.order_status = 'CONFIRMED'
    order.upi_uri = null
    order.paid_at = new Date().toISOString()
    saveState(st)
    return order as T
  }

  if (/^\/api\/orders\/[^/]+\/status$/.test(pathname) && method === 'PATCH') {
    const code = pathname.split('/')[3]
    const order = st.orders.find((o) => o.order_code === code)
    if (!order) throw new Error('Order not found.')
    order.order_status = opts.body.order_status
    saveState(st)
    return order as T
  }

  if (pathname === '/api/mitra/status' && method === 'GET') {
    return { mitra_online: true, mitra_base_url: 'demo://browser', env: 'MOCK', app: 'Paytm Mitra (Browser Demo)' } as T
  }

  if (pathname === '/api/mitra/drops' && method === 'GET') {
    return { mitra_online: true, drops: st.drops } as T
  }

  if (/^\/api\/mitra\/drops\/[^/]+\/reserve$/.test(pathname) && method === 'POST') {
    const slug = pathname.split('/')[4]
    const drop = st.drops.find((d) => d.slug === slug)
    if (!drop) throw new Error('Drop not found.')
    const units = Number(opts.body.units) || 1
    if (drop.spots_left < units) throw new Error('Not enough spots left.')
    drop.spots_left -= units
    const voucherCode = `VOUCH-${Math.random().toString(36).slice(2, 8).toUpperCase()}`
    const deposit = drop.voucher_deposit_paise * units
    try {
      sessionStorage.setItem(`demo_drop_${voucherCode}`, JSON.stringify({ deposit, units }))
    } catch {
      /* ignore */
    }
    saveState(st)
    return {
      voucher_code: voucherCode,
      deposit_paid_paise: deposit,
      units_reserved: units,
      is_paid: false,
    } as T
  }

  if (/^\/api\/mitra\/drops\/[^/]+\/reservations\/[^/]+\/pay$/.test(pathname) && method === 'POST') {
    const slug = pathname.split('/')[4]
    const voucherCode = pathname.split('/')[6]
    const drop = st.drops.find((d) => d.slug === slug)
    let deposit = drop?.voucher_deposit_paise || 5000
    let units = 1
    try {
      const saved = sessionStorage.getItem(`demo_drop_${voucherCode}`)
      if (saved) {
        const parsed = JSON.parse(saved)
        deposit = parsed.deposit
        units = parsed.units
      }
    } catch {
      /* ignore */
    }
    if (drop?.guarantee) drop.guarantee.paid_units += units
    saveState(st)
    return { voucher_code: voucherCode, deposit_paid_paise: deposit, units_reserved: units, is_paid: true } as T
  }

  if (pathname === '/api/demand-requests' && method === 'GET') {
    return [...st.demand].reverse() as T
  }

  if (pathname === '/api/demand-requests' && method === 'POST') {
    const req: DemandRequest = {
      id: st.nextDemandId++,
      query_text: opts.body.query_text,
      locality: opts.body.locality || 'Lodha Heaven · Phase 1',
      customer_name: opts.body.customer_name || 'Lodha Heaven Resident',
      synced_to_mitra: true,
      mitra_merchant_id: 1,
      sync_note: 'Recorded in browser demo (Mitra X-RAY sync)',
      created_at: new Date().toISOString(),
    }
    st.demand.push(req)
    saveState(st)
    return req as T
  }

  throw new Error(`Unsupported demo route: ${method} ${pathname}`)
}
