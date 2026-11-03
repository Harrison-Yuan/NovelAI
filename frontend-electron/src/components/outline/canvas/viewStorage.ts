/**
 * 数据层 · 视图态的落点（localStorage）
 *
 * ⚠️ 这一格存在**哪**是这一刀里唯一一处"看起来可以随手选、选错了要付账"的决定：
 * 展示层的坐标、折叠状态、视角，**不许进 `outline.json`**。三条凭据：
 * · 作者 2026-11-03 那句「别把投影当事实存」（N46 同一形状）；
 * · `outline_edit._reject_invented` 会当场拒收（写侧闸门），发出去只会换来一句 400；
 * · 真漏过去也不会静默 —— 模型外的键被 `extra='allow'` 收下之后，下一次
 *   `GET /api/outline` 把它列进 `unknown_keys`，面板与注入段都**当众念出来**。
 *
 * 于是坐标的家只能在浏览器：按作品分键（换一本书不能带着上一本的布局来），
 * 并且**读不到就是没有**（不猜、不迁移、不与盘上的东西比对 —— 它本来就不是那份文件的一部分）。
 */
import type { CanvasViewState, Point, Viewport } from './outlineCanvas.types.ts'
import { IDENTITY, clampScale } from './viewportMath.ts'

const PREFIX = 'outline-canvas'

export function viewKey(projectPath: string): string {
  return `${PREFIX}:${projectPath}`
}

/** 存进去之前先过一遍形状：localStorage 里躺着的可能是三个版本前写坏的任何东西。 */
export function loadView(projectPath: string, storage?: Pick<Storage, 'getItem'>): CanvasViewState {
  const empty: CanvasViewState = { viewport: IDENTITY, positions: {}, collapsed: {} }
  if (!projectPath) return empty
  const holder = storage ?? globalThis.localStorage
  let raw: string | null = null
  try {
    raw = holder.getItem(viewKey(projectPath))
  } catch {
    return empty
  }
  if (!raw) return empty
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return empty
  }
  return normalize(parsed, empty)
}

export function saveView(projectPath: string, view: CanvasViewState, storage?: Pick<Storage, 'setItem'>): void {
  if (!projectPath) return
  const holder = storage ?? globalThis.localStorage
  try {
    holder.setItem(viewKey(projectPath), JSON.stringify({ viewport: view.viewport, positions: view.positions, collapsed: view.collapsed }))
  } catch {
    // 存不下不拦任何一次编辑：布局是**可丢**的那一半（内容才是不能丢的那一半）
  }
}

/**
 * 一份来路不明的读数 → 三个形状都合法的值。
 *
 * 每条都有具体的坏形状对着：坐标写成字符串会让节点跑到 NaN 上（整片画布空白而没有任何报错），
 * scale 写成 0 会把所有节点除爆（`dragTo` 里那一处 `scale === 0` 的兜底就是从这儿来的）。
 */
export function normalize(input: unknown, fallback: CanvasViewState): CanvasViewState {
  if (!isRecord(input)) return fallback
  return {
    viewport: readViewport(input.viewport, fallback.viewport),
    positions: readPoints(input.positions),
    collapsed: readFlags(input.collapsed),
  }
}

function readViewport(value: unknown, fallback: Viewport): Viewport {
  if (!isRecord(value)) return fallback
  const x = numberOr(value.x, fallback.x)
  const y = numberOr(value.y, fallback.y)
  return { x, y, scale: clampScale(numberOr(value.scale, fallback.scale)) }
}

function readPoints(value: unknown): Record<string, Point> {
  if (!isRecord(value)) return {}
  const out: Record<string, Point> = {}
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
