import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { useCurrent } from '../hooks/useCurrent'
import { useExecutionStream } from '../hooks/useExecutionStream'
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader, StatusDot, STATUS_STYLE } from '../components/ui'
import { ExecGraph } from '../components/ExecGraph'
import { fmtMs } from '../utils/format'
import type { NodeStatus } from '../types/api'
import { Network } from 'lucide-react'

export default function LiveGraph() {
  const { id, setId } = useCurrent()
  const hist = useAsync(() => api.history(30), [], 5000)
  const stream = useExecutionStream(id)
  const [sel, setSel] = useState<string | null>(null)
  useEffect(() => { if (!id && hist.data?.length) setId(hist.data[0].request_id) }, [id, hist.data, setId])
  useEffect(() => setSel(null), [id])

  const node = stream.graph?.nodes.find((n) => n.id === sel)
  const phaseTone = stream.phase === 'live' ? 'info' : stream.phase === 'done' ? 'good' : stream.phase === 'error' ? 'bad' : stream.phase === 'reconnecting' ? 'warn' : 'neutral'

  return (
    <div className="space-y-5">
      <PageHeader title="Live Execution Graph" sub="Nodes change state as real backend events arrive over Server-Sent Events. Reconnects replay missed events."
        right={<select className="input !w-72" value={id ?? ''} onChange={(e) => setId(e.target.value || null)}>
          <option value="">Select a request…</option>
          {(hist.data ?? []).map((h) => <option key={h.request_id} value={h.request_id}>{h.question.slice(0, 50)} · {h.request_id}</option>)}
          {id && !(hist.data ?? []).some((h) => h.request_id === id) && <option value={id}>{id} (running)</option>}
        </select>} />
      {hist.loading && !hist.data ? <Loading /> : hist.error && !hist.data ? <ErrorBox error={hist.error} onRetry={hist.reload} /> :
        !id ? <Card><Empty title="No executions to visualise" hint="Run a request in the Playground; its graph appears here live." icon={<Network className="h-6 w-6" />} /></Card> : (
          <div className="grid gap-4 xl:grid-cols-4">
            <div className="space-y-3 xl:col-span-3">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={phaseTone}>stream: {stream.phase}</Badge><Badge>{stream.events.length} events</Badge>
                {(['PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'SKIPPED'] as NodeStatus[]).map((s) => <span key={s} className={`flex items-center gap-1 text-[11px] ${STATUS_STYLE[s].text}`}><StatusDot s={s} />{s}</span>)}
              </div>
              {stream.error && <ErrorBox error={stream.error} />}
              {stream.graph ? <ExecGraph graph={stream.graph} selected={sel} onSelect={setSel} /> : <Card><Loading label={stream.phase === 'error' ? 'Stream error' : 'Waiting for the router to select a path…'} /></Card>}
            </div>
            <div className="space-y-4">
              <Card title="Node details">
                {node ? (
                  <dl className="space-y-2 text-sm">
                    <div><dt className="label">Component</dt><dd>{node.component}</dd></div>
                    <div><dt className="label">Kind</dt><dd className="font-mono text-xs">{node.kind}</dd></div>
                    <div><dt className="label">Status</dt><dd className={STATUS_STYLE[node.status].text}>{node.status}</dd></div>
                    <div><dt className="label">Duration</dt><dd className="font-mono">{fmtMs(node.duration_ms)}</dd></div>
                    {node.detail && <div><dt className="label">Detail</dt><dd className="text-mute">{node.detail}</dd></div>}
                  </dl>
                ) : <div className="text-xs text-mute">Click a node to inspect it.</div>}
              </Card>
              <Card title="Termination">
                {stream.result ? <div className="text-sm"><Badge tone={stream.result.success ? 'good' : 'warn'}>{stream.result.success ? 'accepted' : 'uncertain / failed'}</Badge><p className="mt-2 text-mute">{stream.result.termination_reason}</p>
                  {stream.result.escalations.map((e, i) => <div key={i} className="mt-2 rounded-lg border border-amber/30 bg-amber/5 p-2 text-xs"><b className="text-amber">{e.type}</b> {e.from} → {e.to}<div className="text-mute">{e.reason}</div></div>)}</div>
                  : <div className="text-xs text-mute">Pending…</div>}
              </Card>
              <Card title="Event log">
                <ol className="max-h-64 space-y-1 overflow-y-auto font-mono text-[11px]">{stream.events.map((e) => <li key={e.seq}><span className="text-dim">{e.seq}</span> <span className="text-accent">{e.type}</span>{e.node ? <span className="text-mute"> {e.node}</span> : null}</li>)}</ol>
              </Card>
            </div>
          </div>
        )}
    </div>
  )
}
