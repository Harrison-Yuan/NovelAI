/**
 * 引擎层 · 连线的纯计算（**不含状态、不碰 DOM**）
 *
 * 三件事各自是"算错一次就会被作者当成 bug"的：
 * · **端口坐标**：从哪一格拖出来（右中 / 左中），预览线与落地边都靠它；
 * · **落点是哪张卡**：只用**布局矩形**判定，不用 DOM —— 视口外的卡也必须能连上
 *   （裁切只决定画不画 DOM，不决定哪些条目算数，这一族老病与 `dragMath` 同源）；
 * · **这条边合不合法**：自连 / 重复 / 成环 / 主线单一路径。四条与后端 `graph_rules`
 *   一一对应 —— 前端先判是为了**当场说清**，后端再判是为了**守住绕过 UI 的写入**。
 */
import type { CanvasEdge, CanvasPoint } from '../types.ts'
import type { LayoutNode } from './canvasLayout.ts'

export type PortSide = 'out' | 'in'

export type ConnectProblem = 'self' | 'duplicate' | 'cycle' | 'mainOut' | 'mainIn'

/** 这一张卡的某个端口在画布坐标系里的位置。 */
export function portPoint(node: LayoutNode, side: PortSide): CanvasPoint {
  return {
    x: side === 'out' ? node.x + node.width : node.x,
    y: node.y + node.height / 2,
  }
}

/** 这一点落在哪张卡上（半边相交不算，必须真在矩形里）。 */
export function nodeAt(nodes: LayoutNode[], point: CanvasPoint): LayoutNode | undefined {
  return nodes.find((node) => (
    point.x >= node.x &&
    point.x <= node.x + node.width &&
    point.y >= node.y &&
    point.y <= node.y + node.height
  ))
}

/**
 * "从这里再拖一条**主线**"会不会撞车 —— 松手在空白、准备新建一场戏时用它。
 *
 * 单独一条是因为那时**还没有目标节点**：`connectProblem` 要两个端点，
 * 而这里只问"起点还有没有主线名额"。不先问的话，作者会先看到一张新卡被建出来、
 * 再被后端把那条边拒掉，留下一张孤零零的卡。
 */
export function newFromProblem(edges: CanvasEdge[], from: string, main: boolean): ConnectProblem | null {
  if (!main) return null
  return edges.some((edge) => edge.main && edge.from === from) ? 'mainOut' : null
}

/**
 * 加一条 `from → to` 会不会违反那两条不变量。`null` = 可以连。
 *
 * **主线单一路径**：`main: true` 的边整体构成一条路径 —— 所以每个事件至多一个主线后继、
 * 至多一个主线前驱。分叉 / 合入照旧允许，但它们只能是支线（`main: false`）。
 */
export function connectProblem(
  edges: CanvasEdge[],
  from: string,
  to: string,
  main: boolean
): ConnectProblem | null {
  if (from === to) return 'self'
  if (edges.some((edge) => edge.from === from && edge.to === to)) return 'duplicate'

  // 成环：在现有边上从 `to` 出发能不能走回 `from`
  const adjacency = new Map<string, string[]>()
  for (const edge of edges) {
    const list = adjacency.get(edge.from)
    if (list) list.push(edge.to)
    else adjacency.set(edge.from, [edge.to])
  }
  const seen = new Set<string>([to])
  const stack = [to]
  while (stack.length) {
    const at = stack.pop() as string
    if (at === from) return 'cycle'
    for (const next of adjacency.get(at) ?? []) {
      if (!seen.has(next)) {
        seen.add(next)
        stack.push(next)
      }
    }
  }

  if (main) {
    if (edges.some((edge) => edge.main && edge.from === from)) return 'mainOut'
    if (edges.some((edge) => edge.main && edge.to === to)) return 'mainIn'
  }
  return null
}
