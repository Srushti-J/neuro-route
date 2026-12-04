import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { FlaskConical, Play } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { Badge, Card, ChartTip, Empty, ErrorBox, Loading, Meter, PageHeader, Segmented } from '../components/ui'
import { COLORS, fmtCost, fmtNum, fmtPct, fmtSec, fmtSigned, fmtTime } from '../utils/format'
import type { BenchAgg, Mode } from '../types/api'

const MODES: { v: Mode; label: string }[] = [{ v: 'ECONOMY', label: 'Economy' }, { v: 'BALANCED', label: 'Balanced' }, { v: 'QUALITY', label: 'Quality' }, { v: 'LOW_LATENCY', label: 'Low latency' }]
const CATS = ['general', 'summarization', 'code', 'math', 'document']

function Delta({ label, v, lowerBetter = true }: { label: string; v: number | null; lowerBetter?: boolean }) {
  const good = v != null && v > 0
  const bad = v != null && v < 0
  return (
    <div className="card px-4 py-3">
      <div className="label">{label}</div>
      <div className={`mt-1 font-mono text-2xl font-semibold ${good ? 'text-accent' : bad ? 'text-rose' : 'text-mute'}`}>{fmtSigned(v)}</div>
      <div className="text-[11px] text-dim">{lowerBetter ? 'positive = NeuroRoute lower (better)' : 'positive = NeuroRoute higher (better)'}</div>
    </div>
  )
}

export default function Benchmark() {
  const [mode, setMode] = useState<Mode>('BALANCED')
  const [trials, setTrials] = useState(1)
  const [limit, setLimit] = useState<number | ''>('')
  const [cats, setCats] = useState<string[]>([])
  const [err, setErr] = useState<string | null>(null)
  const res = useAsync(api.benchResults, [], 1500)
  const d = res.data
  const running = !!d?.progress?.running
  const R = d?.results && !d.results.error ? d.results : null

  const start = async () => {
    setErr(null)
    try { await api.benchRun({ mode, trials, limit: limit === '' ? null : limit, categories: cats.length ? cats : null }); res.reload() }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
  }
  const pair = (k: keyof BenchAgg, label: string) => R ? { name: label, Fixed: Number(R.fixed[k]), NeuroRoute: Number(R.neuroroute[k]) } : null
  const charts = R ? [pair('quality', 'Quality (0–1)'), pair('latency_s', 'Latency (s)'), pair('tokens', 'Tokens / query'), pair('cost_usd', 'Cost (USD)'), pair('success_rate', 'Task success'), pair('escalation_rate', 'Escalation rate')] : []
  const pct = d?.progress && d.progress.total ? d.progress.done / d.progress.total : 0

  return (
    <div className="space-y-5">
      <PageHeader title="Benchmark Center" sub="Fixed advanced-model pipeline vs NeuroRoute on the same 30 reproducible queries, same budgets, same objective scorer." />
      {d?.mock_mode && <div className="rounded-xl border border-amber/40 bg-amber/10 p-3 text-sm text-amber">Backend is in MOCK MODE. Benchmark numbers come from canned responses and are NOT evidence of real performance.</div>}

      <Card title="Run configuration">
        <div className="grid gap-4 md:grid-cols-4">
          <div className="md:col-span-2"><div className="label mb-1.5">NeuroRoute mode</div><Segmented value={mode} options={MODES} onChange={setMode} /></div>
          <label className="text-xs text-mute">Trials per query<input type="number" min={1} max={5} className="input mt-1" value={trials} onChange={(e) => setTrials(Math.max(1, Math.min(5, Number(e.target.value))))} /></label>
          <label className="text-xs text-mute">Query limit (blank = all 30)<input type="number" min={1} className="input mt-1" value={limit} onChange={(e) => setLimit(e.target.value === '' ? '' : Number(e.target.value))} /></label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-1.5"><span className="label mr-1">Categories</span>{CATS.map((c) => <button key={c} onClick={() => setCats(cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c])} className={`chip transition ${cats.includes(c) ? '!border-accent/60 !text-accent' : ''}`}>{c}</button>)}<span className="text-xs text-dim">(none selected = all)</span></div>
        <div className="mt-4 flex items-center gap-3">
          <button className="btn btn-primary" disabled={running} onClick={start}><Play className="h-4 w-4" />{running ? 'Running…' : 'Run benchmark'}</button>
          {running && d?.progress && <div className="flex-1 max-w-md"><Meter value={pct} tone="sky" /><div className="mt-1 text-xs text-mute">{d.progress.done}/{d.progress.total} executions</div></div>}
        </div>
        {err && <div className="mt-3"><ErrorBox error={err} /></div>}
      </Card>

      {res.loading && !d ? <Loading /> : res.error && !d ? <ErrorBox error={res.error} onRetry={res.reload} /> : d?.results?.error ? <ErrorBox error={d.results.error} /> : !R ? (
        <Card><Empty title="No benchmark has been run" hint="Results appear here only after you run one against your live providers." icon={<FlaskConical className="h-6 w-6" />} /></Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Delta label="Latency change" v={R.summary.latency_reduction_pct} />
            <Delta label="Token change" v={R.summary.token_reduction_pct} />
            <Delta label="Cost change" v={R.summary.cost_reduction_pct} />
            <Delta label="Quality change" v={R.summary.quality_change_pct} lowerBetter={false} />
            <Delta label="Success change" v={R.summary.success_rate_change_pct} lowerBetter={false} />
          </div>
          <div className="text-xs text-dim">{R.summary.note} Fixed model: {R.fixed_model}. {R.queries} queries × {R.trials} trial(s). Token counts flagged “est.” in rows when providers did not report usage.</div>

          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {charts.map((c) => c && (
              <Card key={c.name} title={c.name}><div className="h-40"><ResponsiveContainer><BarChart data={[c]} margin={{ left: -15 }}>
                <CartesianGrid stroke="#1a212b" vertical={false} /><XAxis dataKey="name" hide /><YAxis stroke="#5d6877" fontSize={11} /><Tooltip {...ChartTip} /><Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Fixed" fill={COLORS.mute} radius={[4, 4, 0, 0]} /><Bar dataKey="NeuroRoute" fill={COLORS.accent} radius={[4, 4, 0, 0]} />
              </BarChart></ResponsiveContainer></div></Card>
            ))}
          </div>

          <Card title="Side-by-side aggregate" pad={false}>
            <table className="w-full"><thead><tr><th className="th">Metric</th><th className="th">Fixed</th><th className="th">NeuroRoute</th></tr></thead><tbody>
              {([['Quality', (a: BenchAgg) => a.quality.toFixed(3)], ['Avg latency', (a: BenchAgg) => fmtSec(a.latency_s)], ['Avg tokens', (a: BenchAgg) => fmtNum(a.tokens, 0)], ['Avg cost', (a: BenchAgg) => fmtCost(a.cost_usd)], ['Task success', (a: BenchAgg) => fmtPct(a.success_rate)], ['Verified / partial', (a: BenchAgg) => fmtPct(a.verified_rate)], ['Escalation rate', (a: BenchAgg) => fmtPct(a.escalation_rate)]] as [string, (a: BenchAgg) => string][]).map(([l, f]) => <tr key={l} className="border-t border-line"><td className="td">{l}</td><td className="td font-mono">{f(R.fixed)}</td><td className="td font-mono">{f(R.neuroroute)}</td></tr>)}
            </tbody></table>
          </Card>

          <Card title="By category" pad={false}><div className="overflow-x-auto"><table className="w-full min-w-[640px]"><thead><tr><th className="th">Category</th><th className="th">Quality F / N</th><th className="th">Latency F / N</th><th className="th">Cost F / N</th><th className="th">Success F / N</th></tr></thead><tbody>
            {Object.entries(R.by_category).map(([c, v]) => <tr key={c} className="border-t border-line"><td className="td">{c}</td><td className="td font-mono">{v.fixed.quality?.toFixed(2)} / {v.neuroroute.quality?.toFixed(2)}</td><td className="td font-mono">{fmtSec(v.fixed.latency_s)} / {fmtSec(v.neuroroute.latency_s)}</td><td className="td font-mono">{fmtCost(v.fixed.cost_usd)} / {fmtCost(v.neuroroute.cost_usd)}</td><td className="td font-mono">{fmtPct(v.fixed.success_rate)} / {fmtPct(v.neuroroute.success_rate)}</td></tr>)}
          </tbody></table></div></Card>

          <Card title="Individual results" pad={false}><div className="max-h-96 overflow-auto"><table className="w-full min-w-[760px]"><thead className="sticky top-0 bg-panel"><tr><th className="th">Query</th><th className="th">Trial</th><th className="th">Pipeline</th><th className="th">Quality</th><th className="th">Latency</th><th className="th">Tokens</th><th className="th">Cost</th><th className="th">Models</th></tr></thead><tbody>
            {R.rows.map((r, i) => <tr key={i} className="border-t border-line"><td className="td font-mono">{r.id}</td><td className="td">{r.trial + 1}</td><td className="td"><Badge tone={r.pipeline === 'fixed' ? 'neutral' : 'good'}>{r.pipeline}</Badge></td><td className="td font-mono">{r.quality.toFixed(2)}</td><td className="td font-mono">{fmtSec(r.latency_s)}</td><td className="td font-mono">{r.tokens}{r.tokens_estimated ? ' est.' : ''}</td><td className="td font-mono">{fmtCost(r.cost_usd)}</td><td className="td text-xs text-mute">{r.models.join(', ') || '—'}{r.escalated && <Badge tone="warn"> esc</Badge>}</td></tr>)}
          </tbody></table></div></Card>
        </>
      )}

      <Card title="Benchmark history (this server session)" pad={false}>
        {d?.history?.length ? <table className="w-full"><thead><tr><th className="th">When</th><th className="th">Mode</th><th className="th">Queries×trials</th><th className="th">Latency Δ</th><th className="th">Tokens Δ</th><th className="th">Cost Δ</th><th className="th">Quality Δ</th><th className="th"></th></tr></thead><tbody>
          {[...d.history].reverse().map((h, i) => <tr key={i} className="border-t border-line"><td className="td">{fmtTime(h.ts)}</td><td className="td">{h.mode}</td><td className="td">{h.queries}×{h.trials}</td><td className="td font-mono">{fmtSigned(h.summary.latency_reduction_pct)}</td><td className="td font-mono">{fmtSigned(h.summary.token_reduction_pct)}</td><td className="td font-mono">{fmtSigned(h.summary.cost_reduction_pct)}</td><td className="td font-mono">{fmtSigned(h.summary.quality_change_pct)}</td><td className="td">{h.mock_mode && <Badge tone="warn">MOCK</Badge>}</td></tr>)}
        </tbody></table> : <Empty title="No runs yet" hint="History is kept in memory and resets when the backend restarts." />}
      </Card>
    </div>
  )
}
