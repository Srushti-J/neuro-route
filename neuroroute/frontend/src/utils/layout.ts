import type { GraphData } from '../types/api'

/** Layered left→right layout from the real edge list (longest-path layering). Parallel nodes share a column. */
export function layoutGraph(g: GraphData, xGap = 250, yGap = 118): Record<string, { x: number; y: number }> {
  const ids = g.nodes.map((n) => n.id)
  const preds: Record<string, string[]> = Object.fromEntries(ids.map((i) => [i, []]))
  g.edges.forEach(([a, b]) => { if (preds[b]) preds[b].push(a) })
  const layer: Record<string, number> = {}
  const depth = (id: string, seen: Set<string> = new Set()): number => {
    if (layer[id] !== undefined) return layer[id]
    if (seen.has(id)) return 0
    seen.add(id)
    const p = preds[id] ?? []
    layer[id] = p.length ? Math.max(...p.map((x) => depth(x, seen))) + 1 : 0
    return layer[id]
  }
  ids.forEach((i) => depth(i))
  const cols: Record<number, string[]> = {}
  ids.forEach((i) => { (cols[layer[i]] ??= []).push(i) })
  const pos: Record<string, { x: number; y: number }> = {}
  Object.entries(cols).forEach(([l, list]) => {
    list.forEach((id, idx) => { pos[id] = { x: Number(l) * xGap, y: (idx - (list.length - 1) / 2) * yGap } })
  })
  return pos
}
