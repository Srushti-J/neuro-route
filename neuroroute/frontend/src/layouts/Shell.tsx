import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { Activity, BarChart3, Boxes, Cpu, GitBranch, LayoutDashboard, Menu, Network, Sparkles, SlidersHorizontal, X } from 'lucide-react'
import { useConnection } from '../hooks/useConnection'
import { Disconnected, Badge } from '../components/ui'
import { cn } from '../utils/format'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, group: 'Observe' },
  { to: '/playground', label: 'Playground', icon: Sparkles, group: 'Observe' },
  { to: '/graph', label: 'Live Graph', icon: Network, group: 'Observe' },
  { to: '/routing', label: 'Routing Intelligence', icon: GitBranch, group: 'Analyze' },
  { to: '/models', label: 'Model Registry', icon: Boxes, group: 'Analyze' },
  { to: '/benchmark', label: 'Benchmark Center', icon: BarChart3, group: 'Evaluate' },
  { to: '/optimization', label: 'Optimization', icon: SlidersHorizontal, group: 'Evaluate' },
]

export default function Shell() {
  const { connected, health, error } = useConnection()
  const [open, setOpen] = useState(false)
  const groups = [...new Set(NAV.map((n) => n.group))]
  const providers = health ? Object.entries(health.providers) : []

  const sidebar = (
    <nav className="flex h-full flex-col gap-5 p-4">
      <div className="flex items-center gap-2.5 px-1">
        <div className="grid h-8 w-8 place-items-center rounded-lg bg-accent text-bg"><Activity className="h-4 w-4" strokeWidth={3} /></div>
        <div><div className="text-sm font-semibold leading-none">NeuroRoute</div><div className="mt-1 text-[10px] uppercase tracking-widest text-dim">Inference OS</div></div>
      </div>
      {groups.map((g) => (
        <div key={g}>
          <div className="label mb-1.5 px-2">{g}</div>
          <div className="flex flex-col gap-0.5">
            {NAV.filter((n) => n.group === g).map((n) => (
              <NavLink key={n.to} to={n.to} end={n.to === '/'} onClick={() => setOpen(false)}
                className={({ isActive }) => cn('flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition', isActive ? 'bg-panel2 text-ink shadow-[inset_2px_0_0_#34d399]' : 'text-mute hover:bg-panel hover:text-ink')}>
                <n.icon className="h-4 w-4" />{n.label}
              </NavLink>
            ))}
          </div>
        </div>
      ))}
      <div className="mt-auto card p-3">
        <div className="label mb-2">Providers</div>
        {connected === false || !health ? <div className="text-xs text-mute">{connected === null ? 'Connecting…' : 'Unknown (offline)'}</div> : (
          <ul className="space-y-1.5">
            {Object.entries(health.providers).map(([k, v]) => (
              <li key={k} className="flex items-center justify-between text-xs" title={v.reason}>
                <span className="flex items-center gap-1.5"><Cpu className="h-3 w-3 text-dim" />{k}</span>
                <span className={v.available ? 'text-accent' : 'text-rose'}>{v.available ? 'online' : 'offline'}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 border-r border-line bg-panel/60 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden"><div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} /><aside className="relative h-full w-64 border-r border-line bg-panel">{sidebar}</aside></div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-line bg-bg/70 px-4 backdrop-blur">
          <div className="flex items-center gap-3">
            <button className="btn !p-2 lg:hidden" onClick={() => setOpen(!open)} aria-label="Menu">{open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}</button>
            <div className="flex items-center gap-2 text-sm">
              <span className={cn('h-2 w-2 rounded-full', connected ? 'bg-accent' : connected === false ? 'bg-rose' : 'bg-amber animate-pulse')} />
              <span className="text-mute">{connected ? 'Backend connected' : connected === false ? 'Backend offline' : 'Connecting…'}</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {health?.mock_mode && <Badge tone="warn">MOCK MODE · canned responses, not real inference</Badge>}
            {health && <Badge tone={health.search_configured ? 'good' : 'neutral'}>search {health.search_configured ? 'on' : 'off'}</Badge>}
            {health && <Badge tone="neutral">retriever: {health.retriever}</Badge>}
            <span className="hidden text-xs text-dim md:inline">{providers.filter(([, v]) => v.available).length}/{providers.length} models up</span>
          </div>
        </header>
        {connected === false && <Disconnected error={error} />}
        <main className="min-h-0 flex-1 overflow-y-auto p-4 md:p-6"><Outlet /></main>
      </div>
    </div>
  )
}
