/**
 * 大纲画布窗口的**路由形状**（纯函数，谁都能拿去算 —— 包括 node 侧的化身测试）
 *
 * 这一只文件刻意**不 import 任何项目模块**（连 `@/` 都没有）：
 * `main.tsx` 在启动那一趟就要读它来决定挂哪棵树，而化身测试是 `node --test` 直接跑的
 * —— 一旦这里牵进 store/axios，那条 `@/` 别名在 node 下根本解析不了，判据会整族跑不起来
 * （同一个原因还决定了 `canvas/index.ts` 为什么不能带那份 CSS）。
 *
 * ⚠️ 这里只有"怎么拼、怎么拆"。真正开窗口（那座桥、兜底、没开作品时说哪句话）在
 * `outlineCanvasWindow.ts` —— 那一只文件才有副作用。
 */

/** 画布窗口那一条 hash 路由（主进程装载时拼的就是这一串）。 */
export const CANVAS_ROUTE = '#/outline-canvas'

/** 主进程 `open-outline-canvas-window` 那个通道名（main / preload / 这座桥三处共用）。 */
export const OPEN_CANVAS_IPC = 'open-outline-canvas-window'

/**
 * 拼一只画布窗口的 hash：`#/outline-canvas?work=<id>[&template=<id>]`。
 *
 * 带 `template` 时这扇窗开在**模板预览**：只读画这份模板的画布，头部给「套用此模板」，
 * 套用成功后才切回这本书自己的大纲。模板库那一步不再跳主区的模板详情页。
 */
export function canvasWindowHash(workId: string, templateId?: string | null): string {
  const base = `${CANVAS_ROUTE}?work=${encodeURIComponent(workId)}`
  return templateId ? `${base}&template=${encodeURIComponent(templateId)}` : base
}

/**
 * 从 `location.hash` 里读出"这一扇窗口是不是画布窗口、它该画哪一本书、是否在预览某个模板"。
 *
 * ⚠️ 只看前缀，参数按 `URLSearchParams` 拆 —— 必须与 `canvasWindowHash` **对称**：
 * 不对称的形状是"窗口开出来了，却认不出自己该画什么"，那是一整扇空白窗，
 * 而它看起来像加载慢。作品 id 里带 `/`、`?`、`%` 都不稀罕（路径派生的 id 就有），
 * 所以 encode/decode 这一对必须两头同一只函数。
 */
export function parseCanvasWindowRoute(hash: string): {
  canvas: boolean
  workId: string | null
  templateId: string | null
} {
  // 只认"整段等于"或"后面紧跟 `?`"：光 `startsWith` 会把 `#/outline-canvasaurus` 也认成画布
  // （那条判据抓到过我一次 —— 误判之后挂上去的是编辑台外壳，而它看起来像"加载慢"）
  const mine = hash === CANVAS_ROUTE || hash.startsWith(`${CANVAS_ROUTE}?`)
  if (!mine) return { canvas: false, workId: null, templateId: null }
  const query = hash.includes('?') ? hash.slice(hash.indexOf('?') + 1) : ''
  const params = new URLSearchParams(query)
  return { canvas: true, workId: params.get('work'), templateId: params.get('template') }
}
