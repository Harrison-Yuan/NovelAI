/**
 * 引擎层 · 拖拽（区分"拖画布"与"拖节点"）
 *
 * 这一只文件里唯一要紧的一条：**拖节点时要把手上的屏幕位移除以当前的 `scale`**，
 * 否则画布放大 2 倍之后节点会跑两倍快（缩小则跟不上手）。
 * 两个位移是**两种不同的量**：
 * · 拖画布改的是容器矩阵的 `x/y`（屏幕像素，不除以 scale）；
 * · 拖节点改的是节点在 world 坐标系里的坐标（**必须除以 scale**）。
 * 混用 == 同一个表达式在两种缩放给出两个答案。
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
  return { x: session.origin.x + dx / session.scale, y: session.origin.y + dy / session.scale }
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
