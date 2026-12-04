import type {
  BenchResponse, DocumentsInfo, ExecutionResponse, ExecutionResult, HealthInfo, HistoryItem, InferenceBody,
  ModelInfo, ModelsHealth, Mode, OptStatus, Overview, Performance,
} from '../types/api'

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, init)
  } catch {
    throw new ApiError('Cannot reach the NeuroRoute backend. Is uvicorn running on port 8000?', 0)
  }
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try {
      const j = await res.json()
      msg = j?.error?.message ?? (typeof j?.detail === 'string' ? j.detail : JSON.stringify(j?.detail ?? j))
    } catch { /* non-JSON body */ }
    throw new ApiError(msg, res.status)
  }
  return (await res.json()) as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  base: BASE,
  health: () => request<HealthInfo>('/api/health'),
  models: () => request<ModelInfo[]>('/api/models'),
  modelsHealth: () => request<ModelsHealth>('/api/models/health'),
  setPreference: (key: string, preferred: boolean) => request<ModelInfo>(`/api/models/${key}/preference`, json({ preferred })),
  overview: () => request<Overview>('/api/analytics/overview'),
  performance: () => request<Performance>('/api/analytics/performance'),
  history: (limit = 50) => request<HistoryItem[]>(`/api/routing/history?limit=${limit}`),
  start: (b: InferenceBody) => request<{ request_id: string; status: string }>('/api/inference', json({ ...b, wait: false })),
  runFixed: (query: string, mode: Mode) => request<ExecutionResult>('/api/inference/fixed', json({ query, mode, wait: true })),
  execution: (id: string) => request<ExecutionResponse>(`/api/execution/${id}`),
  feedback: (request_id: string, score: 1 | -1) => request<{ ok: boolean }>('/api/feedback', json({ request_id, score })),
  documents: () => request<DocumentsInfo>('/api/documents'),
  upload: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<{ document: string; chunks: number; characters: number; retriever: string }>('/api/documents/upload', { method: 'POST', body: fd })
  },
  uploadAttachment: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return request<{ attachment_id: string; kind: 'image' | 'audio'; name: string; bytes: number }>('/api/attachments/upload', { method: 'POST', body: fd })
  },
  benchRun: (b: { mode: Mode; trials: number; limit?: number | null; categories?: string[] | null }) =>
    request<{ status: string }>('/api/benchmark/run', json(b)),
  benchResults: () => request<BenchResponse>('/api/benchmark/results'),
  optStatus: () => request<OptStatus>('/api/optimization/status'),
  optToggle: (on: boolean) => request<{ enabled: boolean }>(`/api/optimization/${on ? 'enable' : 'disable'}`, { method: 'POST' }),
  eventsUrl: (id: string, after = 0) => `${BASE}/api/execution/${id}/events?after=${after}`,
}
