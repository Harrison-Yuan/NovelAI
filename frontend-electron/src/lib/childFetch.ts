/**
 * 委派那一格「要不要去读子的历史」这件事的判据 —— 纯函数，React 一点都进不来。
 *
 * 为什么单独成模块：它是这次修复（P0-1 回看历史时展开委派格只剩一个 session id）
 * 唯一真正的新逻辑。判断一旦长在 hook 里，就得连 React、SSE、HTTP 一起才能观察它，
 * 而本仓的前端没有测试运行器 —— 结果就是这条规矩 0 覆盖，
 * 恰是 `docs/transcript-projection.md` §3.3 说的"TS reducer 是 0 覆盖"那个空档。
 * 抽出来之后 `node --test` 就能跑，不需要新增任何依赖。
 *
 * 规矩本身：
 * - `idle`（从没读过）与 `failed`（读过但失败，界面上有「再读一次」）→ 该读；
 * - `loading` / `ready` → 不该读。`ready` 包含"实时补丁已经在写那一格"那种情况：
 *   盘上正在流出来的东西，历史读一次反而会把更新的一份盖回去。
 */

export type ChildLoadState = 'idle' | 'loading' | 'ready' | 'failed'

export type ChildStates = Record<string, ChildLoadState>

export interface ChildDecision {
  states: ChildStates
  /** 调用方此刻该不该去 `GET /transcript` 捞这条子会话 */
  read: boolean
}

/** 已经发出去、还没回来的那些（同一拍里展开两次不该变成两个请求）。
 *  它是"此刻在途"这份事实的唯一持有者，所以住在调用方。 */
export function requestChild(
  states: ChildStates,
  sessionId: string,
  inFlight: ReadonlySet<string>,
): ChildDecision {
  const current = states[sessionId] ?? 'idle'
  if (!sessionId || inFlight.has(sessionId) || current === 'loading' || current === 'ready') {
    return { states, read: false }
  }
  return { states: { ...states, [sessionId]: 'loading' }, read: true }
}

/** 那一格里有内容了：实时补丁写进来，或者历史读回来了。两路共用一个记号，
 *  因为对"还要不要去读盘"这个问题，它们的答案相同。 */
export function markFilled(states: ChildStates, sessionId: string): ChildStates {
  if (!sessionId || states[sessionId] === 'ready') return states
  return { ...states, [sessionId]: 'ready' }
}

export function markFailed(states: ChildStates, sessionId: string): ChildStates {
  return { ...states, [sessionId]: 'failed' }
}

/** 桶被清空（换会话 / 开新一轮 / reset）时，那份"读过了"的判断必须跟着清空 ——
 *  留着它就等于对着一格空桶说"它没留下过程"，而真相是"我没去看"。 */
export function forgetChild(states: ChildStates, sessionId: string): ChildStates {
  if (!(sessionId in states)) return states
  const next = { ...states }
  delete next[sessionId]
  return next
}
