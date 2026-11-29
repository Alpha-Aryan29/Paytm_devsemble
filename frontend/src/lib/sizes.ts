export const SIZES = ['S', 'M', 'L', 'XL', 'XXL'] as const
export type Size = (typeof SIZES)[number]

export interface GroupRow {
  name: string
  size: Size
}

const isSize = (s: string): s is Size => (SIZES as readonly string[]).includes(s)

/**
 * Parse a pasted list (one person per line) into rows.
 * Accepts "Aman, L", "Aman - L", "Aman L", "1. Aman (XL)", or just "Aman" (gets defaultSize).
 */
export function parseGroupList(text: string, defaultSize: Size): GroupRow[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const cleaned = line.replace(/^\d+[.)]\s*/, '').replace(/[()]/g, ' ').trim()
      const m = cleaned.match(/^(.*?)[\s,;:\-\t]+([A-Za-z]{1,3})$/)
      if (m && isSize(m[2].toUpperCase())) {
        return { name: m[1].replace(/[\s,;:\-]+$/, '').trim(), size: m[2].toUpperCase() as Size }
      }
      return { name: cleaned, size: defaultSize }
    })
    .filter((r) => r.name.length > 0)
}

export function sizeSummary(sizes: Record<string, number> | null | undefined): string {
  if (!sizes) return ''
  return SIZES.filter((s) => sizes[s]).map((s) => `${s} ${sizes[s]}`).join(' · ')
}

export function countSizes(rows: { size: string }[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const r of rows) out[r.size] = (out[r.size] || 0) + 1
  return out
}
