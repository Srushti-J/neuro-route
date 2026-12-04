// Types mirror the real backend responses (backend/app/agents/workflows.py, backend/app/main.py).

export type Mode = 'ECONOMY' | 'BALANCED' | 'QUALITY' | 'LOW_LATENCY'
export type NodeStatus = 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'SKIPPED'
export type Level = 'LOW' | 'MEDIUM' | 'HIGH'
export type VerificationStatus = 'VERIFIED' | 'PARTIALLY_VERIFIED' | 'UNVERIFIED' | 'FAILED'

export interface Budget {
  input_tokens: number
  output_tokens: number
  total_tokens: number
  tokens_estimated: boolean
  model_calls: number
  model_ms: number
  retrieval_ms: number
  tool_ms: number
  total_latency_s: number
  api_cost_usd: number
  limits: { tokens: number; calls: number; seconds: number; cost_usd: number }
  remaining_tokens: number
  budget_consumed: number
}

export interface RoutePlan {
  primary: string
  verifier: string | null
  use_retrieval: boolean
  tools: string[]
  verify: boolean
  mode: Mode
  task_kind: string
  max_output_tokens: number
  reasons: string[]
  rejected: Record<string, string>
  pathway: string
  best_effort: boolean
  optimizer_note: string
}

export interface GraphNode {
  id: string
  component: string
  kind: string
  status: NodeStatus
  detail: string
  duration_ms: number | null
  meta: Record<string, unknown>
}
export interface GraphData {
  nodes: GraphNode[]
  edges: [string, string][]
}

export interface Confidence {
  score: number
  status: VerificationStatus
  components: Record<string, number>
  weights: Record<string, number>
  issues: string[]
  action: string
  note: string
}

export interface ModelCall {
  node: string
  model: string
  provider?: string
  model_id?: string
  ok: boolean
  role?: string
  error?: string
  input_tokens?: number
  output_tokens?: number
  latency_ms?: number
  tokens_estimated?: boolean
}

export interface ToolCall {
  tool: string
  input: string
  success: boolean
  output_summary: string
  error: string
  duration_ms: number
  data: Record<string, unknown>
}

export interface RetrievalHit {
  doc: string
  chunk: number
  score: number
  text: string
}

export interface Escalation {
  type: 'escalation' | 'fallback'
  from: string
  to: string
  reason: string
  confidence?: number
}

export interface ExecutionResult {
  request_id: string
  question: string
  pipeline: 'neuroroute' | 'fixed'
  mode: Mode
  answer: string
  success: boolean
  accepted?: boolean
  analysis?: {
    category: string
    modality: string
    needs_freshness: boolean
    needs_math: boolean
    has_document: boolean
    has_image?: boolean
    has_audio?: boolean
    subtasks: number
    output_format: string
    intent: string
    signals: string[]
  }
  complexity: { score: number; category: Level; explanation: string; estimated_tokens?: number; strategy?: string; factors?: Record<string, number> }
  risk: { level: Level; domains: string[]; explanation: string }
  route: RoutePlan | null
  graph: GraphData
  model_calls: ModelCall[]
  models_used: string[]
  tools: ToolCall[]
  retrieval: RetrievalHit[]
  confidence: Confidence | null
  escalations: Escalation[]
  termination_reason: string
  budget: Budget
  latency_s: number
  created_at?: number
}

export type ExecutionResponse =
  | ({ status: 'completed' } & ExecutionResult)
  | { status: 'running'; request_id: string; events: ExecEvent[] }

export interface ExecEvent {
  seq: number
  ts: number
  type: string
  node: string | null
  data: Record<string, unknown>
}

export interface ModelInfo {
  key: string
  model_id: string
  provider: string
  capabilities: string[]
  quality_prior: Record<string, number>
  context_window: number
  price_in_per_m: number | null
  price_out_per_m: number | null
  pricing_note: string
  avg_latency_ms: number
  available: boolean
  unavailable_reason: string
  reliability: number
  calls: number
  failures: number
  preferred: boolean
}

export interface HealthInfo {
  status: string
  mock_mode: boolean
  providers: Record<string, { available: boolean; reason: string }>
  search_configured: boolean
  retriever: string
}

export interface ModelsHealth {
  providers: Record<string, { ok: boolean; models: string[]; error: string | null }>
  models: Record<string, { available: boolean; reason: string }>
  search: { available: boolean }
}

export interface Overview {
  empty: boolean
  message?: string
  total_requests?: number
  avg_latency_s?: number
  avg_confidence?: number | null
  total_tokens?: number
  total_cost_usd?: number
  success_rate?: number
  escalation_rate?: number
  fallback_rate?: number
  verification_rate?: number
  by_complexity?: Record<string, number>
  model_usage?: Record<string, number>
  tool_usage?: Record<string, number>
  routing_distribution?: Record<string, number>
  series?: { request_id: string; created_at: number | null; latency_s: number; tokens: number; cost_usd: number; escalated: boolean }[]
}

export interface Performance {
  models: Record<string, { avg_latency_ms: number; calls: number; failures: number; reliability: number }>
}

export interface HistoryItem {
  request_id: string
  question: string
  pipeline: string
  mode: Mode
  complexity: ExecutionResult['complexity']
  risk: ExecutionResult['risk']
  route: RoutePlan | null
  confidence: number | null
  latency_s: number
  escalations: Escalation[]
  termination_reason: string
  created_at?: number
  success: boolean
  models_used: string[]
  tokens: number
  cost_usd: number
}

export interface DocumentsInfo {
  retriever: string
  documents: { name: string; chunks: number }[]
}

export interface BenchAgg {
  n: number
  quality: number
  latency_s: number
  tokens: number
  cost_usd: number
  success_rate: number
  escalation_rate: number
  verified_rate: number
}
export interface BenchSummary {
  latency_reduction_pct: number | null
  token_reduction_pct: number | null
  cost_reduction_pct: number | null
  quality_change_pct: number | null
  success_rate_change_pct: number | null
  note: string
}
export interface BenchRow {
  id: string
  category: string
  trial: number
  pipeline: 'fixed' | 'neuroroute'
  quality: number
  latency_s: number
  tokens: number
  tokens_estimated: boolean
  cost_usd: number
  success: boolean
  escalated: boolean
  verification: string
  models: string[]
  confidence: number | null
  request_id: string
}
export interface BenchResult {
  error?: string
  mode: Mode
  trials: number
  queries: number
  fixed_model: string
  fixed: BenchAgg
  neuroroute: BenchAgg
  summary: BenchSummary
  by_category: Record<string, { fixed: BenchAgg; neuroroute: BenchAgg }>
  rows: BenchRow[]
}
export interface BenchResponse {
  progress: { running: boolean; done: number; total: number } | null
  results: BenchResult | null
  history: { ts: number; mode: Mode; trials: number; queries: number; mock_mode: boolean; fixed: BenchAgg; neuroroute: BenchAgg; summary: BenchSummary }[]
  mock_mode: boolean
}

export interface OptStatus {
  enabled: boolean
  min_observations: number
  observations: number
  successful: number
  mean_reward: number | null
  baseline: { n: number; mean_reward: number | null; avg_latency_s: number | null; avg_cost_usd: number | null }
  adaptive: { n: number; mean_reward: number | null; avg_latency_s: number | null; avg_cost_usd: number | null }
  history: { ts: number; reward: number; model: string; adaptive: boolean }[]
  recommendations: { context: Record<string, string>; recommended_model: string; mean_reward: number; observations: number }[]
  message: string | null
}

export interface InferenceBody {
  attachment_ids?: string[]
  query: string
  mode: Mode
  wait: boolean
  budget?: { max_tokens: number; max_calls: number; max_seconds: number; max_cost_usd: number }
}
