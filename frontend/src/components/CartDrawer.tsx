import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import QRCode from 'qrcode'
import { api, rupees } from '../lib/api'
import type { Order, Product, Shop } from '../lib/types'
import { SPRING_CRISP, SPRING_MOMENTUM, SwipeableDrawer } from './FluidUI'

export interface CartEntry {
  product: Product
  qty: number
}

interface Props {
  open: boolean
  onClose: () => void
  shop: Shop | null
  cart: CartEntry[]
  locality: string
  onUpdateQty: (productId: number, delta: number) => void
  onClearCart: () => void
  activeOrder: Order | null
  onOrderCreated: (order: Order) => void
  onOrderPaid: (order: Order) => void
}

const STEPS = ['CONFIRMED', 'PACKING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const
const STEP_LABEL: Record<string, string> = {
  CONFIRMED: 'Order confirmed',
  PACKING: 'Shop is packing',
  OUT_FOR_DELIVERY: 'Rider on the way',
  DELIVERED: 'Delivered',
}

export default function CartDrawer({
  open,
  onClose,
  shop,
  cart,
  locality,
  onUpdateQty,
  onClearCart,
  activeOrder,
  onOrderCreated,
  onOrderPaid,
}: Props) {
  const [name, setName] = useState('Aarav Mehta')
  const [phone, setPhone] = useState('9876543210')
  const [flat, setFlat] = useState('Tower B-704, Lodha Heaven')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [qr, setQr] = useState<string | null>(null)
  const idemKey = useRef(`ml_idem_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`)
  const payEventId = useRef(`EVT-ML-${Date.now()}`)

  useEffect(() => {
    if (!activeOrder?.upi_uri) {
      setQr(null)
      return
    }
    QRCode.toDataURL(activeOrder.upi_uri, { margin: 1, width: 200, color: { dark: '#0f172a', light: '#ffffff' } })
      .then(setQr)
      .catch(() => setQr(null))
  }, [activeOrder?.upi_uri])

  const subtotal = cart.reduce((sum, e) => sum + e.product.price_paise * e.qty, 0)
  const mrpTotal = cart.reduce((sum, e) => sum + e.product.mrp_paise * e.qty, 0)
  const totalSavings = Math.max(0, mrpTotal - subtotal)
  const deliveryFee = subtotal >= 9900 || subtotal === 0 ? 0 : 1500
  const freeGap = Math.max(0, 9900 - subtotal)
  const total = subtotal + deliveryFee

  const placeOrder = async () => {
    if (!shop || cart.length === 0) return
    if (!name.trim() || !phone.trim() || !flat.trim()) {
      setError('Enter your name, mobile number, and flat/tower address.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const order = await api<Order>('/api/orders', {
        body: {
          shop_id: shop.id,
          customer_name: name.trim(),
          customer_phone: phone.trim(),
          locality,
          delivery_address: flat.trim(),
          items: cart.map((e) => ({ product_id: e.product.id, qty: e.qty })),
          idempotency_key: idemKey.current,
        },
      })
      idemKey.current = `ml_idem_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
      payEventId.current = `EVT-ML-${order.order_code}-${Math.random().toString(36).slice(2, 6)}`
      onClearCart()
      onOrderCreated(order)
    } catch (e: any) {
      setError(e.message || 'Could not place order.')
    } finally {
      setBusy(false)
    }
  }

  const simulatePay = async () => {
    if (!activeOrder) return
    setBusy(true)
    setError(null)
    try {
      const paid = await api<Order>(`/api/orders/${activeOrder.order_code}/pay`, {
        body: { event_id: payEventId.current },
      })
      onOrderPaid(paid)
    } catch (e: any) {
      setError(e.message || 'Payment failed.')
    } finally {
      setBusy(false)
    }
  }

  const stage = activeOrder ? (activeOrder.payment_status === 'PAID' ? 'tracker' : 'upi') : 'cart'

  return (
    <SwipeableDrawer
      open={open}
      onClose={onClose}
      title={
        stage === 'tracker'
          ? `Order ${activeOrder?.order_code}`
          : stage === 'upi'
            ? 'Paytm UPI Payment (Demo)'
            : 'Checkout'
      }
      subtitle={
        stage === 'cart' && shop
          ? `⚡ Delivery in ${shop.eta_mins} minutes · ${shop.name}`
          : activeOrder
            ? `${activeOrder.shop_name} · ${activeOrder.delivery_address}`
            : undefined
      }
    >
      <AnimatePresence mode="wait" initial={false}>
        {stage === 'upi' && activeOrder && (
          <motion.div
            key="upi-stage"
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            transition={SPRING_CRISP}
            className="space-y-4"
          >
            <div className="rounded-2xl border-2 border-[#00B9F5] overflow-hidden bg-white shadow-md">
              <div className="bg-[#002E6E] text-white px-4 py-3 flex items-center justify-between">
                <div>
                  <div className="type-micro text-[10px] uppercase text-sky-200 font-bold">Pay with</div>
                  <div className="font-black text-base">
                    Paytm <span className="text-[#00B9F5]">UPI</span>
                  </div>
                </div>
                <span className="text-[10px] font-black bg-[#F8CB46] text-[#1C1C1C] px-2 py-0.5 rounded">
                  DEMO · ENV={activeOrder.payment_mode}
                </span>
              </div>
              <div className="p-5 text-center space-y-3">
                <div className="text-xs text-slate-500">Paying {activeOrder.shop_name}</div>
                <div className="type-display text-3xl font-black text-[#1C1C1C] tabular-nums">
                  {rupees(activeOrder.total_paise)}
                </div>
                <div className="relative mx-auto w-[176px] h-[176px] rounded-2xl border border-slate-200 p-1.5 flex items-center justify-center">
                  {qr ? <img src={qr} alt="Mock Paytm UPI QR" className="w-full h-full rounded-xl" /> : <span className="text-xs text-slate-400">QR</span>}
                  <span className="absolute bottom-2 bg-slate-900/90 text-white text-[9px] font-black px-2 py-0.5 rounded-full">
                    DEMO · NOT REAL PAYEE
                  </span>
                </div>
                <button
                  onClick={simulatePay}
                  disabled={busy}
                  className="tactile w-full py-3.5 rounded-xl bg-gradient-to-r from-[#002970] to-[#00BAF2] hover:opacity-95 text-white font-black text-sm shadow-md disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  <span>🔊</span>
                  <span>{busy ? 'Verifying with Soundbox…' : `Paytm Soundbox UPI Pay · ${rupees(activeOrder.total_paise)}`}</span>
                </button>
                <p className="text-[10px] text-slate-400">
                  No real money moves. The shopkeeper gets a Soundbox chime the instant you pay.
                </p>
              </div>
            </div>
            {error && <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-3 rounded-xl">{error}</div>}
          </motion.div>
        )}

        {stage === 'tracker' && activeOrder && (
          <motion.div
            key="tracker-stage"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={SPRING_MOMENTUM}
            className="space-y-4"
          >
            <div className="bg-gradient-to-r from-[#002970] to-[#00BAF2] text-white rounded-2xl p-4 flex items-center gap-3 shadow-md">
              <div className="w-10 h-10 rounded-xl bg-white/20 flex items-center justify-center text-xl shrink-0">🔊</div>
              <div>
                <div className="font-black text-sm">
                  {activeOrder.order_status === 'DELIVERED'
                    ? 'Delivered to your door!'
                    : `Arriving in ${activeOrder.shop_eta_mins} minutes`}
                </div>
                <div className="text-xs text-sky-100 flex items-center gap-1.5 mt-0.5">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  <span>Paid {rupees(activeOrder.total_paise)} via Paytm UPI Soundbox</span>
                </div>
              </div>
            </div>

            <div className="surface-card rounded-2xl p-4 space-y-3">
              <div className="type-micro text-[10px] font-bold uppercase text-[#002970]">Live Order Status</div>
              <ol className="space-y-2.5">
                {STEPS.map((step, idx) => {
                  const curIdx = Math.max(0, STEPS.indexOf(activeOrder.order_status as any))
                  const done = idx <= curIdx
                  return (
                    <li key={step} className="flex items-center gap-3 text-xs">
                      <span
                        className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-black ${
                          done ? 'bg-[#00BAF2] text-[#002970]' : 'bg-slate-200 text-slate-500'
                        }`}
                      >
                        {done ? '✓' : idx + 1}
                      </span>
                      <span className={done ? 'font-black text-[#002970]' : 'text-slate-400'}>{STEP_LABEL[step]}</span>
                    </li>
                  )
                })}
              </ol>
            </div>

            <div className="surface-card rounded-2xl p-4 space-y-2 text-xs">
              <div className="font-bold text-slate-900">Items ({activeOrder.items_json.reduce((s, i) => s + i.qty, 0)})</div>
              {activeOrder.items_json.map((it, idx) => (
                <div key={idx} className="flex justify-between items-center text-slate-600 tabular-nums">
                  <div className="flex items-center gap-2">
                    {it.image_url ? (
                      <img src={it.image_url} alt={it.name} className="w-7 h-7 rounded-md object-cover border border-slate-200" />
                    ) : (
                      <span className="text-sm">{it.emoji || '🛍️'}</span>
                    )}
                    <span>
                      {it.qty} × {it.name} ({it.unit_label})
                    </span>
                  </div>
                  <span className="font-semibold text-slate-900">{rupees(it.line_total_paise)}</span>
                </div>
              ))}
            </div>
          </motion.div>
        )}

        {stage === 'cart' && (
          <motion.div key="cart-stage" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="space-y-4">
            {cart.length === 0 ? (
              <div className="text-center py-12 text-xs text-slate-400 space-y-2">
                <div className="text-4xl">🛍️</div>
                <p className="font-semibold text-slate-600">Your basket is empty</p>
                <p>Add groceries, snacks, or stationery from Lodha Heaven shops.</p>
              </div>
            ) : (
              <>
                <div className="bg-[#E8F8FD] border border-[#00BAF2]/40 rounded-xl px-3.5 py-2.5 text-xs font-bold text-[#002970] flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <span className="text-sm">⚡</span>
                    {freeGap === 0
                      ? 'Free Paytm Express Delivery Unlocked!'
                      : `Add ${rupees(freeGap)} more for FREE delivery`}
                  </span>
                  {totalSavings > 0 && (
                    <span className="text-[#00B562] bg-white px-2 py-0.5 rounded-full text-[10px] font-black border border-emerald-200">
                      Saved {rupees(totalSavings)}
                    </span>
                  )}
                </div>

                <div className="surface-card rounded-2xl divide-y divide-slate-100">
                  {cart.map(({ product, qty }) => (
                    <div key={product.id} className="p-3.5 flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="w-12 h-12 rounded-xl bg-[#F4F7FC] border border-slate-200/80 overflow-hidden shrink-0 flex items-center justify-center">
                          {product.image_url ? (
                            <img src={product.image_url} alt={product.name} className="w-full h-full object-cover" />
                          ) : (
                            <span className="text-2xl">{product.emoji}</span>
                          )}
                        </div>
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-[#0F172A] truncate">{product.name}</div>
                          <div className="text-[11px] text-slate-500 tabular-nums">
                            {product.unit_label} · <span className="font-bold text-[#002970]">{rupees(product.price_paise)}</span>
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center bg-[#002970] rounded-lg overflow-hidden text-white font-black text-xs shrink-0 shadow-xs">
                        <button
                          onClick={() => onUpdateQty(product.id, -1)}
                          className="tactile px-2.5 py-1.5 hover:bg-[#001D52]"
                          aria-label={`Decrease ${product.name}`}
                        >
                          −
                        </button>
                        <span className="px-2 tabular-nums">{qty}</span>
                        <button
                          onClick={() => onUpdateQty(product.id, 1)}
                          className="tactile px-2.5 py-1.5 hover:bg-[#001D52]"
                          aria-label={`Increase ${product.name}`}
                        >
                          +
                        </button>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="surface-card rounded-2xl p-4 space-y-2.5">
                  <div className="type-micro text-[10px] font-bold uppercase text-[#002970]">Delivering to {locality}</div>
                  <input
                    value={flat}
                    onChange={(e) => setFlat(e.target.value)}
                    placeholder="Tower / Flat e.g. Tower B-704"
                    className="w-full px-3 py-2 border border-slate-300/90 rounded-xl text-xs focus:ring-2 focus:ring-[#00BAF2] outline-none"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Your name"
                      className="px-3 py-2 border border-slate-300/90 rounded-xl text-xs focus:ring-2 focus:ring-[#00BAF2] outline-none"
                    />
                    <input
                      value={phone}
                      onChange={(e) => setPhone(e.target.value.replace(/[^\d]/g, '').slice(0, 10))}
                      placeholder="Mobile"
                      className="px-3 py-2 border border-slate-300/90 rounded-xl text-xs focus:ring-2 focus:ring-[#00BAF2] outline-none tabular-nums"
                    />
                  </div>
                </div>

                <div className="surface-card rounded-2xl p-4 text-xs space-y-1.5 tabular-nums">
                  <div className="font-black text-[#0F172A] mb-1">Bill details</div>
                  <div className="flex justify-between text-slate-600">
                    <span>Items total</span>
                    <span>{rupees(subtotal)}</span>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <span>Delivery charge</span>
                    <span className={deliveryFee === 0 ? 'text-[#00B562] font-bold' : ''}>
                      {deliveryFee === 0 ? 'FREE' : rupees(deliveryFee)}
                    </span>
                  </div>
                  <div className="flex justify-between font-black text-[#002970] text-sm pt-2 border-t border-slate-100">
                    <span>Grand total</span>
                    <span>{rupees(total)}</span>
                  </div>
                </div>

                {error && <div className="bg-red-50 border border-red-200 text-red-700 text-xs font-semibold p-3 rounded-xl">{error}</div>}

                <button
                  onClick={placeOrder}
                  disabled={busy}
                  className="tactile w-full py-3.5 rounded-xl bg-gradient-to-r from-[#002970] via-[#0045A5] to-[#00BAF2] hover:opacity-95 text-white font-black text-sm shadow-md flex items-center justify-between px-4 disabled:opacity-50"
                >
                  <span className="tabular-nums">{rupees(total)} TOTAL</span>
                  <span className="flex items-center gap-1.5">
                    {busy ? 'Securing…' : 'Proceed to Paytm UPI ▸'}
                  </span>
                </button>
              </>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </SwipeableDrawer>
  )
}
