/**
 * 引擎层 · 方向键走到哪一条（**纯函数**）
 *
 * 为什么要有它：一块能摆几十条的画布上，作者想逐条看一遍只能拖、缩放、点卡片 ——
 * 而"顺着这条链读一遍"正是这块画布的读法（x 来自队列位置）。方向键是该有的通路，
 * 它必须从**数据与布局**算，不许在视图层写一套"看起来差不多"的邻居判断。
 *
 * 四个键各自的语义，都对得上这里的一种真实结构：
 *
 * · `←` / `→`：
 *   - 队列里的行 ⇒ 走的是**链**（列表顺序，`Layout.order`），与它挂在哪条横道无关；
 *   - 横道自己的卡 ⇒ 走的是那张**平表的顺序**。横道不在链上，所以给它链的邻居是撒谎。
 * · `↑` / `↓`：换到**竖直方向上最近的那一横道**，用 x 中心最接近来破平 ——
 *   这就是"同一条链上往上/往下挪一道"的样子，也是这块版面上唯一能从布局算出来的邻居。
 *
 * 两条边界要说清：
 * · 没有选区时 `←`/`→` 从**头/尾**开始（`order[0]` / 最后一个），不是什么都不动 ——
 *   刚开一扇窗时作者按方向键，本意就是"从这里开始走"；
 * · 走到边界**不回绕**（`→` 停在最后一条）。链有头尾，绕回去会让人迷失方向；
 *   回绕属于"跳到下一条命中"那一族（搜索那里回绕，理由见 `canvasSearch.stepHit`），
 *   两件事不同形就别共用一个规矩。
 */

import type { Layout } from './canvasLayout.ts'

export interface FocusNode {
  id: string
  /** 这一张卡是哪一列（角色名，不是调用方那两列叫什么）。 */
  kind: 'sequence' | 'lane'
  x: number
  y: number
  width: number
  height: number
  /** 队列的列表位置 / 横道的平表位置。 */
  order: number
}

export type FocusDirection = 'left' | 'right' | 'up' | 'down'

export interface FocusInput {
  nodes: FocusNode[]
  /** 队列按列表位置的 id 串（就是 `Layout.order`）。 */
  chain: string[]
  current: string | null
  direction: FocusDirection
}

const centerX = (node: FocusNode): number => node.x + node.width / 2

/** 同一张平面上按 `order` 排好同类卡（横道卡之间才比横道顺序）。 */
function siblingsOf(nodes: FocusNode[], node: FocusNode): FocusNode[] {
  return nodes.filter((other) => other.kind === node.kind).sort((a, b) => a.order - b.order)
}

export function stepFocus(input: FocusInput): string | null {
  const { nodes, chain, current, direction } = input
  if (!nodes.length) return null

  const byId = new Map(nodes.map((node) => [node.id, node]))
  if (!current) {
    // 空选区起手：←/→ 落到链的头/尾；↑/↓ 落到最上/最下那道的第一张卡
    if (direction === 'left') return chain[0] ?? nodes[0]?.id ?? null
    if (direction === 'right') return chain[chain.length - 1] ?? nodes[0]?.id ?? null
    const sorted = [...nodes].sort((a, b) => a.y - b.y || a.x - b.x)
    const last = [...nodes].sort((a, b) => b.y - a.y || a.x - b.x)
    return (direction === 'up' ? sorted[0] : last[0])?.id ?? null
  }

  const node = byId.get(current)
  if (!node) return null

  if (direction === 'left' || direction === 'right') {
    const forward = direction === 'right'
    if (node.kind === 'sequence') {
      const at = chain.indexOf(node.id)
      if (at < 0) return null
      const next = at + (forward ? 1 : -1)
      return next >= 0 && next < chain.length ? chain[next] : node.id
    }
    const rows = siblingsOf(nodes, node)
    const at = rows.findIndex((row) => row.id === node.id)
    const next = at + (forward ? 1 : -1)
    return next >= 0 && next < rows.length ? rows[next].id : node.id
  }

  // ↑ / ↓：竖直方向上严格分离的那些卡里，取**先按垂直距离、再按水平距离**最近的一张
  const below = direction === 'down'
  const candidates = nodes
    .filter((other) => other.id !== node.id)
    .filter((other) => (below ? other.y > node.y + node.height - 1 : other.y + other.height < node.y + 1))
  if (!candidates.length) return node.id
  const vertical = (other: FocusNode): number =>
    below ? other.y - (node.y + node.height) : node.y - (other.y + other.height)
  const best = [...candidates].sort((a, b) => {
    const gap = vertical(a) - vertical(b)
    if (gap !== 0) return gap
    return Math.abs(centerX(a) - centerX(node)) - Math.abs(centerX(b) - centerX(node))
  })[0]
  return best?.id ?? node.id
}

/**
 * 布局 → 漫游要吃的那张表。
 *
 * 单独放出来有两个理由：① `order` 该取哪一个**是布局的事**（队列取列表位置、横道取平表位置），
 * 视图层自己拼就会在两处各猜一遍；② 它得能被纯函数测试直接喂一份 `Layout` 跑，
 * 而不必渲染任何东西。
 */
export function focusNodes(layout: Layout): FocusNode[] {
  return layout.nodes.map((node) => ({
    id: node.id,
    kind: node.kind,
    x: node.x,
    y: node.y,
    width: node.width,
    height: node.height,
    order: node.kind === 'sequence' ? layout.order.indexOf(node.id) : node.laneOrder,
  }))
}
