import type { ReactNode } from 'react'
import { motion } from 'framer-motion'
import { AlertTriangle, Inbox, Loader2, WifiOff } from 'lucide-react'
import { cn } from '../utils/format'
import type { NodeStatus } from '../types/api'

export function Card({ title, right, children, className, pad = true }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <motion.section initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className={cn('card', className)}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <h3 className="text-[13px] font-medium text-ink">{title}</h3>
          <div className="flex items-center gap-2">{right}</div>
        </header>
      )}
      <div className={cn(pad && 'p-4')}>{children}</div>
    </motion.section>
  )
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: 'good' | 'warn' | 'bad' }) {
  return (
    <div className="card px-4 py-3">
      <div className="label">{label}</div>
      <div className={cn('mt-1 font-mono text-2xl font-semibold tracking-tight', tone === 'good' && 'text-accent', tone === 'warn' && 'text-amber', tone === 'bad' && 'text-rose')}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-mute">{sub}</div>}
    </div>
  )
}

const TONES: Record<string, string> = {
  good: 'border-accent/30 bg-accent/10 text-accent', warn: 'border-amber/30 bg-amber/10 text-amber',
  bad: 'border-rose/30 bg-rose/10 text-rose', info: 'border-sky/30 bg-sky/10 text-sky',
  violet: 'border-violet/30 bg-violet/10 text-violet', neutral: 'border-line2 bg-panel2 text-mute',
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: keyof typeof TONES }) {
  return <span className={cn('inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium', TONES[tone])}>{children}</span>
}

export const levelTone = (l?: string) => (l === 'HIGH' ? 'bad' : l === 'MEDIUM' ? 'warn' : 'good')
export const verifTone = (s?: string) =>
  s === 'VERIFIED' ? 'good' : s === 'PARTIALLY_VERIFIED' ? 'info' : s === 'UNVERIFIED' ? 'warn' : s === 'FAILED' ? 'bad' : 'neutral'

export const STATUS_STYLE: Record<NodeStatus, { dot: string; ring: string; text: string }> = {
  PENDING: { dot: 'bg-dim', ring: 'border-line2', text: 'text-dim' },
  RUNNING: { dot: 'bg-sky animate-pulse', ring: 'border-sky/70', text: 'text-sky' },
  COMPLETED: { dot: 'bg-accent', ring: 'border-accent/50', text: 'text-accent' },
  FAILED: { dot: 'bg-rose', ring: 'border-rose/60', text: 'text-rose' },
  SKIPPED: { dot: 'bg-dim/50', ring: 'border-line', text: 'text-dim' },
}
export const StatusDot = ({ s }: { s: NodeStatus }) => <span className={cn('inline-block h-2 w-2 rounded-full', STATUS_STYLE[s].dot)} />

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="flex items-center gap-2 py-10 text-sm text-mute justify-center"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>
}
export function Skeleton({ className }: { className?: string }) { return <div className={cn('skeleton rounded-lg', className)} /> }

export function ErrorBox({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-rose/30 bg-rose/5 p-4 text-sm">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose" />
      <div className="flex-1"><div className="font-medium text-rose">Request failed</div><div className="mt-0.5 text-mute break-words">{error}</div></div>
      {onRetry && <button className="btn" onClick={onRetry}>Retry</button>}
    </div>
  )
}
export function Empty({ title, hint, icon }: { title: string; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
      <div className="text-dim">{icon ?? <Inbox className="h-6 w-6" />}</div>
      <div className="text-sm text-ink/80">{title}</div>
      {hint && <div className="max-w-sm text-xs text-mute">{hint}</div>}
    </div>
  )
}
export function Disconnected({ error }: { error?: string | null }) {
  return (
    <div className="flex items-center gap-3 border-b border-rose/30 bg-rose/10 px-4 py-2 text-sm text-rose">
      <WifiOff className="h-4 w-4" />
      <span>Backend disconnected. {error ?? ''} Start it with <code className="font-mono">uvicorn app.main:app --port 8000</code>. Data shown may be stale.</span>
    </div>
  )
}
export function PageHeader({ title, sub, right }: { title: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-xl font-semibold tracking-tight">{title}</h1>{sub && <p className="mt-1 text-sm text-mute">{sub}</p>}</div>
      <div className="flex items-center gap-2">{right}</div>
    </div>
  )
}
export function Meter({ value, tone = 'accent' }: { value: number; tone?: 'accent' | 'violet' | 'sky' | 'amber' | 'rose' }) {
  const c = { accent: 'bg-accent', violet: 'bg-violet', sky: 'bg-sky', amber: 'bg-amber', rose: 'bg-rose' }[tone]
  return <div className="h-1.5 w-full overflow-hidden rounded-full bg-line"><div className={cn('h-full rounded-full transition-all duration-500', c)} style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} /></div>
}
export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { v: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-line2 bg-bg p-0.5">
      {options.map((o) => (
        <button key={o.v} onClick={() => onChange(o.v)} className={cn('rounded-md px-3 py-1.5 text-xs font-medium transition', value === o.v ? 'bg-panel2 text-accent shadow-inner' : 'text-mute hover:text-ink')}>{o.label}</button>
      ))}
    </div>
  )
}
export const ChartTip = {
  contentStyle: { background: '#141922', border: '1px solid #2a3340', borderRadius: 8, fontSize: 12, color: '#e7ecf3' },
  labelStyle: { color: '#8b97a8' }, cursor: { fill: 'rgba(255,255,255,0.04)' },
}
