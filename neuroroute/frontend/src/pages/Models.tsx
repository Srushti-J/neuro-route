import { RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { Badge, Card, Empty, ErrorBox, Loading, Meter, PageHeader } from '../components/ui'
import { fmtMs, fmtNum, fmtPct, modelColor } from '../utils/format'

export default function Models() {
  const models = useAsync(api.models, [], 6000)
  const [checking, setChecking] = useState(false)
  const [hErr, setHErr] = useState<string | null>(null)

  const recheck = async () => {
    setChecking(true); setHErr(null)
    try { await api.modelsHealth(); models.reload() } catch (e) { setHErr(e instanceof Error ? e.message : String(e)) } finally { setChecking(false) }
  }
  const toggle = async (key: string, v: boolean) => { try { await api.setPreference(key, v); models.reload() } catch (e) { setHErr(e instanceof Error ? e.message : String(e)) } }

  return (
    <div className="space-y-5">
      <PageHeader title="Model Registry" sub="Capabilities, availability and observed performance. Latency is a prior until a model has actually been called."
        right={<button className="btn" onClick={recheck} disabled={checking}><RefreshCw className={`h-4 w-4 ${checking ? 'animate-spin' : ''}`} />Re-run health checks</button>} />
      {hErr && <ErrorBox error={hErr} />}
      {models.loading && !models.data ? <Loading /> : models.error && !models.data ? <ErrorBox error={models.error} onRetry={models.reload} /> :
        !models.data?.length ? <Card><Empty title="No models registered" /></Card> : (
          <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            {models.data.map((m) => (
              <Card key={m.key} title={<span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: modelColor(m.key) }} />{m.key}</span>}
                right={<Badge tone={m.available ? 'good' : 'bad'}>{m.available ? 'available' : 'unavailable'}</Badge>}>
                <div className="font-mono text-xs text-mute">{m.provider}/{m.model_id}</div>
                {!m.available && <div className="mt-2 rounded-lg border border-rose/30 bg-rose/5 p-2 text-xs text-rose">{m.unavailable_reason || 'health check failed'}</div>}
                <div className="mt-3 flex flex-wrap gap-1.5">{m.capabilities.map((c) => <span key={c} className="chip">{c}</span>)}</div>
                <div className="mt-4 space-y-2">
                  <div className="label">Quality prior (configured, not measured)</div>
                  {Object.entries(m.quality_prior).map(([k, v]) => <div key={k} className="flex items-center gap-2 text-xs"><span className="w-16 text-mute">{k}</span><div className="flex-1"><Meter value={v} tone="violet" /></div><span className="w-8 text-right font-mono">{v.toFixed(2)}</span></div>)}
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                  <div><dt className="label">Avg latency</dt><dd className="font-mono">{fmtMs(m.avg_latency_ms)} {m.calls === 0 && <span className="text-dim">(prior)</span>}</dd></div>
                  <div><dt className="label">Calls / failures</dt><dd className="font-mono">{m.calls} / {m.failures}</dd></div>
                  <div><dt className="label">Reliability</dt><dd className="font-mono">{m.calls ? fmtPct(m.reliability) : '—'}</dd></div>
                  <div><dt className="label">Context</dt><dd className="font-mono">{fmtNum(m.context_window)}</dd></div>
                  <div className="col-span-2"><dt className="label">Pricing</dt><dd className="font-mono">{m.price_in_per_m == null ? 'local compute · no API spend' : `$${m.price_in_per_m}/M in · $${m.price_out_per_m}/M out (configured estimate)`}</dd></div>
                </dl>
                <label className="mt-4 flex cursor-pointer items-center justify-between border-t border-line pt-3 text-sm">
                  <span>Allow router to use this model</span>
                  <input type="checkbox" className="h-4 w-4 accent-emerald-400" checked={m.preferred} onChange={(e) => toggle(m.key, e.target.checked)} />
                </label>
              </Card>
            ))}
          </div>
        )}
    </div>
  )
}
