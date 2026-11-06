/**
 * 引擎层 · 自动布局（**按因果图算，不引图库**）
 *
 * v3 的数据是一张**因果图**（事件节点 + 因果边），不再是"线性队列 + 泳道"。
 * 布局因此从"两轴（x=队列位置、y=横道）"换成"DAG 分层"：
 *
 * · **x = 拓扑层级**：一个事件的 x 由"从某个起点到它要经过几步因果"决定 —— 主线从左到右
 *   流式展开，分叉（一场戏引出多场）与合入（多场戏汇成一场）自然落在主线的左右；
 * · **y = 同一层里的序号**：让同一层的节点上下错开，不重叠。
 *
 * 主线（`main` 边）不在这里单独提出来排 —— 拓扑层级天然让主线大致成一条流，
 * "主线单一路径"那条不变量由后端判，布局只负责"节点别叠、顺序别乱"。
 *
 * 层内次序不用输入顺序，而用**重心排序**（barycenter，Dify 的 `elk-layout.ts` 里
 * `layered` 也是这一套）：每一轮把节点排到"它上游（或下游）节点的平均行号"上，
 * 上下各扫几轮，把交叉的支线捋顺。行号相同则主线优先、再按原序，保证**确定性**。
 *
 * 手动拖过的节点走 `manual`：布局算出来的只是投影，用户摆过的位置覆盖它。
 */
import type { CanvasEdge, CanvasNodeData, CanvasPoint } from '../types.ts'

export const NODE_W = 500
/**
 * 一张卡的**最大**高度（100% 缩放时的标准尺寸：500×260）。
 *
 * 卡上只画预览，装不下的内容由右侧抽屉编辑 —— 所以这里不是"尽量长高"，
 * 而是"到此为止"：超过就在卡上裁掉，绝不把画布撑成一条条长条。
 */
export const NODE_MAX_H = 260
/** 相邻两层的水平间距。调用方排"新建那张卡放在哪"时要与布局用同一个数。 */
export const GAP_X = 48
/** 纵向步长 = 一张满高卡 + 一点呼吸位（同一层里上下错开用它）。 */
export const ROW_H = NODE_MAX_H + 24
export const ORIGIN_X = 32
export const ORIGIN_Y = 32

/** 卡头的固定高度。 */
const HEAD_H = 44
/** 一行文字的高度。 */
const LINE_H = 18
/** 格与格之间。 */
const CELL_GAP = 4
/** 一格大约放得下几个汉字（500px 宽、11px 字号，约 40 个；取 38 留一点余量）。 */
const CHARS_PER_LINE = 38

export interface LayoutNode {
  id: string
  x: number
  y: number
  width: number
  height: number
  /** 是否在主线路径上（`main` 边的起点或终点）。 */
  main: boolean
}

export interface EdgePath {
  id: string
  from: string
  to: string
  main: boolean
}

export interface Layout {
  nodes: LayoutNode[]
  edges: EdgePath[]
  /** 拓扑顺序（主线大致在前）。 */
  order: string[]
}

interface LayoutInput {
  events: CanvasNodeData[]
  edges: CanvasEdge[]
  collapsed: Record<string, boolean>
  /** 用户手动摆过的（覆盖投影）；**只在前端这一侧**。 */
  manual?: Record<string, CanvasPoint>
}

/** 一格大约几行：换行按段算，段内按字数折行（至少一行）。 */
function wrappedLines(text: string): number {
  if (!text) return 1
  return text.split('\n').reduce((n, para) => n + Math.max(1, Math.ceil([...para].length / CHARS_PER_LINE)), 0)
}

/** 一张卡的高度：按内容估，**封顶 `NODE_MAX_H`**（估高只是留白，估矮才会叠）。 */
function nodeHeight(node: CanvasNodeData): number {
  const texts = Object.values(node.cells)
  const lines = texts.length ? texts.reduce((n, text) => n + wrappedLines(text), 0) : 1
  const gaps = Math.max(0, texts.length - 1) * CELL_GAP
  return Math.min(NODE_MAX_H, HEAD_H + lines * LINE_H + gaps)
}

/** 拓扑排序（Kahn），同时给每个节点算"最长路径层级"。 */
function topoLevel(events: CanvasNodeData[], edges: CanvasEdge[]): Map<string, number> {
  const adj = new Map<string, string[]>()
  const indeg = new Map<string, number>()
  for (const event of events) {
    adj.set(event.id, [])
    indeg.set(event.id, 0)
  }
  for (const edge of edges) {
    if (!adj.has(edge.from) || !adj.has(edge.to)) continue
    adj.get(edge.from)!.push(edge.to)
    indeg.set(edge.to, (indeg.get(edge.to) ?? 0) + 1)
  }

  const level = new Map<string, number>()
  const queue: string[] = []
  for (const event of events) {
    if ((indeg.get(event.id) ?? 0) === 0) {
      queue.push(event.id)
      level.set(event.id, 0)
    }
  }
  // 入度为 0 的节点也可能没被边指到（孤立节点），也归进来
  for (const event of events) {
    if (!level.has(event.id)) {
      queue.push(event.id)
      level.set(event.id, 0)
    }
  }

  let head = 0
  while (head < queue.length) {
    const id = queue[head]!
    head += 1
    for (const to of adj.get(id) ?? []) {
      indeg.set(to, (indeg.get(to) ?? 1) - 1)
      level.set(to, Math.max(level.get(to) ?? 0, (level.get(id) ?? 0) + 1))
      if ((indeg.get(to) ?? 0) === 0) queue.push(to)
    }
  }
  return level
}

/** 前驱/后继（只认两端都在事件表里的边）。 */
function neighbours(events: CanvasNodeData[], edges: CanvasEdge[]) {
  const ids = new Set(events.map((event) => event.id))
  const preds = new Map<string, string[]>()
  const succs = new Map<string, string[]>()
  for (const id of ids) {
    preds.set(id, [])
    succs.set(id, [])
  }
  for (const edge of edges) {
    if (!ids.has(edge.from) || !ids.has(edge.to)) continue
    succs.get(edge.from)!.push(edge.to)
    preds.get(edge.to)!.push(edge.from)
  }
  return { preds, succs }
}

/** 每个节点当前落在第几行（层内序号）。扫的时候要来回读。 */
function rowIndexes(rows: Map<number, string[]>): Map<string, number> {
  const index = new Map<string, number>()
  for (const ids of rows.values()) ids.forEach((id, row) => index.set(id, row))
  return index
}

/**
 * 把一层的节点排到"邻居的平均行号"上 —— 重心的本义。
 * 没有邻居的保持原位；重心相同则主线优先，再按当前次序（稳定、可复现）。
 */
function orderByBarycenter(
  ids: string[],
  side: Map<string, string[]>,
  index: Map<string, number>,
  mainNodes: Set<string>
): string[] {
  const current = new Map(ids.map((id, row) => [id, row]))
  const bary = new Map<string, number>()
  for (const id of ids) {
    const rows = (side.get(id) ?? [])
      .map((neighbour) => index.get(neighbour))
      .filter((row): row is number => row !== undefined)
    bary.set(id, rows.length ? rows.reduce((sum, row) => sum + row, 0) / rows.length : current.get(id) ?? 0)
  }
  return [...ids].sort((a, b) => {
    const diff = bary.get(a)! - bary.get(b)!
    if (Math.abs(diff) > 1e-9) return diff
    const mainDiff = (mainNodes.has(a) ? 0 : 1) - (mainNodes.has(b) ? 0 : 1)
    if (mainDiff !== 0) return mainDiff
    return current.get(a)! - current.get(b)!
  })
}

/**
 * 层内次序：先按主线优先给个初值，再上下交替扫 `SWEEPS` 轮重心排序。
 * 下行用前驱、上行用后继 —— 一个方向扫完，下个方向才有准确的行号可读。
 */
const SWEEPS = 4

function orderRows(
  byLevel: Map<number, string[]>,
  preds: Map<string, string[]>,
  succs: Map<string, string[]>,
  mainNodes: Set<string>
): Map<number, string[]> {
  const rows = new Map<number, string[]>()
  for (const [l, ids] of byLevel) {
    rows.set(l, [...ids].sort((a, b) => (mainNodes.has(a) ? 0 : 1) - (mainNodes.has(b) ? 0 : 1)))
  }
  const levels = [...rows.keys()].sort((a, b) => a - b)
  for (let sweep = 0; sweep < SWEEPS; sweep += 1) {
    const down = sweep % 2 === 0
    for (const l of down ? levels : [...levels].reverse()) {
      const ids = rows.get(l)!
      if (ids.length < 2) continue
      rows.set(l, orderByBarycenter(ids, down ? preds : succs, rowIndexes(rows), mainNodes))
    }
  }
  return rows
}

/**
 * 算一遍布局。**纯函数**：同样的输入必给同样的坐标。
 */
export function layoutOutline(input: LayoutInput): Layout {
  const { events, edges, collapsed, manual = {} } = input
  const byId = new Map(events.map((event) => [event.id, event]))
  const mainNodes = new Set<string>()
  for (const edge of edges) {
    if (edge.main) {
      mainNodes.add(edge.from)
      mainNodes.add(edge.to)
    }
  }

  const level = topoLevel(events, edges)

  const byLevel = new Map<number, string[]>()
  for (const event of events) {
    const l = level.get(event.id) ?? 0
    const arr = byLevel.get(l) ?? []
    arr.push(event.id)
    byLevel.set(l, arr)
  }

  const { preds, succs } = neighbours(events, edges)
  const rows = orderRows(byLevel, preds, succs, mainNodes)

  const nodes: LayoutNode[] = []
  for (const [l, ordered] of [...rows.entries()].sort((a, b) => a[0] - b[0])) {
    ordered.forEach((id, row) => {
      const node = byId.get(id)!
      const height = collapsed[id] ? 34 : nodeHeight(node)
      const hand = manual[id]
      nodes.push({
        id,
        x: hand?.x ?? ORIGIN_X + l * (NODE_W + GAP_X),
        y: hand?.y ?? ORIGIN_Y + row * ROW_H,
        width: NODE_W,
        height,
        main: mainNodes.has(id),
      })
    })
  }

  return {
    nodes,
    edges: edges.map((edge) => ({ id: edge.id, from: edge.from, to: edge.to, main: edge.main })),
    order: events.map((event) => event.id),
  }
}

/** 「一键整理排版」要清掉的手动偏移：返回**没有**任何手动位置的布局。 */
export function autoLayout(input: Omit<LayoutInput, 'manual'>): Layout {
  return layoutOutline({ ...input, manual: {} })
}
