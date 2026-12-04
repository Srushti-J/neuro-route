import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Area, AreaChart } from 'recharts'
import { Sparkles } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { Badge, Card, ChartTip, Empty, ErrorBox, Loading, Meter, PageHeader, Stat, levelTone, verifTone } from '../components/ui'
import { COLORS, compact, fmtCost, fmtNum, fmtPct, fmtSec, fmtTime, modelColor } from '../utils/format'
import { useCurrent } from '../hooks/useCurrent'
import { useNavigate } from 'react-router-dom'

const entries = (o?: Record<string, number>) => Object.entries(o ?? {}).map(([name, value]) => ({ name, value }))
const axis = { stroke: '#5d6877', fontSize: 11, tickLine: false, axisLine: false } as const

export default function Overview() {
  const ov = useAsync(api.overview, [], 4000)
  const perf = useAsync(api.performance, [], 4000)
  const hist = useAsync(() => api.history(8), [], 4000)
  const health = useAsync(api.health, [], 5000)
  const { setId } = useCurrent()
  const nav = useNavigate()

  if (ov.loading && !ov.data) return <Loading />
  if (ov.error && !ov.data) return <ErrorBox error={ov.error} onRetry={ov.reload} />
  const o = ov.data!

  const stats = !o.empty && (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      <Stat label="Requests" value={fmtNum(o.total_requests)} sub="NeuroRoute pipeline" />
      <Stat label="Avg latency" value={fmtSec(o.avg_latency_s)} />
      <Stat label="Avg confidence" value={o.avg_confidence != null ? o.avg_confidence.toFixed(2) : '—'} sub="heuristic, uncalibrated" />
      <Stat label="Tokens" value={compact(o.total_tokens ?? 0)} sub="provider-reported or flagged est." />
      <Stat label="API cost" value={fmtCost(o.total_cost_usd)} sub="local models: no spend" />
      <Stat label="Success rate" value={fmtPct(o.success_rate)} tone={(o.success_rate ?? 0) >= 0.8 ? 'good' : 'warn'} sub={`${fmtPct(o.escalation_rate)} escalated · ${fmtPct(o.fallback_rate)} had model failures`} />
    </div>
  )

  const series = (o.series ?? []).map((s, i) => ({ i: i + 1, latency: s.latency_s, tokens: s.tokens, t: fmtTime(s.created_at) }))
  const perfRows = Object.entries(perf.data?.models ?? {}).map(([k, v]) => ({ name: k, latency: Math.round(v.avg_latency_ms), calls: v.calls, failures: v.failures, reliability: v.reliability }))

  return (
    <div className="space-y-5">
      <PageHeader title="Overview" sub="Live metrics computed from real recorded executions." right={<Link to="/playground" className="btn btn-primary"><Sparkles className="h-4 w-4" />New request</Link>} />

      <Card title="System health" right={health.data?.mock_mode ? <Badge tone="warn">MOCK MODE</Badge> : undefined}>
        {health.data ? (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            {Object.entries(health.data.providers).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-line bg-bg/50 p-3" title={v.reason}>
                <div className="flex items-center justify-between"><span className="font-mono text-sm">{k}</span><Badge tone={v.available ? 'good' : 'bad'}>{v.available ? 'available' : 'unavailable'}</Badge></div>
                {!v.available && <div className="mt-1.5 line-clamp-2 text-xs text-mute">{v.reason || 'health check failed'}</div>}
              </div>
            ))}
            <div className="rounded-lg border border-line bg-bg/50 p-3"><div className="flex items-center justify-between"><span className="font-mono text-sm">web search</span><Badge tone={health.data.search_configured ? 'good' : 'neutral'}>{health.data.search_configured ? 'configured' : 'not configured'}</Badge></div></div>
          </div>
        ) : health.error ? <ErrorBox error={health.error} onRetry={health.reload} /> : <Loading />}
      </Card>

      {o.empty ? (
        <Card><Empty title="No executions yet" hint={<>{o.message} Charts here populate only from real runs.</>} icon={<Sparkles className="h-6 w-6" />} /></Card>
      ) : (
        <>
          {stats}
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Latency per request (s)" className="xl:col-span-2">
              <div className="h-56"><ResponsiveContainer><LineChart data={series} margin={{ left: -15, right: 8, top: 5 }}>
                <CartesianGrid stroke="#1a212b" vertical={false} /><XAxis dataKey="i" {...axis} /><YAxis {...axis} />
                <Tooltip {...ChartTip} formatter={(v: number) => [`${v.toFixed(2)} s`, 'latency']} labelFormatter={(l) => `Request #${l}`} />
                <Line type="monotone" dataKey="latency" stroke={COLORS.accent} strokeWidth={2} dot={{ r: 2 }} />
              </LineChart></ResponsiveContainer></div>
            </Card>
            <Card title="Requests by complexity">
              <div className="h-56"><ResponsiveContainer><BarChart data={entries(o.by_complexity)} margin={{ left: -20 }}>
                <CartesianGrid stroke="#1a212b" vertical={false} /><XAxis dataKey="name" {...axis} /><YAxis allowDecimals={false} {...axis} />
                <Tooltip {...ChartTip} />
                <Bar dataKey="value" radius={[4, 4, 0, 0]}>{entries(o.by_complexity).map((e) => <Cell key={e.name} fill={e.name === 'HIGH' ? COLORS.rose : e.name === 'MEDIUM' ? COLORS.amber : COLORS.accent} />)}</Bar>
              </BarChart></ResponsiveContainer></div>
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Token consumption per request">
              <div className="h-52"><ResponsiveContainer><AreaChart data={series} margin={{ left: -10 }}>
                <CartesianGrid stroke="#1a212b" vertical={false} /><XAxis dataKey="i" {...axis} /><YAxis {...axis} tickFormatter={compact} />
                <Tooltip {...ChartTip} /><Area type="monotone" dataKey="tokens" stroke={COLORS.violet} fill={COLORS.violet} fillOpacity={0.18} />
              </AreaChart></ResponsiveContainer></div>
            </Card>
            <Card title="Model utilization (calls used)">
              <div className="h-52"><ResponsiveContainer><BarChart data={entries(o.model_usage)} layout="vertical" margin={{ left: 20 }}>
                <XAxis type="number" allowDecimals={false} {...axis} /><YAxis type="category" dataKey="name" width={130} {...axis} />
                <Tooltip {...ChartTip} /><Bar dataKey="value" radius={[0, 4, 4, 0]}>{entries(o.model_usage).map((e) => <Cell key={e.name} fill={modelColor(e.name)} />)}</Bar>
              </BarChart></ResponsiveContainer></div>
            </Card>
            <Card title="Routing distribution (pathways)">
              <div className="space-y-2.5">
                {entries(o.routing_distribution).sort((a, b) => b.value - a.value).map((r) => (
                  <div key={r.name}><div className="mb-1 flex justify-between text-xs"><span className="truncate font-mono text-ink/80" title={r.name}>{r.name}</span><span className="text-mute">{r.value} · {fmtPct(r.value / (o.total_requests || 1))}</span></div><Meter value={r.value / (o.total_requests || 1)} tone="violet" /></div>
                ))}
              </div>
            </Card>
          </div>

          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Model performance (observed)" className="xl:col-span-2">
              {perfRows.length ? (
                <table className="w-full"><thead><tr><th className="th">Model</th><th className="th">Avg latency</th><th className="th">Calls</th><th className="th">Failures</th><th className="th">Reliability</th></tr></thead>
                  <tbody>{perfRows.map((r) => <tr key={r.name} className="border-t border-line"><td className="td font-mono">{r.name}</td><td className="td">{r.calls ? `${r.latency} ms` : <span className="text-dim">no calls yet (prior {r.latency} ms)</span>}</td><td className="td">{r.calls}</td><td className="td">{r.failures}</td><td className="td">{r.calls ? fmtPct(r.reliability) : '—'}</td></tr>)}</tbody></table>
              ) : <Empty title="No model stats" />}
            </Card>
            <Card title="Tool usage & escalation">
              <div className="space-y-3 text-sm">
                {entries(o.tool_usage).length ? entries(o.tool_usage).map((t) => <div key={t.name} className="flex justify-between"><span className="font-mono">{t.name}</span><span className="text-mute">{t.value}×</span></div>) : <div className="text-mute">No tools invoked yet.</div>}
                <div className="border-t border-line pt-3"><div className="mb-1 flex justify-between text-xs"><span>Escalation frequency (confidence-driven)</span><span>{fmtPct(o.escalation_rate)}</span></div><Meter value={o.escalation_rate ?? 0} tone="amber" /></div>
                <div><div className="mb-1 flex justify-between text-xs"><span>Requests with model failures (fallback)</span><span>{fmtPct(o.fallback_rate)}</span></div><Meter value={o.fallback_rate ?? 0} tone="rose" /></div>
                <div><div className="mb-1 flex justify-between text-xs"><span>Verification success</span><span>{fmtPct(o.verification_rate)}</span></div><Meter value={o.verification_rate ?? 0} tone="sky" /></div>
              </div>
            </Card>
          </div>
        </>
      )}

      <Card title="Recent executions" pad={false}>
        {hist.data && hist.data.length ? (
          <div className="overflow-x-auto"><table className="w-full min-w-[720px]"><thead><tr><th className="th">Query</th><th className="th">Complexity</th><th className="th">Risk</th><th className="th">Pathway</th><th className="th">Conf.</th><th className="th">Latency</th><th className="th">Result</th></tr></thead>
            <tbody>{hist.data.map((h) => (
              <tr key={h.request_id} className="cursor-pointer border-t border-line hover:bg-panel2/60" onClick={() => { setId(h.request_id); nav('/graph') }}>
                <td className="td max-w-[280px] truncate" title={h.question}>{h.question}</td>
                <td className="td"><Badge tone={levelTone(h.complexity.category)}>{h.complexity.category} {h.complexity.score}</Badge></td>
                <td className="td"><Badge tone={levelTone(h.risk.level)}>{h.risk.level}</Badge></td>
                <td className="td font-mono text-xs">{h.route?.pathway ?? '—'}</td>
                <td className="td font-mono">{h.confidence?.toFixed(2) ?? '—'}</td>
                <td className="td font-mono">{fmtSec(h.latency_s)}</td>
                <td className="td"><Badge tone={h.success ? 'good' : 'bad'}>{h.success ? 'ok' : 'uncertain/failed'}</Badge>{h.escalations.length > 0 && <span className="ml-1"><Badge tone="warn">escalated</Badge></span>}</td>
              </tr>))}</tbody></table></div>
        ) : <Empty title="Nothing here yet" hint="Executions appear after you run a request." />}
      </Card>
    </div>
  )
}
