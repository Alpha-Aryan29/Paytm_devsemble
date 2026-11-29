import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api } from '../lib/api'
import { SPRING_CRISP } from './FluidUI'

interface ImportedSignal {
  id: number
  source: string
  raw_text: string
}

export interface ImportResult {
  source: 'whatsapp' | 'voice'
  messages_found: number
  created: ImportedSignal[]
  skipped_duplicates: number
  transcript?: string | null
  engine?: string | null
  used_fallback?: boolean
  note?: string | null
}

interface Props {
  merchantId: number
  whatsappEnabled: boolean
  voiceEnabled: boolean
  aiAvailable: boolean
  onImported: (result: ImportResult) => Promise<void> | void
}

const MAX_RECORD_SECONDS = 60

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader()
    r.onload = () => resolve(String(r.result))
    r.onerror = () => reject(r.error)
    r.readAsDataURL(blob)
  })
}

/** X-RAY inputs: WhatsApp chat export and voice notes -> demand signals -> re-ranked opportunities. */
export default function XrayInputs({ merchantId, whatsappEnabled, voiceEnabled, aiAvailable, onImported }: Props) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [last, setLast] = useState<ImportResult | null>(null)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const timer = useRef<number | null>(null)

  useEffect(() => () => {
    if (timer.current) window.clearInterval(timer.current)
    recorder.current?.stream.getTracks().forEach((t) => t.stop())
  }, [])

  if (!whatsappEnabled && !voiceEnabled) return null

  const run = async (key: string, fn: () => Promise<ImportResult>) => {
    setBusy(key)
    setError(null)
    try {
      const res = await fn()
      setLast(res)
      await onImported(res)
    } catch (e: any) {
      setError(e.message || 'Import failed')
    } finally {
      setBusy(null)
    }
  }

  const importWhatsApp = (body: Record<string, unknown>) =>
    run('whatsapp', () => api<ImportResult>('/api/opportunities/import/whatsapp', { merchantId, body: { merchant_id: merchantId, ...body } }))

  const importVoice = (body: Record<string, unknown>) =>
    run('voice', () => api<ImportResult>('/api/opportunities/import/voice', { merchantId, body: { merchant_id: merchantId, ...body } }))

  const onChatFile = async (file: File | undefined) => {
    if (!file) return
    if (file.size > 500_000) return setError('That chat file is too big (max 500 KB). Export without media.')
    importWhatsApp({ filename: file.name, text: await file.text() })
  }

  const onAudioFile = async (file: File | undefined) => {
    if (!file) return
    if (file.size > 8 * 1024 * 1024) return setError('Voice note is too big (max 8 MB).')
    importVoice({ audio_base64: await blobToBase64(file), mime_type: file.type || 'audio/mpeg' })
  }

  const stopRecording = () => {
    if (timer.current) window.clearInterval(timer.current)
    timer.current = null
    recorder.current?.stop()
    setRecording(false)
  }

  const startRecording = async () => {
    setError(null)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      return setError('Recording needs a browser with microphone access (and https or localhost). Use the demo voice note instead.')
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream)
      chunks.current = []
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data)
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        const blob = new Blob(chunks.current, { type: rec.mimeType || 'audio/webm' })
        if (blob.size === 0) return setError('Nothing was recorded. Try again.')
        importVoice({ audio_base64: await blobToBase64(blob), mime_type: blob.type.split(';')[0] || 'audio/webm' })
      }
      recorder.current = rec
      rec.start()
      setRecording(true)
      setSeconds(0)
      timer.current = window.setInterval(() => {
        setSeconds((s) => {
          if (s + 1 >= MAX_RECORD_SECONDS) stopRecording()
          return s + 1
        })
      }, 1000)
    } catch {
      setError('Microphone permission was blocked. Use "Demo voice note" or upload an audio file.')
    }
  }

  const btn = 'tactile px-3 py-2 rounded-xl text-xs font-bold border disabled:opacity-50'

  return (
    <div className="surface-card p-5 rounded-2xl space-y-4">
      <div>
        <h3 className="type-heading font-black text-base text-slate-950">Add enquiries</h3>
        <p className="text-xs text-slate-500 mt-0.5">
          Bring in WhatsApp chats and voice notes. X-RAY re-ranks opportunities and links every new message as evidence.
        </p>
      </div>

      <div className="grid sm:grid-cols-2 gap-3.5">
        {whatsappEnabled && (
          <div className="bg-slate-50/80 border border-slate-200/80 rounded-xl p-3.5 space-y-2.5">
            <div className="text-xs font-extrabold text-slate-900">💬 WhatsApp chat</div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              In WhatsApp: chat › More › Export chat › Without media. Upload the .txt here.
            </p>
            <div className="flex flex-wrap gap-2">
              <label className={`${btn} bg-slate-900 text-white border-slate-900 hover:bg-slate-800 cursor-pointer ${busy ? 'pointer-events-none opacity-50' : ''}`}>
                Upload .txt
                <input type="file" accept=".txt,text/plain" className="hidden" onChange={(e) => { onChatFile(e.target.files?.[0]); e.target.value = '' }} />
              </label>
              <button disabled={!!busy} onClick={() => importWhatsApp({ use_demo: true })} className={`${btn} bg-white border-slate-300/90 text-slate-700 hover:bg-slate-50`}>
                {busy === 'whatsapp' ? 'Importing…' : 'Use sample chat'}
              </button>
            </div>
          </div>
        )}

        {voiceEnabled && (
          <div className="bg-slate-50/80 border border-slate-200/80 rounded-xl p-3.5 space-y-2.5">
            <div className="text-xs font-extrabold text-slate-900 flex items-center justify-between gap-2">
              <span>🎙️ Voice note</span>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${aiAvailable ? 'bg-emerald-100/80 text-emerald-800' : 'bg-amber-100/80 text-amber-900'}`}>
                {aiAvailable ? 'AI transcription on' : 'Offline: demo transcript'}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Hindi, Hinglish or English. Each request in the note becomes a demand signal.
            </p>
            <div className="flex flex-wrap gap-2">
              {!recording ? (
                <button disabled={!!busy} onClick={startRecording} className={`${btn} bg-red-600 text-white border-red-600 hover:bg-red-700`}>● Record</button>
              ) : (
                <button onClick={stopRecording} className={`${btn} bg-red-50 text-red-700 border-red-300 animate-pulse tabular-nums`}>■ Stop · {seconds}s</button>
              )}
              <label className={`${btn} bg-white border-slate-300/90 text-slate-700 hover:bg-slate-50 cursor-pointer ${busy || recording ? 'pointer-events-none opacity-50' : ''}`}>
                Upload audio
                <input type="file" accept="audio/*" className="hidden" onChange={(e) => { onAudioFile(e.target.files?.[0]); e.target.value = '' }} />
              </label>
              <button disabled={!!busy || recording} onClick={() => importVoice({ use_demo: true })} className={`${btn} bg-white border-slate-300/90 text-slate-700 hover:bg-slate-50`}>
                {busy === 'voice' ? 'Transcribing…' : 'Demo voice note'}
              </button>
            </div>
          </div>
        )}
      </div>

      <AnimatePresence>
        {error && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={SPRING_CRISP}
            className="bg-red-50 border border-red-200 text-red-800 text-xs font-semibold p-3 rounded-xl"
          >
            {error}
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {last && (
          <motion.div
            key={`${last.source}-${last.created.length}-${last.messages_found}`}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={SPRING_CRISP}
            className="bg-sky-50/80 border border-sky-200/80 rounded-xl p-3.5 space-y-2 text-xs"
          >
            <div className="font-bold text-sky-950">
              {last.created.length} new signal{last.created.length === 1 ? '' : 's'} from {last.source === 'voice' ? 'the voice note' : 'WhatsApp'}
              {last.skipped_duplicates > 0 && <span className="font-normal text-sky-800"> · {last.skipped_duplicates} already imported</span>}
            </div>
            {last.note && <div className="text-amber-900 bg-amber-50 border border-amber-200/80 rounded-lg px-2.5 py-1.5">{last.note}</div>}
            {last.transcript && (
              <div className="text-slate-700 italic leading-relaxed">“{last.transcript}”</div>
            )}
            {last.created.length > 0 && (
              <ul className="space-y-1 max-h-40 overflow-y-auto">
                {last.created.map((s) => (
                  <li key={s.id} className="flex gap-2">
                    <span className="font-mono text-[10px] text-slate-400 shrink-0 tabular-nums">#{s.id}</span>
                    <span className="text-slate-800">{s.raw_text}</span>
                  </li>
                ))}
              </ul>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
