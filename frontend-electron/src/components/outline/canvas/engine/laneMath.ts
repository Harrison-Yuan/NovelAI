/**
 * 引擎层 · 分组与线的几何（纯函数）
 *
 * 分组与线都是**贴在卡片上的标签**（0 / 1 / N 个）：不是容器、不参与排布。
 * 于是它们在画布上的样子只能**从成员算出来**，绝不能反过来"把卡摆进一个框里"——
 * 后者等于要求一场戏只属于一个分组，而那是调用方的本体没有的规矩。
 *
 * · **分组** = 成员矩形的一圈包络（可以重叠、可以互相包含，因为一场戏能同时属于两组）；
 * · **线** = 成员按叙事顺序串起来的一条弧（它说的是"跨场的轨迹"，本来就不占位置）。
 *
 * ⚠️ 这里只有几何：不认得哪一列是分组、哪一列是线（那由调用方的 `schema` 点名），
 * 也不碰 DOM。色档是**从 id 算出来的稳定值** —— 同一条标签每次打开都是同一个颜色，
 * 而"随机配个色"会让作者每次重画都要重新认一遍哪条是哪条。
 */
import type { CanvasPoint } from '../types.ts'

/** 一只矩形（包络与命中区都只用这四个数）。 */
export interface CanvasRect {
  x: number
  y: number
  width: number
  height: number
}

/** CSS 里那几档 `--oc-tone-n` 的个数（改了这里要同时改样式那份）。 */
export const LANE_TONES = 8

/** 包络在成员之外让出这么多（框要能看出一圈，又不能把隔壁那条线缠死）。 */
const BAND_PAD = 18

/**
 * 一条标签的色档：`id` 的 FNV-1a 取模。
 *
 * 为什么是 hash 而不是数组下标：下标会随**别的标签被删掉**而漂色，
 * 而作者记住的是「那条蓝的是主角弧」。按 id 算，删掉中间一条，其余一个字都不变。
 */
export function laneTone(id: string): number {
  let hash = 0x811c9dc5
  for (let i = 0; i < id.length; i += 1) {
    hash ^= id.charCodeAt(i)
    hash = Math.imul(hash, 0x01000193) >>> 0
  }
  return hash % LANE_TONES
}

/** 把 style 要用的一档颜色拼成 `--oc-tone`（视图层只读这一格，不自己配色）。 */
export function laneToneVars(id: string): Record<string, string> {
  return { '--oc-tone': `var(--oc-tone-${laneTone(id)})` }
}

/**
 * 成员矩形的包络。没有成员 ⇒ `null`（画一条空框等于凭空多出一块没人要的图形）。
 *
 * 成员里若有还没算出矩形的（视口外也一样有矩形，但新建那条可能还没进布局），
 * 调用方**不许**拿 `undefined` 凑数：这里只认拿得到的那些，一个都凑不出来就是 `null`。
 */
export function laneBounds(members: CanvasRect[]): CanvasRect | null {
  if (!members.length) return null
  let left = Infinity
  let top = Infinity
  let right = -Infinity
  let bottom = -Infinity
  for (const rect of members) {
    left = Math.min(left, rect.x)
    top = Math.min(top, rect.y)
    right = Math.max(right, rect.x + rect.width)
    bottom = Math.max(bottom, rect.y + rect.height)
  }
  return {
    x: left - BAND_PAD,
    y: top - BAND_PAD,
    width: right - left + BAND_PAD * 2,
    height: bottom - top + BAND_PAD * 2,
  }
}

/**
 * 一条线依次经过的那几个点：每张卡**顶边中点**再往上抬 `lift`。
 *
 * 抬到卡上面而不是穿卡而过：线说的是"这几场连起来是同一件事"，
 * 压在正文上就把正文划花了（而卡片里的字才是作者要读的东西）。
 */
export function laneAnchors(rects: CanvasRect[], lift: number): CanvasPoint[] {
  return rects.map((rect) => ({ x: rect.x + rect.width / 2, y: rect.y - lift }))
}

/**
 * 过这几个点的一条平滑弧（Catmull-Rom 转三次贝塞尔）。
 *
 * 为什么不用折线：折线在两点之间会直直穿过第三张卡的头顶；
 * 为什么不用 `d3-shape`：这里要的只是"顺着一个序列弯过去"，两只点、三只点都算得出来。
 * 少于两个点没有线可画 ⇒ 空串（调用方据此不画这一条）。
 */
export function arcPath(points: CanvasPoint[]): string {
  if (points.length < 2) return ''
  const at = (index: number): CanvasPoint => points[Math.max(0, Math.min(points.length - 1, index))]
  const parts = [`M ${points[0].x} ${points[0].y}`]
  for (let i = 0; i < points.length - 1; i += 1) {
    const p0 = at(i - 1)
    const p1 = at(i)
    const p2 = at(i + 1)
    const p3 = at(i + 2)
    const c1 = { x: p1.x + (p2.x - p0.x) / 6, y: p1.y + (p2.y - p0.y) / 6 }
    const c2 = { x: p2.x - (p3.x - p1.x) / 6, y: p2.y - (p3.y - p1.y) / 6 }
    parts.push(`C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${p2.x} ${p2.y}`)
  }
  return parts.join(' ')
}

/**
 * 一张卡上那条**归属色条**的背景：一条标签一段，从上到下堆（多归属就是分几段）。
 *
 * 用硬分段的 `linear-gradient`（同色两停）而不是画好几个 `<div>`：色条只有 3px 宽，
 * DOM 切分在缩放下会露缝、会抖，渐变是浏览器自己按亚像素铺的。
 * 没有归属 ⇒ 空串（调用方据此**一个都不画**，不是画一根灰色的"没分组" —— 空是常态，
 * 每场戏都该有颜色会逼作者为凑色给散场乱挂标签）。
 */
export function laneStripe(tones: number[]): string {
  if (!tones.length) return ''
  const step = 100 / tones.length
  const stops = tones.map(
    (tone, index) => `var(--oc-tone-${tone}) ${(index * step).toFixed(4)}% ${((index + 1) * step).toFixed(4)}%`
  )
  return `linear-gradient(to bottom, ${stops.join(', ')})`
}
