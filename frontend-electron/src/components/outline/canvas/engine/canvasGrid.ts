/**
 * 引擎层 · 网格底纹（**纯视觉**，不吸附）
 *
 * 这件事只有两个数要算：**画多大一格**、**往哪偏**。两处都必须跟世界坐标同一套矩阵，
 * 否则平移之后格子会"跑"，而作者只会觉得画面在抖。
 *
 * 两条口径：
 * · **基础格 4px**：32 / 48 / 500 / 260 / 284 / 548 全都能被 4 整除（布局常量与卡片尺寸同源）；
 *   若用 8px，500 与 284 就除不尽，底纹会和卡片的边"差半格"。
 * · **按缩放分级**：4px 细线只在 100% 以上画。缩小之后 4px 在屏幕上只剩 1–2px，
 *   线会挤成一层灰噪点（还带摩尔纹）—— 所以每退一档就把格子放大 4 倍，
 *   让屏幕上的间距始终落在 4–8px；太小（< 25%）就干脆不画。
 *
 * ⚠️ 这里**没有**任何"把坐标凑到格子上"的逻辑，那是吸附。全画布只有对齐吸附那一套
 * （`alignGuides.ts`）；两套量化规则叠在一起，会出现"参考线画了、卡却差 3px"。
 */
import type { CanvasViewport } from '../types.ts'

/** 基础格：世界坐标 4px（与布局常量同源）。 */
export const GRID_UNIT = 4

/**
 * 这一档缩放该画多大的格子（世界坐标）。`null` = 这一档不画。
 * 阈值刻意取 1 / 0.5 / 0.25 三档：每退一档乘 4，屏幕上的格距就还在 4–8px。
 */
export function gridStep(scale: number): number | null {
  if (!Number.isFinite(scale) || scale <= 0) return null
  if (scale >= 1) return GRID_UNIT
  if (scale >= 0.5) return GRID_UNIT * 4
  if (scale >= 0.25) return GRID_UNIT * 16
  return null
}

export interface GridStyle {
  backgroundSize: string
  backgroundPosition: string
}

/**
 * 底纹的 CSS 两个量。
 *
 * · `backgroundSize` = 世界格 × 缩放（屏幕像素）；
 * · `backgroundPosition` = 世界原点在屏幕上的位置，取模到一个格以内 —— 取模是为了让坐标
 *   不随平移无限增长，负的补成正的（`((x % n) + n) % n`）。
 */
export function gridStyle(viewport: CanvasViewport): GridStyle | null {
  const step = gridStep(viewport.scale)
  if (step === null) return null
  const size = step * viewport.scale
  const at = (offset: number): number => ((offset % size) + size) % size
  return {
    backgroundSize: `${size}px ${size}px`,
    backgroundPosition: `${at(viewport.x)}px ${at(viewport.y)}px`,
  }
}
