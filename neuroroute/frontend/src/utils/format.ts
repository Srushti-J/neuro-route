export const fmtNum = (n: number | null | undefined, d = 0) =>
  n === null || n === undefined || Number.isNaN(n) ? '—' : n.toLocaleString(undefined, { maximumFractionDigits: d })
export const fmtSec = (s: number | null | undefined) =>
  s === null || s === undefined ? '—' : s < 1 ? `${Math.round(s * 1000)} ms` : `${s.toFixed(2)} s`
export const fmtMs = (ms: number | null | undefined) =>
  ms === null || ms === undefined ? '—' : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`
export const fmtCost = (c: number | null | undefined) =>
  c === null || c === undefined ? '—' : c === 0 ? '$0 (local)' : `$${c < 0.01 ? c.toFixed(5) : c.toFixed(3)}`
export const fmtPct = (p: number | null | undefined, d = 0) =>
  p === null || p === undefined ? '—' : `${(p * 100).toFixed(d)}%`
export const fmtSigned = (p: number | null | undefined) =>
  p === null || p === undefined ? 'n/a' : `${p > 0 ? '+' : ''}${p.toFixed(1)}%`
export const fmtTime = (ts?: number | null) => (ts ? new Date(ts * 1000).toLocaleTimeString() : '—')
export const cn = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')
export const compact = (n: number) => Intl.NumberFormat(undefined, { notation: 'compact' }).format(n)

export const COLORS = { accent: '#34d399', violet: '#8b7cf6', sky: '#4f9cf9', amber: '#f5b544', rose: '#f0657a', mute: '#8b97a8' }
export const modelColor = (name: string) =>
  /gemini/i.test(name) ? COLORS.sky : /qwen/i.test(name) ? COLORS.violet : /gemma/i.test(name) ? COLORS.accent : COLORS.amber
