import { useEffect, useRef, useState } from 'react'
import { api } from '../services/api'
import type { ExecEvent, ExecutionResult, GraphData } from '../types/api'
import { applyEvent } from '../utils/liveGraph'

export type StreamPhase = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'done' | 'error'

const TYPES = [
  'request_accepted', 'complexity_analysis_started', 'complexity_analysis_completed', 'route_selected',
  'retrieval_started', 'retrieval_completed', 'tool_executed', 'model_execution_started',
  'model_execution_completed', 'model_execution_failed', 'fallback_triggered', 'validation_completed',
  'verification_started', 'verification_completed', 'verification_failed', 'confidence_evaluated',
  'escalation_triggered', 'execution_completed', 'execution_failed',
]

/** Subscribes to GET /api/execution/{id}/events (SSE). Events are de-duplicated by `seq`, so an automatic
 *  EventSource reconnect (which replays from the start) never double-applies. On completion the authoritative
 *  result (final graph included) is fetched from GET /api/execution/{id}. */
export function useExecutionStream(requestId: string | null) {
  const [events, setEvents] = useState<ExecEvent[]>([])
  const [graph, setGraph] = useState<GraphData | null>(null)
  const [result, setResult] = useState<ExecutionResult | null>(null)
  const [phase, setPhase] = useState<StreamPhase>('idle')
  const [error, setError] = useState<string | null>(null)
  const seen = useRef(new Set<number>())

  useEffect(() => {
    setEvents([]); setGraph(null); setResult(null); setError(null); seen.current = new Set()
    if (!requestId) { setPhase('idle'); return }
    setPhase('connecting')
    const es = new EventSource(api.eventsUrl(requestId))
    let closed = false

    const finish = async () => {
      closed = true
      es.close()
      try {
        const r = await api.execution(requestId)
        if (r.status === 'completed') {
          setResult(r)
          setGraph(r.graph)
        }
        setPhase('done')
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        setPhase('error')
      }
    }

    const onEv = (m: MessageEvent) => {
      const ev = JSON.parse(m.data) as ExecEvent
      if (seen.current.has(ev.seq)) return
      seen.current.add(ev.seq)
      setEvents((p) => [...p, ev])
      setGraph((p) => applyEvent(p, ev))
      setPhase('live')
      if (ev.type === 'execution_completed' || ev.type === 'execution_failed') void finish()
    }
    TYPES.forEach((t) => es.addEventListener(t, onEv as EventListener))
    es.onerror = () => {
      if (closed) return
      if (es.readyState === EventSource.CLOSED) { setError('Event stream closed unexpectedly'); setPhase('error') }
      else setPhase('reconnecting')   // browser retries automatically; seq-dedupe prevents duplicates
    }
    return () => { closed = true; es.close() }
  }, [requestId])

  return { events, graph, result, phase, error }
}
