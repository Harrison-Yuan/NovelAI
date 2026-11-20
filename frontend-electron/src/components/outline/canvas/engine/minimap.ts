/**
 * 引擎层 · 小地图的换算（纯函数）
 *
 * 小地图要回答两个方向的问题，而它们必须用**同一份比例**（各算一遍的那一刻，
 * 方框会慢慢与卡对不上，还不报错）：
 * · 世界坐标 → 小地图坐标（把卡画成一个个小方块、把可视区画成一个框）；
 * · 小地图坐标 → 世界坐标（点一下/拖一下，把视口挪过去）。
 *
 * 取景口径：**只按卡片**。把当前可视区也算进去的话，"拖小地图"会变成一只反馈环
 * （指针坐标 → 挪视口 → 取景变大 → 同一指针落到的世界点又变了 ⇒ 方框在手底下抖）。
 * 可视区那个框按同一份比例画，超出取景的部分由 SVG 自己裁掉。
 * 比例**只缩不放**（`≤ 1`）：两三条内容被撑成满格，作者会以为整张图就这么点。
 */
import type { LayoutNode } from './canvasLayout.ts'
import type { CanvasPoint, CanvasViewport } from '../types.ts'
import type { Size } from './viewportMath.ts'

export interface MiniMapView {
  /** 世界 → 小地图的缩放（0 = 还没有东西可画）。 */
  scale: number
  /** 世界原点落在小地图上的位置。 */
  offset: CanvasPoint
  /** 取景框在世界里的尺寸（调试与判据用）。 */
  world: Size
}

const EMPTY: MiniMapView = { scale: 0, offset: { x: 0, y: 0 }, world: { width: 0, height: 0 } }

export function miniMapView(nodes: LayoutNode[], box: Size, padding = 8): MiniMapView {
  if (box.width <= 0 || box.height <= 0) return EMPTY
  const rects = nodes
    .filter((node) => node.width > 0 && node.height > 0)
    .map((node) => ({ x: node.x, y: node.y, width: node.width, height: node.height }))
  if (!rects.length) return EMPTY

  const minX = Math.min(...rects.map((rect) => rect.x))
  const minY = Math.min(...rects.map((rect) => rect.y))
  const maxX = Math.max(...rects.map((rect) => rect.x + rect.width))
  const maxY = Math.max(...rects.map((rect) => rect.y + rect.height))
  const width = Math.max(1, maxX - minX)
  const height = Math.max(1, maxY - minY)
  const room = {
    width: Math.max(1, box.width - padding * 2),
    height: Math.max(1, box.height - padding * 2),
  }
  const scale = Math.min(room.width / width, room.height / height, 1)
  return {
    scale,
    offset: {
      x: (box.width - width * scale) / 2 - minX * scale,
      y: (box.height - height * scale) / 2 - minY * scale,
    },
    world: { width, height },
  }
}

/** 世界坐标 → 小地图坐标。 */
export function miniPoint(view: MiniMapView, point: CanvasPoint): CanvasPoint {
  return { x: view.offset.x + point.x * view.scale, y: view.offset.y + point.y * view.scale }
}

/** 小地图坐标 → 世界坐标（`scale = 0` 时交回原点，调用方不该在这之前画它）。 */
export function worldAtMini(view: MiniMapView, point: CanvasPoint): CanvasPoint {
  if (view.scale <= 0) return { x: 0, y: 0 }
  return { x: (point.x - view.offset.x) / view.scale, y: (point.y - view.offset.y) / view.scale }
}

/**
 * 把世界的某一点摆到**屏幕正中**（小地图点一下的语义），缩放不动。
 * 推导只这一行：屏幕上 `center = world * scale + viewport` ⇒ 反解 `viewport`。
 */
export function viewportCenteredOn(
  viewport: CanvasViewport,
  world: CanvasPoint,
  size: Size
): CanvasViewport {
  return {
    ...viewport,
    x: size.width / 2 - world.x * viewport.scale,
    y: size.height / 2 - world.y * viewport.scale,
  }
}
