// API base: VITE_API_BASE if set (an empty value means same origin, e.g. Firebase Hosting rewrites
// /api and /public to Cloud Run), otherwise the same host the page was loaded from on port 8000.
// The fallback lets a phone on the same Wi-Fi (http://192.168.x.y:5173) reach the backend.
const ENV_API_BASE = import.meta.env.VITE_API_BASE as string | undefined
export const API_BASE: string =
  ENV_API_BASE !== undefined ? ENV_API_BASE.replace(/\/$/, '') : `${window.location.protocol}//${window.location.hostname}:8000`

// --- Session token (issued by /api/auth/login, HMAC-signed, expires) ---
const TOKEN_KEY = 'mitra_token'
let memoryToken: string | null = null
export const UNAUTHORIZED_EVENT = 'mitra:unauthorized'

export function getAuthToken(): string | null {
  if (memoryToken) return memoryToken
  try {
    memoryToken = localStorage.getItem(TOKEN_KEY)
  } catch {
    /* private mode */
  }
  return memoryToken
}

export function setAuthToken(token: string | null): void {
  memoryToken = token
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* private mode: keep the in-memory token for this tab */
  }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export async function api<T = any>(
  path: string,
  opts: { method?: string; body?: unknown; merchantId?: number | null; signal?: AbortSignal } = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  // Identity comes from the signed session token; the server derives X-Merchant-Id from it.
  const token = getAuthToken()
  if (token && path.startsWith('/api/')) headers['Authorization'] = `Bearer ${token}`
  if (opts.merchantId) headers['X-Merchant-Id'] = String(opts.merchantId)
  const res = await fetch(`${API_BASE}${path}`, {
    method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  })
  if (res.status === 401 && path.startsWith('/api/') && !path.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail ?? err)
    throw new ApiError(res.status, detail || `Request failed (${res.status})`)
  }
  return res.json()
}

/**
 * Premium soundbox voice: MP3 from the server (ElevenLabs), or null to fall back to the browser voice.
 * Gives up after `timeoutMs` so an alert is never late.
 */
export async function fetchSpeech(text: string, lang: 'hi' | 'en', timeoutMs = 4000): Promise<Blob | null> {
  const token = getAuthToken()
  if (!token) return null
  const ctrl = new AbortController()
  const timer = window.setTimeout(() => ctrl.abort(), timeoutMs)
  try {
    const res = await fetch(`${API_BASE}/api/soundbox/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ text, lang }),
      signal: ctrl.signal,
    })
    if (!res.ok || !(res.headers.get('content-type') || '').startsWith('audio/')) return null
    return await res.blob()
  } catch {
    return null
  } finally {
    window.clearTimeout(timer)
  }
}

/** Integer paise -> "₹1,234" / "₹1,234.50". Display only. */
export function rupees(paise: number): string {
  const sign = paise < 0 ? '-' : ''
  const abs = Math.abs(Math.trunc(paise))
  const r = Math.floor(abs / 100)
  const p = abs % 100
  return `${sign}₹${r.toLocaleString('en-IN')}${p ? '.' + String(p).padStart(2, '0') : ''}`
}

export interface AppConfig {
  env: string
  payments: string
  ai_available: boolean
  /** ElevenLabs soundbox voice is configured on the server (key never reaches the browser). */
  premium_voice?: boolean
  features: Record<string, boolean>
}

export const DEFAULT_CONFIG: AppConfig = { env: 'MOCK', payments: 'MOCK', ai_available: false, features: {} }

/** Features default to ON if the flag is missing (e.g. backend older than frontend). */
export const feature = (cfg: AppConfig, name: string) => cfg.features[name] !== false
