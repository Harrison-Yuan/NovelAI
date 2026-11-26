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

/**
 * 把世界里的某一块**移进可视区**：只平移、不改缩放，且给的是**最小**那一次移动。
 *
 * 为什么要有这一只：作者新建一条、搜索跳到一条、按方向键走到一条之后，那条**必须在屏幕上**。
 * 只做 `select()` 而不滚过去，画出来的那张卡可能整个在视口外 —— 裁切那里会把它的 DOM 渲染出来
 * （`visibleNodeIds` 的 `keep`），而"渲染了"从来不等于"看得见"（看不见 ≠ 不存在 那一族的反面）。
 * 于是最坏的现象是：作者按下「＋」，什么都没发生。
 *
 * 三条刻意的做法：
 * · **最小平移**：已经看得见就一个字都不动；差 10 个像素就只挪 10 个 —— 整屏跳一次
 *   会让人以为画布被重置了（视角这东西一动就该有理由）；
 * · **不改 `scale`**：缩放是作者自己定的，定位一条不该顺手替他放大；
 * · **那块比可视区还大时居中**：两头的约束互相矛盾（`lo > hi`），这时候"贴左边"会让
 *   右半边看不见，居中是唯一两边都不撒谎的放法。
 *
 * ⚠️ 换算走 `worldToScreen` 那一只（全场唯一能信的那一套屏幕↔世界换算），这里不另写公式 ——
 * 另写一份"看起来一样的"就是第二个家，早晚与滚轮缩放那一头给出两个锚点。
 */
export function panToReveal(
  viewport: CanvasViewport,
  rect: Rect,
  size: Size,
  margin = 48
): CanvasViewport {
  if (![rect.x, rect.y, rect.width, rect.height].every((n) => Number.isFinite(n))) return viewport
  if (size.width <= 0 || size.height <= 0) return viewport
  const scale = viewport.scale
  const topLeft = worldToScreen(viewport, { x: rect.x, y: rect.y })
  const w = rect.width * scale
  const h = rect.height * scale

  const axis = (screenPos: number, extent: number, available: number): number => {
    const lo = margin - screenPos // 左/上边缘不许跑到可视区外
    const hi = available - margin - screenPos - extent // 右/下边缘同理
    if (lo > hi) return (available - extent) / 2 - screenPos // 那块比可视区大 ⇒ 居中
    // 已经看得见时这一对约束一正一负，`Math.min(Math.max(0, lo), hi)` 自己就给回 0 ——
    // 不必再写一条"看得见就返回"的短路（那条是死支：它挡不住任何一种写错的挪法）
    return Math.min(Math.max(0, lo), hi)
  }

  return { ...viewport, x: viewport.x + axis(topLeft.x, w, size.width), y: viewport.y + axis(topLeft.y, h, size.height) }
}

/** 容器那一条 CSS transform。**顺序有意义**：先平移再缩放（与 `screenToWorld` 同源）。 */
export function containerTransform(viewport: CanvasViewport): string {
  return `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.scale})`
}

/**
 * 适应视图：把所有东西**装进这一屏**，居中，且**不放大**（`scale ≤ 1`）。
 *
 * 为什么要有这一只：长队列 + 多卷之后，"我到底有多少条、它们怎么分布"这件事得有一眼看得见的地方。
 * 三条刻意的做法：
 * · **不放大**：两三条内容被撑到满屏只会让人以为画布坏了（`fit` 的意思是"装得下"，不是"填满"）；
 * · **居中**：留白两边相等，否则一按就贴到某个角上，作者还得自己挪回来；
 * · **坏读数不动**：没有矩形、容器还没量到、矩形全是 NaN ⇒ 交回 `IDENTITY`（视图层会原样写回去）。
 */
export function fitViewport(rects: Rect[], size: Size, padding = 48): CanvasViewport {
  const usable = rects.filter((rect) => (
    [rect.x, rect.y, rect.width, rect.height].every((n) => Number.isFinite(n)) && rect.width > 0 && rect.height > 0
  ))
  if (!usable.length || size.width <= 0 || size.height <= 0) return IDENTITY
  const minX = Math.min(...usable.map((rect) => rect.x))
  const minY = Math.min(...usable.map((rect) => rect.y))
  const maxX = Math.max(...usable.map((rect) => rect.x + rect.width))
  const maxY = Math.max(...usable.map((rect) => rect.y + rect.height))
  const width = Math.max(1, maxX - minX)
  const height = Math.max(1, maxY - minY)
  const room = {
    width: Math.max(1, size.width - padding * 2),
    height: Math.max(1, size.height - padding * 2),
  }
  const scale = clampScale(Math.min(room.width / width, room.height / height, 1))
  return {
    scale,
    x: (size.width - width * scale) / 2 - minX * scale,
    y: (size.height - height * scale) / 2 - minY * scale,
  }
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
