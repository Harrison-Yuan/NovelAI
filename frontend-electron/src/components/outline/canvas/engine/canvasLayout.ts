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

/* ── 卡面的版面尺寸（与 `styles/outline-canvas.css` 里那几条**同源**，改一边要改另一边）──
   这张卡现在只有四层：抬头 → 归属标签 → 一句正文 → 一行读数 + 底行。
   ⚠️ 估高的规矩换了：以前是把**九格全加起来**（一格一行），所以稍微填了点东西就顶到
   `NODE_MAX_H`；现在卡面只画一格，其余压成一行读数 —— 再按旧式加就会算出一堆空卡。
   真正要紧的是**别算矮**：卡是 `overflow: hidden`，算矮一格，底行那句「待批」就被裁掉了
   （控件被裁比正文被裁严重得多：正文在抽屉里还看得见，控件裁了就等于功能没了）。 */
/** 抬头那一行（17px 的卡名 + 上下内边距）。 */
const HEAD_H = 44
/** 归属标签那一行（一条 24 高 + 上边距）。 */
const LANES_H = 28
/** 正文一行：15px × 1.6。 */
const LINE_H = 24
/* 卡面上最多画几行正文，超出用省略号截断（与 CSS 那条 `-webkit-line-clamp` **同一个数**）。
   5 不是随手取的：它是"挂满标签的卡仍然不超过 `NODE_MAX_H`"的上界 ——
   44 + 28 + 5×24 + 26 + 34 = 252 ≤ 260。再多一行就要顶破标称高度（268），
   少一行则卡面上那句话被截得太短，作者看不出这一场讲的是什么。 */
const LEAD_MAX_LINES = 5
/** 那行读数（「已填 3/9 格」，它同时是打开抽屉的按钮）。 */
const META_H = 26
/** 底行：调用方那句状态（采纳态那一类）+ 就近动作。 */
const FOOT_H = 34
/** **不许低于这一格**：抬头 + 读数 + 底行 —— 一格正文都不画也得把控件装下。 */
export const NODE_MIN_H = HEAD_H + META_H + FOOT_H
/** 收起的那张卡：只剩抬头 + 读数 + 底行（正文不画，标签也不画）。 */
const COLLAPSED_H = NODE_MIN_H
/** 一行放得下几个汉字：卡宽 500 减掉两条把手区（左右各 34）再除以 15px。 */
const CHARS_PER_LINE = 26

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
  /**
   * 卡面上那一句正文是哪一格（`leadKeyOf(schema.event.cells, nameKey)` 的结果）。
   * 估高要数的就是这一格的字数 —— 与卡片渲染同一个家，不许两边各猜一次。
   */
  leadKey?: string
}

/**
 * 卡面上画的那一句正文取**哪一格**：第一格不是卡片名的内容。
 *
 * ⚠️ 这条规矩只有一个家：布局估高与卡片渲染必须数同一格的字数，
 * 否则估的是「写」那一格、画的是另一格，卡面高度就跟着内容瞎跳。
 * 为什么不直接照调用方点名的 `headline`：分组与线的 `headline` 就是它们的名字那一格。
 */
export function leadKeyOf(keys: string[], nameKey?: string): string | undefined {
  return keys.find((key) => key !== nameKey)
}

/** 一段文大约几行：换行按段算，段内按字数折行（至少一行）。 */
function wrappedLines(text: string): number {
  if (!text) return 1
  return text.split('\n').reduce((n, para) => n + Math.max(1, Math.ceil([...para].length / CHARS_PER_LINE)), 0)
}

/**
 * 一张卡的高度：抬头 +（挂了标签才有）那一行标签 + 一句正文（**最多 `LEAD_MAX_LINES` 行**，
 * 再多就截断）+ 读数 + 底行。封顶 `NODE_MAX_H`，**封底 `MIN_H`**。
 *
 * 封顶是为了不把画布撑成一条条长条；封底是为了那句「待批」不被裁掉。
 * `leadKey` 缺席（调用方没点名的读数）时按"正文零行"估，仍然保底 `MIN_H` —— 那是宁可留白也不裁控件。
 */
function nodeHeight(node: CanvasNodeData, leadKey?: string): number {
  const lead = leadKey ? node.cells[leadKey] ?? '' : ''
  const lines = lead ? Math.min(LEAD_MAX_LINES, wrappedLines(lead)) : 0
  const lanes = node.groupIds?.length || node.threadIds?.length ? LANES_H : 0
  return Math.min(NODE_MAX_H, Math.max(NODE_MIN_H, HEAD_H + lanes + lines * LINE_H + META_H + FOOT_H))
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
  const { events, edges, collapsed, manual = {}, leadKey } = input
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
      const height = collapsed[id] ? COLLAPSED_H : nodeHeight(node, leadKey)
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
