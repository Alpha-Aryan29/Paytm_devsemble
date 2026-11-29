import { useCallback, useEffect, useRef, useState } from 'react'
import { rupees } from '../lib/api'
import type { Campaign, Reservation } from '../lib/types'

type Lang = 'hi' | 'en'

interface Toast {
  id: number
  title: string
  body: string
}

// Per-viewer conveniences only (safe if storage is unavailable).
function readPref<T>(key: string, fallback: T): T {
  try {
    const v = localStorage.getItem(key)
    return v === null ? fallback : (JSON.parse(v) as T)
  } catch {
    return fallback
  }
}
function writePref(key: string, v: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(v))
  } catch {
    /* ignore */
  }
}

const isPaid = (r: Reservation) => r.status === 'CONFIRMED' || r.status === 'REDEEMED'

export function announcement(lang: Lang, units: number, orderValuePaise: number, itemWord: string) {
  const amount = rupees(orderValuePaise)
  const spokenAmount = Math.round(orderValuePaise / 100).toLocaleString('en-IN')
  if (lang === 'hi') {
    return {
      text: `Naya booking: ${units} ${itemWord}, ${amount}`,
      speech: `Naya booking. ${units} ${itemWord}. ${spokenAmount} rupaye.`,
    }
  }
  const plural = units === 1 ? itemWord : `${itemWord}s`
  return {
    text: `New booking: ${units} ${plural}, ${amount}`,
    speech: `New booking. ${units} ${plural}. ${spokenAmount} rupees.`,
  }
}

/**
 * Paytm-Soundbox-style alert: when a newly PAID reservation appears in the live data,
 * play a ding, speak the booking (speechSynthesis) and show a toast.
 * Browsers block audio until the user interacts, hence the explicit "Enable sound" step.
 */
/** reservations: the list fetched for this campaign, or null while it is still loading/switching. */
export function useSoundbox(campaign: Campaign | null, reservations: Reservation[] | null, enabledByFlag: boolean) {
  const [soundOn, setSoundOn] = useState(false) // must be switched on by a click each session (autoplay rule)
  const [muted, setMuted] = useState<boolean>(() => readPref('mitra_soundbox_muted', false))
  const [lang, setLang] = useState<Lang>(() => readPref<Lang>('mitra_soundbox_lang', 'hi'))
  const [toasts, setToasts] = useState<Toast[]>([])
  const seen = useRef<{ campaignId: number | null; ids: Set<number> | null }>({ campaignId: null, ids: null })
  const audioCtx = useRef<AudioContext | null>(null)

  useEffect(() => writePref('mitra_soundbox_muted', muted), [muted])
  useEffect(() => writePref('mitra_soundbox_lang', lang), [lang])

  const ding = useCallback(() => {
    const ctx = audioCtx.current
    if (!ctx) return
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
  }, [])

  const speak = useCallback(
    (speech: string) => {
      if (!('speechSynthesis' in window)) return
      const u = new SpeechSynthesisUtterance(speech)
      const voices = window.speechSynthesis.getVoices()
      const want = lang === 'hi' ? ['hi-IN', 'hi', 'en-IN'] : ['en-IN', 'en-GB', 'en-US', 'en']
      const voice = want.map((l) => voices.find((v) => v.lang.toLowerCase().startsWith(l.toLowerCase()))).find(Boolean)
      if (voice) u.voice = voice
      u.lang = voice?.lang || (lang === 'hi' ? 'hi-IN' : 'en-IN')
      u.rate = 0.95
      window.speechSynthesis.cancel()
      window.speechSynthesis.speak(u)
    },
    [lang],
  )

  const pushToast = (title: string, body: string) => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t.slice(-2), { id, title, body }])
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 7000)
  }

  // Detect newly paid reservations. The first snapshot per campaign is the baseline (no alerts).
  useEffect(() => {
    // Never take a baseline from a list that is not loaded yet: that would announce every old booking.
    if (!enabledByFlag || !campaign || reservations === null) return
    const paidIds = new Set(reservations.filter(isPaid).map((r) => r.id))
    const s = seen.current
    if (s.campaignId !== campaign.id || s.ids === null) {
      seen.current = { campaignId: campaign.id, ids: paidIds }
      return
    }
    const fresh = reservations.filter((r) => isPaid(r) && !s.ids!.has(r.id))
    fresh.forEach((r) => s.ids!.add(r.id))
    if (fresh.length === 0) return

    const itemWord = /shirt|tee/i.test(`${campaign.item_name} ${campaign.title}`) ? 'T-shirt' : 'piece'
    fresh.forEach((r, i) => {
      const value = r.units_reserved * campaign.target_price_paise
      const a = announcement(lang, r.units_reserved, value, itemWord)
      pushToast(a.text, `${r.customer_name} · token ${rupees(r.deposit_paid_paise)} paid`)
      if (soundOn && !muted) {
        window.setTimeout(() => {
          ding()
          window.setTimeout(() => speak(a.speech), 450)
        }, i * 3500)
      }
    })
  }, [reservations, campaign, enabledByFlag, soundOn, muted, lang, ding, speak])

  const enableSound = () => {
    try {
      audioCtx.current = audioCtx.current || new AudioContext()
      audioCtx.current.resume()
    } catch {
      /* no WebAudio: speech still works */
    }
    setSoundOn(true)
    setMuted(false)
    ding()
    speak(lang === 'hi' ? 'Mitra soundbox chalu hai.' : 'Mitra soundbox is on.')
  }

  return {
    enabledByFlag,
    soundOn,
    muted,
    lang,
    toasts,
    enableSound,
    setMuted,
    setLang,
    dismiss: (id: number) => setToasts((t) => t.filter((x) => x.id !== id)),
    test: () => {
      const a = announcement(lang, 2, 2 * (campaign?.target_price_paise ?? 49900), 'T-shirt')
      pushToast(a.text, 'Test alert')
      if (soundOn && !muted) {
        ding()
        window.setTimeout(() => speak(a.speech), 450)
      }
    },
  }
}

export type SoundboxState = ReturnType<typeof useSoundbox>

export function SoundboxControls({ sb }: { sb: SoundboxState }) {
  if (!sb.enabledByFlag) return null
  if (!sb.soundOn) {
    return (
      <button
        onClick={sb.enableSound}
        className="text-xs font-bold bg-slate-900 text-white px-3 py-1.5 rounded-lg hover:bg-slate-700"
        title="Browsers only allow sound after you click once"
      >
        🔊 Enable sound
      </button>
    )
  }
  return (
    <div className="flex items-center gap-1 bg-slate-100 rounded-lg p-0.5 text-xs font-bold">
      <button
        onClick={() => sb.setMuted(!sb.muted)}
        aria-pressed={sb.muted}
        className={`px-2 py-1 rounded-md ${sb.muted ? 'text-slate-400' : 'bg-white shadow-sm text-slate-900'}`}
        title={sb.muted ? 'Unmute soundbox' : 'Mute soundbox'}
      >
        {sb.muted ? '🔇' : '🔊'}
      </button>
      {(['hi', 'en'] as const).map((l) => (
        <button
          key={l}
          onClick={() => sb.setLang(l)}
          aria-pressed={sb.lang === l}
          className={`px-2 py-1 rounded-md ${sb.lang === l ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}
        >
          {l === 'hi' ? 'हिं' : 'EN'}
        </button>
      ))}
      <button onClick={sb.test} className="px-2 py-1 rounded-md text-slate-500 hover:text-slate-900" title="Play a test alert">
        Test
      </button>
    </div>
  )
}

export function SoundboxToasts({ sb }: { sb: SoundboxState }) {
  return (
    <div className="fixed top-20 right-4 left-4 sm:left-auto z-50 space-y-2 sm:w-80" aria-live="polite">
      {sb.toasts.map((t) => (
        <div key={t.id} className="bg-slate-900 text-white rounded-xl shadow-2xl px-4 py-3 flex items-start gap-3">
          <span className="text-xl" aria-hidden>
            🔔
          </span>
          <div className="flex-1 min-w-0">
            <div className="font-black text-sm">{t.title}</div>
            <div className="text-[11px] text-slate-300 truncate">{t.body}</div>
          </div>
          <button onClick={() => sb.dismiss(t.id)} className="text-slate-400 hover:text-white" aria-label="Dismiss">
            ×
          </button>
        </div>
      ))}
    </div>
  )
}
