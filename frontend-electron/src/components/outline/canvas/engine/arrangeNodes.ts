/**
 * 引擎层 · 多选之后"排整齐"（对齐 / 等距分布）
 *
 * 只算**要挪哪几张、挪到哪**，不碰状态：调用方把这一串交给 `setPositions`，
 * 一批位置 = 一条撤销（与拖一张卡是同一件事，不是 N 件）。
 *
 * 两条口径：
 * · **对齐**用选区的**外接矩形**当基准（左/中/右 × 上/中/下）—— 不拿"第一个选中的"当基准，
 *   那样结果取决于点选顺序，作者第二次做同样的操作会得到另一个形状；
 * · **等距**按**边缘间距**均分（不是中心距均分）：卡高矮不一，中心距均分会让视觉缝隙不匀。
 *   首尾两张不动，中间的按 `(总跨度 − 尺寸之和) / (n − 1)` 落位 —— 首尾本来就贴着边界，
 *   公式代入后它们的位置不变，所以不必再写一条"首尾不许动"的特判。
 */
import type { LayoutNode } from './canvasLayout.ts'
import type { CanvasPointMove } from '../types.ts'

/** 六种对齐：三条竖线（左/中/右）× 三条横线（上/中/下）。 */
export type AlignMode = 'left' | 'centerX' | 'right' | 'top' | 'middleY' | 'bottom'
/** 两个方向上的等距分布。 */
export type DistributeAxis = 'x' | 'y'

/** 选区里**布局认得的**那几张（不在布局里的号不参与；分组/线本来就不是节点）。 */
function picked(nodes: LayoutNode[], ids: string[]): LayoutNode[] {
  const wanted = new Set(ids)
  return nodes.filter((node) => wanted.has(node.id))
}

function move(node: LayoutNode, x: number, y: number): CanvasPointMove[] {
  if (x === node.x && y === node.y) return []
  return [{ id: node.id, from: { x: node.x, y: node.y }, to: { x, y } }]
}

/**
 * 对齐：少于两张时什么都不做（一张卡"左对齐"没有意义，也不该进撤销栈）。
 * 已经在位的那几张不产生挪位 —— 一次"什么都没动"的动作不许举脏标记。
 */
export function alignMoves(nodes: LayoutNode[], ids: string[], mode: AlignMode): CanvasPointMove[] {
  const cards = picked(nodes, ids)
  if (cards.length < 2) return []
  const left = Math.min(...cards.map((node) => node.x))
  const right = Math.max(...cards.map((node) => node.x + node.width))
  const top = Math.min(...cards.map((node) => node.y))
  const bottom = Math.max(...cards.map((node) => node.y + node.height))
  const centerX = (left + right) / 2
  const middleY = (top + bottom) / 2

  return cards.flatMap((node) => {
    let x = node.x
    let y = node.y
    if (mode === 'left') x = left
    else if (mode === 'centerX') x = centerX - node.width / 2
    else if (mode === 'right') x = right - node.width
    else if (mode === 'top') y = top
    else if (mode === 'middleY') y = middleY - node.height / 2
    else y = bottom - node.height
    return move(node, x, y)
  })
}

/**
 * 等距分布：少于三张时什么都不做（两张之间没有"中间"可谈）。
 * 按当前坐标排序，首尾保持原位，中间几张落到等间隙的位置上。
 */
export function distributeMoves(nodes: LayoutNode[], ids: string[], axis: DistributeAxis): CanvasPointMove[] {
  const cards = picked(nodes, ids)
  if (cards.length < 3) return []
  const start = (node: LayoutNode): number => (axis === 'x' ? node.x : node.y)
  const size = (node: LayoutNode): number => (axis === 'x' ? node.width : node.height)
  const sorted = [...cards].sort((a, b) => start(a) - start(b))
  const first = sorted[0]!
  const last = sorted[sorted.length - 1]!
  const span = start(last) + size(last) - start(first)
  const used = sorted.reduce((sum, node) => sum + size(node), 0)
  const gap = (span - used) / (sorted.length - 1)

  let cursor = start(first)
  return sorted.flatMap((node) => {
    const at = cursor
    cursor += size(node) + gap
    return axis === 'x'
      ? move(node, at, node.y)
      : move(node, node.x, at)
  })
}
