/**
 * 引擎层 · 无限画布的矩阵（Pan & Zoom）
 *
 * 核心那一招：**不给每个节点算绝对位置**，而是把 `viewport` 当成一只套在所有节点外面的
 * 容器矩阵 —— 渲染时只有容器的 `transform` 变，节点坐标不动。于是：
 * · 平移/缩放的代价与节点数**无关**（不是"改 2000 个节点的 left/top"）；
 * · 节点坐标是画布坐标系（world）里的量，与屏幕像素解耦 ⇒ 换窗口大小不会把布局搅乱。
 *
 * ⚠️ 这一半状态属于**展示层投影**：它**绝不进内容**。存哪儿（localStorage？IndexedDB？
 * 服务端一份用户设置？）是调用方的事 —— 这一层只算矩阵，一个存储 API 都不碰。
 *
 * 每条换算都是纯函数 ⇒ 可以直接被 `*.test.ts` 用 node --test 跑（不需要渲染夹具）。
 * `screenToWorld` / `worldToScreen` / `worldWindow` 一并从 `index.ts` 导出：
 * 调用方要做"滚到某一条"、"把某个浮层钉在某个节点上"这类事时，必须拿得到同一套换算，
 * 另写一份就是第二个家。
 */
import type { CanvasPoint, CanvasViewport } from '../types.ts'

export const MIN_SCALE = 0.2
const MAX_SCALE = 2.5
const DEFAULT_SCALE = 1

export const IDENTITY: CanvasViewport = { x: 0, y: 0, scale: DEFAULT_SCALE }

export function clampScale(scale: number): number {
  // 一条规则，不留特例：非数字回落成缺省，其余一律夹进 `[MIN, MAX]`。
  // `0` 与负数落进"太小"那一档 ⇒ **夹完必定 ≥ MIN_SCALE（0.2）**，
  // 这一条就是 `dragMath.dragTo` 那里不再写除零兜底的凭据（那条分支曾经空转）。
  if (!Number.isFinite(scale)) return DEFAULT_SCALE
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale))
}

/** 平移：加在容器上，与 scale **无关**（拖 100 个像素就是 100 个屏幕像素）。 */
export function panBy(viewport: CanvasViewport, dx: number, dy: number): CanvasViewport {
  return { ...viewport, x: viewport.x + dx, y: viewport.y + dy }
}

/**
 * 以**光标为锚**缩放：滚轮时画面不能往指外跑，用户盯着的那个点必须还在原地。
 *
 * 推导（一次说清，免得下次有人"顺手简化成 `x *= factor`"）：
 * 设缩放前 `w = (p - x) / s`，要求缩放后同一个 `w` 仍落在 `p` ⇒
 * `p = x' + w * s'` ⇒ `x' = p - (p - x) * (s' / s)`。
 * 少除以旧 scale 的那一步是这类画布最常见的一处错：缩放会往左上角漂移。
 */
export function zoomAt(viewport: CanvasViewport, factor: number, cursor: CanvasPoint): CanvasViewport {
  const next = clampScale(viewport.scale * factor)
  if (next === viewport.scale) return viewport
  const ratio = next / viewport.scale
  return {
    scale: next,
    x: cursor.x - (cursor.x - viewport.x) * ratio,
    y: cursor.y - (cursor.y - viewport.y) * ratio,
  }
}

export function screenToWorld(viewport: CanvasViewport, point: CanvasPoint): CanvasPoint {
  return { x: (point.x - viewport.x) / viewport.scale, y: (point.y - viewport.y) / viewport.scale }
}

export function worldToScreen(viewport: CanvasViewport, point: CanvasPoint): CanvasPoint {
  return { x: point.x * viewport.scale + viewport.x, y: point.y * viewport.scale + viewport.y }
}

/** 容器那一条 CSS transform。**顺序有意义**：先平移再缩放（与 `screenToWorld` 同源）。 */
export function containerTransform(viewport: CanvasViewport): string {
  return `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.scale})`
}

/**
 * 视口在世界坐标系里看得见的那一块 —— 裁切（`viewportCull.ts`）与"滚到某一条"都吃它。
 */
export function worldWindow(viewport: CanvasViewport, size: Size): Rect {
  const origin = screenToWorld(viewport, { x: 0, y: 0 })
  const far = screenToWorld(viewport, { x: size.width, y: size.height })
  return { x: origin.x, y: origin.y, width: far.x - origin.x, height: far.y - origin.y }
}

export interface Size {
  width: number
  height: number
}

export interface Rect {
  x: number
  y: number
  width: number
  height: number
}
