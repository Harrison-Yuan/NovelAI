/**
 * 引擎层 · 视口外节点的卸载（虚拟列表那套想法）
 *
 * ⚠️ 两条边界，写坏了都比不做更糟：
 *
 * 1. **看不见 ≠ 不存在**。裁切只决定"这一帧画哪些 DOM"，绝不决定"哪些条目算数"：
 *    列表顺序、链线端点、"第几行"那句读数都从**全量**算（`canvasLayout.ts` 收整份输入）。
 *    把顺序按可见集算，界面就会看见"第 3 行"在两处之间跳。
 * 2. **选中的那一条永远画出来**。裁掉选区 = 刚打的字凭空消失，
 *    而 contenteditable 的焦点还在它上面 —— 那种"看着丢了"比丢真东西更难查。
 *
 * 还有第三件事在这一层之外，但在这里记一句：调用方的数据今天可能只有几条，
 * 所以这一族裁切像是给"以后"准备的。它今天就能被单元测试驱动（不需要 2000 个节点），
 * 而没有测试的裁切代码是**已经在付账的复杂度** —— 因此这里只做一个纯函数，不做窗口化滚动器。
 */
import type { Rect, Size } from './viewportMath.ts'
import { worldWindow } from './viewportMath.ts'
import type { LayoutNode } from './canvasLayout.ts'

/** 视口外多留一圈，滚轮时边缘不会一片空白追着刷新。 */
const OVERSCAN = 240

/** 平移/缩放那一只矩阵（这里只吃 scale 与 x/y，不依赖名字）。 */
type ViewportLike = { x: number; y: number; scale: number }

function nodeRect(node: LayoutNode): Rect {
  return { x: node.x, y: node.y, width: node.width, height: node.height }
}

export function expand(rect: Rect, by: number): Rect {
  return { x: rect.x - by, y: rect.y - by, width: rect.width + by * 2, height: rect.height + by * 2 }
}

function intersects(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y
}

/**
 * 这一帧要画的节点 id 集合。
 *
 * `keep` 里那几条（选中的、正在编辑的）无条件进来 —— 见文件头那条 2。
 */
export function visibleNodeIds(
  nodes: LayoutNode[],
  viewport: ViewportLike,
  size: Size,
  keep: Array<string | null> = []
): Set<string> {
  const world = expand(worldWindow(viewport, size), OVERSCAN)
  const out = new Set<string>()
  for (const node of nodes) {
    if (intersects(nodeRect(node), world)) out.add(node.id)
  }
  for (const id of keep) if (id) out.add(id)
  return out
}

/**
 * 横道要不要画。返回**下标**而不是横道 id：
 * 「没归属」那一道没有 id，而它必须能被裁出来 —— 那道承载的是"这些行还没挂上去"这句话，
 * 它空着也得画（`看不见 ≠ 不存在` 那一族）。
 */
export function visibleLanes(
  lanes: Array<{ laneId: string | null; x: number; y: number; width: number; height: number }>,
  viewport: ViewportLike,
  size: Size
): Set<number> {
  const world = expand(worldWindow(viewport, size), OVERSCAN)
  const out = new Set<number>()
  lanes.forEach((lane, index) => {
    if (intersects({ x: lane.x, y: lane.y, width: lane.width, height: lane.height }, world)) out.add(index)
  })
  return out
}
