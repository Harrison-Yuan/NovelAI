/**
 * 引擎层 · 因果边的几何（纯函数）
 *
 * 一条边有两个用处，而它们必须读**同一份控制点**：
 * · 画出来（SVG path 的 `d`）；
 * · 在它的中点放一枚"在这里插一条"的按钮（Dify `custom-edge.tsx` 的 `EdgeLabelRenderer`
 *   就是这件事 —— 线中点那一下是作者说"这场戏夹在这两场中间"最自然的手势）。
 *
 * 各算一遍的话，按钮会慢慢从线上漂走（改一次弯曲系数就漂一点），而这种漂移不报错。
 * 所以中点从路径本身取：正向边取三次贝塞尔 `t = 0.5` 那一处；
 * 回头边是两段曲线在 `(中点, dip)` 相接，接点就是它的中点。
 *
 * ⚠️ 这里只有几何，没有"能不能插"的判断（那在 `connectMath`）；也没有 DOM。
 */
import type { LayoutNode } from './canvasLayout.ts'
import type { CanvasPoint } from '../types.ts'

export interface EdgeCurve {
  /** SVG path。 */
  d: string
  /** 线的中点（世界坐标）：放"在中间插入"那枚按钮的地方。 */
  mid: CanvasPoint
}

/** 出边接在右中、入边接在左中（与端口那两份坐标同源，见 `connectMath.portPoint`）。 */
function anchors(node: LayoutNode): { left: CanvasPoint; right: CanvasPoint } {
  return {
    left: { x: node.x, y: node.y + node.height / 2 },
    right: { x: node.x + node.width, y: node.y + node.height / 2 },
  }
}

/** 三次贝塞尔在 `t` 处的点。 */
function cubicAt(p0: CanvasPoint, p1: CanvasPoint, p2: CanvasPoint, p3: CanvasPoint, t: number): CanvasPoint {
  const u = 1 - t
  const a = u * u * u
  const b = 3 * u * u * t
  const c = 3 * u * t * t
  const d = t * t * t
  return {
    x: a * p0.x + b * p1.x + c * p2.x + d * p3.x,
    y: a * p0.y + b * p1.y + c * p2.y + d * p3.y,
  }
}

/** 一条从左到右的贝塞尔；往回走时绕到下面，不穿过任何一张卡。 */
export function edgeCurve(from: LayoutNode, to: LayoutNode): EdgeCurve {
  const start = anchors(from).right
  const end = anchors(to).left
  const dx = Math.max(48, Math.abs(end.x - start.x) / 2)
  if (end.x >= start.x) {
    const c1 = { x: start.x + dx, y: start.y }
    const c2 = { x: end.x - dx, y: end.y }
    return {
      d: `M ${start.x} ${start.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${end.x} ${end.y}`,
      mid: cubicAt(start, c1, c2, end, 0.5),
    }
  }
  const dip = Math.max(start.y, end.y) + 56
  const middle = { x: (start.x + end.x) / 2, y: dip }
  return {
    d:
      `M ${start.x} ${start.y} C ${start.x + dx} ${start.y}, ${start.x + dx} ${dip}, ${middle.x} ${middle.y} ` +
      `C ${end.x - dx} ${dip}, ${end.x - dx} ${end.y}, ${end.x} ${end.y}`,
    // 两段在这里相接：接点就是整条回头线的中点（也正好在两张卡下方的空处）
    mid: middle,
  }
}
