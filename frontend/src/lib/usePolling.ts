import { useEffect, useRef } from 'react'

/**
 * Call `fn` immediately and then every `intervalMs` while `enabled`.
 * Skips a tick if the previous call is still running.
 * It keeps polling while the tab is hidden on purpose: the soundbox must still announce bookings
 * when the dashboard window is in the background during a demo (calls are cheap and local).
 */
export function usePolling(fn: () => Promise<unknown> | void, intervalMs: number, enabled: boolean) {
  const fnRef = useRef(fn)
  fnRef.current = fn

  useEffect(() => {
    if (!enabled) return
    let busy = false
    let stopped = false
    const tick = async () => {
      if (busy || stopped) return
      busy = true
      try {
        await fnRef.current()
      } catch {
        // Polling errors are transient (server restarting, Wi-Fi blip); next tick retries.
      } finally {
        busy = false
      }
    }
    tick()
    const id = window.setInterval(tick, intervalMs)
    return () => {
      stopped = true
      window.clearInterval(id)
    }
  }, [intervalMs, enabled])
}
