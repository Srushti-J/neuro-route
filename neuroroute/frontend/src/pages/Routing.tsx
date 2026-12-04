import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { GitBranch, X, Check } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { useCurrent } from '../hooks/useCurrent'
import { Badge, Card, ChartTip, Empty, ErrorBox, Loading, Meter, PageHeader, levelTone, verifTone } from '../components/ui'
import { COLORS, fmtSec } from '../utils/format'
import type { ExecutionResponse } from '../types/api'

export default function Routing() {
  const { id, setId } = useCurrent()
  const hist = useAsync(() => api.history(50), [], 6000)
  const sel = id ?? hist.data?.[0]?.request_id ?? null
  const ex = useAsync<ExecutionResponse | null>(() => (sel ? api.execution(sel) : Promise.resolve(null)), [sel])
  const r = ex.data && ex.data.status === 'completed' ? ex.data : null

  return (
    <div className="space-y-5">
      <PageHeader title="Routing Intelligence" sub="Why each decision was made: complexity drivers, risk, selected and rejected options, and confidence factors."
        right={<select className="input !w-72" value={sel ?? ''} onChange={(e) => setId(e.target.value)}>{(hist.data ?? []).map((h) => <option key={h.request_id} value={h.request_id}>{h.question.slice(0, 50)} · {h.pipeline}</option>)}</select>} />
      {hist.loading && !hist.data ? <Loading /> : hist.error && !hist.data ? <ErrorBox error={hist.error} onRetry={hist.reload} /> :
        !sel ? <Card><Empty title="No routing decisions yet" hint="Run a request to see its routing analysis." icon={<GitBranch className="h-6 w-6" />} /></Card> :
          ex.loading && !r ? <Loading /> : ex.error ? <ErrorBox error={ex.error} onRetry={ex.reload} /> : !r ? <Card><Empty title="Execution still running" hint="Reload in a moment." /></Card> : (
            <>
              <div className="grid gap-4 xl:grid-cols-3">
                <Card title="Complexity analysis" right={<Badge tone={levelTone(r.complexity.category)}>{r.complexity.category} · {r.complexity.score}/100</Badge>}>
                  <p className="text-sm text-mute">{r.complexity.explanation}</p>
                  {r.complexity.factors && <div className="mt-3 h-48"><ResponsiveContainer><BarChart layout="vertical" margin={{ left: 30 }} data={Object.entries(r.complexity.factors).filter(([, v]) => v > 0).map(([name, value]) => ({ name, value: Number(value.toFixed(1)) }))}>
                    <CartesianGrid stroke="#1a212b" horizontal={false} /><XAxis type="number" stroke="#5d6877" fontSize={11} /><YAxis type="category" dataKey="name" width={90} stroke="#5d6877" fontSize={11} /><Tooltip {...ChartTip} /><Bar dataKey="value" fill={COLORS.violet} radius={[0, 4, 4, 0]} /></BarChart></ResponsiveContainer></div>}
                  {r.analysis && <div className="mt-3 flex flex-wrap gap-1.5"><span className="chip">task: {r.analysis.category}</span><span className="chip">{r.analysis.subtasks} subtask(s)</span><span className="chip">intent: {r.analysis.intent}</span>{r.analysis.signals.map((s) => <span key={s} className="chip">{s}</span>)}</div>}
                </Card>
                <Card title="Risk assessment (independent)" right={<Badge tone={levelTone(r.risk.level)}>{r.risk.level}</Badge>}>
                  <p className="text-sm text-mute">{r.risk.explanation}</p>
                  {r.risk.domains.length > 0 && <div className="mt-3 flex gap-1.5">{r.risk.domains.map((d) => <Badge key={d} tone="warn">{d}</Badge>)}</div>}
                  <div className="mt-4 text-xs text-dim">Risk raises the quality floor and forces verification regardless of how short or simple the query is.</div>
                </Card>
                <Card title="Confidence evaluation" right={r.confidence && <Badge tone={verifTone(r.confidence.status)}>{r.confidence.status}</Badge>}>
                  {r.confidence ? (<>
                    <div className="font-mono text-3xl">{r.confidence.score.toFixed(2)}</div>
                    <div className="mt-3 space-y-2">{Object.entries(r.confidence.components).map(([k, v]) => <div key={k}><div className="flex justify-between text-xs"><span>{k} <span className="text-dim">(w {r.confidence!.weights[k]?.toFixed(2)})</span></span><span className="font-mono">{v.toFixed(2)}</span></div><Meter value={v} tone={v >= 0.7 ? 'accent' : v >= 0.4 ? 'amber' : 'rose'} /></div>)}</div>
                    {r.confidence.issues.length > 0 && <ul className="mt-3 list-disc pl-5 text-xs text-amber">{r.confidence.issues.map((i, k) => <li key={k}>{i}</li>)}</ul>}
                    <div className="mt-3 text-[11px] text-dim">{r.confidence.note}</div>
                  </>) : <div className="text-sm text-mute">No confidence evaluation (execution failed before generation).</div>}
                </Card>
              </div>

              {r.route && (
                <div className="grid gap-4 xl:grid-cols-2">
                  <Card title="Routing decision" right={<Badge tone="violet">{r.mode}</Badge>}>
                    <div className="mb-3 font-mono text-sm text-accent">{r.route.pathway}</div>
                    <ul className="space-y-2 text-sm">{r.route.reasons.map((x, i) => <li key={i} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-accent" /><span className="text-ink/85">{x}</span></li>)}</ul>
                    {r.route.optimizer_note && <div className="mt-3 rounded-lg border border-violet/30 bg-violet/5 p-2 text-xs text-violet">Adaptive policy: {r.route.optimizer_note}</div>}
                  </Card>
                  <Card title="Rejected alternatives">
                    {Object.keys(r.route.rejected).length ? <ul className="space-y-2 text-sm">{Object.entries(r.route.rejected).map(([k, v]) => <li key={k} className="flex gap-2"><X className="mt-0.5 h-4 w-4 shrink-0 text-rose" /><span><b className="font-mono">{k}</b> <span className="text-mute">— {v}</span></span></li>)}</ul> : <div className="text-sm text-mute">Nothing was rejected.</div>}
                  </Card>
                </div>
              )}

              <Card title="Escalations, fallbacks & termination">
                {r.escalations.length ? <div className="space-y-2">{r.escalations.map((e, i) => <div key={i} className="rounded-lg border border-amber/30 bg-amber/5 p-3 text-sm"><Badge tone="warn">{e.type}</Badge> <span className="font-mono">{e.from} → {e.to}</span>{e.confidence != null && <span className="text-mute"> · confidence {e.confidence.toFixed(2)}</span>}<div className="mt-1 text-xs text-mute">{e.reason}</div></div>)}</div> : <div className="text-sm text-mute">No escalation was needed.</div>}
                <div className="mt-3 text-sm"><span className="text-dim">Termination:</span> {r.termination_reason}</div>
                <div className="mt-1 text-xs text-dim">Latency {fmtSec(r.latency_s)} · {r.model_calls.length} model call(s)</div>
              </Card>
            </>
          )}
    </div>
  )
}
