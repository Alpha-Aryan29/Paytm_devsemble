import { useEffect, useRef } from 'react'

/**
 * Interactive "demand network" background: drifting dots that link when close and part around
 * the pointer. Plain 2D canvas (no three.js), sized to its parent, paused when off-screen,
 * a single still frame under prefers-reduced-motion. Decorative only (aria-hidden).
 */
const COLORS = ['#00b9f5', '#2563eb', '#6366f1', '#10b981', '#38bdf8']
const LINK_DIST = 110
const REPEL_DIST = 120

interface P { x: number; y: number; vx: number; vy: number; r: number; c: string }

export default function ParticleField({ density = 1, className = '' }: { density?: number; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    const parent = canvas?.parentElement
    const ctx = canvas?.getContext('2d')
    if (!canvas || !parent || !ctx) return

    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    let w = 0, h = 0, raf = 0, visible = true
    let parts: P[] = []
    const mouse = { x: -9999, y: -9999 }

    const seed = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      w = parent.clientWidth
      h = parent.clientHeight
      canvas.width = Math.round(w * dpr)
      canvas.height = Math.round(h * dpr)
      canvas.style.width = `${w}px`
      canvas.style.height = `${h}px`
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      const n = Math.max(24, Math.min(140, Math.round(((w * h) / 9000) * density)))
      parts = Array.from({ length: n }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        r: 1.2 + Math.random() * 1.8,
        c: COLORS[(Math.random() * COLORS.length) | 0],
      }))
    }

    const draw = () => {
      ctx.clearRect(0, 0, w, h)
      for (let i = 0; i < parts.length; i++) {
        const a = parts[i]
        for (let j = i + 1; j < parts.length; j++) {
          const b = parts[j]
          const dx = a.x - b.x, dy = a.y - b.y
          const d2 = dx * dx + dy * dy
          if (d2 < LINK_DIST * LINK_DIST) {
            ctx.globalAlpha = (1 - Math.sqrt(d2) / LINK_DIST) * 0.22
            ctx.strokeStyle = a.c
            ctx.lineWidth = 0.8
            ctx.beginPath()
            ctx.moveTo(a.x, a.y)
            ctx.lineTo(b.x, b.y)
            ctx.stroke()
          }
        }
      }
      for (const p of parts) {
        ctx.globalAlpha = 0.75
        ctx.fillStyle = p.c
        ctx.beginPath()
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.globalAlpha = 1
    }

    const step = () => {
      for (const p of parts) {
        const dx = p.x - mouse.x, dy = p.y - mouse.y
        const d2 = dx * dx + dy * dy
        if (d2 < REPEL_DIST * REPEL_DIST && d2 > 0.01) {
          const f = (1 - Math.sqrt(d2) / REPEL_DIST) * 0.9
          p.x += (dx / Math.sqrt(d2)) * f * 2
          p.y += (dy / Math.sqrt(d2)) * f * 2
        }
        p.x += p.vx
        p.y += p.vy
        if (p.x < -10) p.x = w + 10; else if (p.x > w + 10) p.x = -10
        if (p.y < -10) p.y = h + 10; else if (p.y > h + 10) p.y = -10
      }
      draw()
      raf = visible ? requestAnimationFrame(step) : 0
    }

    const onMove = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect()
      mouse.x = e.clientX - r.left
      mouse.y = e.clientY - r.top
    }
    const onLeave = () => { mouse.x = mouse.y = -9999 }

    seed()
    if (reduced) { draw() } else { raf = requestAnimationFrame(step) }

    const ro = new ResizeObserver(() => { seed(); if (reduced) draw() })
    ro.observe(parent)
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting
      if (visible && !raf && !reduced) raf = requestAnimationFrame(step)
    })
    io.observe(canvas)
    parent.addEventListener('pointermove', onMove)
    parent.addEventListener('pointerleave', onLeave)

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
      parent.removeEventListener('pointermove', onMove)
      parent.removeEventListener('pointerleave', onLeave)
    }
  }, [density])

  return <canvas ref={ref} aria-hidden="true" className={`absolute inset-0 pointer-events-none ${className}`} />
}
