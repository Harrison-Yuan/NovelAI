/**
 * 引擎层 · 拖拽（区分"拖画布"与"拖节点"，以及"落在哪一条横道上"）
 *
 * 这一只文件里唯一要紧的一条：**拖节点时要把手上的屏幕位移除以当前的 `scale`**，
 * 否则画布放大 2 倍之后节点会跑两倍快（缩小则跟不上手）。
 * 两个位移是**两种不同的量**：
 * · 拖画布改的是容器矩阵的 `x/y`（屏幕像素，不除以 scale）；
 * · 拖节点改的是节点在 world 坐标系里的坐标（**必须除以 scale**）。
 * 混用 == 同一个表达式在两种缩放给出两个答案。
 *
 * 落点那一半要说清它算的是**什么**：命中一条横道 = 给这一行**加一个归属标签**，
 * 不是"换父节点"。组件的数据里根本没有 `parent` 这个键，所以这里翻不出"摘下/挂上"那种动作。
 */
import type { CanvasPoint, CanvasViewport } from '../types.ts'

export type DragTarget = { kind: 'canvas' } | { kind: 'node'; id: string }

export interface DragSession {
  target: DragTarget
  /** 起手那一点的屏幕坐标 */
  from: CanvasPoint
  /** 起手时该对象的位置（canvas=容器 x/y；node=节点 world x/y） */
  origin: CanvasPoint
  scale: number
}

export function beginDrag(
  target: DragTarget,
  from: CanvasPoint,
  origin: CanvasPoint,
  viewport: CanvasViewport
): DragSession {
  return { target, from, origin, scale: viewport.scale }
}

/**
 * 拖到屏幕坐标 `to` 时，那个对象**应该在**哪里。
 *
 * ⚠️ 返回的是"新位置"而不是"增量"：调用方拿到就直接写进 Store ——
 * 于是"拖拽"这个动作在 Store 里与"输入坐标"是同一件事，没有第二条通路。
 */
export function dragTo(session: DragSession, to: CanvasPoint): CanvasPoint {
  const dx = to.x - session.from.x
  const dy = to.y - session.from.y
  if (session.target.kind === 'canvas') {
    return { x: session.origin.x + dx, y: session.origin.y + dy }
  }
  // 这里**不写除零兜底**：`scale` 只可能来自 `clampScale` 之后那份读数，而它夹出的
  // 下限是 `MIN_SCALE`（0.2）—— 除数恒为正数不是运气，是那只函数给的凭据。
  // 这一条以前有一条 `scale === 0` 的分支守着，它永远走不到；
  // **空转的防御分支不是安全，是让下一个人以为除零真能发生**。
  return { x: session.origin.x + dx / session.scale, y: session.origin.y + dy / session.scale }
}

/**
 * 落在哪一条横道里 ⇒ 这一行的归属标签该加什么。
 *
 * ⚠️ 命中判据只用**布局算出来的矩形**，不用 DOM 量出来的 —— 视图层可以被裁切（视口外不渲染），
 * 那时 DOM 上根本没有这个节点，而归属必须照样能算（"看不见 ≠ 不存在"那一族老病）。
 * 落在所有横道之外 ⇒ `null`（不猜测、不吸附、不改标签）。
 *
 * ⚠️ 命中「没归属」那一道时交回的是 `{ laneId: null }` 而**不是** `null`：
 * 那道不是一条横道，但它是一个**明确的落点** —— 把一条事件丢进去 = "从所有横道里摘掉"。
 * 这里若返回 `null`，归属就只能加、不能减（作者唯一的办法是删掉整卷）。
 */
export interface LaneHit {
  /** `null` = 落在「没归属」那一道上（它是落点，不是横道）。 */
  laneId: string | null
}

export function laneHit(lanes: Lane[], point: CanvasPoint): LaneHit | null {
  for (const lane of lanes) {
    if (inRect(point, lane)) return { laneId: lane.laneId }
  }
  return null
}

/** 落在第几道（只看真横道，`没归属` 那道不参与排序）。落点在上半 = 那道之前的空位。 */
export function laneDropIndex(lanes: Lane[], point: CanvasPoint): number {
  let index = 0
  for (const lane of lanes) {
    if (lane.laneId === null) continue
    if (point.y >= lane.y + lane.height / 2) index += 1
  }
  return index
}

/** 一张最小的布局矩形（与 `LayoutNode` 结构相同，但不 import 它 —— 引擎层两只文件不许互相当类型根）。 */
interface RectNode {
  id: string
  x: number
  y: number
  width: number
  height: number
}

/** 框选：这一块世界矩形里碰到了哪几张。半边相交也算（与裁切同一套判定）。 */
export function nodesInRect(nodes: RectNode[], rect: { x: number; y: number; width: number; height: number }): string[] {
  return nodes
    .filter((node) => (
      node.x < rect.x + rect.width &&
      node.x + node.width > rect.x &&
      node.y < rect.y + rect.height &&
      node.y + node.height > rect.y
    ))
    .map((node) => node.id)
}

/** 这一点在不在这张卡的矩形里（"拖到另一张卡身上 = 换到它那个位置"用它）。 */
export function hitNode(node: RectNode, point: CanvasPoint): boolean {
  return (
    point.x >= node.x &&
    point.x <= node.x + node.width &&
    point.y >= node.y &&
    point.y <= node.y + node.height
  )
}

export interface Lane {
  /** 没归属那一条用 `null`（它不是一条横道，只是"还没放上去"的那些行的落点）。 */
  laneId: string | null
  x: number
  y: number
  width: number
  height: number
  /** 这一道是否收起（收起时行不画、条数写在带上）。布局算出来的读数。 */
  collapsed?: boolean
  /** 这一道里有多少行（收起时那句"还有几条"要用它）。 */
  count?: number
}

function inRect(point: CanvasPoint, rect: { x: number; y: number; width: number; height: number }): boolean {
  return (
    point.x >= rect.x &&
    point.x <= rect.x + rect.width &&
    point.y >= rect.y &&
    point.y <= rect.y + rect.height
  )
}
