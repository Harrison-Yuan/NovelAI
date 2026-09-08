/**
 * 「上次开着哪几章」的快照 —— 纯函数，React 与 localStorage 都进不来。
 *
 * 为什么按作品分开存：章节 id 形如 `chapter_00001`，**每本书都有它**。
 * 一份摊平的"上次打开的章节"在换书时会把另一本书的 tab 恢复进来，
 * 而这些 id 在新书里恰好也存在 —— 于是既不报错也不空白，只是恢复了错的那几章。
 *
 * 为什么不直接持久化 store 里那个 `openedChapterIds`：App 启动第一步就是
 * `setCurrentNovel(null)`（避免闪一下上次会话的旧作品），那一步必然把它清空。
 * 这份快照说的不是"此刻开着什么"，而是"上次会话结束前开着什么"，两者本就不该同一个格子。
 *
 * 坏数据一律降级成"没有快照"而不是抛：它只是让作者少看到几个 tab，
 * 不值得为此把整个启动流程卡住。
 *
 * 已知局限：localStorage 在同一应用的所有窗口间共享，所以两个窗口开同一本书时，
 * 后写的那个会盖掉前一个的快照（下次重开只恢复最后那次的样子）。
 * 这与 store 里 `currentNovel` / `currentChapter` 的持久化同级，不影响任何内容。
 */

export interface WorkTabs {
  ids: string[]
  activeId: string | null
}

export const SESSION_TABS_KEY = 'novel.workTabs'

/** 最多记几部作品的 tab：再多就是无限增长的一本旧作品名单，挤掉最久没碰的 */
export const MAX_WORKS = 30

export const EMPTY_TABS: WorkTabs = { ids: [], activeId: null }

type Store = Record<string, WorkTabs>

function parse(raw: string | null | undefined): Store {
  if (!raw) return {}
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return {}
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
  const out: Store = {}
  for (const [workId, value] of Object.entries(parsed as Record<string, unknown>)) {
    const tabs = normalizeEntry(value)
    if (tabs) out[workId] = tabs
  }
  return out
}

function normalizeEntry(value: unknown): WorkTabs | null {
  if (!value || typeof value !== 'object') return null
  const v = value as { ids?: unknown; activeId?: unknown }
  if (!Array.isArray(v.ids)) return null
  const ids = v.ids.filter((x): x is string => typeof x === 'string')
  return {
    ids: [...new Set(ids)],
    activeId: typeof v.activeId === 'string' ? v.activeId : null,
  }
}

/**
 * 挑出属于这本书、而且这本书里还真实存在的那些 tab。
 *
 * `knownIds` 是刚拿到的章节列表 —— 快照写下之后章节可能被删了，
 * 恢复一个已经不存在的 tab 就是留一个点开的空白页。
 */
export function readTabs(
  raw: string | null | undefined,
  workId: string,
  knownIds: readonly string[],
): WorkTabs {
  if (!workId) return EMPTY_TABS
  const entry = parse(raw)[workId]
  if (!entry) return EMPTY_TABS

  const known = new Set(knownIds)
  const ids = entry.ids.filter((id) => known.has(id))
  // 激活那章可以**不在** tab 列表里（"当前章节由别处直接置入"是 store 承认的一种形状），
  // 所以它只要求"这本书里还存在"；已经被删了才退回最后一个还活着的 tab。
  const active =
    entry.activeId && known.has(entry.activeId)
      ? entry.activeId
      : (ids[ids.length - 1] ?? null)
  return { ids, activeId: active }
}

/**
 * 写下这本书这次的 tab。**空列表也要写** ——
 * 作者把 tab 全关了，重开应用就不该又冒出那几个来。
 * 去重/校验留给读那一侧（`parse`）：唯一可能塞进脏数据的是外部改过的 localStorage，
 * 而 store 的规矩本就是同一章不会有两格，在这里再立一道只是重复。
 */
export function writeTabs(
  raw: string | null | undefined,
  workId: string,
  tabs: WorkTabs,
): string {
  if (!workId) return raw ?? '{}'
  const store = parse(raw)
  delete store[workId]
  store[workId] = { ids: tabs.ids, activeId: tabs.activeId }

  // 超过上限就挤掉最久没写的那几部（重新插入即"最新"，靠的就是对象保持键序）
  const overflow = Object.keys(store).length - MAX_WORKS
  if (overflow > 0) {
    for (const stale of Object.keys(store).slice(0, overflow)) delete store[stale]
  }
  return JSON.stringify(store)
}

// ── localStorage 那层薄壳（读写都容错，快照坏不等于功能坏） ──

function readRaw(): string | null {
  try {
    return localStorage.getItem(SESSION_TABS_KEY)
  } catch {
    return null
  }
}

export function loadTabsForWork(workId: string, knownIds: readonly string[]): WorkTabs {
  return readTabs(readRaw(), workId, knownIds)
}

export function saveTabsForWork(workId: string, tabs: WorkTabs): void {
  try {
    localStorage.setItem(SESSION_TABS_KEY, writeTabs(readRaw(), workId, tabs))
  } catch {
    /* 写不进去只意味着下次重开没有 tab 恢复，不影响任何编辑 */
  }
}

/** 这份快照与那份是否等价（订阅者据此决定要不要动 localStorage） */
export function sameTabs(a: WorkTabs, b: WorkTabs): boolean {
  return (
    a.activeId === b.activeId &&
    a.ids.length === b.ids.length &&
    a.ids.every((id, i) => id === b.ids[i])
  )
}

/** 上一次镜像到快照里的那本书的 tab 状态 */
export interface MirroredTabs {
  workId: string
  tabs: WorkTabs
}

/**
 * 此刻的 tab 状态该不该写进快照。
 *
 * 只有"同一本书、列表真的变了"才写，两条否决各有其故：
 *   · 没有上一次（`prev === null`）—— 这是这本书刚进 store，此刻的列表还是上一本留下的残留，
 *     写下去就盖掉了这本书自己要恢复的那份。章节 id 形如 `chapter_00001`，每本书都有它，
 *     所以"残留"不会因为换了书而被任何过滤挡掉。
 *   · 换了书 —— 同上，那一帧的列表永远属于旧书。
 * 不写不等于丢：之后每一次增删 tab 都会写，快照始终跟上最后一次操作。
 */
export function shouldWriteTabs(
  prev: MirroredTabs | null,
  next: MirroredTabs,
): boolean {
  if (!prev || prev.workId !== next.workId) return false
  return !sameTabs(prev.tabs, next.tabs)
}
