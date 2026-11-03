/**
 * 引擎层 · 拖拽（区分"拖画布"与"拖节点"）
 *
 * 这一只文件里唯一要紧的一条，是作者点出来的那句：**拖节点时要把手 screen 上的位移除以
 * 当前的 `scale`**，否则画布放大 2 倍之后节点会跑两倍快（缩小则跟不上手）。
 * 两个位移是**两种不同的量**：
 * · 拖画布改的是容器矩阵的 `x/y`（屏幕像素，不除以 scale）；
 * · 拖节点改的是节点在 world 坐标系里的坐标（**必须除以 scale**）。
 * 混用 == 同一个表达式在两种缩放给出两个答案，那与"字段说 3、位置在 5"是同一条病。
 */
import type { Point, Viewport } from './outlineCanvas.types.ts'

export type DragTarget = { kind: 'canvas' } | { kind: 'node'; id: string }

interface DragSession {
  target: DragTarget
  /** 起手那一点的屏幕坐标 */
  from: Point
  /** 起手时该对象的位置（canvas=容器 x/y；node=节点 world x/y） */
  origin: Point
  scale: number
}

export function beginDrag(target: DragTarget, from: Point, origin: Point, viewport: Viewport): DragSession {
  return { target, from, origin, scale: viewport.scale }
}

/**
 * 拖到屏幕坐标 `to` 时，那个对象**应该在**哪里。
 *
 * ⚠️ 返回的是"新位置"而不是"增量"：调用方（视图层）拿到就直接写进 Store ——
 * 于是"拖拽"这个动作在 Store 里与"输入坐标"是同一件事，没有第二条通路。
 */
export function dragTo(session: DragSession, to: Point): Point {
  const dx = to.x - session.from.x
  const dy = to.y - session.from.y
  if (session.target.kind === 'canvas') {
    return { x: session.origin.x + dx, y: session.origin.y + dy }
  }
  // 这里**不写除零兜底**：`scale` 只可能来自 `clampScale` 之后那份读数，而它夹出的
  // 下限是 `MIN_SCALE`（0.2）—— 除数恒为正数不是运气，是那只函数给的凭据。
  // 这一条以前有一条 `scale === 0` 的分支守着，它永远走不到；§二十五 教过：
  // **空转的防御分支不是安全，是让下一个人以为除零真能发生**。
  return { x: session.origin.x + dx / session.scale, y: session.origin.y + dy / session.scale }
}

/**
 * 落点在哪一卷的泳道里 ⇒ 这一条事件的归属标签该怎么改（拖进/拖出卷）。
 *
 * ⚠️ 命中判据只用**布局算出来的矩形**，不用 DOM 量出来的 —— 视图层可以被裁切（视口外不渲染），
 * 那时 DOM 上根本没有这个节点，而归属必须照样能算（"看不见 ≠ 不存在"那一族老病）。
 * 落在所有泳道之外 ⇒ `null`（不猜测、不吸附、不改标签）。
 */
export function laneHit(lanes: Lane[], point: Point): string | null {
  for (const lane of lanes) {
    if (inRect(point, lane)) return lane.volumeId
  }
  return null
}

export interface Lane {
  /** 未定卷那一条用 `null`（它没有卷可认领，但事件得有个位置画）。 */
  volumeId: string | null
  x: number
  y: number
  width: number
  height: number
}

function inRect(point: Point, rect: { x: number; y: number; width: number; height: number }): boolean {
  return (
    point.x >= rect.x &&
    point.x <= rect.x + rect.width &&
    point.y >= rect.y &&
    point.y <= rect.y + rect.height
  )
}
