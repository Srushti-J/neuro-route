import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileText, Image as ImageIcon, Network, Play, ThumbsDown, ThumbsUp, Upload, X } from 'lucide-react'
import { api } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { useCurrent } from '../hooks/useCurrent'
import { useExecutionStream } from '../hooks/useExecutionStream'
import { Badge, Card, Empty, ErrorBox, Meter, PageHeader, Segmented, Stat, StatusDot, levelTone, verifTone } from '../components/ui'
import { fmtCost, fmtMs, fmtNum, fmtSec } from '../utils/format'
import type { ExecutionResult, Mode } from '../types/api'

// Prompt suggestions only (the five required demos). They are inputs, not results.
const DEMOS = [
  { label: '1 · Simple', q: 'What is object-oriented programming?' },
  { label: '2 · Coding', q: 'Write a Python function to find duplicate values in a list and explain its time complexity.' },
  { label: '3 · Fresh info', q: 'Explain the latest developments in agentic AI.' },
  { label: '4 · Document', q: "Analyze the uploaded document's methodology, limitations and future research opportunities." },
  { label: '5 · Escalation', q: 'Is it better to do the thing with that approach or the other one?' },
]
const MODES: { v: Mode; label: string }[] = [
  { v: 'ECONOMY', label: 'Economy' }, { v: 'BALANCED', label: 'Balanced' }, { v: 'QUALITY', label: 'Quality' }, { v: 'LOW_LATENCY', label: 'Low latency' },
]

function Answer({ text }: { text: string }) {
  const parts = text.split(/(```[\s\S]*?```)/g)
  return (
    <div className="space-y-3 text-sm leading-relaxed text-ink/90">
      {parts.map((p, i) => p.startsWith('```')
        ? <pre key={i} className="overflow-x-auto rounded-lg border border-line bg-bg p-3 font-mono text-xs">{p.replace(/^```\w*\n?/, '').replace(/```$/, '')}</pre>
        : <p key={i} className="whitespace-pre-wrap">{p}</p>)}
    </div>
  )
}

export default function Playground() {
  const { id, setId } = useCurrent()
  const nav = useNavigate()
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<Mode>('BALANCED')
  const [budget, setBudget] = useState({ max_tokens: 6000, max_calls: 6, max_seconds: 180, max_cost_usd: 0.05 })
  const [submitting, setSubmitting] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [fb, setFb] = useState<number | null>(null)
  const [fixed, setFixed] = useState<ExecutionResult | null>(null)
  const [fixedBusy, setFixedBusy] = useState(false)
  const [uploadMsg, setUploadMsg] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const mediaRef = useRef<HTMLInputElement>(null)
  const [media, setMedia] = useState<{ attachment_id: string; kind: string; name: string }[]>([])
  const docs = useAsync(api.documents, [])
  const stream = useExecutionStream(id)
  const r = stream.result

  useEffect(() => { setFb(null); setFixed(null) }, [id])

  const run = async () => {
    if (!query.trim()) return
    setSubmitting(true); setErr(null)
    try { const s = await api.start({ query, mode, wait: false, budget, attachment_ids: media.map((m) => m.attachment_id) }); setId(s.request_id) }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
    finally { setSubmitting(false) }
  }
  const upload = async (f: File | undefined) => {
    if (!f) return
    setUploadMsg('Uploading…')
    try { const u = await api.upload(f); setUploadMsg(`${u.document}: ${u.chunks} chunks indexed (${u.retriever})`); docs.reload() }
    catch (e) { setUploadMsg(`Upload failed: ${e instanceof Error ? e.message : e}`) }
  }
  const attach = async (f: File | undefined) => {
    if (!f) return
    try { const a = await api.uploadAttachment(f); setMedia((m) => [...m, a]) }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
  }
  const runFixed = async () => {
    setFixedBusy(true)
    try { setFixed(await api.runFixed(query || r?.question || '', mode)) } catch (e) { setErr(e instanceof Error ? e.message : String(e)) }
    finally { setFixedBusy(false) }
  }
  const sendFb = async (s: 1 | -1) => { if (!r) return; try { await api.feedback(r.request_id, s); setFb(s) } catch (e) { setErr(e instanceof Error ? e.message : String(e)) } }
  const running = stream.phase === 'connecting' || stream.phase === 'live' || stream.phase === 'reconnecting'
  const b = r?.budget

  return (
    <div className="space-y-5">
      <PageHeader title="Playground" sub="Every request builds its own execution pathway. Answers, traces and metrics below are real backend output." />
      <div className="grid gap-5 xl:grid-cols-5">
        <div className="space-y-4 xl:col-span-2">
          <Card title="Request">
            <textarea className="input min-h-[120px] resize-y" placeholder="Ask anything…  (Ctrl+Enter to run)" value={query} onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) void run() }} />
            <div className="mt-3 flex flex-wrap gap-1.5">{DEMOS.map((d) => <button key={d.label} className="chip transition hover:border-accent/50 hover:text-ink" onClick={() => setQuery(d.q)}>{d.label}</button>)}</div>
            <div className="mt-4 label">Routing mode</div>
            <div className="mt-1.5"><Segmented value={mode} options={MODES} onChange={setMode} /></div>
            <details className="mt-4 rounded-lg border border-line bg-bg/40 p-3">
              <summary className="cursor-pointer text-xs text-mute">Computational budget (enforced during execution)</summary>
              <div className="mt-3 grid grid-cols-2 gap-3">
                {([['max_tokens', 'Max tokens'], ['max_calls', 'Max model calls'], ['max_seconds', 'Max seconds'], ['max_cost_usd', 'Max cost (USD)']] as const).map(([k, l]) => (
                  <label key={k} className="text-xs text-mute">{l}<input type="number" step={k === 'max_cost_usd' ? 0.01 : 1} className="input mt-1" value={budget[k]} onChange={(e) => setBudget({ ...budget, [k]: Number(e.target.value) })} /></label>
                ))}
              </div>
            </details>
            <div className="mt-4 flex items-center gap-2">
              <button className="btn btn-primary flex-1" disabled={submitting || running || !query.trim()} onClick={run}><Play className="h-4 w-4" />{submitting || running ? 'Running…' : 'Run with NeuroRoute'}</button>
              <input ref={fileRef} type="file" accept=".pdf,.txt,.md" className="hidden" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = '' }} />
              <button className="btn" onClick={() => fileRef.current?.click()} title="Upload PDF or TXT"><Upload className="h-4 w-4" />Document</button>
              <input ref={mediaRef} type="file" accept="image/*,audio/*" className="hidden" onChange={(e) => { void attach(e.target.files?.[0]); e.target.value = '' }} />
              <button className="btn" onClick={() => mediaRef.current?.click()} title="Attach an image or audio clip"><ImageIcon className="h-4 w-4" />Media</button>
            </div>
            {media.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">{media.map((m) => <span key={m.attachment_id} className="chip">{m.kind}: {m.name}<button aria-label="remove" onClick={() => setMedia(media.filter((x) => x.attachment_id !== m.attachment_id))}><X className="h-3 w-3" /></button></span>)}</div>}
            {uploadMsg && <div className="mt-2 text-xs text-mute">{uploadMsg}</div>}
            {err && <div className="mt-3"><ErrorBox error={err} /></div>}
          </Card>
          <Card title="Indexed documents" right={<Badge>{docs.data?.retriever ?? '—'}</Badge>}>
            {docs.data?.documents.length ? <ul className="space-y-1.5 text-sm">{docs.data.documents.map((d) => <li key={d.name} className="flex items-center justify-between"><span className="flex items-center gap-2"><FileText className="h-3.5 w-3.5 text-dim" />{d.name}</span><span className="text-xs text-mute">{d.chunks} chunks</span></li>)}</ul>
              : <div className="text-xs text-mute">None. Retrieval only activates when documents exist and the query refers to them.</div>}
          </Card>
        </div>

        <div className="space-y-4 xl:col-span-3">
          {!id ? <Card><Empty title="Run a request to see the answer and execution trace" hint="Use a demo chip, or upload a document and ask about it." /></Card> : (
            <>
              <Card title="Answer" right={<>{r && <Badge tone={r.accepted ? 'good' : r.success ? 'warn' : 'bad'}>{r.accepted ? 'accepted' : r.success ? 'answered · low confidence' : 'failed'}</Badge>}{running && <Badge tone="info">{stream.phase}</Badge>}</>}>
                {r ? <Answer text={r.answer} /> : stream.error ? <ErrorBox error={stream.error} /> : <div className="flex items-center gap-2 py-8 text-sm text-mute"><StatusDot s="RUNNING" />Executing… see live trace below.</div>}
                {r && (
                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
                    {r.models_used.map((m, i) => <Badge key={i} tone="violet">{m}</Badge>)}
                    {r.confidence && <Badge tone={verifTone(r.confidence.status)}>{r.confidence.status} · {r.confidence.score.toFixed(2)}</Badge>}
                    <span className="flex-1" />
                    <button className={`btn !p-2 ${fb === 1 ? 'border-accent text-accent' : ''}`} onClick={() => sendFb(1)} title="Good answer"><ThumbsUp className="h-4 w-4" /></button>
                    <button className={`btn !p-2 ${fb === -1 ? 'border-rose text-rose' : ''}`} onClick={() => sendFb(-1)} title="Bad answer"><ThumbsDown className="h-4 w-4" /></button>
                    <button className="btn" onClick={() => nav('/graph')}><Network className="h-4 w-4" />Graph</button>
                  </div>
                )}
              </Card>

              {r && b && (
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Stat label="Complexity" value={r.complexity.score} sub={<Badge tone={levelTone(r.complexity.category)}>{r.complexity.category}</Badge>} />
                  <Stat label="Risk" value={r.risk.level} sub={r.risk.domains.join(', ') || 'no sensitive domain'} tone={r.risk.level === 'HIGH' ? 'bad' : r.risk.level === 'MEDIUM' ? 'warn' : undefined} />
                  <Stat label="Latency" value={fmtSec(r.latency_s)} sub={`models ${fmtMs(b.model_ms)}`} />
                  <Stat label="Tokens" value={fmtNum(b.total_tokens)} sub={b.tokens_estimated ? 'includes estimates' : 'provider-reported'} />
                  <Stat label="API cost" value={fmtCost(b.api_cost_usd)} sub="configured pricing" />
                  <Stat label="Model calls" value={b.model_calls} sub={`limit ${b.limits.calls}`} />
                  <Stat label="Escalations" value={r.escalations.filter((e) => e.type === 'escalation').length} sub="confidence-driven" />
                  <div className="card px-4 py-3"><div className="label">Budget used</div><div className="mt-2"><Meter value={b.budget_consumed} tone={b.budget_consumed > 0.8 ? 'rose' : 'accent'} /></div><div className="mt-1 text-xs text-mute">{(b.budget_consumed * 100).toFixed(0)}%</div></div>
                </div>
              )}

              {r?.route && (
                <Card title="Execution details" right={<Badge>{r.route.pathway}</Badge>}>
                  <details open><summary className="cursor-pointer text-xs text-mute">Why this pathway</summary>
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-ink/85">{r.route.reasons.map((x, i) => <li key={i}>{x}</li>)}</ul></details>
                  {r.model_calls.some((c) => !c.ok) && (
                    <div className="mt-3 space-y-1.5"><div className="label text-rose">Failed model calls (fallback triggered)</div>
                      {r.model_calls.filter((c) => !c.ok).map((c, i) => <div key={i} className="rounded-lg border border-rose/30 bg-rose/5 p-2 text-xs"><span className="font-mono text-rose">{c.model}</span> — {c.error}</div>)}
                    </div>
                  )}
                  <div className="mt-3 text-xs text-mute">Termination: <span className="text-ink/90">{r.termination_reason}</span></div>
                  {r.tools.length > 0 && <div className="mt-3 space-y-1.5">{r.tools.map((t, i) => <div key={i} className="rounded-lg border border-line bg-bg/50 p-2 text-xs"><span className="font-mono text-accent">{t.tool}</span> · {t.success ? t.output_summary : <span className="text-rose">{t.error}</span>} · {fmtMs(t.duration_ms)}</div>)}</div>}
                  {r.retrieval.length > 0 && <div className="mt-3 space-y-1.5"><div className="label">Retrieved passages</div>{r.retrieval.map((h, i) => <div key={i} className="rounded-lg border border-line bg-bg/50 p-2 text-xs"><div className="mb-1 flex justify-between text-mute"><span>[{i + 1}] {h.doc} · chunk {h.chunk}</span><span>relevance {h.score.toFixed(2)}</span></div>{h.text}</div>)}</div>}
                  {r.confidence && r.confidence.issues.length > 0 && <div className="mt-3"><div className="label mb-1">Detected issues</div><ul className="list-disc pl-5 text-xs text-amber">{r.confidence.issues.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
                  <div className="mt-4 flex items-center gap-2 border-t border-line pt-3">
                    <button className="btn" disabled={fixedBusy} onClick={runFixed}>{fixedBusy ? 'Running fixed pipeline…' : 'Compare with fixed pipeline'}</button>
                    <span className="text-xs text-dim">Runs this query on the always-advanced-model baseline (real call).</span>
                  </div>
                  {fixed && <div className="mt-3 grid grid-cols-3 gap-3 text-xs"><div className="rounded-lg border border-line p-2"><div className="label">Fixed latency</div><div className="font-mono text-base">{fmtSec(fixed.latency_s)}</div><div className="text-mute">vs {fmtSec(r.latency_s)}</div></div><div className="rounded-lg border border-line p-2"><div className="label">Fixed tokens</div><div className="font-mono text-base">{fmtNum(fixed.budget.total_tokens)}</div><div className="text-mute">vs {fmtNum(r.budget.total_tokens)}</div></div><div className="rounded-lg border border-line p-2"><div className="label">Fixed cost</div><div className="font-mono text-base">{fmtCost(fixed.budget.api_cost_usd)}</div><div className="text-mute">vs {fmtCost(r.budget.api_cost_usd)}</div></div></div>}
                </Card>
              )}

              <Card title="Live execution trace" right={<Badge>{stream.events.length} events</Badge>}>
                {stream.events.length === 0 ? <div className="text-xs text-mute">Waiting for events…</div> : (
                  <ol className="max-h-72 space-y-1 overflow-y-auto font-mono text-xs">
                    {stream.events.map((e) => (
                      <li key={e.seq} className="flex gap-2"><span className="w-6 text-right text-dim">{e.seq}</span><span className="text-accent">{e.type}</span>{e.node && <span className="text-mute">· {e.node}</span>}</li>
                    ))}
                  </ol>
                )}
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
