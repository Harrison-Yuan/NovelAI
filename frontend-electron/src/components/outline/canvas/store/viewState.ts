/**
 * 数据层 · 视图态（展示层那一半）的**形状守卫**
 *
 * ⚠️ 这一只文件里**一个存储 API 都没有**。
 * 视图态（视角、坐标、折叠）**绝不进内容**，但它存哪儿是**调用方的事**：
 * localStorage、IndexedDB、服务端一份用户设置、还是干脆每次从默认值起 —— 组件不许替调用方决定，
 * 更不许自己伸手碰 `localStorage`（那等于把"这份东西住在哪"长进组件里，
 * 开源出去之后第一个想换落点的人就得 fork）。
 * 本项目把落点放在 `components/outline/canvasViewStorage.ts`（按作品分键的 localStorage）。
 *
 * 但**形状校验**属于组件：它知道 `viewport.positions.collapsed` 各自长什么样，
 * 也知道一份坏读数会把画布弄成什么样子。于是这一只文件从 `index.ts` 导出去，
 * 调用方从自己那台存储里读出任何东西之后，过一遍 `normalizeViewState` 再喂给 `viewState`。
 *
 * 为什么非要有这道守卫（不是防御性编程的仪式）：
 * 存着的东西可能是三个版本前写坏的、别的标签页写了一半的、或用户自己打开控制台改过的。
 * 坐标写成字符串会让节点跑到 `NaN` 上（整片画布空白而没有任何报错），
 * `scale` 写成 0 会把所有节点除爆 —— `dragMath.dragTo` 里那个"不必兜底"的凭据就是这里给的地板。
 */
import type { CanvasPoint, CanvasViewState, CanvasViewport } from '../types.ts'
import { IDENTITY, clampScale } from '../engine/viewportMath.ts'

export function emptyViewState(): CanvasViewState {
  return { viewport: IDENTITY, positions: {}, collapsed: {}, grid: false, unassignedOnly: false }
}

/**
 * 一份来路不明的读数 → 三个形状都合法的值。
 *
 * 每条都有具体的坏形状对着（见文件头那两种）。
 */
export function normalizeViewState(input: unknown, fallback: CanvasViewState = emptyViewState()): CanvasViewState {
  if (!isRecord(input)) return fallback
  return {
    viewport: readViewport(input.viewport, fallback.viewport),
    positions: readPoints(input.positions),
    collapsed: readFlags(input.collapsed),
    // 只认真正的 boolean：`"yes"` / `1` 这类读数一律回落（否则底纹会"自己开着"）
    grid: typeof input.grid === 'boolean' ? input.grid : (fallback.grid ?? false),
    // 同一道判据：这一格开着时整张图会淡掉一批卡，"自己开着"比底纹自己开着更难被察觉
    unassignedOnly:
      typeof input.unassignedOnly === 'boolean'
        ? input.unassignedOnly
        : (fallback.unassignedOnly ?? false),
  }
}

function readViewport(value: unknown, fallback: CanvasViewport): CanvasViewport {
  if (!isRecord(value)) return fallback
  const x = numberOr(value.x, fallback.x)
  const y = numberOr(value.y, fallback.y)
  return { x, y, scale: clampScale(numberOr(value.scale, fallback.scale)) }
}

function readPoints(value: unknown): Record<string, CanvasPoint> {
  if (!isRecord(value)) return {}
  const out: Record<string, CanvasPoint> = {}
  for (const [id, raw] of Object.entries(value)) {
    if (!isRecord(raw)) continue
    const x = raw.x
    const y = raw.y
    if (typeof x === 'number' && typeof y === 'number' && Number.isFinite(x) && Number.isFinite(y)) {
      out[id] = { x, y }
    }
  }
  return out
}

function readFlags(value: unknown): Record<string, boolean> {
  if (!isRecord(value)) return {}
  const out: Record<string, boolean> = {}
  for (const [id, raw] of Object.entries(value)) {
    if (typeof raw === 'boolean') out[id] = raw
  }
  return out
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function numberOr(value: unknown, fallback: number): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}
