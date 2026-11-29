import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, type PanInfo } from 'motion/react'
import { fetchSpeech, rupees } from '../lib/api'
import type { Campaign, Reservation } from '../lib/types'
import { SegmentedControl, SPRING_MOMENTUM, projectMomentum } from './FluidUI'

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
      // Premium voice (ElevenLabs) reads Devanagari far more naturally than romanised Hindi
      tts: `नई बुकिंग। ${units} ${itemWord}। ${spokenAmount} रुपये।`,
    }
  }
  const plural = units === 1 ? itemWord : `${itemWord}s`
  return {
    text: `New booking: ${units} ${plural}, ${amount}`,
    speech: `New booking. ${units} ${plural}. ${spokenAmount} rupees.`,
    tts: `New booking. ${units} ${plural}. ${spokenAmount} rupees.`,
  }
}

/**
 * Paytm-Soundbox-style alert: when a newly PAID reservation appears in the live data,
 * play a ding, speak the booking (speechSynthesis) and show a toast on the same beat.
 * Browsers block audio until the user interacts, hence the explicit "Enable sound" step.
 */
/** reservations: the list fetched for this campaign, or null while it is still loading/switching. */
export function useSoundbox(
  campaign: Campaign | null,
  reservations: Reservation[] | null,
  enabledByFlag: boolean,
  premiumVoice = false,
) {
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

  const browserSpeak = useCallback(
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

  // Premium voice first (server-side ElevenLabs, cached); on any failure or delay, the browser voice.
  const [voiceEngine, setVoiceEngine] = useState<'premium' | 'browser'>('premium')
  const speak = useCallback(
    (speech: string, tts?: string) => {
      if (!premiumVoice) {
        browserSpeak(speech)
        return
      }
      fetchSpeech(tts || speech, lang).then((blob) => {
        if (!blob) {
          setVoiceEngine('browser')
          browserSpeak(speech)
          return
        }
        const url = URL.createObjectURL(blob)
        const el = new Audio(url)
        el.onended = () => URL.revokeObjectURL(url)
        el.play().then(
          () => setVoiceEngine('premium'),
          () => {
            URL.revokeObjectURL(url)
            setVoiceEngine('browser')
            browserSpeak(speech)
          },
        )
      })
    },
    [premiumVoice, lang, browserSpeak],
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
      const body = `${r.customer_name} · token ${rupees(r.deposit_paid_paise)} paid`
      if (soundOn && !muted) {
        // Trigger toast and chime on the same beat so visual and audio arrive in harmony
        window.setTimeout(() => {
          pushToast(a.text, body)
          ding()
          window.setTimeout(() => speak(a.speech, a.tts), 450)
        }, i * 3500)
      } else {
        pushToast(a.text, body)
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
    speak(lang === 'hi' ? 'Mitra soundbox chalu hai.' : 'Mitra soundbox is on.', lang === 'hi' ? 'मित्रा साउंडबॉक्स चालू है।' : undefined)
  }

  return {
    enabledByFlag,
    soundOn,
    muted,
    lang,
    toasts,
    premiumVoice,
    voiceEngine: premiumVoice ? voiceEngine : 'browser',
    enableSound,
    setMuted,
    setLang,
    dismiss: (id: number) => setToasts((t) => t.filter((x) => x.id !== id)),
    test: () => {
      const a = announcement(lang, 2, 2 * (campaign?.target_price_paise ?? 49900), 'T-shirt')
      pushToast(a.text, 'Test alert')
      if (soundOn && !muted) {
        ding()
        window.setTimeout(() => speak(a.speech, a.tts), 450)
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
        className="tactile text-xs font-bold bg-slate-900 text-white px-3 py-1.5 rounded-xl hover:bg-slate-800 shadow-sm"
        title="Browsers only allow sound after you click once"
      >
        🔊 Enable sound
      </button>
    )
  }
  return (
    <div className="flex items-center gap-1 bg-slate-200/75 rounded-xl p-1 text-xs font-bold">
      <button
        onClick={() => sb.setMuted(!sb.muted)}
        aria-pressed={sb.muted}
        className={`tactile px-2 py-1 rounded-lg ${sb.muted ? 'text-slate-400' : 'bg-white shadow-sm text-slate-900'}`}
        title={sb.muted ? 'Unmute soundbox' : 'Mute soundbox'}
      >
        {sb.muted ? '🔇' : '🔊'}
      </button>
      <SegmentedControl
        layoutId="soundbox-lang"
        ariaLabel="Soundbox language"
        value={sb.lang}
        onChange={sb.setLang}
        size="sm"
        bare
        options={[
          { value: 'hi', label: 'हिं' },
          { value: 'en', label: 'EN' },
        ]}
      />
      <span
        className={`hidden lg:inline px-1.5 py-0.5 rounded-md text-[10px] ${
          sb.voiceEngine === 'premium' ? 'bg-gradient-to-r from-sky-500 to-indigo-500 text-white' : 'text-slate-500'
        }`}
        title={sb.voiceEngine === 'premium' ? 'Natural voice (ElevenLabs), cached on the server' : 'Browser voice'}
      >
        {sb.voiceEngine === 'premium' ? '✨ AI voice' : 'Browser voice'}
      </span>
      <button
        onClick={sb.test}
        className="tactile px-2 py-1 rounded-lg text-[11px] text-slate-600 hover:text-slate-950 hover:bg-white/60"
        title="Play a test alert"
      >
        Test
      </button>
    </div>
  )
}

export function SoundboxToasts({ sb }: { sb: SoundboxState }) {
  const onToastDragEnd = (id: number, _: MouseEvent | TouchEvent | PointerEvent, info: PanInfo) => {
    const projected = info.offset.x + projectMomentum(info.velocity.x, 0.985)
    if (Math.abs(projected) > 100 || Math.abs(info.offset.x) > 75) {
      sb.dismiss(id)
    }
  }

  return (
    <div className="fixed top-20 right-4 left-4 sm:left-auto z-50 space-y-2.5 sm:w-80 pointer-events-none" aria-live="polite">
      <AnimatePresence initial={false}>
        {sb.toasts.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, y: -14, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, x: 90, scale: 0.94, transition: { duration: 0.18, ease: 'easeOut' } }}
            transition={SPRING_MOMENTUM}
            drag="x"
            dragConstraints={{ left: -40, right: 200 }}
            dragElastic={0.4}
            onDragEnd={(e, info) => onToastDragEnd(t.id, e, info)}
            className="pointer-events-auto glass-toast text-white rounded-2xl px-4 py-3 flex items-start gap-3 cursor-grab active:cursor-grabbing"
          >
            <span className="text-xl shrink-0 mt-0.5" aria-hidden>
              🔔
            </span>
            <div className="flex-1 min-w-0">
              <div className="font-extrabold text-sm tracking-tight">{t.title}</div>
              <div className="text-[11px] text-slate-300 truncate mt-0.5">{t.body}</div>
            </div>
            <button
              onClick={() => sb.dismiss(t.id)}
              className="tactile text-slate-400 hover:text-white text-base leading-none px-1"
              aria-label="Dismiss"
            >
              ×
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
