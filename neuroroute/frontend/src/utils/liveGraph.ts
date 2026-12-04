import type { ExecEvent, GraphData, GraphNode, NodeStatus } from '../types/api'

/** Applies one REAL backend event to the graph. Nothing here is simulated; every transition maps to an event. */

const num = (id: string) => {
  const m = id.match(/_(\d+)$/)
  return m ? Number(m[1]) : 1
}
const kindOf = (id: string): string =>
  id.startsWith('generate') ? 'model' : id.startsWith('validate') ? 'validate' : id.startsWith('verify') ? 'verify'
    : id.startsWith('confidence') ? 'confidence' : id.startsWith('escalation') ? 'escalation'
      : id.startsWith('tool_') ? 'tool' : id === 'retrieval' ? 'retrieval' : id === 'final' ? 'final' : 'route'

function upsert(g: GraphData, id: string, component: string): GraphNode {
  let n = g.nodes.find((x) => x.id === id)
  if (n) return n
  n = { id, component, kind: kindOf(id), status: 'PENDING', detail: '', duration_ms: null, meta: {} }
  g.nodes.push(n)
  const r = num(id)
  const has = (x: string) => g.nodes.some((y) => y.id === x)
  const sfx = (base: string, k: number) => (k === 1 ? base : `${base}_${k}`)
  let from: string | null = null
  if (id.startsWith('generate')) from = r > 1 ? `escalation_${r - 1}` : null
  else if (id.startsWith('validate')) from = sfx('generate', 1) && `generate_${r}`
  else if (id.startsWith('verify')) from = has(sfx('validate', r)) ? sfx('validate', r) : `generate_${r}`
  else if (id.startsWith('confidence')) {
    from = has(sfx('verify', r)) ? sfx('verify', r) : has(sfx('validate', r)) ? sfx('validate', r) : `generate_${r}`
  } else if (id.startsWith('escalation')) {
    const c = g.nodes.find((x) => x.id === `confidence_${r}`)
    from = c && c.status !== 'PENDING' ? c.id : `generate_${r}`   // fallback follows a failed generate, escalation follows confidence
  }
  if (from && has(from)) g.edges.push([from, id])
  return n
}

function set(n: GraphNode, status: NodeStatus, detail?: string, dur?: number | null) {
  n.status = status
  if (detail !== undefined) n.detail = detail
  if (dur !== undefined && dur !== null) n.duration_ms = dur
}

export function applyEvent(prev: GraphData | null, ev: ExecEvent): GraphData | null {
  const d = ev.data as Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
  if (ev.type === 'route_selected') return JSON.parse(JSON.stringify(d.graph)) as GraphData
  if (!prev || !ev.node) return prev
  const g: GraphData = { nodes: prev.nodes.map((n) => ({ ...n })), edges: prev.edges.map((e) => [...e] as [string, string]) }
  switch (ev.type) {
    case 'retrieval_started': set(upsert(g, ev.node, 'RAG Engine'), 'RUNNING'); break
    case 'retrieval_completed': set(upsert(g, ev.node, 'RAG Engine'), 'COMPLETED', `${d.passages} passages`); break
    case 'tool_executed': set(upsert(g, ev.node, `Tool: ${d.tool}`), d.success ? 'COMPLETED' : 'FAILED', d.success ? String(d.output_summary).slice(0, 80) : String(d.error).slice(0, 80), d.duration_ms); break
    case 'model_execution_started': set(upsert(g, ev.node, `${d.provider}/${d.model}`), 'RUNNING', `${d.provider}/${d.model}`); break
    case 'model_execution_completed': set(upsert(g, ev.node, `${d.provider}/${d.model}`), 'COMPLETED', `${d.output_tokens} tokens`, d.latency_ms); break
    case 'model_execution_failed': set(upsert(g, ev.node, 'model'), 'FAILED', String(d.error)); break
    case 'validation_completed': set(upsert(g, ev.node, 'Code Validator (static)'), d.ok ? 'COMPLETED' : 'FAILED', d.ok ? 'syntax ok' : (d.issues as string[]).join('; ')); break
    case 'verification_started': set(upsert(g, ev.node, `Verifier: ${d.verifier}`), 'RUNNING'); break
    case 'verification_completed': set(upsert(g, ev.node, 'Verifier'), 'COMPLETED', `verdict: ${d.verdict}`); break
    case 'verification_failed': set(upsert(g, ev.node, 'Verifier'), 'FAILED', String(d.error)); break
    case 'confidence_evaluated': set(upsert(g, ev.node, 'Confidence Engine'), 'COMPLETED', `${Number(d.score).toFixed(2)} ${d.status}`); break
    case 'escalation_triggered':
    case 'fallback_triggered': {
      const to = String(d.to_model ?? d.next)
      set(upsert(g, ev.node, `${ev.type === 'fallback_triggered' ? 'Fallback' : 'Escalate'} → ${to}`), 'COMPLETED', String(d.reason))
      const nextGen = `generate_${num(ev.node) + 1}`
      upsert(g, nextGen, to)
      break
    }
    default: break
  }
  return g
}
