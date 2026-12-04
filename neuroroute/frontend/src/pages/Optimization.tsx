import { useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { SlidersHorizontal } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { Badge, Card, ChartTip, Empty, ErrorBox, Loading, Meter, PageHeader, Stat } from '../components/ui'
import { COLORS, fmtCost, fmtSec, modelColor } from '../utils/format'

export default function Optimization() {
  const st = useAsync(api.optStatus, [], 4000)
  const [err, setErr] = useState<string | null>(null)
  const toggle = async (on: boolean) => { try { await api.optToggle(on); st.reload() } catch (e) { setErr(e instanceof Error ? e.message : String(e)) } }
  const s = st.data

  if (st.loading && !s) return <Loading />
  if (st.error && !s) return <ErrorBox error={st.error} onRetry={st.reload} />
  if (!s) return null
  const hist = s.history.map((h, i) => ({ i: i + 1, reward: h.reward, model: h.model, adaptive: h.adaptive }))
  const cmp = (label: string, a: number | null, b: number | null, f: (n: number | null) => string) => (
    <tr className="border-t border-line"><td className="td">{label}</td><td className="td font-mono">{a == null ? '—' : f(a)}</td><td className="td font-mono">{b == null ? '—' : f(b)}</td></tr>
  )

  return (
    <div className="space-y-5">
      <PageHeader title="Optimization Center" sub="Contextual scoring over real outcomes. The adaptive policy changes nothing until enough observations exist."
        right={<button className={`btn ${s.enabled ? 'border-accent/50 text-accent' : ''}`} onClick={() => toggle(!s.enabled)}>Adaptive optimization: {s.enabled ? 'ON' : 'OFF'}</button>} />
      {err && <ErrorBox error={err} />}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Observations" value={s.observations} sub={`min ${s.min_observations} per model per context`} />
        <Stat label="Successful" value={s.successful} sub={s.observations ? `${((s.successful / s.observations) * 100).toFixed(0)}%` : undefined} />
        <Stat label="Mean reward" value={s.mean_reward != null ? s.mean_reward.toFixed(3) : '—'} sub="success, verification, latency, cost" />
        <Stat label="Policy" value={s.enabled ? 'Adaptive' : 'Baseline'} tone={s.enabled ? 'good' : undefined} />
      </div>

      {s.observations === 0 ? <Card><Empty title="No observations yet" hint={s.message ?? ''} icon={<SlidersHorizontal className="h-6 w-6" />} /></Card> : (
        <>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Reward history (latest 200)" className="xl:col-span-2">
              <div className="h-60"><ResponsiveContainer><LineChart data={hist} margin={{ left: -15 }}><CartesianGrid stroke="#1a212b" vertical={false} /><XAxis dataKey="i" stroke="#5d6877" fontSize={11} /><YAxis domain={[0, 1]} stroke="#5d6877" fontSize={11} />
                <Tooltip {...ChartTip} formatter={(v: number, _n, p) => [`${v.toFixed(3)} (${p.payload.model}${p.payload.adaptive ? ', adaptive' : ''})`, 'reward']} />
                <Line type="monotone" dataKey="reward" stroke={COLORS.accent} strokeWidth={2} dot={{ r: 2 }} /></LineChart></ResponsiveContainer></div>
            </Card>
            <Card title="Baseline vs adaptive" pad={false}>
              <table className="w-full"><thead><tr><th className="th"></th><th className="th">Baseline (n={s.baseline.n})</th><th className="th">Adaptive (n={s.adaptive.n})</th></tr></thead><tbody>
                {cmp('Mean reward', s.baseline.mean_reward, s.adaptive.mean_reward, (n) => (n ?? 0).toFixed(3))}
                {cmp('Avg latency', s.baseline.avg_latency_s, s.adaptive.avg_latency_s, (n) => fmtSec(n))}
                {cmp('Avg API cost', s.baseline.avg_cost_usd, s.adaptive.avg_cost_usd, (n) => fmtCost(n))}
              </tbody></table>
              <div className="border-t border-line p-3 text-xs text-dim">{s.adaptive.n === 0 ? 'No request has yet been routed by an adaptive override, so no improvement can be claimed.' : 'Small samples are noisy; treat differences with caution.'}</div>
            </Card>
          </div>
          <Card title="Recommended pathways">
            {s.recommendations.length ? <div className="space-y-2">{s.recommendations.map((r, i) => (
              <div key={i} className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-bg/50 p-3 text-sm">
                {Object.entries(r.context).map(([k, v]) => <span key={k} className="chip">{k}: {v}</span>)}<span className="text-dim">→</span>
                <span className="font-mono" style={{ color: modelColor(r.recommended_model) }}>{r.recommended_model}</span>
                <span className="text-xs text-mute">mean reward {r.mean_reward.toFixed(2)} over {r.observations} obs</span></div>))}</div>
              : <div className="text-sm text-mute">No context has ≥{s.min_observations} observations on at least two models yet, so no recommendation is made.</div>}
          </Card>
          <Card title="Learning progress">
            <div className="mb-1 flex justify-between text-xs text-mute"><span>Observations toward first possible override</span><span>{Math.min(s.observations, s.min_observations * 2)}/{s.min_observations * 2}</span></div>
            <Meter value={Math.min(1, s.observations / (s.min_observations * 2))} tone="violet" />
            <div className="mt-3 text-xs text-dim">Feedback (👍/👎 in the Playground) adjusts each request’s reward by ±0.2. Overrides apply only among models the router already deemed eligible, so safety and budget constraints always hold. <Badge>reward = 0.45·success + 0.25·verification + 0.15·latency + 0.15·cost</Badge></div>
          </Card>
        </>
      )}
    </div>
  )
}
