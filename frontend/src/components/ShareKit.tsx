import { useEffect, useRef, useState } from 'react'
import QRCode from 'qrcode'
import { api, rupees } from '../lib/api'

interface Kit {
  storefront_url: string
  messages: { lang: string; text: string; whatsapp_url: string }[]
  title: string
  item_name: string
  merchant_name: string
  price_paise: number
  token_paise: number
  spots_left: number
  ends_at: string | null
}

/** Public base URL customers' phones can open. Set VITE_PUBLIC_BASE_URL to your LAN address for the demo. */
export const PUBLIC_BASE_URL: string = (import.meta.env.VITE_PUBLIC_BASE_URL || window.location.origin).replace(/\/$/, '')
const isLocalOnly = /\/\/(localhost|127\.0\.0\.1|\[::1\])(:|$)/.test(PUBLIC_BASE_URL)

export default function ShareKit({ campaignId, merchantId, refreshKey }: { campaignId: number; merchantId: number; refreshKey: string }) {
  const [kit, setKit] = useState<Kit | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lang, setLang] = useState('en')
  const [qr, setQr] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [posterUrl, setPosterUrl] = useState<string | null>(null)
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    let cancelled = false
    api<Kit>(`/api/campaigns/${campaignId}/share-kit?origin=${encodeURIComponent(PUBLIC_BASE_URL)}`, { merchantId })
      .then((k) => {
        if (cancelled) return
        setKit(k)
        setError(null)
        return QRCode.toDataURL(k.storefront_url, { width: 480, margin: 1, color: { dark: '#002e6e', light: '#ffffff' } })
      })
      .then((url) => url && !cancelled && setQr(url))
      .catch((e) => !cancelled && setError(e.message))
    return () => {
      cancelled = true
    }
  }, [campaignId, merchantId, refreshKey])

  // Draw the poster whenever the kit/QR changes.
  useEffect(() => {
    if (!kit || !qr || !canvas.current) return
    const img = new Image()
    img.onload = () => {
      drawPoster(canvas.current!, kit, img)
      setPosterUrl(canvas.current!.toDataURL('image/png'))
    }
    img.src = qr
  }, [kit, qr])

  if (error) return <div className="bg-amber-50 border border-amber-200 text-amber-900 text-xs p-3 rounded-xl">Share kit: {error}</div>
  if (!kit) return null
  const msg = kit.messages.find((m) => m.lang === lang) || kit.messages[0]

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(msg.text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      /* clipboard blocked */
    }
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="font-black text-base text-slate-950">Share on WhatsApp</h3>
        <div className="flex bg-slate-100 rounded-lg p-0.5 text-xs font-bold">
          {kit.messages.map((m) => (
            <button key={m.lang} onClick={() => setLang(m.lang)} aria-pressed={lang === m.lang}
              className={`px-2.5 py-1 rounded-md ${lang === m.lang ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}>
              {m.lang === 'hi' ? 'हिंदी' : 'English'}
            </button>
          ))}
        </div>
      </div>

      {isLocalOnly && (
        <div className="text-[11px] bg-amber-50 border border-amber-200 text-amber-900 rounded-lg p-2.5">
          This link uses <strong>localhost</strong>, which other phones can't open. For the demo, set <code>VITE_PUBLIC_BASE_URL</code> to this
          laptop's Wi-Fi address (see DEMO.md).
        </div>
      )}

      <div className="grid md:grid-cols-[1fr_auto] gap-4 items-start">
        <div className="space-y-3">
          <pre className="whitespace-pre-wrap text-xs bg-[#e7ffdb] border border-emerald-200 rounded-xl p-3 font-sans text-slate-900 leading-relaxed">{msg.text}</pre>
          <div className="flex flex-wrap gap-2">
            <a href={msg.whatsapp_url} target="_blank" rel="noreferrer" className="px-3 py-2 rounded-lg text-xs font-bold bg-[#25D366] text-white hover:bg-[#1ebe5a]">
              Share on WhatsApp
            </a>
            <button onClick={copy} className="px-3 py-2 rounded-lg text-xs font-bold border border-slate-300 bg-white hover:bg-slate-50">
              {copied ? '✓ Copied' : 'Copy message'}
            </button>
            {posterUrl && (
              <a href={posterUrl} download={`${kit.title.replace(/[^\w]+/g, '-').toLowerCase()}-poster.png`}
                className="px-3 py-2 rounded-lg text-xs font-bold border border-slate-300 bg-white hover:bg-slate-50">
                Download poster
              </a>
            )}
          </div>
        </div>
        <div className="flex md:flex-col gap-3 items-center">
          {qr && <img src={qr} alt={`QR code for ${kit.storefront_url}`} className="w-32 h-32 rounded-lg border border-slate-200" />}
          {posterUrl && <img src={posterUrl} alt="Campaign poster preview" className="w-24 rounded-md border border-slate-200 shadow-sm" />}
        </div>
      </div>
      <canvas ref={canvas} width={1080} height={1350} className="hidden" />
    </div>
  )
}

function wrap(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/)
  const lines: string[] = []
  let line = ''
  for (const w of words) {
    const test = line ? `${line} ${w}` : w
    if (ctx.measureText(test).width > maxWidth && line) {
      lines.push(line)
      line = w
    } else line = test
  }
  if (line) lines.push(line)
  return lines
}

function drawPoster(c: HTMLCanvasElement, kit: Kit, qr: HTMLImageElement) {
  const ctx = c.getContext('2d')!
  const W = c.width
  const font = (weight: number, size: number) => `${weight} ${size}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, W, c.height)

  // Header band
  ctx.fillStyle = '#002e6e'
  ctx.fillRect(0, 0, W, 190)
  ctx.fillStyle = '#ffffff'
  ctx.font = font(800, 54)
  ctx.textBaseline = 'middle'
  ctx.fillText(kit.merchant_name, 70, 95)
  ctx.fillStyle = '#00b9f5'
  ctx.font = font(800, 34)
  ctx.textAlign = 'right'
  ctx.fillText('PRE-ORDER', W - 70, 95)
  ctx.textAlign = 'left'

  // Title + item
  ctx.fillStyle = '#0f172a'
  ctx.font = font(900, 76)
  let y = 290
  for (const line of wrap(ctx, kit.title, W - 140).slice(0, 2)) {
    ctx.fillText(line, 70, y)
    y += 88
  }
  ctx.fillStyle = '#475569'
  ctx.font = font(500, 38)
  ctx.fillText(wrap(ctx, kit.item_name, W - 140)[0], 70, y + 4)

  // Price
  y += 110
  ctx.fillStyle = '#0f172a'
  ctx.font = font(900, 120)
  ctx.fillText(rupees(kit.price_paise), 70, y)
  ctx.fillStyle = '#0f766e'
  ctx.font = font(700, 40)
  ctx.fillText(`Reserve with a ${rupees(kit.token_paise)} advance token`, 70, y + 92)

  // QR
  const size = 420
  const qx = (W - size) / 2
  const qy = 860 - 40
  ctx.drawImage(qr, qx, qy, size, size)
  ctx.fillStyle = '#0f172a'
  ctx.font = font(800, 42)
  ctx.textAlign = 'center'
  ctx.fillText('Scan to reserve', W / 2, qy + size + 50)
  ctx.font = font(500, 30)
  ctx.fillStyle = '#475569'
  const closes = kit.ends_at ? ` · closes ${new Date(kit.ends_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}` : ''
  ctx.fillText(`Only ${kit.spots_left} spots left${closes}`, W / 2, qy + size + 98)
  ctx.font = font(500, 22)
  ctx.fillStyle = '#94a3b8'
  ctx.fillText('Demo · payments are mocked (ENV=MOCK)', W / 2, c.height - 30)
  ctx.textAlign = 'left'
}
