/**
 * 视图态在这个项目里的**唯一落点**（localStorage，按作品分键）
 *
 * ⚠️ 画布组件**不碰存储**：它只把视角 / 坐标 / 折叠经 `onViewStateChange` 报出来。
 * 存哪儿、按什么键存、读回来的东西合不合法，全是这里的事。之所以要有"只有一个落点"这条规矩：
 * 坐标一会儿在 localStorage、一会儿在组件 state、一会儿进了 `outline.json`，
 * 那三个地方各有各的过期时间，而没人能说出作者看到的布局依据的是哪一份。
 *
 * 为什么坐标**绝不进 `outline.json`**（三条凭据）：
 * · 作者 2026-11-03 那句「别把投影当事实存」（N46 同一形状）；
 * · `outline_edit._reject_invented` 会当场拒收（写侧闸门），发出去只会换来一句 400；
 * · 真漏过去也不会静默 —— 模型外的键被 `extra='allow'` 收下之后，下一次
 *   `GET /api/outline` 把它列进 `unknown_keys`，面板与注入段都**当众念出来**。
 *
 * 读不到就是没有：不猜、不迁移、不与盘上的东西比对 —— 它本来就不是那份文件的一部分。
 */
import type { CanvasViewState } from './canvas/types.ts'
// ⚠️ 从**那一只文件**拿，不从 `./canvas/index.ts` 拿：出口会带进 `.tsx`（node 的
// `--experimental-strip-types` 不处理 JSX），这一族判据就跑不动了。
import { emptyViewState, normalizeViewState } from './canvas/store/viewState.ts'

const PREFIX = 'outline-canvas'

export function viewKey(projectPath: string): string {
  return `${PREFIX}:${projectPath}`
}

/** 读一份视图态：**形状坏了也只回落成缺省**（校验的产地在组件的 `normalizeViewState`）。 */
export function loadViewState(projectPath: string, storage?: Pick<Storage, 'getItem'>): CanvasViewState {
  if (!projectPath) return emptyViewState()
  const holder = storage ?? globalThis.localStorage
  let raw: string | null = null
  try {
    raw = holder.getItem(viewKey(projectPath))
  } catch {
    return emptyViewState()
  }
  if (!raw) return emptyViewState()
  try {
    return normalizeViewState(JSON.parse(raw))
  } catch {
    return emptyViewState()
  }
}

/**
 * 写一份视图态。
 *
 * 存不下**不拦任何一次编辑**：布局是可丢的那一半（内容才是不能丢的那一半），
 * 而这一句必须悄悄咽下去 —— 抛出去会让作者以为他改不动大纲。
 */
export function saveViewState(
  projectPath: string,
  view: CanvasViewState,
  storage?: Pick<Storage, 'setItem'>
): void {
  if (!projectPath) return
  const holder = storage ?? globalThis.localStorage
  try {
    holder.setItem(viewKey(projectPath), JSON.stringify({
      viewport: view.viewport,
      positions: view.positions,
      collapsed: view.collapsed,
      grid: !!view.grid,
      unassignedOnly: !!view.unassignedOnly,
    }))
  } catch {
    // 见上面那句：可丢的一半，丢了不说
  }
}
