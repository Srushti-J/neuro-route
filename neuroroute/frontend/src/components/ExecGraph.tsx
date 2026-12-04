import { useMemo } from 'react'
import { Background, Controls, Handle, MarkerType, MiniMap, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Brain, CheckCircle2, Cpu, Database, FileSearch, Flag, GitBranch, Search, ShieldCheck, Sigma, TrendingUp, Wrench } from 'lucide-react'
import type { GraphData, GraphNode } from '../types/api'
import { layoutGraph } from '../utils/layout'
import { cn, fmtMs } from '../utils/format'
import { STATUS_STYLE } from './ui'

const ICON: Record<string, typeof Cpu> = {
  input: FileSearch, complexity: Sigma, route: GitBranch, retrieval: Database, tool: Wrench, model: Cpu,
  validate: CheckCircle2, verify: ShieldCheck, confidence: Brain, escalation: TrendingUp, final: Flag,
}

type NData = { node: GraphNode; selected: boolean }

function ExecNode({ data }: NodeProps<Node<NData>>) {
  const n = data.node
  const st = STATUS_STYLE[n.status]
  const Icon = n.kind === 'tool' && n.id.includes('search') ? Search : ICON[n.kind] ?? Cpu
  return (
    <div className={cn('w-[200px] rounded-xl border bg-panel px-3 py-2.5 shadow-lg transition', st.ring, data.selected && 'ring-2 ring-accent/40', n.status === 'RUNNING' && 'animate-pulseRing', n.status === 'SKIPPED' && 'opacity-50')}>
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-0 !bg-line2" />
      <div className="flex items-center gap-2">
        <Icon className={cn('h-4 w-4 shrink-0', st.text)} />
        <div className="min-w-0 flex-1 truncate text-[13px] font-medium" title={n.component}>{n.component}</div>
      </div>
      <div className="mt-1.5 flex items-center justify-between text-[11px]">
        <span className={cn('font-mono uppercase tracking-wide', st.text)}>{n.status}</span>
        <span className="font-mono text-mute">{n.duration_ms != null ? fmtMs(n.duration_ms) : ''}</span>
      </div>
      {n.detail && <div className="mt-1 line-clamp-2 text-[11px] text-mute" title={n.detail}>{n.detail}</div>}
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-0 !bg-line2" />
    </div>
  )
}
const nodeTypes = { exec: ExecNode }

export function ExecGraph({ graph, selected, onSelect, height = 520 }: { graph: GraphData; selected?: string | null; onSelect?: (id: string) => void; height?: number }) {
  const { nodes, edges } = useMemo(() => {
    const pos = layoutGraph(graph)
    const status = Object.fromEntries(graph.nodes.map((n) => [n.id, n.status]))
    const nodes: Node<NData>[] = graph.nodes.map((n) => ({ id: n.id, type: 'exec', position: pos[n.id] ?? { x: 0, y: 0 }, data: { node: n, selected: selected === n.id } }))
    const edges: Edge[] = graph.edges.map(([a, b]) => {
      const active = status[a] === 'COMPLETED' && status[b] === 'RUNNING'
      const done = status[a] === 'COMPLETED' && (status[b] === 'COMPLETED' || status[b] === 'FAILED')
      const color = status[b] === 'FAILED' ? '#f0657a' : active ? '#4f9cf9' : done ? '#34d399' : '#2a3340'
      return { id: `${a}->${b}`, source: a, target: b, animated: active, style: { stroke: color, strokeWidth: 1.6, opacity: status[b] === 'SKIPPED' ? 0.3 : 1 }, markerEnd: { type: MarkerType.ArrowClosed, color } }
    })
    return { nodes, edges }
  }, [graph, selected])

  return (
    <div style={{ height }} className="overflow-hidden rounded-xl border border-line bg-bg/60">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.2 }} minZoom={0.3} proOptions={{ hideAttribution: true }}
        nodesConnectable={false} onNodeClick={(_, n) => onSelect?.(n.id)} colorMode="dark">
        <Background gap={22} color="#1a212b" />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable nodeColor={(n) => ((n.data as NData).node.status === 'COMPLETED' ? '#34d399' : (n.data as NData).node.status === 'FAILED' ? '#f0657a' : (n.data as NData).node.status === 'RUNNING' ? '#4f9cf9' : '#2a3340')} />
      </ReactFlow>
    </div>
  )
}
