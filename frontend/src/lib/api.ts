import { handleDemoRequest } from './demoStore'

const ENV_API_BASE = import.meta.env.VITE_API_BASE as string | undefined
const IS_LOCAL_HOST =
  typeof window !== 'undefined' &&
  /^(localhost|127\.0\.0\.1|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(window.location.hostname)

// Use VITE_API_BASE when provided, local port 8001 on localhost/LAN, or empty string for static browser demo fallback.
export const API_BASE: string =
  ENV_API_BASE !== undefined
    ? ENV_API_BASE.replace(/\/$/, '')
    : IS_LOCAL_HOST
      ? `${window.location.protocol}//${window.location.hostname}:8001`
      : ''

export const MITRA_DASHBOARD_URL: string =
  (import.meta.env.VITE_MITRA_DASHBOARD_URL as string | undefined) ||
  (IS_LOCAL_HOST
    ? `${window.location.protocol}//${window.location.hostname}:5173`
    : 'https://paytm-mitra.web.app')

export async function api<T = any>(
  path: string,
  opts: { method?: string; body?: unknown; adminKey?: string | null; signal?: AbortSignal } = {},
): Promise<T> {
  if (!API_BASE) {
    return handleDemoRequest<T>(path, opts)
  }

  const headers: Record<string, string> = {}
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  if (opts.adminKey) headers['X-Admin-Key'] = opts.adminKey

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'),
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    })
    if (!res.ok) {
      const err = await res.json().catch(() => ({}))
      const detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail ?? err)
      throw new Error(detail || `Request failed (${res.status})`)
    }
    return res.json()
  } catch (err) {
    // On static hosts if a configured backend is temporarily unreachable, fall back cleanly on network errors only.
    if (err instanceof TypeError && !IS_LOCAL_HOST) {
      return handleDemoRequest<T>(path, opts)
    }
    throw err
  }
}

export function rupees(paise: number): string {
  const sign = paise < 0 ? '-' : ''
  const abs = Math.abs(Math.trunc(paise))
  const r = Math.floor(abs / 100)
  const p = abs % 100
  return `${sign}₹${r.toLocaleString('en-IN')}${p ? '.' + String(p).padStart(2, '0') : ''}`
}

export function discountPct(mrpPaise: number, pricePaise: number): number {
  if (mrpPaise <= pricePaise || mrpPaise <= 0) return 0
  return Math.round(((mrpPaise - pricePaise) / mrpPaise) * 100)
}
